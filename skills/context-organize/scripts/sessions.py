"""Read only a resolved primary conversation. Persist curated notes, never transcript text."""
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sqlite3
import sys
from contextlib import closing

MAX_LINE = 64 * 1024 * 1024
LIMIT = 4 * 1024 * 1024
ZONE = dt.timezone(dt.timedelta(hours=8))
FIELDS = ("目标","关联主题","适用范围","原要求","更正","当前做法","例外","已有结果","依据","待核对","下一步","相关文件")
SKIP = re.compile(r"^(?:# AGENTS\.md|<(?!(?:send_user_message_question_reply|image)\b)|## Reference|本轮只需核对本会话进度)")
RESTRICTED = re.compile(r"暂不留存|禁止留存|无痕模式|这轮不要记录|本轮不留存|不要保存本次对话|不要记录本次对话")
def key(s):
    return hashlib.sha256(s.encode()).hexdigest()[:24]


def scope_of(cwd):
    here = Path(cwd).resolve()
    root = next((p for p in (here,*here.parents) if (p/".git").exists()), here)
    return key(os.path.normcase(str(root)))


def check_privacy(g, owner):
    record=g.private(g.private(g.APP/"records",False)/owner,False)
    if g.load(record/"state.json").get("privacy"):
        raise ValueError("目标会话已禁止留存")


def chronology(c):
    return (min(c["dates"]),min(c["refs"]),c["fields"]["目标"])


def locate(g, req, *, archived_only=False):
    indexes=[p for p in g.HOME.glob("state_*.sqlite") if re.fullmatch(r"state_\d+\.sqlite",p.name)]
    if not indexes:
        raise ValueError("没有本机会话索引")
    index = g.regular(max(indexes,key=lambda p:int(p.stem.split("_")[-1])))
    sid=req.get("id")
    name=req.get("name")
    if not sid and not name:
        sid=os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID")
    if not sid and not name:
        raise ValueError("缺少会话身份，不自动选择")
    with closing(sqlite3.connect(index.as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        columns={r[1] for r in db.execute("PRAGMA table_info(threads)")}
        labels=[k for k in ("name","title") if k in columns]
        if not sid and not labels:raise ValueError("请提供精确会话标识")
        cond="id=?" if sid else "("+ " OR ".join(k+"=?" for k in labels)+")"
        extra=" AND attached_thread_parent_id IS NULL" if "attached_thread_parent_id" in columns else ""
        found=db.execute("SELECT id,cwd,rollout_path FROM threads WHERE "+cond+
                         " AND source NOT LIKE '%subagent%'"+extra,(sid,) if sid else (name,)*len(labels)).fetchall()
    if req.get("scope"):
        found=[r for r in found if scope_of(r[1])==req["scope"]]
    if len(found)!=1:
        raise ValueError("无匹配的主会话，或有同名会话。请用项目标识或精确会话标识核对。")
    sid,cwd,raw=found[0]
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,128}",sid) or not Path(cwd).is_absolute():
        raise ValueError("会话索引不完整")
    scope=scope_of(cwd)
    if not req.get("name") and not req.get("id") and scope!=g.project_id():
        raise ValueError("当前目录与原会话项目不一致")
    path=Path(raw or "")
    # A saved chapter can outlive a moved transcript. Identity and privacy
    # checks still apply and archived_only callers never open the raw path.
    if not archived_only and (not path.is_absolute() or path.resolve()!=path or
        not any(root in path.parents for root in (g.HOME/"sessions", g.HOME/"archived_sessions")) or
        not path.name.startswith("rollout-") or not path.name.endswith("-"+sid+".jsonl") or
        not g.regular(path).is_file()):
        raise ValueError("未找到可信的本机会话文件")
    check_privacy(g,key(sid))
    check_privacy(g,key(sid+"@"+scope))
    folder,temp=g.directory(sid,False)
    if g.load(folder/"state.json").get("privacy"):
        raise ValueError("目标会话已禁止留存")
    return scope,key(sid),path,sid


def visible(pl):
    role=pl.get("role")
    if role not in ("user","assistant") or pl.get("type")!="message":
        return
    if role=="assistant" and pl.get("phase") not in (None,"final_answer"):
        return
    parts=pl.get("content",[])
    text="\n".join(t.get("text","") for t in parts if t.get("type") in ("input_text","output_text","text")).strip()
    media=any(t.get("type") in ("input_image","input_file") for t in parts)
    if role=="user" and text.startswith("<in-app-browser-context") and "</in-app-browser-context>" in text:
        text=text.split("</in-app-browser-context>",1)[1].strip()
        text=re.sub(r"^## (?:My request for Codex|My request|User request):\s*","",text)
    if text.startswith("# Files mentioned by the user:"):
        text=re.split(r"## (?:My request for Codex|My request|User request):",text)[-1]
        text="\n".join(s for s in text.splitlines() if not s.startswith(("# Files","## ","Distinguish instructions","<image","</image"))).strip()
        media=True
    if text.startswith("<send_user_message_question_reply>"):
        try:
            text=" ".join(str(x.get("answer","")) for x in json.loads(text.split(">",1)[1].split("</",1)[0]))
        except (ValueError,AttributeError):
            return
    if SKIP.match(text) or (not text and not media):
        return
    return role,text,media


def stream(path,sid,stats,end=None):
    with path.open("rb") as fp:
        size=os.fstat(fp.fileno()).st_size
        if end is None:end=size
        if type(end)!=int or end>size or end<1:raise ValueError("来源长度变化")
        first=fp.readline(MAX_LINE+1)
        if len(first)>MAX_LINE or len(first)>end or not first.endswith(b"\n"):raise ValueError("会话头过长")
        obj=json.loads(first)
        if obj.get("type")!="session_meta" or obj["payload"].get("id")!=sid or "subagent" in str(obj["payload"].get("source","")).lower():
            raise ValueError("文件头与主会话不符")
        seen=set()
        digest=hashlib.sha256(first)
        line_no=1
        while fp.tell()<end:
            raw=fp.readline(min(MAX_LINE+1,end-fp.tell()))
            if not raw:break
            line_no+=1
            if len(raw)>MAX_LINE:
                digest.update(raw)
                while raw and not raw.endswith(b"\n") and fp.tell()<end:
                    raw=fp.readline(min(MAX_LINE,end-fp.tell()))
                    digest.update(raw)
                stats["oversize"]+=1
                continue
            if not raw.endswith(b"\n"):
                stats["tail"]+=1
                end-=len(raw)
                break
            digest.update(raw)
            if b'"response_item"' not in raw[:1024] and b'"event_msg"' not in raw[:1024]:
                continue
            if not any(k in raw[:1024] for k in (b'"message"',b'"user_message"',b'"agent_message"')):
                continue
            try:
                o=json.loads(raw)
                pl=o["payload"]
                if o["type"]=="event_msg":
                    if pl.get("type") not in ("user_message","agent_message"):continue
                    if stats["native"]:continue
                    pl={"role":"user" if pl["type"]=="user_message" else "assistant","type":"message",
                        "content":[{"type":"text","text":pl.get("message","")}]}
                elif o["type"]!="response_item":continue
                v=visible(pl)
                if not v:continue
                if o["type"]=="response_item": stats["native"]+=1
                if pl.get("id"):
                    if pl["id"] in seen:continue
                    seen.add(pl["id"])
                date=dt.datetime.fromisoformat(o["timestamp"].replace("Z","+00:00")).astimezone(ZONE).date().isoformat()
            except (TypeError,KeyError,ValueError,AttributeError):
                stats["damaged"]+=1
                continue
            role,text,media=v
            if RESTRICTED.search(text) and role=="user":
                raise ValueError("发现不留存指示，已停止，请核实允许整理的范围")
            stats[role]+=1
            stats["attachments"]+=int(media)
            yield line_no,date,role,text
        stats["end"]=end
        stats["version"]=digest.hexdigest()[:24]


def redact(g,text):
    text=re.sub(r"(?:https?://|/(?:Users|home|var|tmp)/)\S+","[位置略]",text)
    text=re.sub(r"\s+"," ",text).strip()
    if g.PRIVATE.search(text) or g.SENSITIVE.search(text):
        return "〔含需保护的内容，略〕"
    return text or "〔仅附件〕"


def inspect(g,path,sid,req):
    stats=collections.Counter()
    dates={}
    excerpts=[]
    pins={}
    terms=req.get("terms",[])
    anchors=set(req.get("lines",[]))
    for line,date,role,text in stream(path,sid,stats,req.get("end")):
        day=dates.setdefault(date,dict(开始=line,结束=line,提问=0,答复=0))
        day["结束"]=line
        day["提问" if role=="user" else "答复"]+=1
        pins[line]=(date,role)
        if req["action"]!="review" or (req.get("date") and date!=req["date"]):continue
        if line<req.get("start",0) or (anchors and line not in anchors):continue
        if terms and not any(t.casefold() in text.casefold() for t in terms):continue
        if req.get("role") and role!=req["role"]:continue
        if len(excerpts)>=min(req.get("limit",25),100):
            stats.setdefault("next",line)
            continue
        clean=redact(g,text)
        width=min(1500,max(20,req.get("width",180)))
        offset=max(0,req.get("offset",0))
        excerpts.append([line,date,role,clean[offset:offset+width],len(clean)>offset+width])
    return dict(stats=stats,dates=dates,preview=excerpts),pins


def execute(g,req,base):
    if not isinstance(req,dict):raise ValueError("请求必须是对象")
    if os.environ.get("CONTEXT_GUARD_SKIP_RECALL")=="1":
        return {"skipped":"privacy"}
    op=req.get("action","scan")
    if op not in ("scan","review","save","read","recall"):
        raise ValueError("可用操作 scan review save read recall")
    req["action"]=op
    root=g.private(base,False)
    if op=="recall":
        owner=None
        if req.get("name") or req.get("id"):
            scope,owner,_,_=locate(g,req,archived_only=True)
        else:
            scope=g.project_id()
            if req.get("scope",scope)!=scope:
                raise ValueError("跨项目请明确指定会话")
        files=g.private(root/scope,False)
        terms=req.get("terms",[])
        found=[]
        if not isinstance(terms,list) or not terms or not all(isinstance(t,str) and t.strip() for t in terms):raise ValueError("请给出检索主题")
        for file in files.glob("*.json"):
            if owner and file.stem!=owner:continue
            if not re.fullmatch("[a-f0-9]{24}",file.stem):continue
            try:check_privacy(g,file.stem)
            except ValueError:continue
            doc=g.load(file,LIMIT)
            if doc.get("scope")!=scope or doc.get("session")!=file.stem:continue
            for c in doc["chapters"]:
                if all(t.casefold() in g.dump(c["fields"]).casefold() for t in terms):
                    found.append(dict(会话=doc["label"],编号=file.stem[:8],主题=c))
        found.sort(key=lambda hit:(chronology(hit["主题"]),hit["编号"]))
        offset=req.get("offset",0)
        if type(offset)!=int or offset<0:raise ValueError("分页位置无效")
        return {"matches":found[offset:offset+12],"count":len(found),
                "next":offset+12 if offset+12<len(found) else None}
    scope,owner,path,sid=locate(g,req,archived_only=op=="read")
    folder=g.private(root/scope,False)
    file=folder/(owner+".json")
    prior=g.load(file,LIMIT)
    if prior and (prior.get("scope"),prior.get("session"))!=(scope,owner):
        raise ValueError("项目和会话不一致")
    revision=key(g.dump(prior))
    if op=="read":
        saved=dict(prior,chapters=sorted(prior["chapters"],key=chronology)) if prior else prior
        return {"revision":revision,"saved":saved}
    if prior and op=="save":
        prev=prior["stats"]
        if req.get("end",path.stat().st_size)<prev["end"]:raise ValueError("不能用早期快照覆盖新进度")
        if req.get("version")!=prev["version"]:
            mask=collections.Counter()
            for _ in stream(path,sid,mask,prev["end"]):pass
            if mask["version"]!=prev["version"]:raise ValueError("历史段落已变，请重新核实原有来源")
    report,pins=inspect(g,path,sid,req)
    report.update(scope=scope,session=owner,revision=revision)
    if op=="scan":
        covered={d for c in prior.get("chapters",[]) for d in c["dates"]}
        report["uncovered_dates"]=sorted(set(report["dates"])-covered)
        report["saved_end"]=prior.get("stats",{}).get("end",0)
        report["source_advanced"]=report["stats"]["end"]>report["saved_end"]
    if op=="review":
        del report["dates"]
    if op!="save":return report
    if req.get("scope")!=scope or req.get("session")!=owner or req.get("version")!=report["stats"]["version"]:
        raise ValueError("会话、项目或原始记录已经变化，请重新扫描")
    if report["stats"]["tail"] or report["stats"]["damaged"] or report["stats"]["oversize"]:
        raise ValueError("存在残缺或过长的段落，不能确认为完整来源")
    if req.get("revision")!=revision:raise ValueError("记忆已更新，请重新核对")
    label=g.checked(req.get("label"),40)
    chapters={x["fields"]["目标"]:x for x in prior.get("chapters",[])}
    if len(chapters)!=len(prior.get("chapters",[])):raise ValueError("原档案有重名主题，请核对")
    if not req.get("chapters"):raise ValueError("请提供核对过的主题")
    for entry in req["chapters"]:
        fields=entry["fields"]
        if not isinstance(fields,dict) or set(fields)-set(FIELDS) or "目标" not in fields or len(fields)<2:
            raise ValueError("主题和内容不完整")
        clean={k:g.checked(v,80 if k=="目标" else 200) for k,v in fields.items()}
        refs=sorted(set(entry["refs"]))
        if not refs or any(type(i)!=int or i not in pins for i in refs) or not any(pins[i][1]=="user" for i in refs):
            raise ValueError("请核对来源位置")
        first_user=next(i for i in refs if pins[i][1]=="user")
        if "已有结果" in fields and ("依据" not in fields or not any(i>first_user and pins[i][1]=="assistant" for i in refs)):
            raise ValueError("缺少对应结果或核对依据")
        title=clean["目标"]
        if title in chapters and chapters[title]["fields"]==clean:
            refs=sorted(set(refs+chapters[title]["refs"]))
        if title in chapters and chapters[title]["fields"]!=clean and entry.get("replace") is not True:
            raise ValueError("同名主题有更改，请先回读并提交完整版本")
        chapters[title]=dict(fields=clean,refs=refs,dates=sorted({pins[i][0] for i in refs}))
    if not chapters:raise ValueError("没有可保存的主题")
    doc=dict(scope=scope,session=owner,label=label,stats=dict(report["stats"]),
             dates=report["dates"],chapters=sorted(chapters.values(),key=chronology))
    body=g.dump(doc)
    if len(body.encode())>LIMIT:raise ValueError("请精简重复内容")
    if not root.exists():g.private(root)
    g.private(folder)
    with g.session_lock(folder):
        if g.load(file,LIMIT)!=prior:raise ValueError("另一个窗口已更新")
        if doc!=prior:g.atomic(file,body)
        verified=g.load(file,LIMIT)==doc
        if not verified:raise ValueError("保存后回读不一致")
    return dict(verified=True,changed=doc!=prior,revision=key(body),chapters=len(chapters),scope=scope,session=owner)


def main():
    os.umask(0o077)
    raw=sys.stdin.buffer.read(524289)
    if len(raw)>524288:raise ValueError("请分批提交")
    req=json.loads(raw or b"{}")
    g=runpy.run_path(str(Path(__file__).with_name("organize.py")))["engine"]()
    base=g.APP/"session-books"
    if "--workspace" in sys.argv:
        base=g.private(Path.cwd().resolve()/".context-guard",False)/"session-books"
    else:
        g.private(g.APP,False)
    return execute(g,req,base)


if __name__=="__main__":
    try:print(json.dumps(main(),ensure_ascii=False))
    except (ValueError,OSError,TypeError,KeyError,sqlite3.Error,TimeoutError) as exc:
        print(json.dumps({"error":str(exc) if type(exc)==ValueError else "本机资料无法核对，请检查格式和权限"},ensure_ascii=False))
        sys.exit(1)

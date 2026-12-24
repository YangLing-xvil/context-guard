"""Context Guard private desktop library. Only the local UI may enumerate projects."""
from collections import Counter, defaultdict
from contextlib import closing, ExitStack
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import os
import re
import sqlite3
import unicodedata

VERSION = "2.5.0"
TAG = re.compile("[a-f0-9]{24}")
TRASH = "回收站"
STALE = "记录或归属已经变化，请刷新后核对。"


def key(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:24]


def project_names(g, scopes):
    """Read directory labels only. Never follow paths obtained from the thread index."""
    labels = {}
    for path in g.HOME.glob("state_*.sqlite"):
        if not re.fullmatch(r"state_\d+\.sqlite", path.name):
            continue
        try:
            with closing(sqlite3.connect(g.regular(path).as_uri()+"?mode=ro",uri=True,timeout=.2)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                for cwd, in db.execute("SELECT DISTINCT cwd FROM threads WHERE typeof(cwd)='text'"):
                    scope = hashlib.sha256(os.path.normcase(cwd).encode()).hexdigest()[:24]
                    if scope in scopes:
                        labels[scope] = Path(cwd).name
        except (sqlite3.Error, OSError, ValueError):
            continue
    return labels


def catalog(g, folder):
    records = g.private(g.APP/"records",False)
    roots = [records]
    if folder.parent != records and folder.parent.is_dir():
        roots.append(g.private(folder.parent,False))
    paths = g.load(g.APP/"linked-projects.json", 262144)
    result, warnings = {}, []
    for root in roots:
        base = g.private(root/"knowledge",False)
        for path in sorted(base.glob("*.sqlite3")):
            scope = path.stem
            if scope!="global" and not TAG.fullmatch(scope):
                continue
            if scope in paths or scope in result:
                continue
            result[scope] = (root/"hub", "")
    for scope, loc in paths.items():
        if not TAG.fullmatch(scope) or not isinstance(loc,str):
            continue
        base = Path(loc)
        if (not base.is_absolute() or base.name!="knowledge" or base.resolve()!=base or
                base.parent.name!=".context-guard" or not (base/(scope+".sqlite3")).is_file()):
            warnings.append("已关联项目不可用 · "+scope[:6])
            continue
        result[scope] = (records/"hub", base.parent.parent.name)
    result.setdefault("global",(records/"hub",""))
    names = project_names(g, result)
    current = g.project_id()
    here = Path.cwd().resolve()
    names[current] = next((p for p in (here,*here.parents) if (p/".git").exists()),here).name
    for scope,(context,label) in list(result.items()):
        label = "全局记忆" if scope=="global" else label or names.get(scope) or "项目 "+scope[:6]
        result[scope] = (context, label)
    return result,warnings


def collect(g, db, scope):
    """Represent an entire reviewed rule together. Never truncate supporting cards."""
    if db is None:
        return []
    items = []
    def row(kind, identity, title, fields, pack="", stage="", stamp="", extra=None, rev=None):
        rid = key(scope,kind,identity)
        meta = extra or {}
        items.append(dict(id=rid,scope=scope,kind=kind,title=title,fields=fields,pack=pack,
                          stage=stage,stamp=stamp,ver=key(rid,title,fields,pack,stage,rev,stamp,meta),
                          _meta=meta, session=meta.get("owner","")[:7] if kind=="会话摘要" else ""))
    groups = defaultdict(dict)
    for owner,goal,field,value in db.execute(
            "SELECT r.owner,r.goal,r.field,f.value FROM refs r JOIN facts f ON f.id=r.fact AND f.field=r.field"):
        groups[owner,goal][field]=value
    dates = {}
    if g.has_table(db,"checkpoints"):
        dates={(o,t):s for o,t,s in db.execute("SELECT owner,goal,max(stamp) FROM checkpoints GROUP BY owner,goal")}
    for (owner,goal),fields in groups.items():
        kind = ("通用习惯" if goal.startswith("习惯·") else "全局经验") if scope=="global" else "会话摘要"
        row(kind,(owner,goal),goal,{k:fields[k] for k in g.FIELDS if k in fields},
            stamp=dates.get((owner,goal),""),extra=dict(owner=owner))
    if g.has_table(db,"hub_deleted"):
        for num,owner,title,kind,data,ts,current in db.execute("SELECT * FROM hub_deleted"):
            row(kind,("deleted",num),title,json.loads(data),stage=TRASH,stamp=ts,
                extra=dict(owner=owner,trash=num,current=current))
    if not g.has_table(db,"cards"):
        return items
    structured = dict(db.execute("SELECT goal,revision FROM rule_sets")) if g.has_table(db,"rule_sets") else {}
    grouped = defaultdict(list)
    for cid,title,pack,status,body,proof,rev,ts in db.execute("SELECT * FROM cards ORDER BY id"):
        if title in structured:
            grouped[title].append((cid,pack,status,body,proof,rev,ts))
        else:
            row("知识卡",cid,title,dict(内容=body,证据=proof),pack,status,ts,dict(cards=[(cid,rev)]))
    for title,records in grouped.items():
        fields={}
        for _,_,_,body,_,_,_ in records:
            idx=next((i for i in range(1,4) if body.startswith(g.RULE_PREFIX[i])),0)
            fields[g.RULE_FIELDS[idx]]=body[len(g.RULE_PREFIX[idx]):]
        aliases=[a[0] for a in db.execute("SELECT phrase FROM rule_topics WHERE goal=? ORDER BY phrase",(title,))]
        intact=(len(fields)==len(records) and len({r[2] for r in records})==1
                and g.rule_snapshot(db,title)[2]==structured[title])
        if not intact:
            # Keep previous partially retired or non-standard rules visible for inspection.
            fields={"卡片 "+str(r[0])+" · "+r[2]:r[3] for r in records}
        stage=records[0][2] if intact else "需核对"
        row("项目规则",title,title,fields,records[0][1],stage,max(r[-1] for r in records),
            dict(cards=[(r[0],r[5]) for r in records],aliases=aliases,revision=structured[title]))
    return items


def fingerprint(item):
    # Exact after conservative typography normalization. Never drop numbers or signs.
    def fold(text):
        return re.sub(r"\s+"," ",unicodedata.normalize("NFC",text)).strip().rstrip("。")
    return key(item["scope"],item["kind"],item["pack"],item["stage"],
               {k:fold(v) for k,v in item["fields"].items()})


def public(row):
    return {k:v for k,v in row.items() if not k.startswith("_")}


def listing(g, folder, query):
    sources,warnings=catalog(g,folder)
    projects=[]
    groups=Counter()
    items=[]
    for scope,(context,name) in sources.items():
        try:
            with g.library(context,scope) as db:
                part=collect(g,db,scope)
                if g.has_table(db,"hub_meta"):
                    res=db.execute("SELECT label FROM hub_meta WHERE scope=?",(scope,)).fetchone()
                    if res and scope!="global":
                        name=res[0]
                if scope!="global":
                    for entry in g.candidate_rows(db):
                        part.append(dict(id=key(scope,entry),scope=scope,kind="候选习惯",
                            title=entry["主题"],fields={"尚未生效":entry["候选"]},
                            stage="待确认",stamp="",pack="",session="",_meta={},ver=""))
        except (ValueError,sqlite3.Error,OSError,TypeError,KeyError):
            warnings.append("无法读取 "+name+" · "+scope[:6])
            continue
        active=0
        for row in part:
            row["project"]=name
            row["ui"]=row["pack"]=="前端" or bool(re.search(r"\bUI\b|界面设计|前端设计",row["title"],re.I))
            if row["stage"] not in g.RETIRED:
                active+=1
                row["match"]=fingerprint(row)
                groups[row["match"]]+=1
            items.append(row)
        if scope!="global":
            projects.append(dict(scope=scope,name=name,count=active))
    projects.sort(key=lambda p:(-p["count"],p["name"]))
    counts=Counter()
    selected=[]
    section=query.get("scope","all")
    category=query.get("kind","")
    words=str(query.get("q",""))[:120].casefold().split()
    for r in items:
        places=[r["scope"]] if r["scope"]=="global" else ["all",r["scope"]]
        if r["stage"] in g.RETIRED:
            places=["trash" if r["stage"]==TRASH else "expired"]
        else:
            if r["ui"] and r["scope"]!="global": places.append("ui")
            if r["kind"]=="会话摘要": places.append("notes")
            if r["kind"]!="候选习惯" and groups[r["match"]]>1: places.append("dupes")
        counts.update(places)
        if section not in places or (category and category not in [r["kind"],r["pack"]]):
            continue
        hay=" ".join([r["title"],r["kind"],r["project"],r["session"],r["pack"],r["stage"],
                      *r["fields"].values(),*r["_meta"].get("aliases",[])]).casefold()
        if all(word in hay for word in words):
            selected.append(r)
    if section=="dupes":
        selected.sort(key=lambda r:(r["match"],r["title"]))
    else:
        selected.sort(key=lambda r:(r["stamp"],r["id"]),reverse=True)
    underlying=sum(len(r["_meta"].get("cards",[])) for r in selected)
    start=min(max(0,int(query.get("start",0))),max(0,(len(selected)-1)//40*40))
    return dict(projects=projects,counts=counts,rows=[public(r) for r in selected[start:start+40]],
                total=len(selected),cards=underlying,start=start,warnings=warnings,current=g.project_id())



def resolve(db,g,scope,selection):
    entries={r["id"]:r for r in collect(g,db,scope)}
    rows=[]
    for obj in selection:
        if not isinstance(obj,dict):
            raise ValueError(STALE)
        r=entries.get(obj.get("id"))
        if not r or r["ver"]!=obj.get("ver") or r["stage"]=="需核对":
            raise ValueError(STALE)
        rows.append(r)
    return rows


def session_path(g,context,scope,row):
    if row["kind"]!="会话摘要":
        return None
    tag=row["_meta"]["owner"].split(":")[0]
    if not TAG.fullmatch(tag):
        return None
    root=g.knowledge_base(context,scope).parent
    parent=g.private(root,False)
    target=g.private(parent/tag,False)
    return target if target.is_dir() else None


def update_latest(g,path,scope,row,action,new,undo):
    if path is None:
        return False
    info=row["_meta"]
    binding=g.load(path/"scope.json")
    if binding.get("project",scope)!=scope:
        raise ValueError(STALE)
    old=g.recover(path).get("摘要")
    if action=="restore":
        if not info.get("current") or old:
            return False
    elif not old or g.normalize(old["目标"])!=row["title"]:
        snapshot=g.note(path/"before-compact.json")
        if snapshot and g.normalize(snapshot["摘要"]["目标"])==row["title"]:
            backup=path/"before-compact.json"
            undo[backup]=g.contents(backup)
            backup.unlink()
        return False
    elif ({k:g.normalize(v) for k,v in old.items() if k!="目标"}!=row["fields"]
          or binding.get("digest",g.summary_digest(old))!=g.summary_digest(old)):
        raise ValueError("此会话有未同步内容，请先回到原会话核对。")
    state=g.load(path/"state.json")
    if state.get("index_pending") or state.get("privacy") or state.get("paused"):
        raise ValueError("会话暂停或仍待同步，请先在原会话核实。")
    files=[g.regular(path/name) for name in
           ("latest.json","before-compact.json","scope.json","会话记忆.md","state.json")]
    for f in files:
        undo[f]=g.contents(f)
    state.pop("confirmed",None)
    g.atomic(path/"state.json",g.dump(state))
    if action=="delete":
        for f in files[:4]:
            f.unlink(missing_ok=True)
        if g.recover(path).get("摘要"):
            raise ValueError("摘要仍在使用")
    else:
        data=dict(更新时间=g.stamp(),摘要=new)
        g.save_checked(files[0],data)
        if files[1].exists():
            g.save_checked(files[1],data)
        g.atomic(files[2],g.dump(dict(project=scope,digest=g.summary_digest(new))))
        g.publish_view(path)
    return True


def facts_change(g,db,scope,row,action,fields,path,undo):
    meta=row["_meta"]
    owner=meta["owner"]
    title=row["title"]
    db.execute("""CREATE TABLE IF NOT EXISTS hub_deleted (
        id INTEGER PRIMARY KEY,owner TEXT,goal TEXT,kind TEXT,data TEXT,stamp TEXT,was_current INTEGER)""")
    if action=="restore" and db.execute("SELECT 1 FROM refs WHERE owner=?",(owner,)).fetchone():
        raise ValueError("已有同一来源的新版本，不能覆盖。")
    if action!="restore":
        db.execute("DELETE FROM refs WHERE owner=? AND goal=?",(owner,title))
    if action=="delete":
        current=update_latest(g,path,scope,row,action,None,undo)
        db.execute("INSERT INTO hub_deleted VALUES(NULL,?,?,?,?,?,?)",
                   (owner,title,row["kind"],g.dump(row["fields"]),g.stamp(),int(current)))
    else:
        if set(fields)-set(g.FIELDS[1:]) or (scope=="global" and set(fields)!={"已验证"}):
            raise ValueError("请核对摘要字段")
        normalized={k:g.checked(v) for k,v in fields.items() if v}
        new=g.clean(dict(目标=title,**normalized))
        if len(new)!=len(normalized)+1:
            raise ValueError("摘要有重复字段，请核对")
        for k,v in normalized.items():
            db.execute("INSERT OR IGNORE INTO facts(field,value) VALUES(?,?)",(k,v))
            db.execute("INSERT INTO refs SELECT ?,?,?,id FROM facts WHERE field=? AND value=?",
                       (owner,title,k,k,v))
        if scope!="global":
            g.save_segment(db,owner,title,new)
            update_latest(g,path,scope,row,action,new,undo)
        if action=="restore":
            db.execute("DELETE FROM hub_deleted WHERE id=?",(meta["trash"],))
    db.execute("DELETE FROM facts WHERE id NOT IN (SELECT fact FROM refs)")


def card_change(g,db,row,action,fields):
    meta=row["_meta"]
    rule=row["kind"]=="项目规则"
    if rule and action=="edit":
        if set(fields)!=set(row["fields"]):
            raise ValueError("必须保留完整规则字段")
        args=dict(目标=row["title"],包=row["pack"],版本=meta["revision"],
                  别名=[t for t in meta["aliases"] if t!=row["title"]])
        g.record_rule(db,dict(args,**fields))
        return
    if action=="edit":
        if set(fields)!={"内容","证据"}:
            raise ValueError("请核对内容和证据")
        diff=fields
    else:
        diff={"状态":"恢复" if action=="restore" else TRASH}
    for cid,rev in meta["cards"]:
        g.revise(db,SimpleNamespace(id=cid,rev=rev),diff)
    if rule:
        db.execute("""UPDATE rule_topics SET revision=(SELECT rev FROM cards WHERE id=rule_topics.card)
                    WHERE goal=?""",(row["title"],))
        g.seal_rule(db,row["title"])


def change(g,folder,req):
    action=req.get("op")
    scope=req.get("scope")
    sources,_=catalog(g,folder)
    if req.get("confirmed") is not True or scope not in sources:
        raise ValueError("请确认项目和操作")
    context=sources[scope][0]
    if action=="add" and scope=="global":
        title="习惯·"+g.checked(req.get("title"),60).removeprefix("习惯·")
        value=g.checked(req.get("body"))
        data=g.clean(dict(目标=title,已验证=value))
        owner=hashlib.sha256(g.normalize(title).encode()).hexdigest()
        if title=="习惯·":
            raise ValueError("请输入习惯主题")
        g.private(g.APP)
        g.private(g.APP/"records")
        outcome=g.merge_facts(context,scope,owner,data)
        if outcome.get("review_required"):
            raise ValueError("已有同名习惯，请在全局记忆中核对并编辑。")
        return {"ok":True}
    if action not in ("edit","delete","restore","merge"):
        raise ValueError("不支持该操作")
    selection=req.get("rows")
    if not isinstance(selection,list) or len(selection)!=(2 if action=="merge" else 1):
        raise ValueError("请核对所选条目")
    with g.library(context,scope) as db:
        initial=resolve(db,g,scope,selection)
    paths=[session_path(g,context,scope,r) for r in initial]
    undo={}
    with ExitStack() as stack:
        for path in sorted({p for p in paths if p}):
            stack.enter_context(g.session_lock(path))
        try:
            with g.library(context,scope,True) as db:
                rows=resolve(db,g,scope,selection)
                first=rows[0]
                if any((r["stage"]==TRASH)!=(action=="restore") for r in rows):
                    raise ValueError(STALE)
                if action=="merge":
                    other=rows[1]
                    if (first["id"]==other["id"] or first["stage"] in g.RETIRED or
                            fingerprint(first)!=fingerprint(other)):
                        raise ValueError("只能合并同一库内、字段内容一致且状态相同的记录。")
                for i in reversed(range(len(rows))):
                    row=rows[i]
                    op=("delete" if i else "edit") if action=="merge" else action
                    fields=req.get("fields") if op=="edit" else row["fields"]
                    if not isinstance(fields,dict):
                        raise ValueError("请核对修改内容")
                    if action=="merge" and i==0 and fields!=row["fields"]:
                        raise ValueError("合并不能改变保留项，请先单独编辑")
                    if op=="edit" and fields==row["fields"]:
                        continue
                    if "cards" in row["_meta"]:
                        card_change(g,db,row,op,fields)
                    else:
                        facts_change(g,db,scope,row,op,fields,paths[i],undo)
                refreshed=collect(g,db,scope)
                for i,old in enumerate(rows):
                    trash=action=="delete" or i==1
                    if not any((r["stage"]==TRASH)==trash and r["kind"]==old["kind"] and
                               r["title"]==old["title"] and
                               (r["id"]==old["id"] if "cards" in old["_meta"] else
                                r["_meta"]["owner"]==old["_meta"]["owner"]) for r in refreshed):
                        raise ValueError("写入核对未通过")
        except BaseException:
            for f,original in undo.items():
                if original is None:
                    f.unlink(missing_ok=True)
                else:
                    g.atomic(f,original)
            raise
    return {"ok":True}


class Hub:
    def __init__(self,g,folder):
        self.g,self.folder,self.closed=g,folder,False
        self.page=PAGE

    def call(self,action,data):
        if action=="close":
            self.closed=True
            return {"ok":True}
        if action=="list":
            return listing(self.g,self.folder,data)
        if action=="change":
            return change(self.g,self.folder,data)
        raise ValueError("未知操作")


PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>记忆中心 · Context Guard</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#213731;background:#f9faf7;font:14px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft Yahei",sans-serif}
button,input,select,textarea{font:inherit;color:inherit}button,select{cursor:pointer}
button{background:white;border:1px solid #d5ded9;border-radius:8px;padding:8px 13px;transition:background .14s}
button:hover{background:#eef4f0}button:disabled{opacity:.44;cursor:default}button:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible{outline:3px solid #68b99a;outline-offset:1px}
main{display:grid;grid-template-columns:248px minmax(0,1fr);height:100vh}
aside{background:#132f2c;color:#d0dad7;padding:23px 14px;overflow:auto}
.brand{display:flex;align-items:center;gap:11px;font-size:18px;font-weight:600;color:white;margin:0 8px 30px}
.brand small{display:block;color:#acc4bc;font-size:11px;letter-spacing:1px;font-weight:400}
aside h3{margin:24px 11px 7px;color:#9cb7af;font-size:12px;font-weight:500}
aside button{width:100%;display:flex;align-items:center;gap:10px;color:inherit;background:none;border:0;text-align:left;padding:10px 12px;margin:2px 0}
aside button span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:1}
aside button:hover{background:#244541}aside button[aria-current=true]{background:#325750;color:white;font-weight:600}
aside button small{font-size:12px;font-variant-numeric:tabular-nums;color:#b3cfc3}
svg{flex:none;vertical-align:middle}#shell{min-width:0;display:flex;flex-direction:column}
header,.bar,footer,.row,.tools{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header{padding:26px 30px 10px;justify-content:space-between}h1,h2,p{margin:0}h1{font-weight:650;font-size:25px;letter-spacing:-.6px}
h2{font-size:20px;line-height:1.45;overflow-wrap:anywhere}p,small,#status{color:#657771}header p{margin-top:5px;font-size:13px}
.bar{padding:10px 30px 20px}input,select,textarea,.search{background:white;border:1px solid #d6dfda;border-radius:9px;padding:10px 12px;min-width:0}
.search{display:flex;gap:10px;align-items:center;flex:1;color:#668179;padding:0 13px;min-width:180px}
.search input{border:0;background:none;flex:1;color:#253b35;padding-left:0}
.primary{background:#14644e;color:white;border-color:#14644e}.primary:hover{background:#0d4e3c}.risk{color:#a83a32}
#body{display:grid;grid-template-columns:minmax(270px,42%) minmax(0,1fr);border-top:1px solid #dce4df;flex:1;min-height:0;overflow:hidden}
#left{display:flex;flex-direction:column;border-right:1px solid #dce4df;min-width:0;min-height:0}
#list,#details{overflow:auto}#list{flex:1;padding:10px}
#list button{border:1px solid transparent;text-align:left;display:block;width:100%;padding:14px 15px;margin-bottom:2px;background:transparent}
#list button:hover{background:#f0f3f0}#list button[aria-current=true]{background:#e4f1e9;border-color:#c4ded0}
#list strong,#list .excerpt,#list .label{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#list strong{font-size:15px;margin:6px 0 3px}#list .excerpt{color:#5c6d67;font-size:13px}
.label{font-size:12px;color:#326854;overflow-wrap:anywhere}#details{background:white;padding:28px 32px}
#details h2{margin:10px 0}dl{margin:20px 0}dt{color:#386753;font-size:13px;font-weight:600;margin-bottom:5px}
dd{margin:0 0 17px;color:#283f37;line-height:1.85;white-space:pre-wrap;overflow-wrap:anywhere}
#details .tools{border-top:1px solid #e1e9e5;padding-top:19px;margin-top:20px}
footer{padding:10px 15px;border-top:1px solid #dce4df;font-size:12px}footer span{margin-right:auto}footer button{padding:4px 9px}
.notice{padding:12px 14px;background:#f5f5eb;border-radius:8px;margin:14px 0;font-size:13px;color:#655931}
#status:not(:empty){padding:8px 30px;background:#f7f1dd;color:#755316}
dialog{width:min(540px,94%);border:1px solid #d9e1dd;border-radius:16px;color:inherit;padding:24px;box-shadow:0 16px 80px #102e2833}
dialog::backdrop{background:#0b242260}dialog p{margin:10px 0;overflow-wrap:anywhere;white-space:pre-wrap}
label{display:block;margin:12px 0;font-weight:500}textarea,dialog input{display:block;width:100%;margin-top:5px;font-weight:400;resize:vertical}
dialog .tools{justify-content:flex-end;margin-top:20px}#err{color:#ae372c}
#menu{display:none}.empty{padding:30px 16px;color:#637771}
@media(max-width:1040px){main{grid-template-columns:216px minmax(0,1fr)}.bar,header,#details{padding-left:18px;padding-right:18px}}
@media(max-width:850px){main{display:block;height:auto}aside{display:none}main.open aside{display:block}#menu{display:block}#body{display:flex;flex-direction:column;overflow:visible}#left{height:40vh;border-bottom:1px solid #dce4df}#details{overflow:visible}header{padding-top:16px}h1{font-size:21px}}
</style></head>
<body><main><aside>
<div class="brand"><svg width="34" height="37" viewBox="0 0 36 36" fill="none" stroke="#a4dbc4" stroke-width="2" stroke-linejoin="round"><path d="M2 12 18 3l16 9-16 9Z" fill="#a4dbc4"/><path d="m2 18 16 9 16-9M2 24l16 9 16-9"/></svg><div>记忆中心<small>Context Guard 2.5</small></div></div>
<nav id="nav"></nav><h3>单个项目</h3><nav id="projects"></nav></aside>
<section id="shell"><header><div><h1 id="title">全部项目</h1><p id="hint"></p></div>
<div class="tools"><button id="menu">切换项目</button><button id="refresh">刷新</button><button id="exit">关闭</button></div></header>
<div class="bar"><div class="search"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
<input id="q" type="search" maxlength="120" placeholder="搜索标题、规则或项目名称" aria-label="搜索"></div>
<select id="kind" aria-label="分类"></select><button class="primary" id="new">新增全局习惯</button></div>
<div id="status" role="status"></div><div id="body">
<section id="left"><div id="list"></div><footer><span id="page"></span><button id="prev">上一页</button><button id="next">下一页</button></footer></section>
<section id="details" aria-label="记录详情"></section></div></section></main>
<dialog id="modal"><form id="form"><h2 id="action"></h2><p id="about"></p><div id="inputs"></div><p id="err" role="alert"></p>
<div class="tools"><button type="button" id="cancel">取消</button><button class="primary" id="confirm">确认</button></div></form></dialog>
<script>
'use strict'
const $=s=>document.getElementById(s),token=location.hash.slice(1)
history.replaceState(null,'',location.pathname)
const names={all:'全部项目',global:'全局记忆',ui:'UI 与前端',notes:'会话摘要',dupes:'去重合并',expired:'已过期',trash:'回收站'}
const hints={all:'跨项目浏览，知识仍归各自项目。通用习惯请看「全局记忆」。',global:'这里的通用习惯可在不同项目使用。项目规则不会自动转入。',ui:'各项目的前端规则与界面设计，保留原项目归属。',notes:'按会话和目标整理的有效摘要，不包含聊天原文。',dupes:'仅列出同一库内内容一致的候选项。先选保留项，再核对另一条。',trash:'已删除和合并移出的记录可在此恢复。',expired:'已过期的知识卡，不参与日常回读。'}
let scope='all',start=0,serial=0,timer,selected='',pending=null,anchor=null,working=false
function el(tag,text,cls){let e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e}
function btn(text,fn,cls){let b=el('button',text,cls);b.type='button';b.onclick=fn;return b}
function nav(parent,k,label,count,title){
 let b=btn('',()=>go(k));b.append(el('span',label),el('small',String(count||0)))
 b.title=title||label;b.setAttribute('aria-current',String(k===scope));b.dataset.scope=k;parent.append(b)}
async function api(path,data){
 const r=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Guard':token},body:JSON.stringify(data)})
 if(r.status===403)throw Error('入口已失效，请重新打开记忆中心。')
 const obj=await r.json();if(!r.ok)throw Error(obj.error||'请刷新重试');return obj}
function go(k){scope=k;anchor=null;selected='';$('q').value='';start=0
 document.querySelector('main').classList.remove('open')
 let opts=scope==='global'?['通用习惯','全局经验']:['会话摘要','项目规则','知识卡','候选习惯','前端','后端','数据','云服务','执行命令']
 $('kind').replaceChildren(new Option('全部分类',''),...opts.map(t=>new Option(t,t)));$('kind').hidden=k==='notes'
 refresh()}
function brief(r){return r.project+'  /  '+r.kind+(r.pack?' · '+r.pack:'')+(r.session?' · '+r.session:'')}
function ref(r){return {id:r.id,ver:r.ver}}
function detail(r){
 selected=r.id
 for(let b of $('list').children)b.setAttribute('aria-current',String(b.dataset.id===r.id))
 const box=$('details'),dl=el('dl',''),tools=el('div','','tools')
 box.replaceChildren(el('div',brief(r),'label'),el('h2',r.title),el('small',[r.stage,r.stamp?new Date(r.stamp).toLocaleString('zh-CN'):'',r.scope==='global'?'跨项目使用':'项目 '+r.scope.slice(0,6)].filter(Boolean).join(' · ')))
 for(const [k,v] of Object.entries(r.fields))if(v)dl.append(el('dt',k==='已验证'&&r.scope==='global'?'内容':k),el('dd',v))
 box.append(dl,tools)
 if(r.kind==='候选习惯'){tools.append(el('p','尚未全局使用。如需在所有项目使用，请核对后在全局记忆中新增。'));return}
 if(r.stage==='需核对'){tools.append(el('p','规则版本不一致，请先核对原项目。'));return}
 if(scope==='trash'){tools.append(btn('恢复',()=>dialog('restore',r),'primary'));return}
 tools.append(btn('编辑',()=>dialog('edit',r),'primary'),btn('删除',()=>dialog('delete',r),'risk'))
 if(scope==='dupes'){
  if(anchor&&anchor.id!==r.id&&anchor.match===r.match)tools.append(btn('合并到保留项',()=>dialog('merge',anchor,r)))
  else tools.append(btn('保留此条',()=>{anchor=r;detail(r)}))
  if(anchor)box.append(el('p','保留「'+anchor.title+'」 · '+anchor.project+'。请选择内容相同的另一条。','notice'))}
}
async function refresh(msg=''){
 const id=++serial
 try{const data=await api('list',{scope,start,q:$('q').value,kind:$('kind').value})
 if(id!==serial)return
 start=data.start
 $('status').textContent=[msg,...data.warnings].filter(Boolean).join(' · ')
 $('title').textContent=names[scope]||data.projects.find(p=>p.scope===scope)?.name||'单个项目'
 $('hint').textContent=hints[scope]||'仅此项目 · '+scope.slice(0,6)+' · 不影响其他项目的回读'
 if(data.cards)$('hint').textContent+=' · 含 '+data.cards+' 张知识卡，关联规则合并显示'
 $('new').hidden=scope!=='global'
 $('nav').replaceChildren();$('projects').replaceChildren()
 for(const [k,n] of Object.entries(names))nav($('nav'),k,n,data.counts[k])
 for(const p of data.projects){let label=p.name+(p.scope===data.current?' · 当前':'')
 if(data.projects.some(z=>z.name===p.name&&z.scope!==p.scope))label+=' · '+p.scope.slice(0,6)
 nav($('projects'),p.scope,label,p.count,p.name+' · '+p.scope.slice(0,6))}
 $('list').replaceChildren();$('list').scrollTop=0
 for(const r of data.rows){let b=btn('',()=>detail(r));b.dataset.id=r.id
 b.append(el('span',brief(r),'label'),el('strong',r.title),el('span',Object.values(r.fields).join(' · '),'excerpt'));$('list').append(b)}
 $('page').textContent=(data.total?start+1:0)+'–'+(start+data.rows.length)+' / '+data.total
 $('prev').disabled=start===0;$('next').disabled=start+40>=data.total
 if(data.rows.length)detail(data.rows.find(r=>r.id===selected)||data.rows[0])
 else{$('list').append(el('p','没有符合条件的记录','empty'));$('details').replaceChildren(el('p',scope==='dupes'?'未发现同库、同类且内容一致的重复项。':'换个关键词或分类试试。','empty'))}
 }catch(e){$('status').textContent=e.message||'请重新打开记忆中心。'}}
function dialog(op,r,second){
 const titles={edit:'编辑记录',add:'新增全局习惯',delete:'移入回收站',restore:'恢复记录',merge:'确认合并'}
 $('action').textContent=titles[op];$('inputs').replaceChildren();$('err').textContent=''
 let note=r?r.project+' · '+r.title:'此习惯可供所有项目使用。请只填经过确认的通用偏好。'
 if(op==='delete')note+='。将停止日常回读，之后可从回收站恢复。'
 if(op==='merge')note='保留「'+r.title+'」，将「'+second.title+'」移入回收站。请核对两条记录的使用范围。'
 if(r&&r.kind==='会话摘要')note+=' 当前摘要和对应的项目索引会同步更新。'
 $('about').textContent=note
 function field(k,v,max=200){let label=el('label',k),input=el('textarea','');input.value=v;input.name=k;input.rows=v.length>60?4:2;input.maxLength=max;label.append(input);$('inputs').append(label)}
 if(op==='add'){field('主题','',60);field('内容','')}
 if(op==='edit')for(const [k,v] of Object.entries(r.fields))field(k,v,r.kind==='项目规则'?100:200)
 if(op==='merge')for(const x of [r,second])$('inputs').append(el('p',x.title+' '+x.session+'\n'+Object.values(x.fields).join('\n'),'notice'))
 pending={op,scope:r?r.scope:'global',rows:r?[ref(r)]:[],confirmed:true}
 if(second){pending.rows.push(ref(second));pending.fields=r.fields}
 $('confirm').textContent=titles[op];$('modal').showModal()}
$('form').onsubmit=async e=>{e.preventDefault();if(working)return
 let fields=Object.fromEntries(new FormData(e.target));let payload={...pending}
 if(payload.op==='edit')payload.fields=fields
 if(payload.op==='add'){payload.title=fields['主题'];payload.body=fields['内容']}
 working=true;$('confirm').disabled=true
 try{await api('change',payload);$('modal').close();anchor=null;await refresh('已保存，列表已刷新。')}
 catch(e){$('err').textContent=e.message}finally{working=false;$('confirm').disabled=false}}
$('cancel').onclick=()=>$('modal').close()
$('new').onclick=()=>dialog('add')
$('refresh').onclick=()=>{anchor=null;refresh()}
$('exit').onclick=async()=>{try{await api('close',{})}finally{document.body.replaceChildren(el('p','记忆中心已关闭。','empty'));window.close()}}
$('menu').onclick=()=>document.querySelector('main').classList.toggle('open')
$('q').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{start=0;refresh()},180)}
$('kind').onchange=()=>{start=0;refresh()}
$('prev').onclick=()=>{start=Math.max(0,start-40);refresh()}
$('next').onclick=()=>{start+=40;refresh()}
go('all')
</script></body></html>"""

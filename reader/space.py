#!/usr/bin/python3 -I
"""本机个人视图。直接读取现有知识库，只在本人确认时改动其内容。"""
import argparse
import base64
import hashlib
import importlib.util
from collections import Counter
import json
import os
from pathlib import Path
import re
import sqlite3
import webbrowser
import time

APP = Path(__file__).resolve().parent
BASE = APP.parent
ACTIVE = ("已确认", "已验证", "执行中")
LOCKED = "资料库当前只读，请检查本机文件权限。"
LABELS = {
    "规则":"以后怎么做", "验收":"怎么检查做对了没有", "依据":"为什么这样定",
    "入口":"在哪操作", "目标":"当时要做什么", "决定":"已决定的做法", "约束":"要遵守的限制",
    "已验证":"已经核实的结果", "文件":"相关文件", "待核实":"还有什么没确认",
    "下一步":"接下来做什么", "内容":"记住这件事", "证据":"核对依据", "尚未生效":"可能是你的习惯"
}
TERMS = {
    "UI":"页面上能看到和操作的内容，例如按钮、表格和弹窗。",
    "px":"像素，表示界面尺寸或间距的单位。",
    "API":"软件之间约定的数据和调用接口。",
    "抽屉":"从页面边缘展开的面板。",
    "回滚":"恢复到前一个版本或状态。",
    "只读":"只能查看，不能保存修改。"
}


def engine():
    source = BASE / "guard.py"
    if source.is_symlink() or not source.is_file():
        raise ValueError("请保留完整的程序目录。")
    spec=importlib.util.spec_from_file_location("cg_local",source)
    g=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g


def explain(row):
    raw=row["title"]
    heading=re.sub(r"^(?:界面(?:\s*\d+(?:[–—-]\d+)?)?|逐页|操作|习惯|运行|前端|设计|交互)[·｜]\s*","",raw)
    fields=row["fields"]
    order=["规则","内容","决定","已验证","约束","待核实","下一步","文件","验收","证据","入口","依据"]
    ordered=[x for x in order if x in fields]+[x for x in fields if x not in order]
    pieces=[]
    original_number=re.match(r"^界面(\d+)(?:[–—-](\d+))?·",raw)
    for field in ordered:
        value=fields[field]
        if not value:
            continue
        if field=="规则" and original_number:
            first,last=original_number.groups()
            if not last:
                value=re.sub("^"+first+r"\s+","",value)
            elif int(first)<int(last)<=int(first)+15:
                numbers=list(map(str,range(int(first),int(last)+1)))
                marker=r"(?:^|(?<=[。；]))\s*("+"|".join(numbers)+r")\s+"
                if re.findall(marker,value)==numbers:
                    value=re.sub(marker,"\n",value).strip()
        label=LABELS.get(field,field)
        if field=="依据" and value in ("待验","待验证","尚未验证","未实测"):
            label="验证进度"
            value="已经记下做法，实际效果还需要检查。"
        if row["scope"]=="global":
            label="以后按这个习惯做" if row["kind"]=="通用习惯" else "可以跨项目参考的经验"
        if field=="入口":
            value=value.split("｜")[0].strip()
            if re.search(r"\.(?:js|ts|html|md|py|css|json)\b",value,re.I):
                continue
        pieces.append([label,value])
    if not pieces:
        pieces=[["记录内容",heading]]
    text=heading+" "+" ".join(v for _,v in pieces)
    glossary=[]
    for term,desc in TERMS.items():
        if term.isascii():
            hit=re.search(r"(?<![a-z])"+term+r"s?(?![a-z])",text,re.I)
        else:
            hit=term in text
        if hit:
            glossary.append([term,desc])
    return heading,pieces,glossary


def reason(r):
    if r["stage"] in ("已过期","回收站"):
        return ""
    if r["kind"]=="候选习惯":
        return "几个会话里出现过，还没有确认为通用习惯。"
    if r["stage"] in ("待核实","需核对","待确认","想法"):
        return "这条记录尚未确认，使用前先检查依据。"
    if r["fields"].get("待核实"):
        return r["fields"]["待核实"]
    proof=r["fields"].get("依据","")
    if any(x in proof for x in ("待验","未实测","尚未验证","仍需核对","待验证")):
        return "规则已记录，实际效果仍需验证。"
    return ""


def size(path):
    return path.stat().st_size if not path.is_symlink() and path.is_file() else 0


def writable(path):
    parent = path.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    return os.access(parent,os.W_OK) and (not path.exists() or os.access(path,os.W_OK))


def content_version(row):
    value=[row[k] for k in ("scope","kind","title","pack","stage","fields")]
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def assemble(rows,projects,source):
    """只合并阅读顺序。已完成结果与对应记录版本绑定。"""
    assigned=set()
    books=[]
    for proj in projects.values():
        proj.update(review=0,topics=0,finished=0)
    definitions=source.get("books",[])
    for b in definitions:
        ids=[]
        stable=set()
        for ref in b["items"]:
            r=rows.get(ref["id"])
            if not r or r["scope"]!=b["scope"] or not r["active"] or r["id"] in assigned:
                continue
            ids.append(r["id"])
            assigned.add(r["id"])
            if (content_version(r)==ref["digest"] if ref.get("digest") else r["ver"]==ref["ver"]):
                stable.add(r["id"])
                if ref["task"]:
                    r["why"]=ref["task"]
            else:
                r["why"]=r["why"] or r["fields"].get("下一步","") or ("对照更新后的「"+r["heading"]+"」核实原结论是否仍然适用。")
        if not ids:continue
        intact=len(stable)==len(b["items"])
        books.append(dict(key=b["key"],name=b["name"],scope=b["scope"],links=b["links"],ids=ids,
                          lead=b["lead"] if intact else "",changed=not intact,
                          done=[x.copy() for x in b["done"] if x["refs"] and set(x["refs"])<=stable]))
    # 新内容仅在同一个项目内按完全一致的主题名匹配；没有明确归属的单列。
    index={}
    for b in books:
        for title in [b["name"]]+[rows[i]["heading"] for i in b["ids"]]:
            index.setdefault((b["scope"],title),{})[b["key"]]=b
    for i,r in rows.items():
        if not r["active"] or i in assigned:continue
        pair=(r["scope"],r["heading"])
        matches=list(index.get(pair,{}).values())
        if len(matches)==1 and r["heading"] not in ("项目状态","资料目录","使用方式"):
            b=matches[0]
        else:
            b=dict(key="n"+i,name=r["heading"],scope=r["scope"],links=[],ids=[],lead="按原记录整理，尚未编写专题说明。",done=[],new=True)
            books.append(b)
            index.setdefault(pair,{})[b["key"]]=b
        b["ids"].append(i)
        if r["stage"]=="已验证" and not r["why"]:
            b["done"].append(dict(text=r["parts"][0][1],refs=[i]))
    for b in books:
        b["open"]=[]
        b["done"]=[x for x in b["done"] if not any(rows[i]["personal"].get("check") and not rows[i]["why"] for i in x["refs"])]
        for i in b["ids"]:
            r=rows[i]
            r["book"]=b["key"]
            p=r["personal"]
            if p.get("check"):
                r["why"]=p.get("question") or r["why"] or "这项工作还需要确认。"
            elif p.get("result") and p.get("resolved")==content_version(r):
                r["why"]=""
                b["done"].append(dict(text=p["result"],refs=[i],manual=True))
            elif p.get("result"):
                r["why"]="原记录已变化，请重新确认上次填写的结果。"
            if r["why"]:b["open"].append(i)
            r["search"]+=" "+" ".join((b["name"],b["lead"],r["why"],p.get("result",""))).casefold()
        for x in b["done"]:
            for i in x["refs"]:
                rows[i]["search"]+=" "+x["text"].casefold()
        proj=projects[b["scope"]]
        proj["topics"]+=1
        proj["review"]+=len(b["open"])
        proj["finished"]+=len(b["done"])
    return books


def session_views(g,projects,rows,books,warnings):
    library={}
    for root in [g.APP/"session-books"]:
        try:
            if not g.private(root,False).is_dir():continue
        except (ValueError,OSError):
            warnings.append("会话记忆目录不可用")
            continue
        for directory in root.iterdir():
            if not re.fullmatch("[a-f0-9]{24}",directory.name):continue
            try:
                g.private(directory,False)
                for file in directory.glob("*.json"):
                    if not re.fullmatch("[a-f0-9]{24}",file.stem):continue
                    doc=g.load(file,4*1024*1024)
                    scope=directory.name
                    if doc.get("scope")!=scope or doc.get("session")!=file.stem:
                        raise ValueError("归属不一致")
                    label=g.checked(doc["label"],40)
                    dates=sorted(doc["dates"])
                    tab=dict(scope=scope,key=scope+"."+file.stem,label=label,dates=doc["dates"],
                             span=dates[0]+" 至 "+dates[-1],sections=[],notes=[],
                             project=projects.get(scope,{}).get("name","本机项目 "+scope[:6]))
                    for topic in doc["chapters"]:
                        fields=topic["fields"]
                        title=fields["目标"]
                        names=[b["key"] for b in books if b["scope"]==scope and b["name"]==fields.get("关联主题")]
                        tab["sections"].append(dict(title=title,parts=[[k,v] for k,v in fields.items() if k not in ("目标","关联主题")],
                          book=names[0] if len(names)==1 else "",dates=topic["dates"],refs=topic["refs"]))
                    library[tab["key"]]=tab
            except (OSError,KeyError,TypeError,IndexError,ValueError):
                warnings.append("部分会话归属或内容无法核对，已跳过")
    for i,r in rows.items():
        if not r["active"] or r["kind"]!="会话摘要" or not r["thread"] or r["scope"]=="global":continue
        key=r["scope"]+"."+r["thread"]
        tab=library.setdefault(key,dict(key=key,scope=r["scope"],project=r["project"],label="会话 "+r["thread"][:7],
                                       dates={},span="",sections=[],notes=[]))
        tab["notes"].append(i)
    return sorted(library.values(),key=lambda t:(not t["sections"],t["project"],t["label"]))



class Space:
    def __init__(self,g):
        self.g=g
        self.folder,_=g.directory("local-console",False)
        self.h=g.hub()
        self.closed=False
        self.last=time.monotonic()
        self.page=(APP/"index.html").read_text(encoding="utf-8")
        for name in ("style.css","app.js"):
            self.page=self.page.replace("/*"+name+"*/",(APP/name).read_text(encoding="utf-8"))
        self.prefs=g.private(g.private(g.APP)/"space")
        self.prefs_file=self.prefs/"mine.json"
        self.labels=g.load(self.prefs/"display.json")
        self.diagrams={}
        self.rows={}
        self.projects={}
        self.paths={}

    def preferences(self):
        return self.g.load(self.prefs_file,4*1024*1024)

    def scan(self):
        g,h=self.g,self.h
        sources,warnings=h.catalog(g,self.folder)
        prefs=self.preferences()
        rows={}
        projects={}
        paths={}
        groups=Counter()
        for scope,(folder,name) in sources.items():
            try:
                path=g.regular(g.knowledge_base(folder,scope)/(scope+".sqlite3"))
                with g.library(folder,scope) as db:
                    part=h.collect(g,db,scope)
                    if g.has_table(db,'hub_meta'):
                        label=db.execute("SELECT label FROM hub_meta WHERE scope=?",(scope,)).fetchone()
                        if label and scope!="global":name=label[0]
                    if scope!="global":
                        for x in g.candidate_rows(db):
                            part.append(dict(id=h.key(scope,x),scope=scope,kind="候选习惯",title=x["主题"],
                               fields={"尚未生效":x["候选"]},stage="待确认",stamp="",pack="",session="",_meta={},ver=""))
            except (ValueError,sqlite3.Error,OSError,KeyError,TypeError):
                warnings.append("有一个资料库暂时无法读取，已保留原文件。")
                continue
            common=scope=="global"
            default,blurb,icon=self.labels.get(scope,[name,"","folder"])
            if common:
                default,blurb,icon="全局记忆","供所有项目参考的习惯和通用经验","globe"
            user=prefs.get("p."+scope,{})
            label=user.get("alias") or default
            paths[scope]=path
            info=dict(id=scope,name=label,original=name,alias=user.get("alias",""),default=default,desc=blurb,icon=icon,
                      bytes=size(path)+size(Path(str(path)+"-wal")),canWrite=writable(path),
                      count=0,cards=0,notes=0,ui=0,review=0,items=0,latest="")
            projects[scope]=info
            for r in part:
                heading,pieces,terms=explain(r)
                meta=r["_meta"]
                active=r["stage"] not in g.RETIRED
                notes=r["kind"]=="会话摘要"
                if active and r["kind"]!="候选习惯":
                    match=h.fingerprint(r)
                    groups[match]+=1
                else:
                    match=""
                mark=prefs.get("r."+r["id"],{})
                why=reason(r)
                ui=not common and (r["pack"]=="前端" or bool(re.search(r"\bUI\b|界面设计|前端设计",r["title"],re.I)))
                count=len(meta.get("cards",[]))
                if active:
                    info["count"]+=1
                    info["items"]+=int(not notes)
                    info["notes"]+=int(notes)
                    info["cards"]+=count
                    info["ui"]+=int(ui)
                    info["latest"]=max(info["latest"],r["stamp"] or "")
                text=" ".join([label,name,r["title"],r["stage"],r["kind"],r["pack"],
                               mark.get("memo",""),*r["fields"].values(),*meta.get("aliases",[])])
                rows[r["id"]]=dict(h.public(r),heading=heading,project=label,active=active,
                     thread=meta.get('owner','').split(':',1)[0] if notes else '',match=match,personal=mark,why=why,ui=ui,parts=pieces,terms=terms,
                     cards=count,search=text.casefold())
        for r in rows.values():
            r["duplicate"]=bool(r["match"] and groups[r["match"]]>1)
        books=assemble(rows,projects,g.load(self.prefs/"books.json",4*1024*1024))
        guides=g.load(self.prefs/"guide.json",512*1024)
        cases=g.load(self.prefs/"cases.json",1024*1024)
        references=g.load(self.prefs/"manual.json",2*1024*1024)
        walk=g.load(self.prefs/"walkthrough.json",2*1024*1024)
        self.diagrams={}
        for book in books:
            supplement=walk.get(book["key"],{})
            versions=supplement.get("pins",{})
            pairs=supplement.get("rows",[])
            if (supplement.get("scope")==book["scope"] and supplement.get("name")==book["name"]
                    and versions and set(versions)==set(book["ids"])
                    and all(content_version(rows[i])==digest for i,digest in versions.items())
                    and isinstance(pairs,list) and pairs and isinstance(supplement.get("title"),str)
                    and all(isinstance(pair,list) and len(pair)==2 and all(isinstance(v,str) for v in pair) for pair in pairs)):
                book["walk"]={"title":supplement["title"],"rows":pairs}
            story=cases.get(book["key"],{})
            pins=story.get("pins",{})
            book["steps"]=[]
            if (story.get("scope")==book["scope"] and story.get("title")==book["name"] and pins
                    and all(i in book["ids"] and content_version(rows[i])==value for i,value in pins.items())):
                book["steps"]=story["steps"]
                book["focus"]=story.get("focus","")
            spec=guides.get(book["name"],{})
            if spec.get("scope")!=book["scope"]:
                spec={}
            book["question"]=spec.get("question",book["name"])
            pins=spec.get("pins",{})
            items=sorted((rows[i] for i in book["ids"]),key=lambda x:x["stamp"],reverse=True)
            book["latest"]=items[0]["stamp"]
            if book.get("new") or not book.get("lead"):
                book["lead"]=next((r["fields"][field] for r in items for field in ("规则","决定","已验证","内容","待核实","约束") if r["fields"].get(field)),items[0]["heading"])
            image_groups={}
            for r in items:
                supplement=references.get(r["id"],{})
                r["manual"]=[]
                if supplement.get("scope")==book["scope"] and content_version(r)==supplement.get("pin"):
                    for entry in supplement["items"]:
                        item=entry.copy()
                        name=item.pop("file","")
                        sha=item.pop("sha","")
                        if name and sha and re.fullmatch(r"d[0-9]{1,3}",item["id"]):
                            self.diagrams[item["id"]]=(name,sha,r["id"],r["ver"])
                            item["picture"]=True
                            item["ratio"]=self.image_ratio(name)
                            item["imageGroup"]=image_groups.setdefault(sha,item["id"])
                        r["manual"].append(item)
                r["search"]+=" "+book["question"].casefold()
                r["facts"]=[[k,v] for k,v in r["fields"].items() if v]
        self.rows,self.projects,self.paths=rows,projects,paths
        return dict(sessions=session_views(g,projects,rows,books,warnings),books=books,projects=sorted(projects.values(),key=lambda x:-x["count"]),
                    rows=[{k:v for k,v in r.items() if k not in ("fields","session")}
                          | {"summary":r["parts"][0][1]} for r in rows.values()],
                    warnings=warnings,updated=g.stamp(),settings=os.access(self.prefs,os.W_OK))

    def get(self,obj):
        row=self.rows.get(obj.get("id"))
        if not row or row["ver"]!=obj.get("ver"):
            raise ValueError("条目刚刚更新过，请刷新后再试。")
        return row

    def mark(self,obj):
        name=obj.get("type")
        if name=="alias":
            scope=obj.get("scope")
            if scope not in self.projects or scope=="global":
                raise ValueError("请选择一个项目")
            k="p."+scope
            value={"alias":self.g.checked(obj["value"],36)} if obj.get("value") else {}
        else:
            r=self.get(obj)
            k="r."+r["id"]
            value=r["personal"].copy()
            if name in ("check","finish"):
                self.scan()
                r=self.get(obj)
            if name=="memo":
                if obj.get("value"):
                    value["memo"]=self.g.checked(obj["value"],200)
                else:
                    value.pop("memo",None)
            elif name=="star":
                value["star"]=not value.get("star")
            elif name=="check":
                value.update(check=True,question=self.g.checked(obj.get("value") or r["why"] or "待重新核对",200))
                value.pop("result",None)
                value.pop("resolved",None)
            elif name=="finish":
                result=obj.get("value","").strip()
                if not r["why"] or not result:
                    raise ValueError("请填写核对后的实际结果。")
                value.update(check=False,resolved=content_version(r),result=self.g.checked(result,200))
            else:
                raise ValueError("请选择要做的操作")
        with self.g.session_lock(self.prefs):
            store=self.preferences()
            if store.get(k,{})!=obj.get("before",{}):
                raise ValueError("另一个窗口已修改，请刷新后再操作。")
            if value:store[k]=value
            else:store.pop(k,None)
            if len(self.g.dump(store).encode())>4*1024*1024:
                raise ValueError("本地备注已满，请先精简旧备注。")
            self.g.atomic(self.prefs_file,self.g.dump(store))
            if self.preferences()!=store:raise ValueError("请刷新并检查备注")
        return {"ok":True}

    def image_path(self,name):
        if (not isinstance(name,str) or not re.fullmatch(r"[\w -]+\.png",name)
                or Path(name).name!=name or "\\" in name):
            raise ValueError("图稿文件名无效。")
        path=self.prefs/"images"/name
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>5*1024*1024:
            raise ValueError("本机原图暂不可用，仍可查看文字定稿。")
        return path

    def image_ratio(self,name):
        # Read only dimensions for layout. Actual pixels still require version and hash checks.
        try:
            with self.image_path(name).open("rb") as f:
                head=f.read(512)
            if head[:8]!=b"\x89PNG\r\n\x1a\n" or head[12:16]!=b"IHDR":return None
            w,h=int.from_bytes(head[16:20],"big"),int.from_bytes(head[20:24],"big")
            if 0<w<=65536 and 0<h<=65536:
                return max(0.25,min(12,round(w/h,6)))
        except (OSError,ValueError,RuntimeError):
            return None

    def diagram(self,obj):
        key=obj.get("key")
        if type(key)!=str or key not in self.diagrams:
            raise ValueError("此规则没有可用的对比图。")
        name,sha,rid,ver=self.diagrams[key]
        if obj.get("id")!=rid or obj.get("ver")!=ver:
            raise ValueError("条目或文件版本已改变，请刷新后重试。")
        path=self.image_path(name)
        body=path.read_bytes()
        if hashlib.sha256(body).hexdigest()!=sha:
            raise ValueError("原图已更改，暂时只显示文字，请核对图稿版本。")
        if not body.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("原图格式已变化。")
        return dict(content=base64.b64encode(body).decode("ascii"))

    def call(self,action,obj):
        self.last=time.monotonic()
        if action=="close":
            self.closed=True
            return {"ok":True}
        if action=="space":return self.scan()
        if action=="diagram":return self.diagram(obj)
        if action=="details":return self.get(obj)
        if action=="mark":return self.mark(obj)
        if action=="location":
            path=self.paths.get(obj.get("scope"))
            if not path:raise ValueError("资料位置已变化")
            return {"folder":str(path.parent)}
        if action=="change":
            scope=obj.get("scope")
            if scope not in self.paths or not writable(self.paths[scope]):
                raise ValueError(LOCKED)
            return self.h.change(self.g,self.folder,obj)
        raise ValueError("请刷新页面后重试")


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description="在本机查阅 Context Guard 项目手册")
    parser.add_argument("--manual",action="store_true",help="显示本机临时地址，不打开浏览器")
    parser.add_argument("--check",action="store_true",help="检查程序文件，不打开资料库")
    args=parser.parse_args()
    g=engine()
    if args.check:
        g.hub()
        g.desk()
        for name in ("index.html","app.js","style.css"):
            (APP / name).read_text(encoding="utf-8")
        print("Reader OK")
        return
    if not g.HOME.is_dir():
        raise SystemExit("请先安装 Context Guard，或检查 CODEX_HOME。")
    control=Space(g)
    server,url=g.desk().server_for(control)
    with server:
        if args.manual or not webbrowser.open(url):
            print(url,flush=True)
        print("本地记忆空间已开启。请保留本窗口，点页面右上角的「关闭」结束。",flush=True)
        while not control.closed and time.monotonic()-control.last<8*3600:
            server.handle_request()


if __name__=="__main__":
    main()

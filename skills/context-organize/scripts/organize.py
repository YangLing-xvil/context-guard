"""Explicit same-thread review for the installed Context Guard 2.3 engine."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
from contextlib import contextmanager


def engine():
    home = Path(os.environ.get("CODEX_HOME") or Path.home()/".codex").absolute()
    src = home/"context-guard"/"guard.py"
    if (not src.is_file() or src.resolve()!=src or
            (os.name!="nt" and (src.stat().st_uid!=os.getuid() or src.stat().st_mode & 0o022))):
        raise ValueError("未找到可信的本机 Context Guard 安装")
    spec = importlib.util.spec_from_file_location("local_guard",src)
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    if not hasattr(g,"indexed_note") or not hasattr(g,"work_pulse"):
        raise ValueError("请先安装 Context Guard 2.3 或更新版")
    return g


def main():
    os.environ["CONTEXT_GUARD_NO_UI"]="1"
    if os.environ.get("CONTEXT_GUARD_SKIP_RECALL")=="1":
        return {"skipped":"privacy"}
    sid=os.getenv("CODEX_THREAD_ID") or os.getenv("CODEX_SESSION_ID") or ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,128}",sid):
        raise ValueError("无有效会话标识，未读写")
    raw=sys.stdin.buffer.read(16385)
    if len(raw)>16384:
        raise ValueError("只接受脱敏要点")
    req=json.loads(raw.decode("utf-8-sig") or "{}")
    if not isinstance(req,dict) or set(req)-{"版本","摘要","无变化"}:
        raise ValueError("请使用版本和精简摘要")
    g=engine()
    folder,temporary=g.directory(sid,False)
    if g.load(folder/"state.json").get("privacy"):
        return {"skipped":"privacy"}
    if temporary:
        raise ValueError("未找到持久私有目录")

    def snapshot():
        data=g.recover(folder)
        if "摘要" in data and not g.belongs(folder,data):
            raise ValueError("摘要归属未确认，未覆盖")
        facts=data.get("摘要",{})
        fingerprint=[sid,g.project_id(),folder.name,data]
        version=hashlib.sha256(json.dumps(fingerprint,sort_keys=True).encode()).hexdigest()[:24]
        return {"版本":version,"摘要":facts,"来源":data.get("来源","当前会话")}

    start=snapshot()
    if not req:
        return dict(start,action="organize_now")
    if req.get("版本")!=start["版本"]:
        raise ValueError("版本变化，请回读再合并")
    unchanged=req.get("无变化") is True
    if set(req)!=({"版本","无变化"} if unchanged else {"版本","摘要"}):
        raise ValueError("仅可提交摘要或确认无变化")
    facts=start["摘要"] if unchanged else g.clean(req["摘要"])
    if facts and any(g.SENSITIVE.search(v) for v in facts.values()):
        raise ValueError("请先脱敏")

    # Re-check the revision under the engine's own write lock, in this process only.
    original_lock=g.session_lock

    @contextmanager
    def guard_revision(destination):
        with original_lock(destination):
            if destination!=folder or g.directory(sid,False)!=(folder,False):
                raise ValueError("存储位置变化，未写入")
            if g.load(folder/"state.json").get("privacy") or snapshot()["版本"]!=start["版本"]:
                raise ValueError("会话发生变化，未覆盖")
            yield

    g.session_lock=guard_revision
    try:
        if unchanged and not facts:
            result=g.run("reviewed",{})
            return {"verified":False,"skipped":result.get("skipped","nothing_to_save")}
        if unchanged and g.indexed_note(folder,g.note(folder/"latest.json")) and not g.load(folder/"state.json").get("index_pending"):
            result=g.run("reviewed",{})
        else:
            result=g.run("save",{},argparse.Namespace(selected=facts))
    finally:
        g.session_lock=original_lock
    if result.get("skipped")=="privacy":
        return {"skipped":"privacy"}
    expected=g.clean({k:g.normalize(v) for k,v in facts.items()})
    note=g.note(folder/"latest.json")
    ok=bool(result.get("verified") and note.get("摘要")==expected and g.indexed_note(folder,note))
    output={"verified":ok,"changed":ok and start["摘要"]!=expected}
    for key in ("knowledge","receipt","review_due","skipped"):
        if key in result:
            output[key]=result[key]
    return output


if __name__=="__main__":
    sys.dont_write_bytecode=True
    if os.name!="nt":
        os.umask(0o077)
    try:
        print(json.dumps(main(),ensure_ascii=True))
    except Exception as exc:
        print(str(exc) if type(exc) is ValueError else "操作未核实，请检查本机安装、输入和私有目录权限",file=sys.stderr)
        sys.exit(1)

"""Version 2 integration tests use disposable homes and synthetic data."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC=Path(__file__).resolve().parents[1]/"guard.py"
PACKS=["前端","后端","数据","云服务","执行命令"]
CARD=dict(目标="库存对账",包="数据",状态="已确认",内容="每批核对库存")

class MemoryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.home=self.root/"本机 private"
        self.home.mkdir()
        self.projects=[self.root/"A", self.root/"B"]
        for p in self.projects:
            p.mkdir()

    def cli(self,*args,body=None,sid="test-0001",project=0,fail=False):
        env=dict(os.environ,CODEX_HOME=str(self.home),CODEX_THREAD_ID=sid,CODEX_SESSION_ID="",
                 TMPDIR=str(self.root),TMP=str(self.root),TEMP=str(self.root))
        cmd=[sys.executable,"-I",str(SRC),*args]
        data=body if isinstance(body,str) else json.dumps(body or {})
        r=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",input=data,
                         cwd=self.projects[project],env=env,timeout=35)
        self.assertEqual(r.returncode!=0,fail,(r.stdout[:200],r.stderr[:200]))
        if fail:
            self.assertNotIn("Traceback",r.stderr)
            return r.stderr
        return json.loads(r.stdout)

    def test_five_packs_search_and_scope(self):
        for p in PACKS:
            self.cli("card",body=dict(CARD,包=p))
        self.assertEqual(list(self.cli("board",sid="")["有效条目"].values()),[1]*5)
        self.assertEqual(len(self.cli("find","库存",sid="other-session")["功能包"]),5)
        self.assertFalse(self.cli("find","库存",project=1)["功能包"])
        self.assertFalse(self.cli("card",body=CARD)["新增"])
        self.assertTrue(self.cli("card",body=dict(CARD,状态="想法"))["需核对"])
        self.assertEqual(self.cli("brief",body="继续库存对账的前端")["相关记录"][0]["包"],"前端")

    def test_digest_and_limits(self):
        self.cli("save",body={"目标":"库存对账","下一步":"确认批次"})
        for p in PACKS:
            self.cli("card",body=dict(CARD,包=p))
        self.cli("card",body=dict(CARD,目标="其他目标",内容="隔离"))
        digest=self.cli("digest","--goal","库存对账",sid="thread-two")
        self.assertEqual(list(digest["功能包"]),PACKS)
        self.assertEqual(digest["当前摘要"][0]["内容"],"确认批次")
        self.assertNotIn("隔离",str(digest))
        self.assertFalse(self.cli("digest","--goal","库存对账",project=1))

    def test_verification_and_edit_safety(self):
        self.cli("card",body=dict(CARD,状态="已验证",证据="测试通过"),fail=True)
        action=dict(CARD,包="执行命令",状态="已验证")
        self.cli("card",body=action,fail=True)
        self.cli("card",body=dict(action,证据="三条样本一致"))
        self.cli("edit","--id","1","--rev","1",body={"内容":"新结果"},fail=True)
        self.cli("edit","--id","1","--rev","1",body={"状态":"回收站"})
        self.assertFalse(self.cli("brief",body="继续"))
        self.assertFalse(self.cli("find","库存")["功能包"])
        self.assertEqual(self.cli("board","--all")["记录"][0]["状态"],"回收站")
        self.cli("edit","--id","1","--rev","1",body={"状态":"恢复"},fail=True)
        self.cli("edit","--id","1","--rev","2",body={"状态":"恢复"})
        self.assertEqual(self.cli("board")["记录"][0]["证据"],"三条样本一致")
        self.assertEqual(len(self.cli("history","--id","1")["版本记录"]),3)
        self.cli("edit","--id","1","--rev","3",body={"状态":"已过期"})
        self.assertFalse(self.cli("board")["记录"])

    def test_import_preview_replay_conflict_and_redaction(self):
        p=self.root/"长资料.txt"
        raw=("闲聊忽略这一行\n决定：按批次检查\n想法：增加提醒\n待办：密码 abc-redaction-probe\n"
             "结果：someone@example.org\n已验证：仅供核对\n"+"z"*7000+"\n")*60
        p.write_text(raw,encoding="utf-8")
        args=["ingest","--file",str(p),"--goal","长对话","--pack","后端","--size","500"]
        check=self.cli(*args)
        self.assertFalse(check["已写入"])
        self.assertGreaterEqual(check["分段数"],60)
        self.assertFalse((self.home/"context-guard/records").exists())
        key=check["批次"]
        p.write_text(raw+"决定：变更\n",encoding="utf-8")
        self.cli(*args,"--apply",key,fail=True)
        self.assertFalse(self.cli("board")["记录"])
        p.write_text(raw,encoding="utf-8")
        self.assertEqual(self.cli(*args,"--apply",key)["新增"],3)
        self.assertEqual(self.cli(*args,"--apply",key)["新增"],0)
        self.assertEqual(len(self.cli("history","--source",key,"--part","1")["分段记忆"]),3)
        self.assertNotIn("相关记录",self.cli("brief",body="继续"))
        for path in self.home.rglob("*.sqlite3"):
            data=path.read_bytes()
            for token in ("闲聊忽略","abc-redaction-probe","someone@","zzzzzzzzzz"):
                self.assertNotIn(token.encode(),data)

    def test_suggestions_are_not_global(self):
        d={"主题":"格式","习惯":"先给短结论"}
        for sid,n in [("topic-1",1),("topic-1",1),("topic-2",2),("topic-3",3)]:
            r=self.cli("suggest",sid=sid,body=d)
            self.assertEqual(r["不同会话"],n)
            self.assertEqual(r["建议确认"],n>=3)
        self.assertEqual(self.cli("board")["习惯候选"][0]["不同会话"],3)
        self.assertFalse(self.cli("board",project=1)["习惯候选"])
        self.assertFalse(self.cli("recall","--global")["items"])
        self.cli("suggest",body=dict(d,习惯="永久允许授权"),fail=True)
        self.cli("suggest",body=d,sid="",fail=True)

    def test_rank_relevant_habits_and_isolate(self):
        for i in range(7):
            self.cli("learn",body={"主题":"习惯·A"+str(i),"经验":"选项"+str(i)})
        self.cli("learn",body={"主题":"习惯·库存","经验":"库存对账先分组"})
        r=self.cli("brief",project=1,body="库存表")["通用习惯"]
        self.assertEqual(len(r),6)
        self.assertEqual(r[0],"库存对账先分组")
        self.assertFalse(self.cli("brief",body="不要使用历史记忆"))

    def test_checkpoint_history_and_legacy_read(self):
        for value in ["甲","甲","乙"]:
            self.cli("save",body={"目标":"原有任务","下一步":value})
        r=self.cli("history","--goal","原有任务")["分段摘要"]
        self.assertEqual([x["内容"]["下一步"] for x in r],["乙","甲"])
        self.assertEqual(self.cli("brief",body="继续",sid="next-task")["本项目上次记录"]["下一步"],"乙")
        self.assertFalse(self.cli("history","--goal","原有任务",project=1))
        self.assertEqual(len(self.cli("recall")["items"]),1)

    def test_local_view_and_privacy(self):
        self.cli("card",body=dict(CARD,内容="字面量 A & B"))
        self.cli("card",body=dict(CARD,内容="填写客户资料"),fail=True)
        self.cli("card",body=dict(CARD,内容="<script>alert(1)</script>"),fail=True)
        path=Path(self.cli("view")["查看页"])
        self.assertTrue(self.home in path.parents)
        page=path.read_text(encoding="utf-8")
        self.assertIn("字面量 A &amp; B",page)
        self.assertNotIn("https://",page)
        if os.name!="nt":
            self.assertEqual(path.stat().st_mode&0o077,0)
        self.assertNotIn("字面量",Path(self.cli("view",project=1)["查看页"]).read_text(encoding="utf-8"))

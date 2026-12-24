"""Invoke the installed engine and the on-demand skill in independent processes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import test_desktop

ENTRY=Path(__file__).resolve().parents[1]/"skills/context-organize/scripts/organize.py"


class Organize(unittest.TestCase):
    setUp=test_desktop.Desktop.setUp
    cli=test_desktop.Desktop.cli
    event=test_desktop.Desktop.event

    def invoke(self,req=None,bad=False,**env):
        run=subprocess.run([sys.executable,"-I",str(ENTRY)],
            input=json.dumps(req or {}),capture_output=True,encoding="utf-8",
            env=dict(os.environ,**env))
        if bad:
            self.assertNotEqual(run.returncode,0)
            return
        self.assertEqual(run.returncode,0,run.stderr)
        return json.loads(run.stdout)

    def test_below_threshold_saves_immediately_and_dedups(self):
        start=self.invoke()
        self.assertEqual(start["摘要"],self.note)
        self.assertEqual(start["action"],"organize_now")
        facts=dict(self.note,已验证="本次新增的核实结果")
        result=self.invoke(dict(版本=start["版本"],摘要=facts))
        self.assertTrue(result["changed"] and result["verified"])
        again=self.invoke(dict(版本=self.invoke()["版本"],摘要=facts))
        self.assertTrue(again["verified"])
        self.assertFalse(again["knowledge"]["updated"] or again["changed"])
        self.assertEqual(self.cli("read",{})["摘要"],facts)
        self.assertNotIn("popup",self.g.load(self.f/"state.json"))

    def test_no_prior_summary_and_no_empty_note(self):
        arg=dict(CODEX_THREAD_ID="resumed-without-note")
        start=self.invoke(**arg)
        self.assertEqual(start["摘要"],{})
        empty=self.invoke(dict(版本=start["版本"],无变化=True),**arg)
        self.assertFalse(empty["verified"])
        first=dict(目标="核对分档",决定="按录入日确定口径")
        result=self.invoke(dict(版本=start["版本"],摘要=first),**arg)
        self.assertTrue(result["verified"])
        self.assertEqual(self.invoke(**arg)["摘要"],first)
        self.assertEqual(self.invoke()["摘要"],self.note)

    def test_stale_or_other_session_refused(self):
        r=self.invoke()
        old=dict(版本=r["版本"],摘要=self.note)
        self.invoke(old,True,CODEX_THREAD_ID="independent-new")
        self.cli("save",dict(self.note,下一步="从另一个窗口更新"))
        self.invoke(old,True)
        self.assertEqual(self.invoke()["摘要"]["下一步"],"从另一个窗口更新")
        os.chdir(self.root)
        self.invoke(old,True)

    def test_privacy_and_unsanitized_content(self):
        r=self.invoke()
        self.invoke(dict(版本=r["版本"],摘要=dict(self.note,文件="客户资料")),True)
        self.invoke(dict(版本=r["版本"],原话="不能存"),True)
        self.invoke({},True,CODEX_THREAD_ID="",CODEX_SESSION_ID="")
        self.assertEqual(self.invoke()["摘要"],self.note)
        self.cli("hook",self.event("UserPromptSubmit",prompt="无痕，本轮暂停保存"))
        self.assertEqual(self.invoke(),{"skipped":"privacy"})

    def test_old_goal_keeps_decisions_not_todos(self):
        a=dict(目标="校验库存",决定="扣除退货",下一步="检查旧目标")
        self.cli("save",a)
        b=dict(目标="核对金额",决定="只使用有效行")
        out=self.invoke(dict(版本=self.invoke()["版本"],摘要=b))
        self.assertTrue(out["verified"])
        with self.g.library(self.f,self.g.project_id()) as db:
            fields=dict(db.execute("SELECT r.field, f.value FROM refs r JOIN facts f ON r.fact=f.id WHERE r.goal=?",(a["目标"],)))
        self.assertEqual(fields,{"决定":a["决定"]})

    def test_missing_index_can_be_repaired(self):
        r=self.invoke()
        with self.g.library(self.f,self.g.project_id(),True) as db:
            db.execute("DELETE FROM refs WHERE goal=?",(self.note["目标"],))
        repaired=self.invoke(dict(版本=r["版本"],无变化=True))
        self.assertTrue(repaired["verified"] and repaired["knowledge"]["updated"])
        self.assertFalse(repaired["changed"])

"""Original-thread priority and numbered handoffs, with no live chats or terminals."""
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import test_desktop


class Policy(unittest.TestCase):
    setUp=test_desktop.Desktop.setUp
    cli=test_desktop.Desktop.cli
    event=test_desktop.Desktop.event
    sample=test_desktop.Desktop.sample
    enable=test_desktop.Desktop.enable
    receive=test_desktop.Desktop.receive
    issue=test_desktop.Desktop.issue

    def test_save_is_not_reset(self):
        self.enable()
        self.g.atomic(self.g.APP/"policy.json", self.g.dump({"compact_first":True}))
        self.sample(950)
        with patch.object(self.d,"start_terminal") as launch:
            status=self.g.run("reviewed",{})
            self.assertEqual(status["percent"],95)
            self.assertTrue(status["checkpoint_verified"])
            self.assertEqual(self.g.note(self.f/"before-compact.json")["摘要"],self.note)
            self.assertEqual(self.g.run("check",{})["percent"],95)
            self.assertFalse(self.g.run("reviewed",{}).get("receipt"))
            self.assertFalse(self.g.run("reviewed",{}).get("transfer"))
            launch.assert_not_called()

    def test_first_choice_compaction_at_limit(self):
        self.enable()
        self.sample(1000)
        with patch.object(self.d,"start_terminal") as launch:
            self.g.run("hook",self.event("PreCompact"))
            self.g.run("reviewed",{})
            self.g.run("hook",self.event())
            self.g.run("hook",self.event("PostCompact"))
            self.assertIsNone(self.g.run("status",{})["percent"])
            self.assertIsNone(self.g.run("reviewed",{})["percent"])
            self.sample(230)
            self.assertEqual(self.g.run("check",{})["percent"],23)
            self.assertEqual(self.g.run("check",{})["本会话记忆"],self.note)
            launch.assert_not_called()

    def test_limit_after_unconfirmed_compaction(self):
        self.enable()
        self.sample(1000)
        self.g.run("hook",self.event("PreCompact"))
        state=self.g.load(self.f/"state.json")
        state["compact_at"]=time.time()-121
        self.g.atomic(self.f/"state.json",self.g.dump(state))
        with patch.object(self.d,"start_terminal") as launch:
            self.g.run("reviewed",{})
            self.g.run("reviewed",{})
            launch.assert_called_once()

    def test_only_current_idle_thread_can_compact(self):
        calls=[]
        details=dict(id="test-thread",cwd=str(self.cwd),status={"type":"idle"})
        def rpc(method,params):
            calls.append((method,params))
            return {"thread":details}
        def run(ok=True):
            return self.g.request_compact(rpc,"test-thread",lambda:ok)
        self.assertEqual(run(False),"host_managed")
        details["status"]["type"]="active"
        self.assertEqual(run(),"busy")
        details["status"]["type"]="notLoaded"
        self.assertEqual(run(),"host_managed")
        details["status"]["type"]="idle"
        details["cwd"]=str(self.root)
        self.assertEqual(run(),"host_managed")
        details["cwd"]=str(self.cwd)
        details["id"]="unrelated"
        self.assertEqual(run(),"host_managed")
        details["id"]="test-thread"
        self.assertEqual(run(),"requested")
        self.assertEqual([c for c in calls if c[0]!="thread/read"],
                         [("thread/compact/start",{"threadId":"test-thread"})])
        self.assertTrue(all(c[1]["includeTurns"] is False for c in calls if c[0]=="thread/read"))

    def test_handoff_chain_and_persistent_receipt(self):
        self.enable()
        self.sample(1000)
        with patch.object(self.d,"start_terminal") as launch:
            self.g.run("reviewed",{})
            code=launch.call_args.args[1]
            self.assertIn("核实第二轮",self.receive(code,"second-thread"))
            (self.d.ticket_root(self.g)/(code+".ok")).unlink()
            receipt=self.g.transfer_status(self.f)
            self.assertEqual((receipt["state"],receipt["previous"],receipt["number"]),("verified",1,2))
        receiver,_=self.g.directory("second-thread",False)
        self.assertTrue(self.g.indexed_note(receiver,self.g.note(receiver/"latest.json")))
        self.assertIn("002",(receiver/"会话记忆.md").read_text("utf8"))
        key=next(r["key"] for r in self.d.summaries(self.g,receiver) if r["current"])
        code=self.d.issue(self.g,receiver,key)
        self.assertIn("核实第二轮",self.receive(code,"third-thread"))
        third,_=self.g.directory("third-thread",False)
        self.assertEqual(self.g.sequence(third)["number"],3)
        self.assertEqual(self.g.sequence(third)["previous"],2)
        self.assertEqual(self.g.sequence(self.f)["number"],1)
        self.assertEqual(self.g.note(third/"latest.json")["摘要"],self.note)

    def test_different_subdirectory_refused(self):
        (self.cwd/".git").mkdir()
        code=self.issue()
        sub=self.cwd/"sub"
        sub.mkdir()
        os.chdir(sub)
        self.assertNotIn("核实第二轮",self.receive(code,"new-id-failed"))
        os.chdir(self.cwd)
        self.assertIn("核实第二轮",self.receive(code,"new-id-right"))

    def test_missing_index_never_rolls(self):
        self.enable()
        self.sample(1000)
        with self.g.library(self.f,self.g.project_id(),True) as db:
            db.execute("delete from refs")
        with patch.object(self.d,"start_terminal") as launch:
            self.g.run("hook",self.event())
            launch.assert_not_called()

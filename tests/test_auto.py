"""Private stores, synthetic hook events and actual installed CLI subprocesses."""
import io
import json
import os
from unittest.mock import patch
import unittest
import test_desktop


class Auto(unittest.TestCase):
    setUp = test_desktop.Desktop.setUp
    cli = test_desktop.Desktop.cli
    event = test_desktop.Desktop.event
    sample = test_desktop.Desktop.sample

    def test_no_event_pulse_checkpoint_dedup_and_readback(self):
        self.assertEqual(self.cli("pulse", {"主题":"继续"})["memory"]["本会话记忆"], self.note)
        batch = dict(新增=20871, 批次="b1")
        status = self.cli("pulse", batch)
        self.assertTrue(status["review_due"])
        self.assertEqual(status["meter"]["pending"], 2)
        self.assertIsNone(status["percent"])
        updated = dict(self.note, 下一步="回读修订结果")
        status = self.cli("pulse", dict(batch, 摘要=updated))
        self.assertTrue(status["verified"] and status["duplicate"])
        self.assertEqual(status["meter"]["to_next"], 9129)
        self.assertEqual(status["meter"]["pending"], 0)
        self.assertEqual(status["memory"]["本会话记忆"], updated)
        self.assertFalse(self.cli("pulse",dict(摘要=updated))["knowledge"]["updated"])
        self.assertTrue(self.cli("pulse",dict(无变化=True))["verified"])

    def test_one_receipt_and_no_modal(self):
        with patch.object(self.d,"spawn_alert") as spawn:
            for n in [700,710,850,851,950,970]:
                self.sample(n)
                msg=self.g.run("hook",self.event("PostToolUse",tool_use_id=str(n),tool_response="好"))
                self.assertNotIn("systemMessage",msg)
                status=self.g.run("reviewed",{})
                self.assertTrue(status["verified"])
                self.assertEqual(bool(status.get("receipt")), n==850)
            spawn.assert_not_called()
        self.g.run("hook",self.event("PreCompact"))
        self.assertEqual(self.g.note(self.f/"before-compact.json")["摘要"],self.note)
        self.g.run("hook",self.event("PostCompact"))
        self.assertNotIn("receipt_shown",self.g.load(self.f/"state.json"))
        self.assertEqual(self.cli("pulse",{})["memory"]["本会话记忆"],self.note)

    def test_repeated_stop_never_opens_a_review_dialog(self):
        self.sample(850)
        with patch.object(self.d,"spawn_alert",return_value=True) as spawn:
            stop=self.event(last_assistant_message="完成本轮")
            self.assertEqual(self.g.run("hook",stop),{})
            self.assertFalse(self.g.run("hook",stop))
            for _ in range(3):
                self.assertFalse(self.g.run("hook",dict(stop,stop_hook_active=True)))
            self.sample(960)
            self.g.run("hook",dict(stop,stop_hook_active=True))
            spawn.assert_not_called()
            self.assertTrue(self.g.load(self.f/"state.json")["review_requested"])
            self.assertTrue(self.g.run("reviewed",{})["verified"])
            self.assertNotIn("popup",self.g.load(self.f/"state.json"))
            self.assertFalse(self.g.run("hook",dict(stop,stop_hook_active=True)))

    def test_tools_do_not_create_work_or_block_stop(self):
        for i in range(20):
            message=self.g.run("hook",self.event("PostToolUse",tool_use_id=str(i),tool_response="好"))
            self.assertEqual(message,{})
        self.assertFalse(self.cli("status",{})["review_due"])
        self.assertEqual(self.g.run("hook",self.event()),{})
        self.assertTrue(self.cli("save",self.note)["verified"])
        self.assertFalse(self.g.run("hook",self.event(stop_hook_active=True)))

    def test_quiet_checkpoint_after_upgrade_preserves_pending_and_recall(self):
        self.g.atomic(self.f/"state.json",self.g.dump(dict(tool_steps=5,retry_requested=True,
                        failed=True,review_requested=True)))
        with patch.object(self.d,"spawn_alert") as spawn:
            for n in (700,850,950):
                self.sample(n)
                event=self.event("PostToolUse",tool_use_id=str(n),tool_response="文"*10300)
                self.assertEqual(self.g.run("hook",event),{})
                self.assertEqual(self.g.run("hook",self.event(turn=str(n),last_assistant_message="进度")), {})
                self.assertEqual(self.g.run("hook",self.event(turn=str(n),stop_hook_active=True)),{})
            spawn.assert_not_called()
        status=self.g.run("status",{})
        self.assertTrue(status["review_due"])
        self.assertEqual(status["meter"]["pending"],3)
        resume=self.g.run("hook",self.event("UserPromptSubmit",turn="next",prompt="继续"))
        self.assertIn("核实第二轮",str(resume))
        self.assertNotIn("本轮只需",str(resume))
        result=self.cli("save",dict(self.note,已验证="操作及回读全部完成"))
        self.assertTrue(result["verified"])
        self.assertFalse(self.cli("status",{})["review_due"])

    def test_pause_including_compaction_and_next_turn(self):
        old=(self.f/"latest.json").read_bytes()
        self.cli("hook",self.event("UserPromptSubmit",prompt="本轮只读，不保存"))
        self.assertFalse(self.cli("hook",self.event(last_assistant_message="文"*10100)))
        self.assertFalse(self.cli("hook",self.event("PreCompact")))
        self.assertFalse((self.f/"before-compact.json").exists())
        self.cli("hook",self.event("PostCompact"))
        self.assertEqual(self.cli("pulse",dict(摘要=dict(self.note,决定="忽略")))["skipped"],"privacy")
        self.assertEqual((self.f/"latest.json").read_bytes(),old)
        self.assertIn("核实第二轮",str(self.cli("hook",self.event("UserPromptSubmit",turn="back",prompt="继续"))))

    def test_isolation_and_short_question(self):
        with patch.dict(os.environ,CODEX_THREAD_ID="short-demo"):
            self.cli("pulse",dict(主题="简短问答"))
            status=self.cli("pulse",dict(无变化=True))
            self.assertFalse(status["verified"])
            self.assertFalse((self.g.directory("short-demo",False)[0]/"latest.json").exists())
        os.chdir(self.root)
        self.assertNotIn("核实第二轮",str(self.cli("pulse",dict(主题="继续"))))
        self.assertTrue(self.cli("pulse",dict(摘要=dict(目标="独立项目",决定="原件不改")))["verified"])
        os.chdir(self.cwd)
        self.assertEqual(self.cli("pulse",{})["memory"]["本会话记忆"],self.note)

    def test_index_fault_no_false_receipt_and_retry(self):
        self.sample(850)
        with patch.object(self.g,"indexed_note",return_value=False),patch.object(self.d,"spawn_alert") as spawn:
            out=self.g.run("save",{},type("Args",(),{"selected": self.note}))
            self.assertFalse(out["verified"])
            self.assertTrue(out["meter"]["index_pending"])
            self.assertNotIn("receipt",out)
            spawn.assert_called_once()
        saved=self.cli("save",self.note)
        self.assertTrue(saved["verified"] and saved["receipt"])
        self.assertFalse(saved["meter"]["index_pending"])

    def test_reject_unsafe_or_ambiguous_requests(self):
        for data in [dict(主题="https://example.test"),dict(原话="聊天"),
                     dict(新增=-1,批次="x"),dict(摘要=self.note,无变化=True),
                     dict(摘要=dict(self.note,文件="身份证"))]:
            with self.assertRaises(ValueError):
                self.g.work_pulse(io.StringIO(json.dumps(data)))
        self.assertEqual(self.cli("pulse",dict(主题="不留存")), {})
        self.assertEqual(self.cli("read",{})["摘要"],self.note)


    def test_pending_survives_compaction_without_duplicate_meter(self):
        self.cli("pulse",dict(批次="important",新增=10001))
        self.cli("hook",self.event("PreCompact"))
        self.cli("hook",self.event("PostCompact"))
        state=self.cli("pulse",dict(主题="继续"))
        self.assertTrue(state["review_due"])
        self.assertEqual(state["meter"]["estimated_added"],0)
        self.assertIn("核实第二轮",str(self.cli("hook",self.event("UserPromptSubmit",prompt="继续"))))
        self.cli("pulse",dict(无变化=True))
        self.assertFalse(self.cli("pulse",{}).get("review_due"))

    def test_readonly_store_does_not_hide_available_memory(self):
        self.sample(880)
        with patch.object(self.g,"session_lock",side_effect=PermissionError):
            result=self.g.work_pulse(io.StringIO("{}"))
            self.assertTrue(result["read_only"])
            self.assertEqual(result["memory"]["本会话记忆"],self.note)
            self.assertNotIn("verified",result)

    def test_wrong_project_hook_never_asks_to_continue(self):
        self.sample(900)
        event=dict(self.event(),cwd=str(self.root))
        self.assertEqual(self.g.run("hook",event),{})
        self.assertFalse(self.g.load(self.f/"state.json").get("retry_requested"))

    def test_client_word_is_not_customer_data(self):
        facts=dict(self.note,已验证="桌面客户端已完成核对")
        self.assertTrue(self.cli("pulse",dict(主题="客户端检查",摘要=facts))["verified"])
        with self.assertRaises(ValueError):
            self.g.work_pulse(io.StringIO(json.dumps(dict(摘要=dict(facts,文件="客户资料")))))
        self.assertEqual(self.cli("read",{})["摘要"],facts)

    def test_legacy_hook_flag_does_not_disable_work_mode_forever(self):
        state=self.f/"state.json"
        self.g.atomic(state,self.g.dump(dict(hooks_seen=True)))
        self.assertTrue(self.cli("pulse",dict(新增=10012,批次="work-old"))["review_due"])
        self.cli("hook",self.event("UserPromptSubmit",prompt="继续"))
        self.assertEqual(self.cli("pulse",dict(新增=10,批次="work-live"))["skipped"],"hooks_active")
        prior=self.g.load(state)
        prior["last_hook_at"]-=901
        self.g.atomic(state,self.g.dump(prior))
        self.assertFalse(self.cli("pulse",{})["meter"]["hooks_seen"])
        self.assertTrue(self.cli("pulse",dict(新增=10000,批次="work-resumed"))["checkpoint"])

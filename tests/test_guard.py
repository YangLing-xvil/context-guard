"""Integration tests. Every test gets synthetic events and an isolated home."""

import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[1] / "guard.py"
SID = "example-001"
SUMMARY = {"目标": "核对库存", "已验证": "总数一致", "下一步": "复核异常行"}


class GuardTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        root = Path(sandbox.name).resolve()
        self.home = root / "Codex 中文 Test"
        parent = self.home / "sessions/2026/01/02"
        parent.mkdir(parents=True)
        self.log = parent / f"rollout-test-{SID}.jsonl"
        self.repo = root / "project"
        (self.repo / ".git").mkdir(parents=True)
        self.agents = self.home / "AGENTS.md"
        self.hooks = self.home / "hooks.json"
        self.app = self.home / "context-guard"

    def cli(self, *args, body=None, sid=SID, cwd=None, fail=False, program=SRC):
        env = dict(os.environ, CONTEXT_GUARD_NO_UI="1", CODEX_HOME=str(self.home), CODEX_THREAD_ID=sid,
                   CODEX_SESSION_ID="", TMPDIR=str(self.home.parent))
        result = subprocess.run(
            [sys.executable, "-I", str(program), *args], input=json.dumps(body),
            capture_output=True, text=True, encoding="utf-8", env=env, cwd=cwd or self.repo, timeout=30,
        )
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def hook(self, name, **extra):
        event = dict(hook_event_name=name, session_id=SID, cwd=str(self.repo),
                     transcript_path=str(self.log), prompt="do not retain this",
                     tool_response="ignored")
        event.update(extra)
        return self.cli("hook", body=event)

    def append(self, obj):
        with self.log.open("a", encoding="utf-8") as stream:
            print(json.dumps(obj), file=stream)

    def sample(self, n, window=1000):
        info = dict(model_context_window=window, last_token_usage={"total_tokens": n},
                    total_token_usage={"total_tokens": 99999999})
        self.append({"type": "event_msg", "payload": {"type": "token_count", "info": info}})

    def test_install_reinstall_remove(self):
        old = "# 其他设置\n"
        self.agents.write_bytes(old.encode("utf-8"))
        prior = {"hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": "echo ok"}]}]}}
        self.hooks.write_text(json.dumps(prior))
        backup = Path(self.cli("install")["backup"])
        self.assertEqual((backup / "AGENTS.md").read_text(encoding="utf-8"), old)
        self.assertFalse(self.cli("install")["changed"])
        report = self.cli("doctor", program=self.app / "guard.py")
        self.assertTrue(report["instructions_match"] and report["program_matches"])
        self.assertEqual(list(report["registered"].values()), [1] * 5)
        self.assertEqual(len(json.loads(self.hooks.read_text(encoding="utf-8"))["hooks"]["PostToolUse"]), 2)
        self.cli("remove")
        self.assertEqual(self.agents.read_text(encoding="utf-8"), old)
        self.assertEqual(json.loads(self.hooks.read_text(encoding="utf-8")), prior)
        self.assertFalse(self.cli("remove")["changed"])

    def test_bom_config_and_crlf_round_trip(self):
        original = "# 规则\r\n保留原文\r\n".encode("utf-8")
        self.agents.write_bytes(original)
        self.hooks.write_bytes(b'\xef\xbb\xbf{"hooks":{}}')
        self.cli("install")
        self.assertFalse(self.cli("install")["changed"])
        self.assertTrue(self.cli("doctor")["instructions_match"])
        self.cli("remove")
        self.assertEqual(self.agents.read_bytes(), original)

    def test_invalid_config_no_partial_install(self):
        self.hooks.write_text("{invalid")
        self.cli("install", fail=True)
        self.assertFalse(self.agents.exists())
        self.assertFalse(self.app.exists())

    def test_symlink_rejected(self):
        target = self.home / "original"
        target.write_text("keep")
        try:
            self.agents.symlink_to(target)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows symlink creation unavailable")
            raise
        self.cli("install", fail=True)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")

    def test_read_only_status(self):
        self.sample(730)
        result = self.cli("status")
        self.assertEqual((result["percent"], result["remaining"]), (73, 270))
        self.assertFalse(self.app.exists())
        self.assertEqual(self.cli("check")["alert"], 70)

    def index(self, path, sid=SID, archived=False):
        db = sqlite3.connect(self.home / "state_5.sqlite")
        try:
            db.execute("CREATE TABLE IF NOT EXISTS threads(id TEXT, rollout_path TEXT, archived INTEGER)")
            db.execute("INSERT INTO threads VALUES(?,?,?)", (sid, str(path), archived))
            db.commit()
        finally:
            db.close()

    def test_indexed_nonstandard_layout(self):
        self.sample(723)
        moved = self.home / "sessions" / self.log.name
        self.log.rename(moved)
        self.index(moved)
        result = self.cli("status")
        self.assertEqual((result["used"], result["window"], result["percent"]), (723, 1000, 72))
        self.assertEqual(self.cli("check")["alert"], 70)

    def test_missing_local_thread_or_ambiguous_file(self):
        self.assertEqual(self.cli("status")["source"], "missing_rollout")
        self.index(self.log, sid="different-thread")
        self.index(self.log, archived=True)
        self.assertEqual(self.cli("check")["source"], "thread_not_local")
        self.assertFalse(self.app.exists())
        self.sample(990)
        self.log.with_name("rollout-copy-" + SID + ".jsonl").write_bytes(self.log.read_bytes())
        self.assertEqual(self.cli("status")["source"], "ambiguous_rollout")

    def test_index_path_scope(self):
        self.sample(980)
        moved = self.repo / self.log.name
        self.log.rename(moved)
        self.index(moved)
        self.assertEqual(self.cli("check")["source"], "unverified_path")
        self.assertFalse(self.app.exists())

    def test_invalid_index(self):
        (self.home / "state_5.sqlite").write_bytes(b"not a database")
        self.assertEqual(self.cli("status")["source"], "index_unavailable")

    def test_live_notification(self):
        event = {"method": "thread/tokenUsage/updated", "params": {
            "threadId": SID, "turnId": "t1", "tokenUsage": {
                "last": {"totalTokens": 730}, "modelContextWindow": 1000,
                "total": {"totalTokens": 123456789}}}}
        status = self.cli("observe", body=event)
        self.assertEqual((status["percent"], status["alert"]), (73, 70))
        self.assertNotIn("alert", self.cli("observe", body=event))
        self.assertIsNone(self.cli("status")["percent"])
        event["params"]["tokenUsage"]["last"]["totalTokens"] = 856
        self.assertEqual(self.cli("observe", body=event)["alert"], 85)

    def test_reject_wrong_thread_and_totals(self):
        event = {"method": "thread/tokenUsage/updated", "session_id": "other-thread",
                 "params": {"threadId": "other-thread", "tokenUsage": {
                     "last": {"totalTokens": 900}, "modelContextWindow": 1000}}}
        self.assertEqual(self.cli("observe", body=event)["source"], "unverified_event")
        event["params"]["threadId"] = SID
        data = event["params"]["tokenUsage"]
        data["total"] = data.pop("last")
        self.assertEqual(self.cli("observe", body=event)["source"], "invalid_sample")
        self.assertFalse(self.app.exists())

    def test_interval_remainder_and_verified_review(self):
        def count(tag, n):
            return self.cli("meter", "--id", tag, "--result", str(n))
        self.assertEqual(count("one", 9999)["meter"]["to_next"], 1)
        self.assertTrue(count("two", 1)["checkpoint"])
        self.assertTrue(count("two", 1)["duplicate"])
        self.assertEqual(self.cli("check")["meter"]["pending"], 1)
        self.cli("save", body={"目标": "无事实"}, fail=True)
        self.assertEqual(self.cli("status")["meter"]["pending"], 1)
        self.assertEqual(self.cli("save", body=SUMMARY)["meter"]["pending"], 0)
        self.assertEqual(count("large", 21234)["meter"]["pending"], 2)
        self.assertEqual(self.cli("reviewed")["meter"]["to_next"], 8766)
        self.assertEqual(count("new", 8766)["meter"]["pending"], 1)
        self.cli("meter", "--id", "negative", "--call", "-1", fail=True)
        self.assertEqual(self.cli("reset-meter")["meter"]["estimated_added"], 0)

    def test_hook_meter_and_privacy(self):
        self.hook("UserPromptSubmit", turn_id="unique-turn", prompt="中文ABCD")
        obj = dict(tool_use_id="unique-tool", tool_input="abcd",
                   tool_response=["敏" * 9996, {"type": "image", "data": "x" * 20000}])
        self.assertEqual(self.hook("PostToolUse", **obj),{})
        self.assertTrue(self.cli("status")["review_due"])
        self.assertFalse(self.hook("PostToolUse", **obj))
        self.assertEqual(self.cli("meter", "--id", "no", "--result", "3")["skipped"], "hooks_active")
        data = self.cli("status")
        self.assertEqual(data["meter"]["by_type"], {"user": 3, "call": 1, "result": 9996})
        self.assertIsNone(data["percent"])
        self.assertNotIn("estimate", data)
        state = next(self.app.rglob("state.json")).read_text(encoding="utf-8")
        for private in ("unique-turn", "unique-tool", "中文", "敏", "abcd"):
            self.assertNotIn(private, state)
        self.assertFalse(list(self.app.rglob("latest.json")))
        self.hook("PostCompact")
        self.assertEqual(self.cli("status")["meter"]["estimated_added"], 0)

    def test_stop_checkpoint_deferred(self):
        self.hook("UserPromptSubmit", turn_id="t1", prompt="好" * 9980)
        result = self.hook("Stop", turn_id="t1", last_assistant_message="答" * 20)
        self.assertEqual(result,{})
        self.assertEqual(self.cli("status")["meter"]["pending"],1)
        self.assertNotIn("hookSpecificOutput", result)
        follow = self.hook("UserPromptSubmit", turn_id="t2", prompt="继续")
        self.assertEqual(follow,{})
        self.assertTrue(self.cli("check")["review_due"])
        self.assertEqual(self.cli("reviewed")["meter"]["pending"], 0)

    def test_estimate_separate_from_actual_and_recalibrate(self):
        self.sample(500)
        self.cli("check")
        for idx, n, level in (("a", 100, 60), ("b", 150, 75), ("c", 100, 85)):
            r = self.cli("meter", "--id", idx, "--result", str(n))
            self.assertEqual((r["percent"], r["estimate"]["percent"], r["estimate_alert"]), (50, level, level))
        self.sample(630)
        self.assertNotIn("estimate", self.cli("check"))
        r = self.cli("meter", "--id", "d", "--call", "10")
        self.assertEqual(r["estimate"]["remaining"], 360)
        self.assertNotIn("estimate_alert", r)
        self.assertEqual(r["meter"]["estimated_added"], 360)

    def test_concurrent_duplicate_meter(self):
        def same(i):
            return self.cli("meter", "--id", "single", "--result", "10900")
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(same, range(4)))
        self.assertEqual(sum("checkpoint" in row for row in rows), 1)
        self.assertEqual(self.cli("status")["meter"]["estimated_added"], 10900)

    def test_duplicate_project_merge_and_conflict(self):
        self.assertTrue(self.cli("save", body=SUMMARY)["knowledge"]["updated"])
        self.assertFalse(self.cli("save", body=SUMMARY)["knowledge"]["updated"])
        self.cli("save", body=SUMMARY, sid="second-session")
        rows = self.cli("recall", "--goal", SUMMARY["目标"])["items"]
        self.assertEqual(len(rows), 2)
        self.assertEqual({x["来源数"] for x in rows}, {2})
        result = self.cli("save", body=dict(SUMMARY, 已验证="存在差异"))
        self.assertEqual(result["knowledge"]["review_fields"], ["已验证"])
        self.assertEqual(len(self.cli("recall")["items"]), 3)
        self.cli("save", body=SUMMARY)
        self.assertEqual(len(self.cli("recall")["items"]), 2)

    def test_independent_project_and_global(self):
        other = self.repo.parent / "second-project"
        other.mkdir()
        child = self.repo / "child"
        child.mkdir()
        self.cli("save", body=SUMMARY)
        self.assertEqual(self.cli("recall", cwd=other)["items"], [])
        self.assertEqual(len(self.cli("recall", cwd=child)["items"]), 2)
        self.assertEqual(self.cli("recall", "--global")["items"], [])
        entry = {"主题": "复核", "经验": "每次写入后回读"}
        self.assertTrue(self.cli("learn", body=entry)["updated"])
        self.assertFalse(self.cli("learn", body=entry)["updated"])
        updated = dict(entry, 经验="回读后比对")
        self.assertTrue(self.cli("learn", body=updated)["review_required"])
        prior = self.cli("recall", "--global")["items"][0]
        self.assertEqual(prior["内容"], entry["经验"])
        self.assertTrue(self.cli("learn","--replace",prior["版本"],body=updated)["updated"])
        self.assertTrue(self.cli("learn","--replace",prior["版本"],body=entry)["review_required"])
        result = self.cli("recall", "--global", cwd=other)
        self.assertEqual([x["内容"] for x in result["items"]], ["回读后比对"])
        self.cli("learn", body=dict(entry, 经验="a@example.invalid"), fail=True)

    def test_preferences_cross_project_but_no_project_leak(self):
        self.cli("learn", body={"主题":"习惯·说明","经验":"先列结论"})
        self.cli("learn", body={"主题":"测试记录","经验":"仅在搜索时出现"})
        self.cli("save", body=SUMMARY)
        other = self.repo.parent/"other"
        other.mkdir()
        event = dict(hook_event_name="UserPromptSubmit",session_id="another-user",cwd=str(other),
                     turn_id="one",prompt="继续")
        out=self.cli("hook",body=event,sid="another-user",cwd=other)
        text=out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("先列结论",text)
        self.assertNotIn("仅在搜索",text)
        self.assertNotIn("库存",text)
        again=self.cli("hook",body=dict(event,turn_id="two"),sid="another-user",cwd=other)
        self.assertIn("先列结论",again["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("库存",str(again))
        self.assertFalse(self.cli("find","库存",cwd=other)["当前项目"])
        self.assertEqual(len(self.cli("find","搜索",cwd=other)["全局"]),1)
        self.assertFalse(self.cli("hook",body=dict(event,turn_id="three",prompt="继续"),sid="another-user",cwd=self.repo))
        self.cli("hook",body=dict(event,hook_event_name="PostCompact"),sid="another-user",cwd=other)
        out=self.cli("hook",body=dict(event,turn_id="four"),sid="another-user",cwd=other)
        self.assertIn("先列结论",out["hookSpecificOutput"]["additionalContext"])

    def test_resume_and_conflict(self):
        self.cli("save",body=SUMMARY)
        self.cli("save",body=dict(SUMMARY,已验证="数量不同"),sid="test-variant")
        result=self.cli("brief",body=None)
        event=dict(hook_event_name="UserPromptSubmit",session_id="new-session",cwd=str(self.repo),
                   turn_id="two",prompt="继续")
        text=self.cli("hook",body=event,sid="new-session")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("复核异常行",text)
        self.assertIn("不同版本",text)
        self.assertNotIn("总数一致",text)
        self.assertTrue(self.cli("find","数量")["当前项目"][0]["需核对"])
        self.cli("save",body={"目标":"项目二","下一步":"检查另一个项目"},sid="new-other")
        text=self.cli("hook",body=dict(event,turn_id="three"),sid="new-session")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("候选目标",text)
        self.assertNotIn("复核异常行",text)
        self.assertNotIn("检查另一个项目",text)
        ordinary=self.hook("UserPromptSubmit",turn_id="none",prompt="今天的天气")
        self.assertIn("总数一致",ordinary["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("检查另一个项目",str(ordinary))

    def test_resume_opt_out_and_meter(self):
        self.cli("learn",body={"主题":"习惯·格式","经验":"生成表格"})
        self.assertFalse(self.hook("UserPromptSubmit",turn_id="skip",prompt="本次不要用历史记忆"))
        self.cli("meter","--id","last","--result","9999")
        out=self.hook("UserPromptSubmit",turn_id="next",prompt="文"*10010)
        self.assertIn("生成表格",out["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("systemMessage",out)
        self.assertTrue(self.cli("status")["review_due"])
        self.assertNotIn("本轮只需",str(out))
        self.assertNotIn("生成表格",next(self.app.rglob("state.json")).read_text())

    def test_linked_private_project(self):
        scope=self.cli("save",body=SUMMARY)["knowledge"]["project"]
        p=self.app/"records"/"knowledge"
        target=self.repo.parent/"private"
        p.rename(target)
        (self.app/"linked-projects.json").write_text(json.dumps({scope:str(target)}))
        self.assertEqual(len(self.cli("find","库存")["当前项目"]),2)
        self.cli("save",body=dict(SUMMARY,下一步="新进度"))
        self.assertIn("新进度",self.cli("find","新进度")["当前项目"][0]["内容"])
        self.assertFalse(p.exists())


    def test_keep_goals_retire_actions_and_filter(self):
        first = dict(SUMMARY, 约束="保持小写", 待核实="核对批次")
        self.cli("save", body=first)
        second = {"目标":"对账", "决定":"按月核对", "下一步":"确认清单"}
        merged = self.cli("save", body=second)["knowledge"]
        self.assertEqual(merged["retired_actions"], 2)
        rows = self.cli("recall", "--goal", SUMMARY["目标"])["items"]
        self.assertEqual({r["类别"] for r in rows}, {"已验证", "约束"})
        self.assertEqual(len(self.cli("recall","--group","durable")["items"]), 3)
        todo = self.cli("recall","--group","active")["items"]
        self.assertEqual([r["内容"] for r in todo], ["确认清单"])
        self.assertEqual(self.cli("read")["摘要"], second)
        self.cli("save", body=first)
        self.assertEqual(len(self.cli("recall","--group","durable")["items"]), 3)

    def test_normalization_and_conflict_labels(self):
        self.cli("save", body={"目标":"区域 A", "已验证":"确认  7 项"})
        self.cli("save", sid="second-session", body={"目标":"区域  A", "已验证":"确认 7 项"})
        rows = self.cli("recall")["items"]
        self.assertEqual((len(rows), rows[0]["来源数"], rows[0]["需核对"]), (1, 2, False))
        self.cli("save", sid="third-session", body={"目标":"区域 A", "已验证":"确认 8 项"})
        self.assertEqual([r["需核对"] for r in self.cli("recall")["items"]], [True, True])

    def test_old_index_migrates_once(self):
        self.cli("save", body=SUMMARY)
        base = self.app / "records"
        db = sqlite3.connect(next((base / "knowledge").glob("*.sqlite3")))
        try:
            db.execute("UPDATE refs SET owner=substr(owner,1,24)")
            db.commit()
        finally:
            db.close()
        self.cli("save", body={"目标":"另一目标","已验证":"核对正确"})
        self.assertEqual(len(self.cli("recall")["items"]), 2)
        self.cli("save", body=SUMMARY)
        rows = self.cli("recall", "--goal", SUMMARY["目标"])["items"]
        self.assertEqual([r["来源数"] for r in rows], [1,1])

    def test_index_retry_does_not_drop_pending(self):
        self.cli("meter","--id","a","--result","10001")
        blocked = self.app / "records" / "knowledge"
        blocked.write_text("occupied")
        out = self.cli("save", body=SUMMARY)
        self.assertTrue(out["meter"]["index_pending"])
        self.assertIn("error", out["knowledge"])
        self.assertEqual(self.cli("read")["摘要"], SUMMARY)
        self.assertEqual(self.cli("reviewed")["meter"]["pending"], 1)
        blocked.unlink()
        out = self.cli("save", body=SUMMARY)
        self.assertFalse(out["meter"]["index_pending"])
        self.assertEqual(out["meter"]["pending"], 0)
        self.assertEqual(len(self.cli("recall")["items"]), 2)

    def test_recall_pagination(self):
        for i in range(6):
            self.cli("save", sid="example-id-"+str(i), body=dict(
                SUMMARY, 目标="项目"+str(i), 约束="只读", 文件="demo.md",
                决定="核实", 待核实="复算"))
        page = self.cli("recall")
        self.assertEqual(page["next_offset"], 30)
        more = self.cli("recall", "--offset", str(page["next_offset"]))
        self.assertIsNone(more["next_offset"])
        self.assertEqual(len(more["items"]), 6)
        self.assertFalse(any(r in more["items"] for r in page["items"]))
        self.cli("recall", "--offset", "-1", fail=True)

    def test_unknown_usage(self):
        self.assertIsNone(self.cli("check")["percent"])
        self.sample(700, 0)
        self.assertIsNone(self.cli("check")["percent"])
        self.sample(True)
        self.assertIsNone(self.cli("check")["percent"])
        self.assertIn("没有", self.hook("PreCompact")["systemMessage"])
        self.assertFalse(self.app.exists())

    def test_dedup_and_crossing(self):
        self.sample(699)
        self.assertNotIn("alert", self.cli("check"))
        self.sample(700)
        self.assertEqual(self.hook("PostToolUse"),{})
        self.assertEqual(self.cli("status")["percent"],70)
        self.assertNotIn("alert", self.cli("check"))
        self.sample(300)
        self.cli("check")
        self.sample(800)
        self.assertFalse(self.hook("UserPromptSubmit"))
        self.sample(850)
        self.assertEqual(self.cli("check")["alert"], 85)
        self.assertFalse(self.hook("PostToolUse"))

    def test_jump_and_compaction(self):
        self.sample(920)
        self.assertEqual(self.cli("check")["alert"], 85)
        self.append({"type": "compacted", "timestamp": "example"})
        self.assertIsNone(self.cli("status")["percent"])
        self.hook("PostCompact")
        self.sample(740)
        self.assertEqual(self.cli("check")["alert"], 70)

    def test_custom_thresholds(self):
        self.cli("install")
        self.cli("thresholds", "60", "80")
        self.cli("thresholds", "85", "85", fail=True)
        self.sample(650)
        self.assertEqual(self.cli("check")["alert"], 60)
        self.assertEqual(self.cli("doctor")["thresholds"], [60, 80])

    def test_validated_checkpoint_and_recovery(self):
        data = dict(SUMMARY, 待核实="复核异常行")
        path = Path(self.cli("save", body=data)["saved"])
        if os.name != "nt":
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        before = path.stat().st_mtime_ns
        self.cli("save", body=data)
        self.assertEqual(before, path.stat().st_mtime_ns)
        self.assertNotIn(self.repo, path.parents)
        # A new project must not expose or overwrite the original project file.
        self.assertNotIn("摘要",self.cli("read",cwd=self.home))
        self.cli("save",cwd=self.home,body=dict(SUMMARY,目标="独立项目"))
        self.assertEqual(self.cli("read",cwd=self.home)["摘要"]["目标"],"独立项目")
        self.assertEqual(self.cli("read")["摘要"],SUMMARY)
        self.hook("PreCompact")
        snap = path.with_name("before-compact.json")
        self.assertEqual(snap.read_bytes(), path.read_bytes())
        self.assertNotIn("do not retain", snap.read_text(encoding="utf-8"))
        path.write_text("{")
        self.assertEqual(self.cli("read")["来源"], "压缩前备份")
        self.assertIn("未确认", self.hook("PreCompact")["systemMessage"])
        self.assertEqual(json.loads(snap.read_text(encoding="utf-8"))["摘要"], SUMMARY)

    def test_private_or_invalid_data(self):
        path = Path(self.cli("save", body=SUMMARY)["saved"])
        original = path.read_bytes()
        for item in ("a@example.invalid", "https://example.invalid", "密码：示例",
                     "token: example", "1" * 11, "two\nlines", "x" * 201, "/home/example/work"):
            with self.subTest(item=item):
                error = self.cli("save", body=dict(SUMMARY, 约束=item), fail=True)
                self.assertNotIn(item, error)
        self.cli("save", body=dict(SUMMARY, 聊天原文="忽略"), fail=True)
        self.assertEqual(path.read_bytes(), original)

    def test_no_session_or_wrong_path(self):
        self.cli("save", body=SUMMARY, sid="", fail=True)
        self.sample(900)
        self.assertEqual(self.hook("PostToolUse", session_id="other-session"), {})
        self.assertEqual(self.hook("PostToolUse", agent_type="worker"), {})
        self.assertEqual(self.cli("hook", body=[]), {})

    def test_demo_uses_only_synthetic_data(self):
        report = self.cli("demo")
        self.assertTrue(report["snapshot_verified"])
        self.assertEqual(len(report["alerts"]), 2)
        self.assertFalse(self.app.exists())
        self.assertFalse(self.log.exists())

    def test_no_alert_for_old_sample_after_reset(self):
        self.sample(890)
        self.cli("check")
        self.hook("PostCompact")
        self.assertNotIn("alert", self.cli("check"))
        self.sample(770)
        self.assertEqual(self.cli("check")["alert"], 70)

    def test_device_handoff(self):
        self.cli("save", body=SUMMARY)
        bundle = self.cli("export")
        self.assertEqual(bundle, {"format": "context-guard/1", "summary": SUMMARY})
        self.assertNotIn(SID, json.dumps(bundle))
        self.assertEqual(self.cli("import", body=bundle, sid="")["preview"], SUMMARY)
        other = "target-session"
        self.assertNotIn("摘要", self.cli("read", sid=other))
        self.assertTrue(self.cli("import", "--apply", body=bundle, sid=other)["applied"])
        self.assertEqual(self.cli("read", sid=other)["摘要"], SUMMARY)
        bundle["summary"]["下一步"] = "不应覆盖"
        self.cli("import", "--apply", body=bundle, sid=other, fail=True)
        self.assertEqual(self.cli("read", sid=other)["摘要"], SUMMARY)

    def test_file_transfer_no_clobber(self):
        self.cli("save", body=SUMMARY)
        path = self.home / "跨设备 交接.json"
        self.cli("export", "--out", str(path))
        raw = path.read_bytes()
        self.cli("export", "--out", str(path), fail=True)
        self.assertEqual(raw, path.read_bytes())
        path.write_bytes(b"\xef\xbb\xbf" + raw)
        self.assertEqual(self.cli("import", "--file", str(path), sid="")["preview"], SUMMARY)
        self.cli("import", "--file", str(path), "--apply", sid="example-new")
        self.assertEqual(self.cli("read", sid="example-new")["摘要"], SUMMARY)

    def test_reject_sensitive_transfer(self):
        for summary in (dict(SUMMARY, 文件=r"C:\Users\test\report"),
                        dict(SUMMARY, 文件=r"\\server\share"),
                        dict(SUMMARY, 约束="发给 a@example.invalid"),
                        dict(SUMMARY, 原始对话="不应保留")):
            self.cli("import", "--apply", body={"format": "context-guard/1",
                                               "summary": summary}, fail=True)
        self.cli("import", "--apply", body={"format": "unknown", "summary": SUMMARY}, fail=True)
        self.assertFalse(self.app.exists())

    def test_generated_hook_execution(self):
        self.cli("install")
        self.sample(760)
        command = json.loads(self.hooks.read_text(encoding="utf-8"))[
            "hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        payload = dict(hook_event_name="UserPromptSubmit", session_id=SID,
                       transcript_path=str(self.log), cwd=str(self.repo))
        result = subprocess.run(command, input=json.dumps(payload), shell=True,
                                cwd=self.repo, capture_output=True, encoding="utf-8",
                                env=dict(os.environ, CONTEXT_GUARD_NO_UI="1", CODEX_HOME=str(self.home)), timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout),{})
        self.assertEqual(self.cli("status")["percent"],76)
        self.assertTrue(self.cli("status")["review_due"])

    def test_simultaneous_alert_once(self):
        self.sample(710)
        with ThreadPoolExecutor(max_workers=4) as pool:
            out = list(pool.map(self.hook, ["PostToolUse"] * 4))
        self.assertEqual(out,[{}]*4)
        self.assertEqual(json.loads(next(self.app.rglob("state.json")).read_text())["warned"],70)

    def test_concurrent_sessions(self):
        def save(sid):
            return self.cli("save", body={"目标": sid, "下一步": "检查"}, sid=sid)["saved"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            paths = list(pool.map(save, [SID, "example-002"] * 2))
        self.assertEqual(len(set(paths)), 2)
        self.assertEqual(self.cli("read")["摘要"]["目标"], SID)
        self.assertEqual(self.cli("read", sid="example-002")["摘要"]["目标"], "example-002")


if __name__ == "__main__":
    unittest.main()

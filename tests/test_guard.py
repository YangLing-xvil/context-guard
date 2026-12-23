"""Integration tests. Every test gets synthetic events and an isolated home."""

import json
import os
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
        env = dict(os.environ, CODEX_HOME=str(self.home), CODEX_THREAD_ID=sid,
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
        self.assertEqual(list(report["registered"].values()), [1] * 4)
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
        self.assertIn("70%", self.hook("PostToolUse")["systemMessage"])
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
        self.assertEqual(self.cli("read", cwd=self.home)["摘要"], SUMMARY)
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
                                env=dict(os.environ, CODEX_HOME=str(self.home)), timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("76%", json.loads(result.stdout)["systemMessage"])

    def test_simultaneous_alert_once(self):
        self.sample(710)
        with ThreadPoolExecutor(max_workers=4) as pool:
            out = list(pool.map(self.hook, ["PostToolUse"] * 4))
        self.assertEqual(sum("systemMessage" in result for result in out), 1)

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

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
        self.home = root / "Codex Test"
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
            capture_output=True, text=True, env=env, cwd=cwd or self.repo, timeout=10,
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
        self.agents.write_text(old)
        prior = {"hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": "echo ok"}]}]}}
        self.hooks.write_text(json.dumps(prior))
        backup = Path(self.cli("install")["backup"])
        self.assertEqual((backup / "AGENTS.md").read_text(), old)
        self.assertFalse(self.cli("install")["changed"])
        report = self.cli("doctor", program=self.app / "guard.py")
        self.assertTrue(report["instructions_match"] and report["program_matches"])
        self.assertEqual(list(report["registered"].values()), [1] * 4)
        self.assertEqual(len(json.loads(self.hooks.read_text())["hooks"]["PostToolUse"]), 2)
        self.cli("remove")
        self.assertEqual(self.agents.read_text(), old)
        self.assertEqual(json.loads(self.hooks.read_text()), prior)
        self.assertFalse(self.cli("remove")["changed"])

    def test_invalid_config_no_partial_install(self):
        self.hooks.write_text("{invalid")
        self.cli("install", fail=True)
        self.assertFalse(self.agents.exists())
        self.assertFalse(self.app.exists())

    def test_symlink_rejected(self):
        target = self.home / "original"
        target.write_text("keep")
        self.agents.symlink_to(target)
        self.cli("install", fail=True)
        self.assertEqual(target.read_text(), "keep")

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
        self.assertNotIn("do not retain", snap.read_text())
        path.write_text("{")
        self.assertEqual(self.cli("read")["来源"], "压缩前备份")
        self.assertIn("未确认", self.hook("PreCompact")["systemMessage"])
        self.assertEqual(json.loads(snap.read_text())["摘要"], SUMMARY)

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

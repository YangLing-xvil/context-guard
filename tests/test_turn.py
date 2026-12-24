"""Exercise the per-turn fallback without desktop events or shared state."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "guard.py"


class TurnTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base / "config"
        self.home.mkdir()
        for project in ("A", "B", "empty"):
            (self.base / project).mkdir()

    def call(self, mode, body, sid="first-thread", project="A", fail=False):
        env = dict(os.environ, CODEX_HOME=str(self.home), TMPDIR=str(self.base),
                   CODEX_THREAD_ID=sid, CODEX_SESSION_ID="", CONTEXT_GUARD_NO_UI="1")
        text = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), mode],
            input=text, encoding="utf-8", capture_output=True, env=env,
            cwd=self.base/project, timeout=20)
        if fail:
            self.assertNotEqual(r.returncode, 0)
            self.assertNotIn(text, r.stdout + r.stderr)
            return
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_new_old_and_hook_agree(self):
        self.call("learn", dict(主题="习惯·展示", 经验="标明比较基准"))
        self.call("card", dict(目标="批次入库", 包="数据", 状态="已确认", 内容="每批单独核对"))
        self.call("save", dict(目标="清点", 下一步="核对仓位"))
        for sid in ("first-thread", "second-thread"):
            result = self.call("turn", "批次入库\n", sid)
            self.assertEqual(result["通用习惯"], ["标明比较基准"])
            self.assertEqual(result["相关记录"][0]["内容"], "每批单独核对")
            self.assertEqual("本会话记忆" in result, sid == "first-thread")
            ev = dict(session_id=sid, hook_event_name="UserPromptSubmit",
                      prompt="批次入库", cwd=str(self.base/"A"), turn_id="demo")
            msg = self.call("hook", ev, sid)["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(result, json.loads(msg.split("\n",1)[1]))
        self.assertNotIn("相关记录", self.call("turn", "继续"))

    def test_same_title_separate_projects(self):
        for name in ("A", "B"):
            self.call("card", dict(目标="核对日期",包="数据",状态="已确认",内容="选用日期"+name),project=name)
        self.call("save", dict(目标="测试摘要",决定="只属于甲项目"))
        for name in ("A", "B"):
            result=self.call("turn", "核对日期",project=name)
            self.assertEqual(result["相关记录"][0]["内容"],"选用日期"+name)
            self.assertEqual("本会话记忆" in result, name=="A")
        self.assertEqual(self.call("turn","核对日期",project="empty"),{})

    def test_no_id_or_consent_and_no_write(self):
        self.call("save",dict(目标="库存规则",决定="只查汇总"))
        self.call("learn",dict(主题="习惯·展示",经验="简洁"))
        def snapshot():
            return {p:p.read_bytes() for p in self.home.rglob("*") if p.is_file()}
        before=snapshot()
        for text in ("本轮不要读取任何记忆","临时对话","无痕","暂停"):
            self.assertEqual(self.call("turn",text),{})
        for text in ("多行\n输入","测试"*52,"https://example.org","/Users/demo/private"):
            self.call("turn",text,fail=True)
        result=self.call("turn","库存规则",sid="")
        self.assertNotIn("本会话记忆",result)
        self.assertEqual(result["通用习惯"],["简洁"])
        self.assertEqual(before,snapshot())

    def test_title_tie_and_pending(self):
        for name,body in (("仓储与费用","仓储费用需要单独复核"),("日常与复核","入库抽样")):
            self.call("card",dict(目标=name,包="数据",状态="已确认",内容=body))
        self.assertEqual(self.call("turn","仓储费用要不要复核")["相关记录"][0]["内容"],"仓储费用需要单独复核")
        self.call("card",dict(目标="旧版计划",包="数据",状态="待核实",内容="等待复核"))
        self.call("save",dict(目标="当前计划",下一步="清点"))
        self.assertNotIn("相关记录",self.call("turn","旧版计划"))
        self.assertIn("候选目标，先确认",self.call("turn","仓储与费用和日常与复核"))

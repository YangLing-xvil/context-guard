"""Exercise the installed desktop flow using temporary projects and synthetic facts."""
import http.client
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "guard.py"


def module(path):
    spec = importlib.util.spec_from_file_location("test_guard", path)
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    return g


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.cwd = self.root / "demo ' items"
        self.cwd.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.cwd)
        env = patch.dict(os.environ, CODEX_HOME=str(self.root), CODEX_THREAD_ID="old-demo",
                         CONTEXT_GUARD_NO_UI="1")
        env.start()
        self.addCleanup(env.stop)
        src = module(SOURCE)
        src.configure()
        self.g = g = module(src.PROGRAM)
        self.d = d = g.desk()
        g.desk = lambda: d
        self.f, temporary = g.directory("old-demo", True)
        self.assertFalse(temporary)
        self.note = dict(目标="验证交接", 已验证="第一轮核对完成", 下一步="核实第二轮")
        self.cli("save", self.note)
        self.c = d.Controller(g, self.f)
        self.key = self.c.state()["notes"][0]["key"]

    def cli(self, action, data):
        proc = subprocess.run([sys.executable, "-I", str(self.g.PROGRAM), action],
                              input=json.dumps(data), capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def receive(self, code, sid="new-demo"):
        event = dict(hook_event_name="UserPromptSubmit", session_id=sid, cwd=str(Path.cwd()),
                     prompt=self.d.PREFIX + code + self.d.SUFFIX, turn_id="fresh-1")
        return self.cli("hook", event)["hookSpecificOutput"]["additionalContext"]

    def issue(self):
        return self.d.issue(self.g, self.f, self.key)

    def test_fresh_process_receipt_and_no_replay(self):
        with patch.object(self.d, "start_terminal"):
            self.c.call("resume", dict(key=self.key))
            with self.assertRaises(ValueError):
                self.c.call("resume", dict(key=self.key))
        code = self.c.code
        self.assertFalse(self.c.call("receipt", {})["received"])
        self.assertNotIn("核实第二轮", (self.d.ticket_root(self.g)/(code+".json")).read_text("utf8"))
        self.assertNotIn("核实第二轮", self.receive(code, "old-demo"))
        self.assertIn("核实第二轮", self.receive(code))
        self.assertTrue(self.c.call("receipt", {})["received"])
        self.assertNotIn("核实第二轮", self.receive(code, "another-demo"))
        other, _ = self.g.directory("new-demo", False)
        self.assertEqual(self.g.recover(other)["摘要"], self.note)

    def test_other_project_and_changed_summary(self):
        code = self.issue()
        os.chdir(self.root)
        self.assertNotIn("核实第二轮", self.receive(code))
        os.chdir(self.cwd)
        self.cli("save", dict(self.note, 下一步="改为只读核对"))
        self.assertNotIn("第一轮核对完成", self.receive(code))
        with self.assertRaises(ValueError):
            self.d.select(self.g, self.f, self.key)

    def test_expired_and_malformed(self):
        with patch.object(self.d.time, "time", return_value=1000):
            code = self.issue()
        self.assertNotIn("核实第二轮", self.receive(code))
        self.assertNotIn("核实第二轮", self.receive("../"+code))

    def test_failed_launch_cleans_ticket(self):
        with patch.object(self.d, "codex_binary", return_value=None), self.assertRaises(ValueError):
            self.c.call("resume", dict(key=self.key))
        self.assertFalse(list(self.d.ticket_root(self.g).glob("*.json")))

    def test_launcher_has_no_summary_and_quotes_project(self):
        d = self.d
        code = self.issue()
        if os.name == "nt":
            with patch.object(d, "codex_binary", return_value="codex.exe"), patch.object(d.subprocess, "Popen") as start:
                d.start_terminal(self.g, code)
                self.assertEqual(start.call_args.args[0], ["codex.exe", "-C", str(self.cwd), d.PREFIX+code+d.SUFFIX])
                self.assertNotIn("CODEX_THREAD_ID", start.call_args.kwargs["env"])
                self.assertEqual(start.call_args.kwargs["creationflags"], subprocess.CREATE_NEW_CONSOLE)
            return
        with patch.object(d.sys, "platform", "darwin"), patch.object(d, "codex_binary", return_value="/bin/echo"), \
                patch.object(d.subprocess, "run") as start:
            d.start_terminal(self.g, code)
            self.assertNotIn("CODEX_THREAD_ID", start.call_args.kwargs["env"])
        command = d.ticket_root(self.g)/(code+".command")
        self.assertNotIn("核实第二轮", command.read_text("utf8"))
        self.assertEqual(subprocess.check_output(["/bin/sh", str(command)], encoding="utf-8").strip(),
                         "-C "+str(self.cwd)+" "+d.PREFIX+code+d.SUFFIX)

    def test_desktop_disabled_preserves_text(self):
        g = self.g
        g.usage = lambda *a: ((950, 1000, "latest"), "", "sample")
        with patch.object(self.d, "desktop_available", return_value=True), patch.object(subprocess, "Popen") as start:
            result = g.run("check", {})
            self.assertEqual(result["alert"], 95)
            self.assertFalse(result["popup_started"])
            start.assert_not_called()

    def test_mac_button_mapping(self):
        for i, choice in enumerate(("dismiss", "memory", "organize", "resume")):
            with patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=str(i))) as runner:
                result = self.d.prompt_mac("示例", "模拟项目", 95, True, True)
                self.assertEqual(result, choice)
                self.assertNotIn("模拟项目", runner.call_args.kwargs["input"])

    def test_markers_before_alert_reset_and_unknown(self):
        g = self.g
        fired = []
        def record(engine, sid, level, pct, estimated, epoch):
            marker = engine.load(self.f/"state.json")["popup"]
            fired.append((marker["level"], level, marker["epoch"] == epoch))
            return True
        self.d.spawn_alert = record
        for n in (69, 70, 75, 85, 94, 95, 99):
            g.usage = lambda *a: ((n, 100, str(n)), "", "sample")
            g.run("check", {})
        self.assertEqual(fired, [])
        self.assertEqual(g.load(self.f/"state.json")["review_level"],95)
        g.run("reset-meter", {})
        self.assertIsNone(self.c.state()["meter"])
        g.usage = lambda *a: (None, "", "no_sample")
        self.assertIsNone(g.run("check", {})["percent"])
        self.assertEqual(len(fired), 0)
        g.usage = lambda *a: ((71, 100, "next"), "", "sample")
        self.assertEqual(g.run("check", {})["alert"], 70)
        self.assertEqual(len(fired), 0)

    def test_estimates_require_a_sample(self):
        g = self.g
        opt = SimpleNamespace(user=100, assistant=0, call=0, result=0, id="a")
        g.usage = lambda *a: (None, "", "no_sample")
        self.assertNotIn("estimate", g.run("meter", {}, opt))
        g.usage = lambda *a: ((650, 1000, "base"), "", "sample")
        g.run("check", {})
        for i, level in enumerate((75, 85, 95)):
            opt.id = "b"+str(i)
            self.assertEqual(g.run("meter", {}, opt)["estimate_alert"], level)
            self.assertTrue(self.c.state()["meter"]["estimated"])

    def test_card_revision_recycle_restore(self):
        for s in ("核对库存", "核对库存。"):
            self.cli("card", dict(目标="库存", 包="前端", 内容=s, 状态="待核实"))
        self.assertEqual(len(self.c.state()["duplicates"]), 2)
        def edit(n, **kw):
            return self.c.call("edit", dict(id=1, rev=n, change=kw))
        self.assertEqual(edit(1, 内容="按批次核对")["版本"], 2)
        with self.assertRaises(ValueError):
            edit(1, 内容="旧版覆盖")
        self.assertFalse(self.c.state()["duplicates"])
        self.assertEqual(edit(2, 状态="回收站")["状态"], "回收站")
        self.assertEqual(edit(3, 状态="恢复")["状态"], "待核实")

    def test_loopback_scope_and_secret(self):
        server, url = self.d.server_for(self.c)
        origin, key = url.split("/#")
        self.assertTrue(origin.startswith("http://127.0.0.1:"))
        with server:
            def request(method="POST", path="/state", **headers):
                conn = http.client.HTTPConnection(*server.server_address, timeout=5)
                worker = threading.Thread(target=server.handle_request)
                worker.start()
                try:
                    conn.request(method, path, "{}", headers)
                    res = conn.getresponse()
                    return res.status, res.read().decode()
                finally:
                    conn.close()
                    worker.join(5)
            status, html = request("GET", "/")
            self.assertEqual(status, 200)
            self.assertNotIn(key, html)
            self.assertNotIn("核实第二轮", html)
            auth = {"Origin":origin, "Content-Type":"application/json", "X-Guard":key}
            self.assertEqual(request()[0], 403)
            self.assertEqual(request(**dict(auth, Origin="https://example.com"))[0], 403)
            self.assertEqual(request(**dict(auth, Host="example.com"))[0], 403)
            self.assertIn("核实第二轮", request(**auth)[1])
            self.assertEqual(request(path="/invalid", **auth)[0], 409)
            self.assertEqual(request(path="/close", **auth)[0], 200)
            self.assertTrue(self.c.closed)

    def event(self, kind="Stop", sid="old-demo", turn="unique", **kw):
        return dict(hook_event_name=kind, cwd=str(self.cwd), session_id=sid, turn_id=turn, **kw)

    def enable(self):
        self.assertFalse(self.cli("doctor", {})["auto_rollover"])
        self.g.atomic(self.g.APP/"rollover.json", self.g.dump({"enabled":True}))
        self.assertTrue(self.cli("doctor", {})["auto_rollover"])
        os.environ["CONTEXT_GUARD_NO_UI"]="0"
        self.d.desktop_available=lambda:True
        self.d.spawn_alert=lambda *a:False

    def sample(self, n):
        path=self.root/"sessions"/"2026"/"01"/"01"
        path.mkdir(parents=True,exist_ok=True)
        with (path/"rollout-test-old-demo.jsonl").open("a",encoding="utf8") as stream:
            info=dict(model_context_window=1000,last_token_usage=dict(total_tokens=n),
                      total_token_usage=dict(total_tokens=999999))
            print(json.dumps(dict(type="event_msg",payload=dict(type="token_count",info=info))),file=stream)

    def test_every_prompt_old_new_pause_and_compact(self):
        view=self.f/"会话记忆.md"
        self.assertIn("核实第二轮",view.read_text("utf8"))
        (self.f/"scope.json").unlink()  # 2.1 installation
        for turn in ["one","two"]:
            msg=self.cli("hook",self.event("UserPromptSubmit",turn=turn,prompt="然后呢？"))
            self.assertIn("核实第二轮",msg["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("核实第二轮",str(self.cli("hook",self.event("UserPromptSubmit",prompt="不要读取历史"))))
        new=self.cli("hook",self.event("UserPromptSubmit",sid="another-thread",prompt="现在进度怎么样？"))
        self.assertIn("核实第二轮",str(new))
        self.cli("hook",self.event("PreCompact"))
        self.cli("hook",self.event("PostCompact"))
        self.assertEqual(self.cli("check",{}).get("skipped"),"privacy")
        self.cli("hook",self.event("UserPromptSubmit",turn="resume",prompt="继续"))
        self.assertEqual(self.cli("check",{})["本会话记忆"],self.note)
        self.cli("save",dict(self.note,下一步="改为复查第三轮"))
        self.assertNotIn("核实第二轮",view.read_text("utf8"))
        os.chdir(self.root)
        self.assertNotIn("复查第三轮",str(self.cli("check",{})))
        self.assertNotIn("复查第三轮",str(self.cli("read",{})))

    def test_rollover_single_and_verified_by_fresh_process(self):
        self.enable()
        launches=[]
        def receive(g,code):
            launches.append(code)
            self.assertIn("核实第二轮",self.receive(code))
        self.d.start_terminal=receive
        for n in (700,850,950,999):
            self.sample(n)
            self.g.run("hook",self.event(turn=str(n)))
        self.assertFalse(launches)
        self.sample(1000)
        self.g.run("hook",self.event())
        self.sample(1001)
        self.g.run("hook",self.event("PreCompact"))
        self.g.run("hook",self.event(turn="duplicate"))
        self.assertEqual(len(launches),1)
        self.assertEqual(self.cli("receipt",{})["state"],"verified")
        self.assertEqual(self.g.note(self.f/"before-compact.json")["摘要"],self.note)
        self.cli("hook",self.event("PostCompact"))
        self.assertEqual(self.cli("receipt",{})["state"],"verified")
        self.assertIn("核实第二轮",str(self.cli("hook",self.event("UserPromptSubmit",sid="new-demo",prompt="接下来呢"))))
        self.assertNotIn("核实第二轮",self.receive(launches[0],"replay-thread"))
        target,_=self.g.directory("new-demo",False)
        self.assertEqual(self.g.note(target/"latest.json")["摘要"],self.note)

    def test_rollover_requires_latest_review_and_identity(self):
        self.enable()
        self.g.run("hook",self.event("UserPromptSubmit",prompt="修改目标"))
        self.sample(1020)
        with patch.object(self.d,"start_terminal") as start:
            blocked=self.g.run("hook",self.event())
            self.assertEqual(blocked,{})
            self.assertTrue(self.g.run("status",{})["review_due"])
            start.assert_not_called()
            self.g.run("reviewed",{})
            start.assert_called_once()
            self.assertEqual(self.cli("receipt",{})["state"],"waiting")
            code=start.call_args.args[1]
            self.g.atomic(self.d.ticket_root(self.g)/(code+".ok"),self.g.dump(dict(digest="wrong")))
            self.assertEqual(self.cli("receipt",{})["state"],"mismatch")

    def test_rollover_never_for_estimate_or_optout(self):
        self.enable()
        self.sample(940)
        self.g.run("check",{})
        with patch.object(self.d,"start_terminal") as start:
            self.g.run("meter",{},SimpleNamespace(id="more",user=0,assistant=0,call=0,result=200))
            self.g.run("hook",self.event())
            self.g.run("hook",self.event("UserPromptSubmit",prompt="不要开启新会话"))
            self.sample(1050)
            self.g.run("reviewed",{})
            self.g.run("hook",self.event("PreCompact"))
            start.assert_not_called()

    def test_rollover_launch_failed_keeps_snapshot(self):
        self.enable()
        self.sample(1000)
        with patch.object(self.d,"start_terminal",side_effect=OSError("terminal unavailable")) as launch:
            result=self.g.run("reviewed",{})
            self.assertEqual("unavailable",result["transfer"]["state"])
            self.g.run("reviewed",{})
            launch.assert_called_once()
        self.assertEqual(self.cli("receipt",{})["state"],"none")
        self.assertEqual(self.g.note(self.f/"before-compact.json")["摘要"],self.note)

    def test_tampered_ticket_no_target_write(self):
        code=self.issue()
        p=self.d.ticket_root(self.g)/(code+".json")
        req=self.g.load(p)
        req["digest"]="wrong"
        self.g.atomic(p,self.g.dump(req))
        self.assertNotIn("核实第二轮",self.receive(code))
        self.assertFalse((self.g.directory("new-demo",False)[0]/"latest.json").exists())

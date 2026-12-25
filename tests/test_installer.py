"""Exercise the ZIP end users download, always with an isolated CODEX_HOME."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "downloads/Context-Guard.zip"


class Installer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        with zipfile.ZipFile(ZIP) as zf:
            zf.extractall(self.base / "中文 Folder")
        self.unpack = self.base / "中文 Folder/Context-Guard"
        self.home = self.base / "配置目录 Test"
        self.home.mkdir()
        self.agents = self.home / "AGENTS.md"
        self.hooks = self.home / "hooks.json"

    def start(self, answers="", check=False, code=0):
        if os.name == "nt":
            command = [os.environ["COMSPEC"], "/d", "/c", "Start-Windows.cmd"]
        else:
            command = ["/bin/sh", "Start-Mac.command"]
        if check:
            command.append("--check")
        env = dict(os.environ, CODEX_HOME=str(self.home), PYTHONUTF8="1")
        result = subprocess.run(command, cwd=self.unpack, env=env, input=answers,
                                timeout=55, capture_output=True, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def test_extracted_launcher_creates_and_repairs_desktop_entry(self):
        # Exercise the exact ZIP layout, including the default desktop location.
        user = self.base / "Test User"
        desktop = user / "Desktop"
        desktop.mkdir(parents=True)
        home = user / ".codex"
        home.mkdir()
        suffix = ".cmd" if os.name == "nt" else ".command"
        shortcut = desktop / ("记忆中心" + suffix)
        expected = (self.unpack / ("Memory-Center" + suffix)).read_bytes()
        launcher = runpy.run_path(str(self.unpack / "support/launch.py"))
        with patch.object(Path, "home", return_value=user), patch.dict(os.environ, CODEX_HOME=str(home)), redirect_stdout(StringIO()):
            g = launcher["load_engine"]()
            g.configure()
            hooks = (home / "hooks.json").read_bytes()
            for attempt in range(3):
                if attempt == 2:
                    shortcut.unlink()
                launcher["library_install"](g)
                self.assertEqual(shortcut.read_bytes(), expected)
                if os.name != "nt":
                    self.assertTrue(os.access(shortcut, os.X_OK))
            shortcut.write_bytes(b"custom")
            launcher["library_install"](g)
            self.assertEqual(shortcut.read_bytes(), b"custom")
            self.assertEqual((home / "hooks.json").read_bytes(), hooks)

    def test_reproducible_zip(self):
        import runpy
        regen = self.base / "fresh.zip"
        runpy.run_path(str(ROOT / "installer/package.py"))["package"](regen)
        self.assertEqual(regen.read_bytes(), ZIP.read_bytes())
        with zipfile.ZipFile(ZIP) as zf:
            self.assertEqual(len(zf.infolist()), 34)
            app="Context-Guard/Install-Mac.app/Contents/"
            self.assertTrue(zf.getinfo(app+"MacOS/Install").external_attr >> 16 & 0o100)
            self.assertEqual(zf.read(app+"Resources/support/guard.py"),zf.read("Context-Guard/support/guard.py"))
            self.assertTrue(zf.getinfo("Context-Guard/Start-Mac.command").external_attr >> 16 & 0o100)
            self.assertIsNone(zf.testzip())

    def quick(self, portable=False):
        user=self.base/"New User"
        home=user/".codex"
        home.mkdir(parents=True,exist_ok=True)
        (user/"Desktop").mkdir(exist_ok=True)
        local=user/"local"
        local.mkdir(exist_ok=True)
        env=dict(os.environ,HOME=str(user),USERPROFILE=str(user),CODEX_HOME=str(home),
                 CONTEXT_GUARD_NO_UI="1",LOCALAPPDATA=str(local))
        if os.name=="nt":
            cmd=[os.environ["COMSPEC"],"/d","/c","Install-Windows.cmd"]
        elif sys.platform=="darwin":
            cmd=["/bin/sh","Install-Mac.app/Contents/MacOS/Install"]
        else:
            cmd=["/bin/sh","Install-Linux.sh"]
        if portable:
            cmd.append("--portable")
        proc=subprocess.run(cmd,cwd=self.unpack,env=env,capture_output=True,stdin=subprocess.DEVNULL,
                            timeout=180,encoding="utf-8",errors="replace")
        self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
        self.assertEqual((home/"context-guard/guard.py").read_bytes(),(self.unpack/"support/guard.py").read_bytes())
        self.assertTrue((home/"skills/context-guard/SKILL.md").is_file())
        self.assertTrue((home/"skills/context-organize/SKILL.md").is_file())
        self.assertFalse((home/"context-guard/records").exists())
        self.assertFalse((home/"config.toml").exists())
        hooks=json.loads((home/"hooks.json").read_bytes())["hooks"]
        self.assertEqual(len(hooks),5)
        if portable:
            self.assertIn("python-3.13.18",str(hooks))
        return hooks

    def test_desktop_denial_leaves_verified_skill(self):
        launcher=runpy.run_path(str(self.unpack/"support/launch.py"))
        main=launcher["library_install"]
        def blocked(*args):
            raise PermissionError("desktop")
        log=StringIO()
        with patch.dict(os.environ,CODEX_HOME=str(self.home)), patch.dict(main.__globals__,desktop_entry=blocked), redirect_stdout(log):
            g=launcher["load_engine"]()
            g.configure()
            main(g)
            main(g)
        self.assertIn("已核对全局",log.getvalue())
        self.assertIn("包内 Memory-Center",log.getvalue())
        self.assertNotIn("PermissionError",log.getvalue())
        self.assertEqual((self.home/"skills/context-guard/SKILL.md").read_bytes(),
                         (self.unpack/"support/context-guard/SKILL.md").read_bytes())

    def test_quick_is_noninteractive(self):
        self.assertEqual(self.quick(),self.quick())

    @unittest.skipUnless(os.getenv("GITHUB_ACTIONS")=="true","requires online release artifacts")
    def test_runtime_bootstrap(self):
        self.assertEqual(self.quick(portable=True),self.quick())

    def test_install_with_discarded_output(self):
        env = dict(os.environ, CODEX_HOME=str(self.home), CONTEXT_GUARD_NO_UI="1")
        subprocess.check_call([sys.executable, "-I", str(self.unpack/"support/guard.py"), "install"],
                              env=env, stdout=subprocess.DEVNULL, timeout=30)
        self.assertTrue(self.hooks.is_file())
        self.assertFalse((self.home/"skills/context-organize").exists())

    def test_packaged_help_renders_percent(self):
        output = subprocess.check_output(
            [sys.executable, "-I", str(self.unpack/"support/guard.py"), "--help"],
            env=dict(os.environ, CODEX_HOME=str(self.home), PYTHONUTF8="1"),
            encoding="utf-8", timeout=30)
        self.assertIn("95% 核对后", " ".join(output.split()))
        self.assertFalse(list(self.home.iterdir()))

    def test_install_check_and_disable(self):
        foreign = {"hooks": [{"type": "command", "command": "echo independent"}]}
        self.agents.write_bytes(b"# user data\n")
        self.hooks.write_text(json.dumps({"hooks": {"Stop": [foreign]}}), encoding="utf-8")
        out = self.start("\n")
        self.assertIn("安装完成", out)
        self.assertIn("$context-organize", out)
        skill = self.home/"skills/context-organize"
        for name in ("SKILL.md","agents/openai.yaml","scripts/organize.py", "scripts/sessions.py"):
            self.assertEqual((skill/name).read_bytes(),
                             (self.unpack/"support/context-organize"/name).read_bytes())
        self.assertIn("/hooks", out)
        self.assertNotIn("5/5 项信任记录匹配", out)
        program = self.home / "context-guard/guard.py"
        self.assertEqual(program.read_bytes(), (self.unpack / "support/guard.py").read_bytes())
        self.assertEqual(len(list(program.parent.glob("backup-*"))), 1)
        self.assertFalse((self.home / "config.toml").exists())
        self.assertFalse((program.parent / "records").exists())
        prior = [p.read_bytes() for p in (program,self.hooks,self.agents)]
        self.assertIn("已安装", self.start("\n"))
        self.assertIn("已安装", self.start(check=True))
        self.assertIn("已取消", self.start("3\nn\n"))
        self.assertEqual(prior, [p.read_bytes() for p in (program,self.hooks,self.agents)])
        self.assertIn("已停用", self.start("3\ny\n"))
        self.assertEqual(self.agents.read_bytes(), b"# user data\n")
        self.assertEqual(json.loads(self.hooks.read_text(encoding="utf-8"))["hooks"], {"Stop":[foreign]})
        self.assertTrue(program.is_file())

    def test_cancel_and_inspect_only(self):
        self.start("q\n")
        self.start(check=True,code=2)
        self.assertFalse(list(self.home.iterdir()))

    def test_no_initialized_codex(self):
        self.home.rmdir()
        self.assertIn("初始化", self.start(check=True,code=2))
        self.assertFalse(self.home.exists())

    def test_corrupt_configuration_is_preserved(self):
        self.hooks.write_text("{invalid")
        self.start("\n",code=1)
        self.assertEqual(self.hooks.read_text(),"{invalid")
        self.assertFalse(self.agents.exists())

    def test_incomplete_extraction(self):
        (self.unpack / "support/launch.py").unlink()
        self.assertIn("解压", self.start(check=True,code=1))
        self.assertFalse(list(self.home.iterdir()))

    def test_add_companion_to_existing_engine_and_preserve_customization(self):
        env = dict(os.environ, CODEX_HOME=str(self.home), CODEX_THREAD_ID="demo-existing-skill",
                   CONTEXT_GUARD_NO_UI="1", PYTHONUTF8="1")
        # Recreate an engine-only install with the launcher's interpreter.
        # CI's test runner can use a different Python path in hook commands.
        self.start("1\n")
        skill = self.home/"skills/context-organize"
        skill.rename(self.base/"saved-companion")
        original = self.hooks.read_bytes()
        self.start(check=True)
        self.assertFalse(skill.exists())
        self.assertIn("$context-organize", self.start("1\n"))
        def invoke(data):
            return json.loads(subprocess.check_output(
                [sys.executable, "-I", str(skill/"scripts/organize.py")],
                input=json.dumps(data), env=env, encoding="utf-8", cwd=self.base))
        first = invoke({})
        facts = {"目标":"检查示例", "决定":"保留原件"}
        self.assertTrue(invoke({"版本":first["版本"], "摘要":facts})["verified"])
        self.assertEqual(invoke({})["摘要"], facts)
        (skill/"SKILL.md").write_bytes(b"custom")
        self.assertIn("未覆盖", self.start("1\n"))
        self.assertEqual((skill/"SKILL.md").read_bytes(), b"custom")
        self.assertEqual(self.hooks.read_bytes(), original)

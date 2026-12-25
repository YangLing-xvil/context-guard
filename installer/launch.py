"""Interactive front end for the standalone Context Guard distribution."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading


def load_engine():
    src = Path(__file__).resolve().with_name("guard.py")
    if not src.is_file():
        raise ValueError("缺少 guard.py。请先完整解压安装包，再打开启动文件。")
    spec = importlib.util.spec_from_file_location("context_guard", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_cli():
    # Do not search the working directory for programs.
    folders = [d for d in os.get_exec_path() if Path(d).is_absolute()
               and Path(d).resolve() != Path.cwd().resolve()]
    if sys.platform == "darwin":
        folders.extend(["/opt/homebrew/bin", "/usr/local/bin"])
    paths = [Path(d) / ("codex.exe" if os.name == "nt" else "codex") for d in folders]
    if sys.platform == "darwin":
        for app in ("ChatGPT", "Codex"):
            base = Path("/Applications") / (app + ".app") / "Contents/Resources"
            paths.extend([base / "codex-cli/bin/codex", base / "codex"])
    return next((p for p in paths if p.is_file() and os.access(p, os.X_OK)), None)


def rpc(proc, number, method, params):
    obj = {"method": method, "params": params}
    if number:
        obj["id"] = number
    print(json.dumps(obj), file=proc.stdin, flush=True)
    if number:
        for line in proc.stdout:
            row = json.loads(line)
            if row.get("id") == number:
                return row["result"]
        raise ValueError("Codex 未返回检查结果")


def probe(cli, hook_file, keys, work):
    # Ask Codex itself for current command hashes. No client login or chat is needed.
    env = dict(os.environ, CODEX_HOME=str(work))
    with subprocess.Popen([str(cli), "app-server"], env=env, cwd=work,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, encoding="utf-8") as p:
        timer = threading.Timer(8, p.kill)
        timer.start()
        try:
            rpc(p, 1, "initialize", {"clientInfo": {"name": "context_guard_check", "version": "1"},
                                     "capabilities": {"experimentalApi": True}})
            rpc(p, None, "initialized", {})
            result = rpc(p, 2, "hooks/list", {"cwds": [str(work)]})["data"][0]
            if result.get("errors"):
                return None
            matches = {}
            for row in result["hooks"]:
                name = row["eventName"][:1].upper() + row["eventName"][1:]
                key = row["key"]
                if name in keys and key.startswith(str(hook_file) + ":"):
                    target, expected = keys[name]
                    if row.get("command") == expected:
                        matches[name] = (row.get("enabled") is True and
                                         target.get(key[len(str(hook_file)):]) == row["currentHash"])
            return matches if set(matches) == set(keys) else None
        finally:
            timer.cancel()
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    p.kill()


def receipts(g, cli):
    """Check saved command fingerprints without trusting, running or changing any hook."""
    if not cli:
        return None
    try:
        cfg = g.contents(g.HOME / "config.toml") or ""
        pairs = re.findall(r'\[hooks\.state\.("(?:[^"\\]|\\.)*")\]\s*trusted_hash\s*=\s*"([^"]+)"', cfg)
        saved = {json.loads(k)[len(str(g.HOOKS)):]: v for k, v in pairs
                 if json.loads(k).startswith(str(g.HOOKS) + ":")}
        if not saved:
            return None
        config = json.loads(g.contents(g.HOOKS).lstrip("\ufeff"))
        own, keys = {}, {}
        for name in g.EVENTS:
            groups = g.handlers(config, name)
            # Keep positions for the original trust keys but do not copy unrelated commands.
            own[name] = []
            for group in groups:
                handlers = []
                for h in group["hooks"]:
                    if g.owned(h):
                        handlers.append(h)
                        keys[name] = (saved, h["command"])
                    else:
                        handlers.append({"type": "command", "command": "ignored"})
                own[name].append(dict(group, hooks=handlers))
        if len(keys) != len(g.EVENTS):
            return None
        with tempfile.TemporaryDirectory(prefix="cg-review-") as temp:
            work = Path(temp).resolve()
            path = work / "hooks.json"
            path.write_text(json.dumps({"hooks": own}), encoding="utf-8")
            return probe(cli, path, keys, work)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, subprocess.SubprocessError):
        return None


def configured(report):
    return (report["program_matches"] and report["instructions_match"]
            and all(n == 1 for n in report["registered"].values()))


def review(g, cli, interactive):
    matches = receipts(g, cli)
    if matches and all(matches.values()):
        print("5/5 项信任记录匹配。可以关闭此窗口，在 Codex 新会话里正常工作。")
        return
    if matches:
        print("请在 Codex 复核 " + "、".join(k for k, v in matches.items() if not v))
    else:
        print("还需在 Codex 确认授权。若之前已确认，请查看 /hooks 的 Active 列。")
    print("打开 Codex → Review hooks，或在 Codex 输入 /hooks。")
    print("只审阅以下五项中指向本程序的命令，核对后逐项信任。")
    print("  " + " · ".join(g.EVENTS))
    print("  " + g.command() + " hook")
    print("五项 Active 均为 1 即可。不要在系统终端直接输入 /hooks。")
    if interactive and cli and sys.stdin.isatty():
        if input("要现在打开 Codex 吗？按 Y 打开，直接回车跳过  ").strip().lower() == "y":
            subprocess.run([str(cli)], cwd=Path.home(), check=False)


def companion(g, install=False, source=None):
    """Keep the optional manual entry independent from hooks and user overrides."""
    source = source or Path(__file__).resolve().parent / "context-organize"
    parent = g.HOME / "skills"
    target = parent / "context-organize"
    names = ("SKILL.md", "agents/openai.yaml", "scripts/organize.py", "scripts/sessions.py")
    if g.linked(parent) or g.linked(target):
        return "技能目录含链接，已跳过整理本会话。"
    if not target.exists() and not install:
        return "可选 1 添加整理本会话。"
    data = {}
    for name in names:
        path = source / name
        if g.linked(source) or g.linked(path.parent) or g.linked(path) or not path.is_file():
            raise ValueError("整理本会话组件不完整，请重新解压安装包")
        data[name] = path.read_bytes()
    # Only migrate the exact, unmodified 2.5 companion. Preserve custom skills.
    import hashlib
    previous = {
        "SKILL.md": "01053ae07d1f865db1c11c5c9e50ddcedf0ff078af2d78b38a2e2374ed8aa51c",
        "agents/openai.yaml": "4246f50668c0e7c84f74b3868423eea7380ad54497c98541d2f0684120dba56d",
        "scripts/organize.py": "76f6b2ddc1707f85778436ca809120bdd3c6aed3a94f084382f9bbd5d2de068d",
    }

    published = {
        "SKILL.md":"c5ece0790393e284e4d59f57370eee13073b49c21467c237a9b4057506678e6d",
        "agents/openai.yaml":"5fc52f5115698d55f02cb568ee0bef886b6f8e60902d7fb08c15545f02e48324",
        "scripts/organize.py":previous["scripts/organize.py"],
        "scripts/sessions.py":"c39d20b37597bd1cbca5f92e2b1daf9976e0cd800bfa4b5b60635c5aa51c1a46",
    }
    def pristine():
        return matches(previous) or matches(published)

    def matches(previous):
        if not target.is_dir() or g.linked(target):
            return False
        expected = set(previous) | {"agents", "scripts"}
        for folder in (target, target/"agents", target/"scripts"):
            if g.linked(folder) or not folder.is_dir():
                return False
            for entry in folder.iterdir():
                if g.linked(entry) or entry.relative_to(target).as_posix() not in expected:
                    return False
        return all((target/name).is_file() and
                   hashlib.sha256((target/name).read_bytes()).hexdigest()==digest
                   for name, digest in previous.items())

    upgrade = install and pristine()
    if not target.exists() or upgrade:
        parent.mkdir(mode=0o700, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".cg-stage-", dir=parent) as temp:
            staged = Path(temp) / target.name
            for name, body in data.items():
                path = staged / name
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                path.write_bytes(body)
            if upgrade:
                backup = Path(tempfile.mkdtemp(prefix="backup-organize-", dir=g.private(g.APP))) / target.name
                if not pristine():
                    raise ValueError("安装过程中旧版内容已变化")
                target.rename(backup)
                try:
                    if target.exists() or g.linked(target):
                        raise ValueError("同名技能已出现，请重新检查")
                    staged.rename(target)
                except BaseException:
                    if not target.exists() and not g.linked(target):
                        backup.rename(target)
                    raise
            else:
                if g.linked(target) or target.exists():
                    raise ValueError("同名技能已出现，请重新检查")
                staged.rename(target)
    for name, body in data.items():
        path = target / name
        if (g.linked(path.parent) or g.linked(path) or not path.is_file()
                or path.read_bytes() != body):
            return "同名技能已有不同内容，保留原件，未覆盖。"
    return "整理本会话已安装。可在原对话输入 $context-organize。"


def library_install(g, desktop=None):
    """Install only our own known skill versions and desktop entry."""
    import hashlib
    source=Path(__file__).resolve().parent
    root=g.HOME/"skills"
    target=root/"context-guard"
    filename=target/"SKILL.md"
    if g.linked(root) or g.linked(target) or g.linked(filename):
        raise ValueError("技能位置包含链接，已跳过。")
    raw=source/"context-guard"/"SKILL.md"
    if not raw.exists():
        raw=source.parent/"SKILL.md"
    content=raw.read_text(encoding="utf-8")
    if not content.startswith("---\nname: context-guard\n") or g.VERSION not in content:
        raise ValueError("技能版本与程序不一致。")
    previous=g.contents(filename)
    known={"9321872cbbdb1b3cea786b5cf2e176c5df542be004324356df7bc2a515bbad82","7a8d23b20f46c06529148329dd5f9e0576e668b735fcf5aad06be155b419af1b","9464dbada3bccecab73a949d2dbe17ba8a10b337ad812230c44beed393e56134","042bd16fdbda514d976f5c8f745b545816c70be3f3234dfa991bfce59b0bd8ee","1fb83e08507ba6653423f703b2c5f4b7f775ed88251aac2d70d230e96e91abc8"}
    if previous and previous!=content and hashlib.sha256(previous.encode()).hexdigest() not in known:
        print("保留自定义 context-guard 技能，未覆盖。")
    elif previous!=content:
        target.mkdir(mode=0o700,parents=True,exist_ok=True)
        if previous is not None:
            backup=Path(tempfile.mkdtemp(prefix="backup-skill-",dir=g.APP))
            g.atomic(backup/"SKILL.md",previous)
        if g.contents(filename)!=previous:
            raise ValueError("全局技能刚刚改变，未覆盖。")
        g.atomic(filename,content)
        if g.contents(filename)!=content:
            raise ValueError("全局技能未能回读。")
    if g.contents(filename)==content:
        print("已核对全局 context-guard 技能。")
    try:
        desktop_entry(g,source,desktop)
    except (OSError,ValueError):
        print("未能更新桌面入口，已保留原配置。请使用包内 Memory-Center 启动文件。")


def desktop_entry(g, source, desktop):
    """Only the optional shortcut touches the desktop."""
    if desktop is None:
        if g.HOME!=(Path.home()/".codex").absolute():
            print("自定义目录可使用包内 Memory-Center 启动文件。")
            return
        desktop=Path.home()/"Desktop"
    if not desktop.is_dir() or g.linked(desktop):
        print("桌面目录不可用，请使用包内 Memory-Center 启动文件。")
        return
    suffix=".cmd" if g.WINDOWS else ".command"
    shortcut=desktop/("记忆中心"+suffix)
    # In the ZIP the user-facing launchers sit beside support/, not inside it.
    launchers=source.parent if source.name=="support" else source
    template=g.regular(launchers/("Memory-Center"+suffix)).read_text(encoding="utf-8")
    if g.WINDOWS:
        template=template.replace("\n","\r\n")
    if g.linked(shortcut) or shortcut.exists():
        if not g.linked(shortcut) and shortcut.is_file() and shortcut.read_bytes()==template.encode():
            print("桌面入口已安装。")
        else:
            print("桌面存在同名文件，未覆盖。请使用包内 Memory-Center。")
        return
    with shortcut.open("xb") as stream:
        stream.write(template.encode())
    if not g.WINDOWS:
        shortcut.chmod(0o700)
    print("桌面入口已安装。双击「记忆中心」即可查看所有项目。")



def run(g, action=None):
    print("\n  Context Guard   " + g.VERSION + "\n")
    if not g.HOME.is_dir():
        print("还没有找到 Codex 的配置目录。请先打开并初始化本机 Codex，再重新运行。")
        print("只用网页或手机？请看安装包内的「使用说明.txt」。")
        return 2
    report = g.doctor()
    ready = configured(report)
    installed = any(report["registered"].values()) or report["instructions_match"]
    if ready:
        print("已安装。默认规则和 5 项事件配置完整。")
    elif installed:
        print("已发现旧版本或不完整的配置，可以更新或修复。")
    else:
        print("长任务每新增约 10,000 Token 请求整理进度，摘要保存在本机。")
    print("配置目录  " + str(g.HOME))
    interactive = action is None
    if interactive:
        if not ready:
            print("安装会写入程序、默认规则和 5 项事件。变更前会备份已有文件。")
        if ready:
            print("  4  独立记忆中心    5  整理知识库    6  续接新会话")
        print("选 1 同时安装整理本会话，保留已有的同名自定义技能。")
        default = "2" if ready else "1"
        print("\n  1  安装或更新    2  检查状态    3  停用    Q  退出")
        choice = input("直接回车" + ("检查状态" if ready else "安装") + "，或输入选项  ").strip().lower()
        if ready and choice=="4":
            return subprocess.call([sys.executable,"-I",str(g.PROGRAM),"center"])
        if ready and choice in ("5","6"):
            directory = input("输入项目文件夹路径，直接回车使用当前目录  ").strip()
            if directory and os.name!="nt":
                import shlex
                try:
                    paths=shlex.split(directory)
                    if len(paths)==1 and not Path(directory).is_dir():
                        directory=paths[0]
                except ValueError:
                    pass
            path=Path(directory.strip('"')).expanduser().resolve()
            if not path.is_dir():
                raise ValueError("未找到项目文件夹")
            section={"4":"memory","5":"organize","6":"summary"}[choice]
            return subprocess.call([sys.executable,"-I",str(g.PROGRAM),"center","--section",section],cwd=path)
        action = {"1": "install", "2": "check", "3": "remove"}.get(choice or default)
        if not action:
            print("已退出，配置未修改。")
            return 0
    if action == "remove":
        if input("将撤下本程序的规则和事件，保留知识库与摘要。输入 Y 确认  ").strip().lower() != "y":
            print("已取消。")
            return 0
        if installed:
            g.configure(remove=True)
            after = g.doctor()
            if any(after["registered"].values()) or after["instructions_match"]:
                raise ValueError("停用未完成，请保留备份并核对配置。")
        print("已停用。其他扩展和已保存的资料不受影响。")
        return 0
    if action == "install" and not ready:
        print("正在用临时样本测试提醒、保存和恢复…", flush=True)
        if not g.demo().get("snapshot_verified"):
            raise ValueError("自测失败，未安装。")
        result = g.configure()
        if result.get("backup"):
            print("原配置已备份到 " + result["backup"])
        report = g.doctor()
        ready = configured(report)
        if not ready:
            raise ValueError("安装后未通过检查，请核对原配置和备份。")
        print("安装完成。自测通过，已核对默认规则和全部 5 项事件。")
    if not ready:
        print("尚未就绪。重新打开本程序并选 1 安装或修复。")
        return 2
    print(companion(g, install=action == "install"))
    if action=="install":
        try:
            library_install(g)
        except (ValueError,OSError) as exc:
            print("全局技能写入失败，请核对 Codex 用户目录中 skills 文件夹的权限。")
            return 2
    review(g, find_cli(), interactive)
    return 0


if __name__ == "__main__":
    if os.name != "nt":
        os.umask(0o077)
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    try:
        action = None if len(sys.argv) == 1 else {"--check":"check","--install":"install"}[sys.argv[1]]
        code = run(load_engine(), action)
    except (KeyboardInterrupt, EOFError):
        print("\n已取消。")
        code = 1
    except PermissionError:
        print("没有权限读写该目录。请使用平时运行 Codex 的账号，检查配置目录权限。")
        code = 1
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        print("操作未完成。", str(error) if type(error) is ValueError else type(error).__name__)
        print("请检查是否已解压全部文件、配置格式是否正确。无需删除原配置。")
        code = 1
    if not code and action=="install" and os.name=="nt" and not os.getenv("CONTEXT_GUARD_NO_UI"):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,
            "安装完成。请在 Codex 输入 /hooks，审阅 Context Guard 的五个事件。全部 Active 后即可继续原会话。",
            "Context Guard", 64)
    sys.exit(code)

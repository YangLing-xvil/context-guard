"""Rebuild the small, auditable end-user ZIP from the tracked sources."""
import stat
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "downloads/Context-Guard.zip"


def package(dest=OUTPUT):
    files = {"Start-Mac.command": "installer/Start-Mac.command",
             "Start-Windows.cmd": "installer/Start-Windows.cmd",
             "使用说明.txt": "installer/使用说明.txt",
             "support/launch.py": "installer/launch.py",
             "support/desk.py": "desk.py",
             "support/hub.py": "hub.py",
             "support/context-guard/SKILL.md": "SKILL.md",
             "Memory-Center.command": "installer/Memory-Center.command",
             "Memory-Center.cmd": "installer/Memory-Center.cmd",
             "Reader.command": "installer/Reader.command",
             "Reader.cmd": "installer/Reader.cmd",
             "support/guard.py": "guard.py"}
    for name in ("space.py", "index.html", "app.js", "style.css"):
        files["support/reader/" + name] = "reader/" + name
    for name in ("SKILL.md", "agents/openai.yaml", "scripts/organize.py", "scripts/sessions.py"):
        files["support/context-organize/" + name] = "skills/context-organize/" + name
    # A self-contained Finder bundle also works after the user moves it.
    app="Install-Mac.app/Contents/"
    for name,source in list(files.items()):
        if (name.startswith("support/") and not name.startswith("support/reader/")) or name=="Memory-Center.command":
            files[app+"Resources/"+name]=source
    files[app+"MacOS/Install"]="installer/Quick.sh"
    files[app+"Info.plist"]="installer/Info.plist"
    files["Install-Windows.cmd"]="installer/Install-Windows.cmd"
    files["Install-Linux.sh"]="installer/Quick.sh"
    dest.parent.mkdir(exist_ok=True)
    with ZipFile(dest, "w") as archive:
        for name, source in files.items():
            member = ZipInfo("Context-Guard/" + name, (2026, 1, 1, 0, 0, 0))
            member.create_system = 3
            mode = 0o755 if name.endswith((".command",".sh","/MacOS/Install")) else 0o644
            member.external_attr = (stat.S_IFREG | mode) << 16
            raw = (ROOT / source).read_bytes().replace(b"\r\n", b"\n")
            if name.endswith((".cmd", ".txt")):
                raw = raw.replace(b"\n", b"\r\n")
            archive.writestr(member, raw)


if __name__ == "__main__":
    package()
    print(OUTPUT.name, OUTPUT.stat().st_size, "bytes")

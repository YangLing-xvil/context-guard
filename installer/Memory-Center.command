#!/bin/sh
# Context Guard 2.5 launcher
set -eu
home=${CODEX_HOME:-"$HOME/.codex"}
program="$home/context-guard/guard.py"
if [ ! -f "$home/context-guard/hub.py" ]; then
    echo '请先在完整安装包中打开 Start-Mac.command，选择 1 更新到 2.5。'
    exit 1
fi
for py in "$HOME/.local/share/context-guard/python-3.13.18/bin/python3" /usr/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3" "$(command -v python3 || :)"; do
    case "$py" in /*) ;; *) continue ;; esac
    [ -x "$py" ] || continue
    if [ "$(uname -s)" = Darwin ] && [ "$py" = /usr/bin/python3 ] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then continue; fi
    if "$py" -I -c 'import sys,sqlite3;sys.exit(sys.version_info<(3,9))' >/dev/null 2>&1; then
        exec "$py" -I "$program" center
    fi
done
echo '请安装 Python 3.9 或以上版本。'
exit 1

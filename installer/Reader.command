#!/bin/sh
# Also works on Linux and WSL: sh Reader.command
set -u
base=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd) || exit 1
finish() {
    if [ -t 0 ] && [ "$check" = "" ]; then
        printf '\n按回车键关闭… '
        read -r unused || :
    fi
    exit "$1"
}
check=""
if [ "${1:-}" = "--check" ]; then check=--check; fi
if [ ! -f "$base/support/reader/space.py" ]; then
    echo '没有找到安装组件。请完整解压 ZIP 后再打开。'
    finish 1
fi
system=$(uname -s)
for exe in "$HOME/.local/share/context-guard/python-3.13.18/bin/python3" /usr/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 \
    "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3" \
    "$(command -v python3 || :)"; do
    case "$exe" in /*) ;; *) continue ;; esac
    [ -x "$exe" ] || continue
    if [ "$system" = Darwin ] && [ "$exe" = /usr/bin/python3 ] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
        continue
    fi
    if "$exe" -I -c 'import sqlite3,sys;sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1; then
        "$exe" -I -B "$base/support/reader/space.py" $check
        finish "$?"
    fi
done
echo '没有找到可用的 Python 3.9 或更高版本。'
echo '请从 https://www.python.org/downloads/ 安装后重试，或打开「使用说明.txt」使用对话版。'
finish 1

#!/bin/sh
# The Finder bundle and the Linux entry share this bootstrap.
set -eu
umask 077
base=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd)
system=$(uname -s)
if [ -f "$base/../Resources/support/launch.py" ]; then base="$base/../Resources"; fi
notify() {
    printf '%s\n' "$1"
    if [ "${CONTEXT_GUARD_NO_UI:-}" = 1 ]; then return; fi
    if [ "$system" = Darwin ]; then
        /usr/bin/osascript -e 'on run argv' -e 'display dialog (item 1 of argv) with title "Context Guard" buttons {"好"} default button 1' -e 'end run' "$1" >/dev/null || :
    elif command -v zenity >/dev/null 2>&1; then
        zenity --info --title="Context Guard" --text="$1" || :
    fi
}
fail() { notify "$1"; exit 1; }
[ -f "$base/support/launch.py" ] || fail '请先完整解压安装包。'
[ -d "${CODEX_HOME:-$HOME/.codex}" ] || fail '请先打开并初始化一次 Codex，再双击安装。'
prefix="$HOME/.local/share/context-guard"
runtime="$prefix/python-3.13.18"
launch() {
    if result=$("$1" -I -B "$base/support/launch.py" --install 2>&1); then
        printf '%s\n' "$result"
        msg='安装完成。请在 Codex 对话框输入 /hooks，审阅 Context Guard 的 5 项命令。全部 Active 后，在原项目继续提问。'
        case "$result" in
          *'5/5 项信任记录匹配'*) msg='安装完成，5 项事件已通过信任检查。重新打开原会话即可使用。';;
        esac
        case "$result" in
          *'已核对全局 context-guard 技能'*) msg="$msg 全局技能已核对。";;
          *'保留自定义'*) msg="$msg 已保留自定义技能。";;
        esac
        case "$result" in
          *'包内 Memory-Center'*) msg="$msg 桌面入口未更改。可双击解压目录中的 Memory-Center.command。";;
        esac
        notify "$msg"
        exit 0
    else
        fail "$result"
    fi
}
if [ "${1:-}" != --portable ]; then
    for py in "$runtime/bin/python3" /usr/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 \
        "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"; do
        [ -x "$py" ] || continue
        if [ "$system" = Darwin ] && [ "$py" = /usr/bin/python3 ] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
            continue
        fi
        if "$py" -I -c 'import sqlite3,sys;sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1; then launch "$py"; fi
    done
fi
case "$system-$(uname -m)" in
    Darwin-arm64) target=aarch64-apple-darwin; asset=887278308; digest=d48c41b0e03bb060c3a87e18b00e4b1947671fb0286fa6c9066e1637f40c82c8 ;;
    Darwin-x86_64) target=x86_64-apple-darwin; asset=887279509; digest=f42a1c210e73a27dcbecb5bafc0ef6733b5d9f2606c73fc714ecef3e3428cfc0 ;;
    Linux-x86_64) target=x86_64-unknown-linux-gnu; asset=887279708; digest=ff74eb4cbfedf13968cb04545b4626bbcd1c05bf976f7dbaa625cb5143ef44b7 ;;
    Linux-aarch64|Linux-arm64) target=aarch64-unknown-linux-gnu; asset=887278470; digest=6ba18019c976442543df14609e3c8d32943a85dff417900cea3fc9290a61748d ;;
    *) fail '未找到此平台的运行环境。请使用手动安装入口。' ;;
esac
[ ! -e "$runtime" ] && [ ! -L "$runtime" ] || fail '运行环境不可用，已保留原文件。请使用手动安装入口。'
mkdir -p "$prefix" || fail '无法创建当前用户的运行目录。'
tmp=$(mktemp -d "$prefix/.install.XXXXXXXX") || fail '创建临时目录失败。'
trap 'rm -rf "$tmp"' EXIT
url="https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-$target-install_only_stripped.tar.gz"
echo '正在下载并校验专用运行环境…'
if [ "$system" = Darwin ] && [ "${CONTEXT_GUARD_NO_UI:-}" != 1 ]; then
    /usr/bin/osascript -e 'display notification "正在准备专用运行环境，请等待安装完成。" with title "Context Guard"' >/dev/null || :
fi
archive="$HOME/Downloads/cpython-3.13.18+20261215-$target-install_only_stripped.tar.gz"
fetch() {
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 1 --connect-timeout 20 --max-time 600 -o "$tmp/runtime.tgz" "$@"
}
if [ -f "$archive" ]; then
    cp "$archive" "$tmp/runtime.tgz" || fail '无法读取已下载的运行环境。'
elif ! fetch "$url"; then
    fetch -H 'Accept: application/octet-stream' "https://api.github.com/repos/astral-sh/python-build-standalone/releases/assets/$asset" ||
        fail '下载失败。检查 GitHub 连接后重试，或使用已有 Python 的手动入口。'
fi
if [ "$system" = Darwin ]; then sum=$(/usr/bin/shasum -a 256 "$tmp/runtime.tgz"); else sum=$(sha256sum "$tmp/runtime.tgz"); fi
[ "${sum%% *}" = "$digest" ] || fail '运行环境校验失败，已停止。'
tar -xzf "$tmp/runtime.tgz" -C "$tmp" || fail '无法展开运行环境。'
"$tmp/python/bin/python3" -I -B -c 'import sqlite3,sys;sys.exit(sys.version_info[:3]!=(3,13,18))' || fail '运行环境自检未通过。'
[ ! -e "$runtime" ] && mv "$tmp/python" "$runtime" || fail '请关闭重复的安装窗口。'
launch "$runtime/bin/python3"

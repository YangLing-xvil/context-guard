@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "NoDefaultCurrentDirectoryInExePath=1"
chcp 65001 >nul
title Context Guard
if not defined CODEX_HOME set "CODEX_HOME=%USERPROFILE%\.codex"
if not exist "%CODEX_HOME%\" (
    echo 请先打开并初始化一次 Codex，再双击安装。
    goto failed
)
if /i "%~1"=="--portable" goto download
call "%~dp0Start-Windows.cmd" --install
if errorlevel 43 goto failed
if errorlevel 42 goto download
if errorlevel 1 goto failed
exit /b 0

:download
echo 正在准备专用运行环境，请等候安装完成。
set "CG_ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "CG_ARCH=%PROCESSOR_ARCHITEW6432%"
set "CG_TARGET="
if /i "%CG_ARCH%"=="AMD64" (
    set "CG_ASSET=887279573"
    set "CG_TARGET=x86_64-pc-windows-msvc"
    set "CG_DIGEST=8eeb270d51cc9cd544cb6c314719f170b251859b61016ec7915494d016ef5932"
)
if /i "%CG_ARCH%"=="ARM64" (
    set "CG_ASSET=887278403"
    set "CG_TARGET=aarch64-pc-windows-msvc"
    set "CG_DIGEST=5c4f730b340221d5513ca9f6490d85e987b7ea295287534bd03a5b4712e0b6db"
)
if not defined CG_TARGET goto failed
if not defined LOCALAPPDATA goto failed
set "CG_RUNTIME=%LOCALAPPDATA%\ContextGuard\python-3.13.18"
if exist "%CG_RUNTIME%" goto failed
set "CG_URL=https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%%2B20261215-%CG_TARGET%-install_only_stripped.tar.gz"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command ^
 "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue';" ^
 "$parent=Split-Path -Parent $env:CG_RUNTIME; $tmp=Join-Path $parent ([guid]::NewGuid().ToString());" ^
 "New-Item -Path $tmp -ItemType Directory -Force | Out-Null; try {" ^
 "$tgz=Join-Path $tmp 'runtime.tgz'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;" ^
 "$cache=Join-Path $env:USERPROFILE ('Downloads\cpython-3.13.18+20261215-'+$env:CG_TARGET+'-install_only_stripped.tar.gz');" ^
 "if (Test-Path -LiteralPath $cache -PathType Leaf) {Copy-Item -LiteralPath $cache -Destination $tgz} else {" ^
 "try {Invoke-WebRequest -UseBasicParsing -Uri $env:CG_URL -OutFile $tgz -TimeoutSec 600} catch {" ^
 "Invoke-WebRequest -UseBasicParsing -Uri ('https://api.github.com/repos/astral-sh/python-build-standalone/releases/assets/'+$env:CG_ASSET) -Headers @{Accept='application/octet-stream'} -OutFile $tgz -TimeoutSec 600}};" ^
 "$hasher=[System.Security.Cryptography.SHA256]::Create(); $stream=[IO.File]::OpenRead($tgz);" ^
 "try {$digest=[BitConverter]::ToString($hasher.ComputeHash($stream)).Replace('-','')} finally {$stream.Dispose(); $hasher.Dispose()};" ^
 "if ($digest -ne $env:CG_DIGEST) {throw 'Runtime checksum mismatch'};" ^
 "& (Join-Path $env:SystemRoot 'System32\tar.exe') -xzf $tgz -C $tmp; if ($LASTEXITCODE) {throw 'Runtime extraction failed'};" ^
 "& (Join-Path $tmp 'python\python.exe') -I -B -c 'import sqlite3,sys;sys.exit(sys.version_info[:3]!=(3,13,18))'; if ($LASTEXITCODE) {throw 'Runtime test failed'};" ^
 "[IO.Directory]::Move((Join-Path $tmp 'python'),$env:CG_RUNTIME)" ^
 "} finally {Remove-Item -LiteralPath $tmp -Recurse -Force}"
if errorlevel 1 goto failed
"%CG_RUNTIME%\python.exe" -I -B "%~dp0support\launch.py" --install
if errorlevel 1 goto failed
exit /b 0
:failed
echo 安装未完成。请检查完整解压、网络及目录权限，或使用 Start-Windows.cmd。
if not defined CONTEXT_GUARD_NO_UI pause
exit /b 1

@echo off
setlocal DisableDelayedExpansion
set "NoDefaultCurrentDirectoryInExePath=1"
chcp 65001 >nul
rem Context Guard 2.5 launcher
if not defined CODEX_HOME set "CODEX_HOME=%USERPROFILE%\.codex"
set "launcher=%CODEX_HOME%\context-guard\guard.py"
set "check=center"
if not exist "%CODEX_HOME%\context-guard\hub.py" goto incomplete
if not exist "%launcher%" goto incomplete
if exist "%LOCALAPPDATA%\ContextGuard\python-3.13.18\python.exe" (
    "%LOCALAPPDATA%\ContextGuard\python-3.13.18\python.exe" -I -B "%launcher%" %check%
    goto done
)
set "test=import sys,sqlite3;sys.exit(sys.version_info < (3,13))"
py.exe -3 -I -c "%test%" >nul 2>&1
if not errorlevel 1 goto pylauncher
for %%P in ("%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" "%LOCALAPPDATA%\Programs\Python\Python315\python.exe" "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe") do (
    if exist "%%~P" (
        "%%~P" -I -c "%test%" >nul 2>&1
        if not errorlevel 1 (
            "%%~P" -I -B "%launcher%" %check%
            goto done
        )
    )
)
for %%P in (python.exe) do set "exe=%%~$PATH:P"
if not defined exe goto missing
if /i "%exe%"=="%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" goto missing
"%exe%" -I -c "%test%" >nul 2>&1
if errorlevel 1 goto missing
"%exe%" -I -B "%launcher%" %check%
goto done
:pylauncher
py.exe -3 -I -B "%launcher%" %check%
goto done
:incomplete
echo 请先解压完整安装包，打开 Start-Windows.cmd 选 1 安装 2.5。
goto fail
:missing
echo 未找到可用的 Python 3.13 或更高版本。
echo 请从 https://www.python.org/downloads/windows/ 安装后重试，或在使用说明中选择对话版。
:fail
pause
exit /b 1
:done
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%

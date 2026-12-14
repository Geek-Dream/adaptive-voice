@echo off
chcp 65001 >nul
setlocal
set "SCRIPT_DIR=%~dp0"
where py >nul 2>&1 && (
  py -3 -X utf8 "%SCRIPT_DIR%install.py" --shared-home "%USERPROFILE%\.adaptive-voice" --init-mode adaptive --verify %*
  exit /b %ERRORLEVEL%
)
where python >nul 2>&1 && (
  python -X utf8 "%SCRIPT_DIR%install.py" --shared-home "%USERPROFILE%\.adaptive-voice" --init-mode adaptive --verify %*
  exit /b %ERRORLEVEL%
)
echo [错误] 未找到 Python 3，请先安装 Python 3.10+ 并勾选 Add to PATH。
exit /b 1

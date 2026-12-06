@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "python\pythonw.exe" (
  echo Program henuz hazirlanmamis. Once build_portable.bat dosyasini bir kez calistirin.
  pause
  exit /b 1
)
start "" "%~dp0python\pythonw.exe" "%~dp0app\main.py"

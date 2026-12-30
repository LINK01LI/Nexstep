@echo off
chcp 65001 >nul
pushd "%~dp0.."
echo ========================================================
echo   Nexstep Local Inbox Server (127.0.0.1:8765)
echo   Open Boss Zhipin / 51job / IGuopin in normal Edge
echo   Then click the Nexstep Companion extension icon!
echo ========================================================
echo.
"%~dp0..\.venv\Scripts\python.exe" -m job_agent.cli listen-inbox
popd
pause

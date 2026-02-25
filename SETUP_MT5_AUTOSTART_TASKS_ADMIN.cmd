@echo off
REM Run this file from an elevated CMD (Run as Administrator)

set ROOT=C:\Users\svmal\clawd

echo Creating MT5 autostart tasks as SYSTEM...

schtasks /Create /F /TN "Clawd\MT5 Bridge Supervisor" /SC ONSTART /RU "SYSTEM" /RL HIGHEST ^
  /TR "powershell -NoProfile -ExecutionPolicy Bypass -File \"%ROOT%\run_mt5_bridge_forever.ps1\""

schtasks /Create /F /TN "Clawd\MT5 Brain Supervisor" /SC ONSTART /RU "SYSTEM" /RL HIGHEST ^
  /TR "powershell -NoProfile -ExecutionPolicy Bypass -File \"%ROOT%\run_mt5_brain_forever.ps1\""

schtasks /Create /F /TN "Clawd\MT5 Position Manager Supervisor" /SC ONSTART /RU "SYSTEM" /RL HIGHEST ^
  /TR "powershell -NoProfile -ExecutionPolicy Bypass -File \"%ROOT%\run_mt5_position_manager_forever.ps1\""

schtasks /Delete /F /TN "Clawd\MT5 System Watchdog" >nul 2>nul
schtasks /Create /F /TN "Clawd\MT5 System Watchdog" /SC MINUTE /MO 2 /RU "SYSTEM" /RL HIGHEST ^
  /TR "\"C:\Python313\python.exe\" -u \"%ROOT%\mt5_system_watchdog.py\""

echo.
echo Query:
schtasks /Query /TN "Clawd\MT5 Bridge Supervisor"
schtasks /Query /TN "Clawd\MT5 Brain Supervisor"
schtasks /Query /TN "Clawd\MT5 System Watchdog"
schtasks /Query /TN "Clawd\MT5 Position Manager Supervisor"

echo.
echo Done.
pause

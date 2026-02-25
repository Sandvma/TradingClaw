@echo off
setlocal
cd /d C:\Users\svmal\clawd
powershell -NoProfile -ExecutionPolicy Bypass -File C:\Users\svmal\clawd\run_mt5_position_manager_forever.ps1 >> C:\Users\svmal\clawd\logs\task_mt5_position_manager_forever.log 2>>&1

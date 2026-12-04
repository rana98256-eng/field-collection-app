@echo off
chcp 65001 >nul
where python >nul 2>nul && (python make_offline.py %*) || (py make_offline.py %*)
pause

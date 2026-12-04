@echo off
chcp 65001 >nul
where python >nul 2>nul && (python master.py %*) || (py master.py %*)
pause

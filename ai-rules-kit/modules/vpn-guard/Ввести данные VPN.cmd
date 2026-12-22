@echo off
where py >nul 2>nul
if errorlevel 1 (python -I "%~dp0vpn_profile.py") else (py -3 -I "%~dp0vpn_profile.py")
pause

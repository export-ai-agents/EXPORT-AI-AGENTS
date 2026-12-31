@echo off
where py >nul 2>nul
if %errorlevel%==0 (py -3 -I "%~dp0update_kit.py" --ask) else (python -I "%~dp0update_kit.py" --ask)
pause

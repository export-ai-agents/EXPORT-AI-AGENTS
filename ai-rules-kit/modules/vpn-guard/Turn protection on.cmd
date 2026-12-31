@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0bypass.ps1" -Action ask
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0guard.ps1" -Action on -Window

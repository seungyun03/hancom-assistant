@echo off
cd /d "%~dp0"
if exist "HancomAssistant.exe" (
    start "" "%~dp0HancomAssistant.exe"
) else (
    pythonw launch.py
)

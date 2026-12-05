@echo off
REM Windows startup script for Backstage
cd /d "%~dp0"
pip install -r requirements.txt --quiet
python app.py
pause

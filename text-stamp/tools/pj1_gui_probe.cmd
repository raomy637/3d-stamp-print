@echo off
cd /d D:\HA1\PJ1
set PYTHONPATH=D:\HA1\PJ1\src
"D:\HA1\PJ1\.venv313\Scripts\python.exe" D:\HA1\pj1_gui_cards_probe.py > D:\HA1\pj1_test\gui_probe.log 2>&1
echo EXIT=%ERRORLEVEL% >> D:\HA1\pj1_test\gui_probe.log

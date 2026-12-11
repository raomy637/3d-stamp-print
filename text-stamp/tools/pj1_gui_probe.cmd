@echo off
if not exist D:\HA1\pj1_test\out mkdir D:\HA1\pj1_test\out
cd /d D:\HA1\PJ1
set PYTHONPATH=D:\HA1\PJ1\src
"D:\HA1\PJ1\.venv313\Scripts\python.exe" D:\HA1\pj1_gui_cards_probe.py --cards D:\HA1\pj1_card\cards.txt --out D:\HA1\pj1_card\gui_cards.png --widen 2:55 > D:\HA1\pj1_card\gui_probe.log 2>&1
echo EXIT=%ERRORLEVEL% >> D:\HA1\pj1_card\gui_probe.log

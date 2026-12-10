@echo off
setlocal
python "%~dp0vps_command.py" --out "%TEMP%\3-xui-vps-install.txt" --copy
if errorlevel 1 pause

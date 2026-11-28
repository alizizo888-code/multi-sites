@echo off
chcp 65001 >nul
cd /d "%~dp0"
git pull --rebase
python app_v4.py

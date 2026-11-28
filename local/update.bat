@echo off
chcp 65001 >nul
cd /d "%~dp0"
git add -A
git commit -m "تحديث من الكمبيوتر"
git pull --rebase
git push
echo.
echo تم الرفع - السيرفر هيسحب التحديث خلال دقيقة
pause

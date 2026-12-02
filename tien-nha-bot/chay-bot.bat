@echo off
chcp 65001 >nul
title Bot chia tien nha
rem Chay bot; neu bot dung (loi, mat mang) thi tu chay lai sau 10 giay.
rem Dong cua so nay de tat han bot.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Chua cai moi truong. Chay truoc:
  echo   python -m venv .venv
  echo   .venv\Scripts\python -m pip install -r requirements.txt
  pause
  exit /b 1
)
if not exist ".env" (
  echo Chua co file .env. Chep .env.example thanh .env roi dien BOT_TOKEN.
  pause
  exit /b 1
)

:loop
echo [%date% %time%] Bat bot...
".venv\Scripts\python.exe" -m bot.main
echo [%date% %time%] Bot dung, chay lai sau 10 giay... (dong cua so de tat han)
timeout /t 10 /nobreak >nul
goto loop

@echo off
title SN Voice Hisab - Offline
cd /d "%~dp0"
echo ============================================
echo    SN Voice Hisab - Bolkar Hisab Kitab
echo    SN Softech Solutions  ^|  9993199719
echo ============================================
where python >nul 2>nul
if errorlevel 1 (
  echo Python install nahi hai. python.org se Python 3.10+ install karein
  echo Install karte waqt "Add Python to PATH" tick karein.
  pause
  exit /b
)
if not exist ".installed" (
  echo Pehli baar packages install ho rahe hain, 2-3 minute lagenge...
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Package install me dikkat. Internet check karke dobara chalayein.
    pause
    exit /b
  )
  echo ok> .installed
)
set DATABASE_URL=
echo Software khul raha hai... band karne ke liye ye window band karein.
python -m streamlit run app.py --server.headless false --browser.gatherUsageStats false
pause

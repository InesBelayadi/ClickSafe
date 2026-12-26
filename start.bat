@echo off
rem Starts ClickSafe and opens it in the browser. The first run also installs it.
rem Close this window to stop ClickSafe.
cd /d "%~dp0clicksafe-ml"
set "PY=.venv\Scripts\python.exe"
if exist .venv\installed goto ready
if exist "%USERPROFILE%\anaconda3\envs\clicksafe_ml\python.exe" (
  set "PY=%USERPROFILE%\anaconda3\envs\clicksafe_ml\python.exe"
  goto ready
)

py -3.10 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3.10 is needed. Install it from https://www.python.org/downloads/release/python-31011/
  echo or run:  winget install Python.Python.3.10
  goto failed
)
echo First run: installing the Python packages. This takes several minutes and about 1.5 GB.
if not exist .venv\Scripts\python.exe py -3.10 -m venv .venv
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto failed
rem The marker shows that every package was installed.
echo ok> .venv\installed
:ready

if not exist .env copy .env.example .env >nul
if not exist "..\frontend\public\firebase-config.js" copy "..\frontend\firebase-config.example.js" "..\frontend\public\firebase-config.js" >nul
if not exist "..\frontend\dist\index.html" (
  where npm >nul 2>&1
  if errorlevel 1 (
    echo Node.js is needed. Install the LTS version from https://nodejs.org and start again.
    goto failed
  )
  echo Building the website. This happens once.
  pushd ..\frontend
  call npm install
  call npm run build
  popd
)
if not exist "..\frontend\dist\index.html" goto failed

echo Starting ClickSafe. The first start downloads a 90 MB text model and can take a few minutes.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 600;$i++){try{Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/health -TimeoutSec 2 | Out-Null; Start-Process http://localhost:8000/app/; break}catch{Start-Sleep 1}}"
"%PY%" -m uvicorn app.main:app --port 8000
echo.
echo ClickSafe has stopped.
pause
exit /b

:failed
echo.
echo ClickSafe could not start. Read the message above, fix it and run start.bat again.
pause
exit /b 1

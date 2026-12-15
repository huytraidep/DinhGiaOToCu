@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PIP_DISABLE_PIP_VERSION_CHECK=1
echo CAR PRICE - Setup and run
echo Please extract the ZIP before running this file.
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3 -m venv .venv
  )
  if errorlevel 1 goto python_error
)
echo Installing required libraries. Internet is needed on the first run.
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto install_error
".venv\Scripts\python.exe" -X utf8 scripts\prepare_shared_data.py
if errorlevel 1 goto data_error
echo Opening http://localhost:8501 - Keep this window open while using the app.
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 goto run_error
exit /b 0
:python_error
echo Python was not found or could not create the environment.
echo Install Python 3.11 or 3.12, enable Add Python to PATH, then try again.
goto failed
:install_error
echo Could not install libraries. Check your Internet connection and Python installation.
goto failed
:data_error
echo Could not prepare the bundled data. See the error above.
goto failed
:run_error
echo Could not start the app. See the error above.
:failed
pause
exit /b 1

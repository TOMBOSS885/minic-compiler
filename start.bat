@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1

".venv\Scripts\python.exe" -m streamlit run visualizer/app.py %*
if errorlevel 1 (
 echo Failed. Check Python and run setup.bat.
 if not defined CI pause
 exit /b 1
)
exit /b 0

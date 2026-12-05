@echo off
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto :broken
"%PY%" -c "import fastapi,uvicorn,networkx,jsonschema" >nul 2>nul
if errorlevel 1 goto :broken
"%PY%" -c "import dotenv" >nul 2>nul
if errorlevel 1 (
  "%PY%" -m pip install --no-index --no-deps --disable-pip-version-check "wheels\python_dotenv-1.2.2-py3-none-any.whl" || goto :failed
)
"%PY%" -c "import fastapi,uvicorn,networkx,jsonschema,dotenv" || goto :failed
"%PY%" launcher.py
if errorlevel 1 goto :failed
exit /b 0
:broken
echo The original Python 3.10 virtual environment is missing or broken.
echo Restore the original .venv folder and ensure the original Python installation still exists.
goto :failed
:failed
echo Launch failed.
pause
exit /b 1

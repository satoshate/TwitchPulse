@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv
    if errorlevel 1 (
        echo Failed to create virtual environment.
        pause
        exit /b 1
    )
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .

if not exist "config.json" (
    python -m twitchpulse init --config config.json
)

python -m twitchpulse run --config config.json
set "EXIT_CODE=%errorlevel%"
echo.
echo TwitchPulse exited with code %EXIT_CODE%.
pause
exit /b %EXIT_CODE%


@echo off
REM Run script for Windows - Activates venv and runs the application

if not exist "venv" (
    echo Virtual environment not found!
    echo Please run setup_venv.bat first to create it.
    pause
    exit /b 1
)

echo Activating virtual environment...
call venv\Scripts\activate.bat

echo.
echo Running Launchpad Macro Keyboard...
echo.
python main.py

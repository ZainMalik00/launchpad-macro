@echo off
REM Run Macro Designer - Activates venv and runs the designer from project root

if not exist "venv" (
    echo Virtual environment not found!
    echo Please run setup_venv.bat first to create it.
    pause
    exit /b 1
)

echo Activating virtual environment...
call venv\Scripts\activate.bat

echo.
echo Running Macro Designer...
echo.
python macro-designer\app.py

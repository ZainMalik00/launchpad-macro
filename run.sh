#!/bin/bash
# Run script for Linux/Mac - Activates venv and runs the application

if [ ! -d "venv" ]; then
    echo "Virtual environment not found!"
    echo "Please run ./setup_venv.sh first to create it."
    exit 1
fi

echo "Activating virtual environment..."
source venv/bin/activate

echo ""
echo "Running Launchpad Macro Keyboard..."
echo ""
python main.py

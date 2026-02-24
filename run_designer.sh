#!/bin/bash
# Run Macro Designer - Activates venv and runs the designer from project root

if [ ! -d "venv" ]; then
    echo "Virtual environment not found!"
    echo "Please run python setup.py first to create it."
    exit 1
fi

echo "Activating virtual environment..."
source venv/bin/activate

echo ""
echo "Running Macro Designer..."
echo ""
python macro-designer/app.py

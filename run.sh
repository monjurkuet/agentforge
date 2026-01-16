#!/bin/bash
# Run script for autonomous planner

if [ ! -d .venv ]; then
    echo "📦 Setting up virtual environment..."
    uv venv
    source .venv/bin/activate
    echo "✓ Virtual environment created"
else
    source .venv/bin/activate
    echo "✓ Virtual environment activated"
fi

echo "📦 Installing dependencies with uv..."
uv pip install httpx pydantic python-dotenv

echo "🎯 Running autonomous planner..."
python3 working_planner.py "$@"

echo "✅ Complete!"

#!/bin/bash
# Run script for autonomous planner

echo "🚀 Installing dependencies with uv..."
if [ ! -d ".venv" ]; then
    uv venv
fi
source .venv/bin/activate
uv pip install -r requirements.txt

echo "📋 Setting up configuration..."
if [ ! -f .env ]; then
    cp .env.example .env
    echo "✓ Created .env from template"
fi

echo "🎯 Running autonomous planner..."
python run.py

echo "✅ Complete!"

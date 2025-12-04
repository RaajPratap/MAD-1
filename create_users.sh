#!/bin/bash
# Wrapper script to create test users with virtual environment

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
    echo "🔄 Activated virtual environment"
fi

# Run the test user creation script
python3 create_test_users.py

# Deactivate virtual environment
if [ -d "venv" ]; then
    deactivate 2>/dev/null || true
fi

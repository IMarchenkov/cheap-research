#!/usr/bin/env bash
# cheap-research setup launcher (macOS). Double-click to run.

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$DIR/../setup_keys.py"

if command -v python3 >/dev/null 2>&1; then
    python3 "$SCRIPT"
elif command -v python >/dev/null 2>&1; then
    python "$SCRIPT"
else
    echo
    echo "Python 3 is not installed or not on PATH."
    echo "Install it from https://www.python.org/downloads/ or via 'brew install python'."
    echo
fi

echo
read -n 1 -s -r -p "Press any key to close..."
echo

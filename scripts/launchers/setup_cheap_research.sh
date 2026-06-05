#!/usr/bin/env bash
# cheap-research setup launcher (Linux). Run from terminal, or right-click -> Run as Program / Open in Terminal.

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$DIR/../setup_keys.py"

if command -v python3 >/dev/null 2>&1; then
    python3 "$SCRIPT"
elif command -v python >/dev/null 2>&1; then
    python "$SCRIPT"
else
    echo
    echo "Python 3 is not installed or not on PATH."
    echo "On Ubuntu/Debian:  sudo apt install python3 python3-tk"
    echo "(python3-tk is needed for the GUI; the script falls back to terminal input if it's missing.)"
    echo
fi

echo
read -n 1 -s -r -p "Press any key to close..."
echo

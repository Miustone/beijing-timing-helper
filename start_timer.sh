#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is not installed."
  exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "Error: Python Tkinter is missing."
  echo "Install it via:"
  echo "  Ubuntu/Debian: sudo apt install python3-tk"
  echo "  Arch Linux:    sudo pacman -S tk"
  echo "  Fedora:        sudo dnf install python3-tkinter"
  exit 1
fi

exec python3 "${SCRIPT_DIR}/beijing_timer.py"
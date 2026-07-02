#!/usr/bin/env bash
# ubuntu2home — one-shot install script
# Installs system deps (ffmpeg, pulseaudio-utils) and Python packages.

set -euo pipefail

echo "=== ubuntu2home setup ==="

# System packages
echo "[1/3] Installing system packages..."
sudo apt-get update -qq
sudo apt-get install -y ffmpeg pulseaudio-utils python3-pip python3-venv \
                        python3-dbus python3-gi gir1.2-glib-2.0

# Virtual environment
echo "[2/3] Creating Python virtual environment (.venv)..."
python3 -m venv .venv
source .venv/bin/activate

# Python packages
echo "[3/3] Installing Python packages..."
pip install --upgrade pip -q
pip install -r requirements.txt

echo ""
echo "Setup complete."
echo ""
echo "Activate the environment:  source .venv/bin/activate"
echo ""
echo "Quick-start commands:"
echo "  python main.py --list-devices          # scan for Cast devices"
echo "  python main.py --list-sources          # list PulseAudio sources"
echo "  python main.py                         # interactive: pick device + stream desktop audio"
echo "  python main.py --device 'Living Room'  # cast desktop audio to named device"
echo "  python main.py --url https://...       # cast a remote URL to chosen device"

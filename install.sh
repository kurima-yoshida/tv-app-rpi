#!/bin/bash
set -e

PROJECT_DIR="/home/kurima/src/tv-app-rpi"
CONFIG_PATH="$PROJECT_DIR/config.toml"

echo "=== tv-app-rpi installer ==="

# Update package list
sudo apt-get update

# Install required system packages
sudo apt-get install -y \
    python3 \
    python3-venv \
    python3-pip \
    mpv \
    libmpv-dev

# Add the user to the input group so evdev can read /dev/input/* without root.
sudo usermod -aG input "$USER"

# Create Python virtual environment
python3 -m venv "$PROJECT_DIR/venv"

# Install Python dependencies
"$PROJECT_DIR/venv/bin/pip" install --upgrade pip
"$PROJECT_DIR/venv/bin/pip" install -r "$PROJECT_DIR/requirements.txt"

# Prompt for EPGStation URL
EPGSTATION_BASE_URL_DEFAULT="http://192.168.10.120:8888"
read -rp "EPGStation base URL [$EPGSTATION_BASE_URL_DEFAULT]: " url
url=${url:-$EPGSTATION_BASE_URL_DEFAULT}

# Update config.toml with the provided URL
sed -i "s|base_url = \"http://192.168.10.120:8888\"|base_url = \"$url\"|" "$CONFIG_PATH"
echo "Updated $CONFIG_PATH with base_url=$url"

# Install systemd service
sudo cp "$PROJECT_DIR/tv-app.service" /etc/systemd/system/tv-app.service
sudo systemctl daemon-reload
sudo systemctl enable tv-app.service

echo ""
echo "Installation complete."
echo "You must log out and log back in (or reboot) for the 'input' group change to take effect."
echo "After that, start the service with: sudo systemctl start tv-app"
echo ""
echo "To run manually for testing:"
echo "  $PROJECT_DIR/venv/bin/python -m tvapp.main"

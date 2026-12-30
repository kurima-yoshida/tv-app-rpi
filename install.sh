#!/bin/bash
set -e

PROJECT_DIR=$(cd "$(dirname "$0")" && pwd)
CONFIG_PATH="$PROJECT_DIR/config.toml"

# Determine the user/group that will run the service.
# If this script is invoked via sudo, use the original user.
if [ -n "$SUDO_USER" ]; then
    INSTALL_USER="$SUDO_USER"
    INSTALL_GROUP=$(id -gn "$SUDO_USER")
else
    INSTALL_USER="$USER"
    INSTALL_GROUP=$(id -gn)
fi

echo "=== tv-app-rpi installer ==="
echo "Project directory: $PROJECT_DIR"
echo "Installing for user: $INSTALL_USER"

# Update package list
sudo apt-get update

# Install required system packages
sudo apt-get install -y \
    python3 \
    python3-venv \
    python3-pip \
    python3-dev \
    build-essential \
    mpv \
    libmpv-dev

# Add the user to the input group so evdev can read /dev/input/* without root.
# Also add to the video group for DRM/KMS access used by mpv.
sudo usermod -aG input,video "$INSTALL_USER"

# Enable the KMS/DRM GPU overlay required by mpv --gpu-context=drm.
# Raspberry Pi OS Bookworm+ uses /boot/firmware/config.txt; older releases use /boot/config.txt.
REBOOT_NEEDED=0
if [ -f /boot/firmware/config.txt ]; then
    BOOT_CONFIG=/boot/firmware/config.txt
elif [ -f /boot/config.txt ]; then
    BOOT_CONFIG=/boot/config.txt
else
    BOOT_CONFIG=""
fi

if [ -n "$BOOT_CONFIG" ]; then
    if grep -qE '^dtoverlay=vc4-fkms-v3d' "$BOOT_CONFIG"; then
        echo "Switching from fkms to kms GPU overlay in $BOOT_CONFIG"
        sudo cp "$BOOT_CONFIG" "$BOOT_CONFIG.bak.$(date +%Y%m%d%H%M%S)"
        sudo sed -i 's/^dtoverlay=vc4-fkms-v3d/dtoverlay=vc4-kms-v3d/' "$BOOT_CONFIG"
        REBOOT_NEEDED=1
    elif ! grep -qE '^dtoverlay=vc4-kms-v3d' "$BOOT_CONFIG"; then
        echo "Enabling KMS/DRM GPU overlay in $BOOT_CONFIG"
        sudo cp "$BOOT_CONFIG" "$BOOT_CONFIG.bak.$(date +%Y%m%d%H%M%S)"
        sudo sh -c "printf '\n# Enable KMS/DRM for mpv GPU context\ndtoverlay=vc4-kms-v3d\n' >> '$BOOT_CONFIG'"
        REBOOT_NEEDED=1
    fi
    if ! grep -qE '^gpu_mem=' "$BOOT_CONFIG"; then
        sudo sh -c "printf 'gpu_mem=128\n' >> '$BOOT_CONFIG'"
    fi
else
    echo "WARNING: Could not find /boot/firmware/config.txt or /boot/config.txt."
    echo "         Make sure KMS/DRM is enabled (dtoverlay=vc4-kms-v3d) for mpv to work."
fi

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

# Generate and install systemd service using the current user/group and install path
SERVICE_FILE=$(mktemp)
sed -e "s|@USER@|$INSTALL_USER|g" \
    -e "s|@GROUP@|$INSTALL_GROUP|g" \
    -e "s|@PROJECT_DIR@|$PROJECT_DIR|g" \
    "$PROJECT_DIR/tv-app.service" > "$SERVICE_FILE"

sudo cp "$SERVICE_FILE" /etc/systemd/system/tv-app.service
rm -f "$SERVICE_FILE"
sudo systemctl daemon-reload
sudo systemctl enable tv-app.service

echo ""
echo "Installation complete."
if [ "$REBOOT_NEEDED" -eq 1 ]; then
    echo "A reboot is required to enable the KMS/DRM GPU overlay."
fi
echo "You must log out and log back in (or reboot) for the 'input' and 'video' group changes to take effect."
echo "After that, start the service with: sudo systemctl start tv-app"
echo ""
echo "To run manually for testing:"
echo "  cd $PROJECT_DIR"
echo "  ./venv/bin/python -m tvapp.main"

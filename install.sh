#!/bin/bash
# Installation script for Art Scanner Service
# Run this script on the Raspberry Pi

set -e

echo "==================================="
echo "Art Scanner Service Installation"
echo "==================================="
echo ""

# Check if running as scanner user
if [ "$USER" != "scanner" ]; then
    echo "Warning: This script should be run as the 'scanner' user"
    echo "Current user: $USER"
    read -p "Continue anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# Update package list
echo "Updating package list..."
sudo apt-get update

# Install system dependencies
echo "Installing system dependencies..."
sudo apt-get install -y \
    python3 \
    python3-pip \
    python3-dev \
    sane-utils \
    libsane1 \
    libsane-dev \
    libusb-dev \
    python3-pil \
    smbclient \
    openssh-client

# Install Python dependencies
echo "Installing Python dependencies..."
pip3 install --user --break-system-packages -r /home/scanner/requirements.txt

# Add scanner user to necessary groups
echo "Adding scanner user to required groups..."
sudo usermod -a -G scanner,plugdev,input scanner

# Set up SANE permissions
echo "Configuring SANE permissions..."
sudo cp /lib/udev/rules.d/60-libsane.rules /etc/udev/rules.d/ || true

# Create Canon P-215II specific udev rule if not exists
if [ ! -f /etc/udev/rules.d/65-canon-scanner.rules ]; then
    echo "Creating Canon scanner udev rule..."
    echo '# Canon P-215II Scanner' | sudo tee /etc/udev/rules.d/65-canon-scanner.rules
    echo 'ATTRS{idVendor}=="1083", ATTRS{idProduct}=="165b", MODE="0666", GROUP="scanner", ENV{libsane_matched}="yes"' | sudo tee -a /etc/udev/rules.d/65-canon-scanner.rules
fi

# Reload udev rules
echo "Reloading udev rules..."
sudo udevadm control --reload-rules
sudo udevadm trigger

# Create scans directory
echo "Creating scans directory..."
mkdir -p /home/scanner/scans

# Create config file if it doesn't exist
if [ ! -f /home/scanner/config.yml ]; then
    echo "Creating default configuration..."
    cp /home/scanner/config.example.yml /home/scanner/config.yml
    echo "Please edit /home/scanner/config.yml to customize settings"
fi

# Make scripts executable
chmod +x /home/scanner/art_scanner.py
chmod +x /home/scanner/web_gallery.py

# Create templates directory for web gallery
mkdir -p /home/scanner/templates

# Install systemd services
echo "Installing systemd services..."
sudo cp /home/scanner/art-scanner.service /etc/systemd/system/
sudo cp /home/scanner/art-scanner-web.service /etc/systemd/system/
sudo systemctl daemon-reload

# Enable and start services
read -p "Enable and start the art scanner service now? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    sudo systemctl enable art-scanner.service
    sudo systemctl start art-scanner.service
    echo ""
    echo "Scanner service started! Checking status..."
    sudo systemctl status art-scanner.service --no-pager
fi

echo ""
read -p "Enable and start the web gallery service now? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    sudo systemctl enable art-scanner-web.service
    sudo systemctl start art-scanner-web.service
    echo ""
    echo "Web gallery service started! Checking status..."
    sudo systemctl status art-scanner-web.service --no-pager
fi

echo ""
echo "==================================="
echo "Installation complete!"
echo "==================================="
echo ""
echo "Next steps:"
echo "1. Edit /home/scanner/config.yml to customize settings"
echo "2. Test scanner: scanimage -L"
echo "3. If service is not running, start it with: sudo systemctl start art-scanner.service"
echo "4. View logs with: journalctl -u art-scanner.service -f"
echo "5. Or check: tail -f /home/scanner/scanner.log"
echo ""
echo "Troubleshooting:"
echo "- List input devices: ls -l /dev/input/event*"
echo "- Test scanner: scanimage --test"
echo "- Check USB devices: lsusb"
echo ""

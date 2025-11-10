#!/bin/bash
# Deployment script for Art Scanner Service
# Copies files to the Raspberry Pi and optionally runs installation

set -e

# Load environment variables from .env file if it exists
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

# Configuration (with defaults)
PI_HOST="${PI_HOST:-scanner.local}"
PI_USER="${PI_USER:-scanner}"
PI_HOME="/home/scanner"

echo "==================================="
echo "Art Scanner Deployment Script"
echo "==================================="
echo ""
echo "Target: $PI_USER@$PI_HOST"
echo ""

# Check if we can reach the Pi
echo "Testing connection to Pi..."
if ! ssh -o ConnectTimeout=5 -o BatchMode=yes "$PI_USER@$PI_HOST" exit 2>/dev/null; then
    echo "Cannot connect to Pi at $PI_HOST"
    echo "Make sure:"
    echo "  1. The Pi is powered on and connected to the network"
    echo "  2. SSH is enabled on the Pi"
    echo "  3. You can authenticate (password or SSH key)"
    echo ""
    echo "You may need to run: ssh $PI_USER@$PI_HOST"
    exit 1
fi

echo "Connection successful!"
echo ""

# Copy files
echo "Copying files to Pi..."
scp -r \
    art_scanner.py \
    art-scanner.service \
    install.sh \
    requirements.txt \
    config.example.yml \
    "$PI_USER@$PI_HOST:$PI_HOME/"

echo "Files copied successfully!"
echo ""

# Ask if we should run installation
read -p "Run installation script on the Pi now? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Running installation script..."
    ssh -t "$PI_USER@$PI_HOST" "cd $PI_HOME && chmod +x install.sh && ./install.sh"
else
    echo "Skipping installation. To install later, run:"
    echo "  ssh $PI_USER@$PI_HOST"
    echo "  cd $PI_HOME"
    echo "  chmod +x install.sh"
    echo "  ./install.sh"
fi

echo ""
echo "==================================="
echo "Deployment complete!"
echo "==================================="

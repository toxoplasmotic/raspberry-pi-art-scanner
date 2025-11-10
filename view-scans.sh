#!/bin/bash
# View scans script - Browse recent scans from the Pi

PI_HOST="${PI_HOST:-scanner.local}"
PI_USER="${PI_USER:-scanner}"
SCAN_DIR="/home/scanner/scans"

echo "Recent scans from $PI_HOST:"
echo "=================================="

ssh "$PI_USER@$PI_HOST" "ls -lht $SCAN_DIR | head -20"

echo ""
echo "To download all scans to current directory:"
echo "  scp $PI_USER@$PI_HOST:$SCAN_DIR/* ."
echo ""
echo "To download latest scan:"
echo "  scp $PI_USER@$PI_HOST:$SCAN_DIR/\$(ssh $PI_USER@$PI_HOST 'ls -t $SCAN_DIR | head -1') ."

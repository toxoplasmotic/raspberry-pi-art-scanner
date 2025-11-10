# Raspberry Pi Art Scanner

A headless scanning solution that transforms a Raspberry Pi 3 Model B+ and Canon imageFORMULA P-215II USB scanner into a simple art scanning station for kids. Press the spacebar on a connected USB keyboard to scan artwork, which can then be displayed on digital art frames or smart displays.

## Features

- **Simple Operation**: Just press spacebar to scan
- **Headless**: Runs automatically on boot, no monitor needed
- **Flexible Output**: Save locally and/or upload to network shares
- **Configurable**: Adjust scan quality, resolution, and output format
- **Reliable**: Auto-restart on failure, logging, and error handling

## Hardware Requirements

- Raspberry Pi 3 Model B+ (or newer)
- Canon imageFORMULA P-215II USB scanner
- USB keyboard
- MicroSD card (16GB+ recommended)
- Power supply for Pi

## Quick Start

### 1. Prepare the Raspberry Pi

Make sure your Raspberry Pi has:
- Raspberry Pi OS (Bullseye or newer) installed
- SSH enabled
- Connected to your network
- User account `scanner`

### 2. Configure Deployment Credentials

Copy the example environment file and update with your Pi's credentials:

```bash
# Copy the example file
cp .env.example .env

# Edit .env with your actual credentials
# PI_HOST=scanner.local
# PI_USER=scanner
# PI_PASSWORD=your_password
```

The `.env` file is gitignored to keep your credentials secure.

### 3. Deploy from Your Computer

**On Windows:**
```batch
deploy.bat
```

**On Linux/Mac or WSL:**
```bash
chmod +x deploy.sh
./deploy.sh
```

The deployment script will:
1. Load credentials from `.env`
2. Copy all necessary files to the Pi
3. Optionally run the installation script

### 4. Verify Installation

SSH into the Pi:
```bash
ssh scanner@scanner.local
```

Check the service status:
```bash
sudo systemctl status art-scanner.service
```

View logs:
```bash
# System journal
journalctl -u art-scanner.service -f

# Application log file
tail -f ~/scanner.log
```

## Configuration

Edit the configuration file on the Pi:

```bash
ssh scanner@scanner.local
nano ~/config.yml
```

### Key Configuration Options

#### Scanner Settings
```yaml
scanner:
  mode: "Color"        # Color, Gray, or Lineart
  resolution: 300      # DPI (150, 300, 600)
  format: "jpeg"       # jpeg, png, or tiff
  jpeg_quality: 95     # 1-100
```

#### Output Settings
```yaml
output:
  local_dir: "/home/scanner/scans"
  filename_pattern: "artwork_{timestamp}"
  keep_local: true
```

#### Network Upload (Optional)

**SMB/CIFS Share (for Windows shares, NAS, etc.):**
```yaml
network:
  enabled: true
  smb:
    enabled: true
    host: "192.168.1.100"
    share: "artwork"
    path: "kids_art"
    username: "user"
    password: "password"
```

**SCP/SFTP (for Linux servers):**
```yaml
network:
  enabled: true
  scp:
    enabled: true
    host: "192.168.1.100"
    path: "/mnt/artwork"
    username: "user"
    key_file: "/home/scanner/.ssh/id_rsa"
```

After changing configuration, restart the service:
```bash
sudo systemctl restart art-scanner.service
```

## Usage

1. **Power on** the Raspberry Pi
2. **Wait** for it to boot (about 30-60 seconds)
3. **Place artwork** on the scanner
4. **Press spacebar** on the connected USB keyboard
5. **Wait** for the scan to complete (you'll hear the scanner)
6. **Repeat** for more artwork!

Scanned images are saved to `/home/scanner/scans/` with timestamps.

## Troubleshooting

### Scanner Not Detected

Check if the scanner is connected:
```bash
lsusb | grep -i canon
scanimage -L
```

You should see the Canon P-215II listed. If not:
1. Reconnect the USB cable
2. Try a different USB port
3. Reboot the Pi

### Keyboard Not Working

List input devices:
```bash
ls -l /dev/input/event*
```

Check service logs:
```bash
journalctl -u art-scanner.service -n 50
```

The service should show which keyboard device it's using.

### Scans Are Low Quality

Edit [config.yml](config.yml) and increase:
```yaml
scanner:
  resolution: 600      # Higher DPI
  jpeg_quality: 100    # Maximum quality
```

### Service Not Starting

Check status and logs:
```bash
sudo systemctl status art-scanner.service
journalctl -u art-scanner.service -n 100 --no-pager
```

Common issues:
- Missing Python dependencies: run `./install.sh` again
- Permission issues: ensure scanner user is in `scanner`, `plugdev`, and `input` groups
- Config file errors: validate YAML syntax

### Network Upload Failing

For SMB:
```bash
# Test SMB connection manually
smbclient //192.168.1.100/artwork -U username
```

For SCP:
```bash
# Test SCP connection manually
scp /home/scanner/scans/test.jpg user@192.168.1.100:/mnt/artwork/
```

## Manual Operations

### Test Scanner
```bash
# List available scanners
scanimage -L

# Perform a test scan
scanimage --test

# Scan to a file
scanimage --format jpeg --output-file test.jpg
```

### Service Management
```bash
# Start service
sudo systemctl start art-scanner.service

# Stop service
sudo systemctl stop art-scanner.service

# Restart service
sudo systemctl restart art-scanner.service

# View status
sudo systemctl status art-scanner.service

# View logs
journalctl -u art-scanner.service -f
```

### Re-deploy After Changes

After making changes to the code on your computer, just run the deployment script again:
```bash
./deploy.sh    # Linux/Mac
deploy.bat     # Windows
```

Then restart the service:
```bash
ssh scanner@scanner.local "sudo systemctl restart art-scanner.service"
```

## File Structure

```
raspberry-pi-art-scanner/
├── art_scanner.py          # Main Python service
├── art-scanner.service     # Systemd service definition
├── config.example.yml      # Example configuration
├── .env.example            # Example environment variables
├── .env                    # Your credentials (gitignored)
├── requirements.txt        # Python dependencies
├── install.sh             # Installation script (runs on Pi)
├── deploy.sh              # Deployment script (Linux/Mac)
├── deploy.bat             # Deployment script (Windows)
├── view-scans.sh          # Helper to view recent scans
└── README.md              # This file
```

On the Raspberry Pi:
```
/home/scanner/
├── art_scanner.py
├── art-scanner.service
├── config.yml            # Your configuration
├── config.example.yml
├── install.sh
├── requirements.txt
├── scanner.log           # Application logs
└── scans/               # Scanned images
    ├── artwork_20250108_143022.jpg
    ├── artwork_20250108_143145.jpg
    └── ...
```

## Advanced Configuration

### SSH Key Authentication (Recommended for SCP)

On the Pi, generate an SSH key:
```bash
ssh-keygen -t rsa -b 4096 -f ~/.ssh/id_rsa -N ""
```

Copy the public key to your destination server:
```bash
ssh-copy-id user@192.168.1.100
```

Update [config.yml](config.yml):
```yaml
network:
  scp:
    enabled: true
    host: "192.168.1.100"
    path: "/mnt/artwork"
    username: "user"
    key_file: "/home/scanner/.ssh/id_rsa"
```

### Custom Scan Settings

The Canon P-215II supports many options. To see all available options:
```bash
scanimage --help -d 'your-device-name'
```

To add custom options, edit [art_scanner.py](art_scanner.py) in the `scan_image()` function.

## Support

For issues or questions about this scanner setup:
1. Check the troubleshooting section above
2. Review logs: `journalctl -u art-scanner.service -n 100`
3. Test scanner manually: `scanimage -L`

## License

This project is provided as-is for personal use.

#!/usr/bin/env python3
"""
Art Scanner Service
Listens for keyboard input and triggers scanner when spacebar is pressed.
"""

import os
import sys
import time
import logging
import signal
import subprocess
from pathlib import Path
from datetime import datetime
from logging.handlers import RotatingFileHandler

import yaml
from evdev import InputDevice, categorize, ecodes

# Global flag for graceful shutdown
running = True


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    global running
    logging.info(f"Received signal {signum}, shutting down gracefully...")
    running = False


def setup_logging(config):
    """Configure logging based on config."""
    log_config = config.get('logging', {})
    log_level = getattr(logging, log_config.get('level', 'INFO'))
    log_file = log_config.get('file', '/home/scanner/scanner.log')
    max_bytes = log_config.get('max_size_mb', 10) * 1024 * 1024
    backup_count = log_config.get('backup_count', 3)

    # Create log directory if it doesn't exist
    log_dir = Path(log_file).parent
    log_dir.mkdir(parents=True, exist_ok=True)

    # Configure root logger
    logger = logging.getLogger()
    logger.setLevel(log_level)

    # File handler with rotation
    file_handler = RotatingFileHandler(
        log_file, maxBytes=max_bytes, backupCount=backup_count
    )
    file_handler.setLevel(log_level)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)

    # Formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


def load_config(config_path='/home/scanner/config.yml'):
    """Load configuration from YAML file."""
    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        logging.error(f"Configuration file not found: {config_path}")
        sys.exit(1)
    except yaml.YAMLError as e:
        logging.error(f"Error parsing configuration: {e}")
        sys.exit(1)


def find_keyboard_device():
    """Find the USB keyboard input device."""
    from evdev import list_devices, InputDevice
    import re

    devices = [InputDevice(path) for path in list_devices()]

    # Read /proc/bus/input/devices to find which device has 'kbd' handler
    try:
        with open('/proc/bus/input/devices', 'r') as f:
            content = f.read()

        # Find devices with 'kbd' handler - these are the main keyboard devices
        for block in content.split('\n\n'):
            if 'kbd' in block and 'event' in block:
                # Extract event number from Handlers line
                for line in block.split('\n'):
                    if line.startswith('H: Handlers='):
                        # Find all event handlers
                        events = re.findall(r'event(\d+)', line)
                        if events:
                            event_path = f'/dev/input/event{events[0]}'
                            # Verify it has KEY_SPACE
                            try:
                                test_dev = InputDevice(event_path)
                                caps = test_dev.capabilities(verbose=False)
                                if ecodes.EV_KEY in caps and ecodes.KEY_SPACE in caps[ecodes.EV_KEY]:
                                    logging.info(f"Found keyboard device with 'kbd' handler: {test_dev.name} at {event_path}")
                                    return event_path
                            except:
                                continue
    except Exception as e:
        logging.warning(f"Could not parse /proc/bus/input/devices: {e}")

    # Fallback: Look for any device that has key capabilities
    for device in devices:
        capabilities = device.capabilities(verbose=False)
        if ecodes.EV_KEY in capabilities:
            # Check if it has the spacebar key
            keys = capabilities[ecodes.EV_KEY]
            if ecodes.KEY_SPACE in keys:
                logging.info(f"Found keyboard device (fallback): {device.name} at {device.path}")
                return device.path

    logging.warning("No keyboard device found, trying /dev/input/event0")
    return '/dev/input/event0'


def get_scanner_device(config):
    """Get the scanner device name."""
    device = config.get('scanner', {}).get('device', 'auto')

    if device == 'auto':
        # Try to auto-detect Canon P-215II
        try:
            result = subprocess.run(
                ['scanimage', '-L'],
                capture_output=True,
                text=True,
                timeout=30  # Increased timeout for network scanner discovery
            )

            # Parse output to find Canon scanner (prioritize USB canon_dr devices)
            canon_devices = []
            for line in result.stdout.split('\n'):
                if 'canon' in line.lower() or 'p-215' in line.lower():
                    # Extract device name from format: device `name' is a ...
                    if '`' in line:
                        device_name = line.split('`')[1].split("'")[0]
                        canon_devices.append(device_name)
                        logging.debug(f"Found Canon device: {device_name}")

            # Prioritize canon_dr:libusb devices (local USB) over network devices
            for dev in canon_devices:
                if dev.startswith('canon_dr:libusb'):
                    logging.info(f"Auto-detected Canon USB scanner: {dev}")
                    return dev

            # Fall back to any canon device
            if canon_devices:
                logging.info(f"Auto-detected Canon scanner: {canon_devices[0]}")
                return canon_devices[0]

            logging.warning("Could not auto-detect Canon scanner, using default")
            return None
        except subprocess.TimeoutExpired:
            logging.warning("Scanner detection timed out, trying direct Canon USB access")
            # Try to use Canon USB device directly without full enumeration
            return 'canon_dr:libusb'  # SANE will find the first canon_dr USB device
        except Exception as e:
            logging.error(f"Error auto-detecting scanner: {e}")
            return None

    return device


def scan_image(config, output_path):
    """Perform a scan using scanimage."""
    scanner_config = config.get('scanner', {})

    device = get_scanner_device(config)
    mode = scanner_config.get('mode', 'Color')
    resolution = scanner_config.get('resolution', 300)
    output_format = scanner_config.get('format', 'jpeg')

    # Build scanimage command
    cmd = ['scanimage']

    if device:
        cmd.extend(['--device-name', device])

    cmd.extend([
        '--format', output_format,
        '--mode', mode,
        '--resolution', str(resolution),
        '--progress',
    ])

    # Add output file
    cmd.extend(['--output-file', str(output_path)])

    logging.info(f"Starting scan with command: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120  # 2 minute timeout
        )

        if result.returncode == 0:
            logging.info(f"Scan completed successfully: {output_path}")

            # If JPEG, apply quality setting by recompressing
            if output_format == 'jpeg':
                apply_jpeg_quality(output_path, scanner_config.get('jpeg_quality', 95))

            return True
        else:
            logging.error(f"Scan failed with return code {result.returncode}")
            logging.error(f"Error output: {result.stderr}")
            return False

    except subprocess.TimeoutExpired:
        logging.error("Scan timed out after 2 minutes")
        return False
    except Exception as e:
        logging.error(f"Error during scan: {e}")
        return False


def apply_jpeg_quality(image_path, quality):
    """Recompress JPEG with specified quality."""
    try:
        from PIL import Image
        img = Image.open(image_path)
        img.save(image_path, 'JPEG', quality=quality, optimize=True)
        logging.debug(f"Applied JPEG quality {quality} to {image_path}")
    except Exception as e:
        logging.warning(f"Could not apply JPEG quality: {e}")


def generate_output_path(config):
    """Generate output file path based on configuration."""
    output_config = config.get('output', {})
    local_dir = Path(output_config.get('local_dir', '/home/scanner/scans'))
    filename_pattern = output_config.get('filename_pattern', 'artwork_{timestamp}')
    file_format = config.get('scanner', {}).get('format', 'jpeg')

    # Create output directory if it doesn't exist
    local_dir.mkdir(parents=True, exist_ok=True)

    # Generate filename
    now = datetime.now()
    filename = filename_pattern.format(
        date=now.strftime('%Y-%m-%d'),
        time=now.strftime('%H-%M-%S'),
        timestamp=now.strftime('%Y%m%d_%H%M%S')
    )

    # Add extension
    if not filename.endswith(f'.{file_format}'):
        filename = f"{filename}.{file_format}"

    return local_dir / filename


def upload_to_network(config, file_path):
    """Upload scanned file to network location."""
    network_config = config.get('network', {})

    if not network_config.get('enabled', False):
        return True

    success = True

    # SMB upload
    if network_config.get('smb', {}).get('enabled', False):
        success = success and upload_to_smb(network_config['smb'], file_path)

    # SCP upload
    if network_config.get('scp', {}).get('enabled', False):
        success = success and upload_to_scp(network_config['scp'], file_path)

    return success


def upload_to_smb(smb_config, file_path):
    """Upload file to SMB share."""
    try:
        host = smb_config.get('host')
        share = smb_config.get('share')
        path = smb_config.get('path', '')
        username = smb_config.get('username')
        password = smb_config.get('password')

        # Use smbclient to upload
        remote_path = f"//{host}/{share}/{path}/{Path(file_path).name}"

        cmd = [
            'smbclient',
            f'//{host}/{share}',
            '-U', f'{username}%{password}',
            '-c', f'cd {path}; put {file_path}'
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        if result.returncode == 0:
            logging.info(f"Successfully uploaded to SMB: {remote_path}")
            return True
        else:
            logging.error(f"SMB upload failed: {result.stderr}")
            return False

    except Exception as e:
        logging.error(f"Error uploading to SMB: {e}")
        return False


def upload_to_scp(scp_config, file_path):
    """Upload file to remote host via SCP."""
    try:
        host = scp_config.get('host')
        remote_path = scp_config.get('path')
        username = scp_config.get('username')
        key_file = scp_config.get('key_file')

        remote = f"{username}@{host}:{remote_path}/"

        cmd = ['scp']

        if key_file:
            cmd.extend(['-i', key_file])

        cmd.extend([str(file_path), remote])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        if result.returncode == 0:
            logging.info(f"Successfully uploaded via SCP to {remote}")
            return True
        else:
            logging.error(f"SCP upload failed: {result.stderr}")
            return False

    except Exception as e:
        logging.error(f"Error uploading via SCP: {e}")
        return False


def main():
    """Main service loop."""
    global running

    # Set up signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Load configuration
    config_path = os.environ.get('SCANNER_CONFIG', '/home/scanner/config.yml')
    config = load_config(config_path)

    # Setup logging
    setup_logging(config)
    logging.info("Art Scanner Service starting...")

    # Find keyboard device
    keyboard_path = find_keyboard_device()

    try:
        logging.debug(f"Attempting to open keyboard device: {keyboard_path}")
        keyboard = InputDevice(keyboard_path)
        logging.info(f"Successfully opened keyboard: {keyboard.name}")
        logging.debug(f"Keyboard path: {keyboard.path}")
        logging.debug(f"Keyboard fd: {keyboard.fd}")
        logging.debug(f"Keyboard capabilities: {keyboard.capabilities(verbose=True)}")
    except Exception as e:
        logging.error(f"Could not open keyboard device: {e}")
        sys.exit(1)

    # Get keyboard configuration
    keyboard_config = config.get('keyboard', {})
    debounce_time = keyboard_config.get('debounce', 2.0)
    trigger_key = keyboard_config.get('trigger_key', 'KEY_SPACE')
    last_scan_time = 0

    logging.info(f"Art Scanner Service ready. Press {trigger_key} to scan.")
    logging.debug("Entering main event loop...")

    # Main event loop
    try:
        event_count = 0
        for event in keyboard.read_loop():
            event_count += 1
            if event_count % 100 == 1:  # Log every 100th event to avoid spam
                logging.debug(f"Event loop alive, processed {event_count} events")

            if not running:
                break

            # Log ALL events for debugging
            logging.debug(f"Raw event: type={event.type}, code={event.code}, value={event.value}")

            # Only process key press events (not release)
            if event.type == ecodes.EV_KEY:
                key_event = categorize(event)
                logging.debug(f"Key event: {key_event.keycode}, state={key_event.keystate}")

                # Debug: log all key presses
                if key_event.keystate == 1:
                    logging.debug(f"Key pressed: {key_event.keycode} (looking for: {trigger_key})")

                # Check if trigger key was pressed
                if key_event.keycode == trigger_key and key_event.keystate == 1:
                    # Check debounce
                    current_time = time.time()
                    if current_time - last_scan_time < debounce_time:
                        logging.debug("Scan request ignored (debounce)")
                        continue

                    last_scan_time = current_time

                    logging.info(f"{trigger_key} pressed - initiating scan")

                    # Generate output path
                    output_path = generate_output_path(config)

                    # Perform scan
                    if scan_image(config, output_path):
                        logging.info(f"Scan saved to: {output_path}")

                        # Upload to network if configured
                        if upload_to_network(config, output_path):
                            logging.info("Network upload completed")

                            # Delete local copy if configured
                            if not config.get('output', {}).get('keep_local', True):
                                try:
                                    os.remove(output_path)
                                    logging.info(f"Removed local copy: {output_path}")
                                except Exception as e:
                                    logging.warning(f"Could not remove local copy: {e}")
                    else:
                        logging.error("Scan failed")

    except KeyboardInterrupt:
        logging.info("Received keyboard interrupt")
    except Exception as e:
        logging.error(f"Unexpected error in main loop: {e}", exc_info=True)
    finally:
        logging.info("Art Scanner Service stopped")
        keyboard.close()


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
Web Gallery for Art Scanner
Simple Flask web interface to view scanned artwork
"""

import os
import logging
from pathlib import Path
from datetime import datetime
from flask import Flask, render_template, send_from_directory, abort, jsonify, request
from PIL import Image
import yaml
import cv2
import numpy as np

app = Flask(__name__)

# Load configuration
def load_config(config_path='/home/scanner/config.yml'):
    """Load configuration from YAML file."""
    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        logging.warning(f"Config file not found: {config_path}, using defaults")
        return {
            'output': {
                'local_dir': '/home/scanner/scans'
            }
        }

config = load_config()
SCANS_DIR = Path(config.get('output', {}).get('local_dir', '/home/scanner/scans'))

@app.route('/')
def index():
    """Main gallery page showing all scanned images."""
    try:
        # Get all image files from scans directory
        if not SCANS_DIR.exists():
            return render_template('gallery.html', images=[], error="Scans directory not found")

        image_files = []
        for ext in ['*.jpg', '*.jpeg', '*.png', '*.tiff']:
            image_files.extend(SCANS_DIR.glob(ext))

        # Sort by modification time, newest first
        images = []
        for img_path in sorted(image_files, key=lambda p: p.stat().st_mtime, reverse=True):
            stat = img_path.stat()
            images.append({
                'filename': img_path.name,
                'size': f"{stat.st_size / 1024:.1f} KB",
                'modified': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S'),
                'timestamp': stat.st_mtime
            })

        return render_template('gallery.html', images=images, total=len(images))
    except Exception as e:
        logging.error(f"Error loading gallery: {e}")
        return render_template('gallery.html', images=[], error=str(e))

@app.route('/image/<filename>')
def serve_image(filename):
    """Serve an image file."""
    try:
        # Security: prevent directory traversal
        if '..' in filename or filename.startswith('/'):
            abort(403)

        return send_from_directory(SCANS_DIR, filename)
    except FileNotFoundError:
        abort(404)

@app.route('/thumbnail/<filename>')
def serve_thumbnail(filename):
    """Serve image as thumbnail (same as full image for now, browser will resize)."""
    return serve_image(filename)

@app.route('/rotate/<filename>', methods=['POST'])
def rotate_image(filename):
    """Rotate an image by 90 degrees clockwise."""
    try:
        # Security: prevent directory traversal
        if '..' in filename or filename.startswith('/'):
            abort(403)

        data = request.get_json()
        direction = data.get('direction', 'cw')  # cw (clockwise) or ccw (counter-clockwise)

        image_path = SCANS_DIR / filename
        if not image_path.exists():
            return jsonify({'error': 'Image not found'}), 404

        # Open image
        img = Image.open(image_path)

        # Get EXIF data to preserve it
        exif = img.info.get('exif', None)

        # Rotate image
        if direction == 'cw':
            # Rotate 90 degrees clockwise (270 counter-clockwise in PIL)
            img_rotated = img.rotate(-90, expand=True)
        else:
            # Rotate 90 degrees counter-clockwise
            img_rotated = img.rotate(90, expand=True)

        # Save back to the same file, preserving quality and EXIF
        save_kwargs = {'quality': 95, 'optimize': True}
        if exif:
            save_kwargs['exif'] = exif

        img_rotated.save(image_path, **save_kwargs)

        logging.info(f"Rotated image {filename} {direction}")

        return jsonify({
            'success': True,
            'message': f'Image rotated {direction}',
            'filename': filename
        })

    except Exception as e:
        logging.error(f"Error rotating image {filename}: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/crop/<filename>', methods=['POST'])
def crop_image(filename):
    """Auto-crop and deskew an image to remove excess scanner bed area and straighten."""
    try:
        # Security: prevent directory traversal
        if '..' in filename or filename.startswith('/'):
            abort(403)

        image_path = SCANS_DIR / filename
        if not image_path.exists():
            return jsonify({'error': 'Image not found'}), 404

        # Read image with OpenCV
        img = cv2.imread(str(image_path))
        if img is None:
            return jsonify({'error': 'Could not read image'}), 500

        img_height, img_width = img.shape[:2]

        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Apply Gaussian blur to reduce noise
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        # Apply adaptive threshold to handle varying lighting
        thresh = cv2.adaptiveThreshold(
            blurred, 255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV,
            11, 2
        )

        # Find contours
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if not contours:
            return jsonify({'error': 'No document detected in image'}), 400

        # Find the largest contour (assumed to be the document)
        largest_contour = max(contours, key=cv2.contourArea)

        # Get bounding rectangle (for area validation)
        x, y, w, h = cv2.boundingRect(largest_contour)

        # Check if detected area is reasonable (at least 20% of image, at most 98%)
        detected_area = (w * h) / (img_width * img_height)
        if detected_area < 0.20:
            return jsonify({'error': 'Detected area too small - document may not be visible'}), 400
        if detected_area > 0.98:
            return jsonify({'error': 'Image already appears to be cropped or document fills entire scanner'}), 400

        # Get minimum area rectangle (this handles rotation)
        rect = cv2.minAreaRect(largest_contour)
        box = cv2.boxPoints(rect)
        box = np.intp(box)

        # Calculate the angle
        angle = rect[2]
        # Adjust angle to be between -45 and 45 degrees
        if angle < -45:
            angle = 90 + angle
        if angle > 45:
            angle = angle - 90

        # Only deskew if angle is significant (> 0.5 degrees)
        if abs(angle) > 0.5:
            # Get rotation matrix
            center = (img_width // 2, img_height // 2)
            rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)

            # Calculate new image dimensions after rotation
            cos = np.abs(rotation_matrix[0, 0])
            sin = np.abs(rotation_matrix[0, 1])
            new_width = int((img_height * sin) + (img_width * cos))
            new_height = int((img_height * cos) + (img_width * sin))

            # Adjust rotation matrix for new dimensions
            rotation_matrix[0, 2] += (new_width / 2) - center[0]
            rotation_matrix[1, 2] += (new_height / 2) - center[1]

            # Rotate image
            img = cv2.warpAffine(img, rotation_matrix, (new_width, new_height),
                                 flags=cv2.INTER_LINEAR,
                                 borderMode=cv2.BORDER_CONSTANT,
                                 borderValue=(255, 255, 255))

            # Update dimensions
            img_height, img_width = img.shape[:2]

            # Recompute contours on deskewed image for accurate cropping
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            thresh = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                          cv2.THRESH_BINARY_INV, 11, 2)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            if contours:
                largest_contour = max(contours, key=cv2.contourArea)
                x, y, w, h = cv2.boundingRect(largest_contour)
            else:
                # If contours not found after rotation, use whole image
                x, y, w, h = 0, 0, img_width, img_height

            logging.info(f"Deskewed image {filename} by {angle:.2f} degrees")
        else:
            logging.info(f"Image {filename} skew angle {angle:.2f} degrees - no deskew needed")

        # Add small margin (10 pixels) to avoid cutting edge of document
        margin = 10
        x = max(0, x - margin)
        y = max(0, y - margin)
        w = min(img_width - x, w + 2 * margin)
        h = min(img_height - y, h + 2 * margin)

        # Crop the image
        cropped_img = img[y:y+h, x:x+w]

        # Convert back to PIL to preserve EXIF and save with good quality
        cropped_rgb = cv2.cvtColor(cropped_img, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(cropped_rgb)

        # Try to preserve EXIF data from original
        try:
            original_pil = Image.open(image_path)
            exif = original_pil.info.get('exif', None)
        except:
            exif = None

        # Save back to the same file
        save_kwargs = {'quality': 95, 'optimize': True}
        if exif:
            save_kwargs['exif'] = exif

        pil_img.save(image_path, **save_kwargs)

        logging.info(f"Cropped image {filename} to {w}x{h}")

        return jsonify({
            'success': True,
            'message': f'Image deskewed and cropped',
            'filename': filename,
            'angle': f'{angle:.2f}' if abs(angle) > 0.5 else '0.00',
            'cropped_size': f'{w}x{h}'
        })

    except Exception as e:
        logging.error(f"Error cropping image {filename}: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/rename/<filename>', methods=['POST'])
def rename_image(filename):
    """Rename an image file."""
    try:
        # Security: prevent directory traversal
        if '..' in filename or filename.startswith('/'):
            abort(403)

        data = request.get_json()
        new_filename = data.get('new_filename', '').strip()

        if not new_filename:
            return jsonify({'error': 'New filename cannot be empty'}), 400

        # Security: prevent directory traversal in new name
        if '..' in new_filename or '/' in new_filename or '\\' in new_filename:
            return jsonify({'error': 'Invalid filename'}), 400

        # Ensure the new filename has an extension
        if '.' not in new_filename:
            # Get extension from original filename
            original_ext = filename.rsplit('.', 1)[-1] if '.' in filename else 'jpeg'
            new_filename = f"{new_filename}.{original_ext}"

        image_path = SCANS_DIR / filename
        new_path = SCANS_DIR / new_filename

        if not image_path.exists():
            return jsonify({'error': 'Image not found'}), 404

        if new_path.exists():
            return jsonify({'error': 'A file with that name already exists'}), 400

        # Rename the file
        image_path.rename(new_path)

        logging.info(f"Renamed image from {filename} to {new_filename}")

        return jsonify({
            'success': True,
            'message': 'Image renamed',
            'old_filename': filename,
            'new_filename': new_filename
        })

    except Exception as e:
        logging.error(f"Error renaming image {filename}: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/delete/<filename>', methods=['POST'])
def delete_image(filename):
    """Delete an image file."""
    try:
        # Security: prevent directory traversal
        if '..' in filename or filename.startswith('/'):
            abort(403)

        image_path = SCANS_DIR / filename
        if not image_path.exists():
            return jsonify({'error': 'Image not found'}), 404

        # Delete the file
        image_path.unlink()

        logging.info(f"Deleted image {filename}")

        return jsonify({
            'success': True,
            'message': f'Image deleted',
            'filename': filename
        })

    except Exception as e:
        logging.error(f"Error deleting image {filename}: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/health')
def health():
    """Health check endpoint."""
    return {'status': 'ok', 'scans_dir': str(SCANS_DIR)}

if __name__ == '__main__':
    # Run on all interfaces, port 80 (requires root or setcap)
    # In production, use a proper WSGI server like gunicorn
    logging.basicConfig(level=logging.INFO)
    app.run(host='0.0.0.0', port=5000, debug=False)

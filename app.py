"""
Drawing Reader — Flask Server
IS6144 Portfolio

A visual semiotics tool that helps people learn to read crafted drawings
by extracting layers and offering interpretive readings.
"""

import os
import uuid
import json
import webbrowser
import threading
from io import BytesIO

from flask import (
    Flask, render_template, request, jsonify, send_from_directory, send_file
)
from PIL import Image

from pipeline.layers import analyse_image
from pipeline.reading import generate_reading, load_conventions
from pipeline.export import export_composite, export_layers_zip

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max upload

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(UPLOAD_DIR, exist_ok=True)

# In-memory store for analysis results (single-user tool)
analyses = {}


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload():
    """Accept an image upload, save it, return an image_id."""
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if not file.filename:
        return jsonify({'error': 'Empty filename'}), 400

    image_id = str(uuid.uuid4())[:12]
    image_dir = os.path.join(UPLOAD_DIR, image_id)
    os.makedirs(image_dir, exist_ok=True)

    # Save original
    original_path = os.path.join(image_dir, 'uploaded_original.png')
    img = Image.open(file.stream).convert('RGB')
    img.save(original_path)

    return jsonify({
        'image_id': image_id,
        'width': img.width,
        'height': img.height,
        'filename': file.filename,
    })


@app.route('/analyse/<image_id>', methods=['POST'])
def analyse(image_id):
    """Run full layer extraction + reading generation."""
    image_dir = os.path.join(UPLOAD_DIR, image_id)
    original_path = os.path.join(image_dir, 'uploaded_original.png')

    if not os.path.exists(original_path):
        return jsonify({'error': 'Image not found'}), 404

    img = Image.open(original_path).convert('RGB')
    layers_dir = os.path.join(image_dir, 'layers')
    os.makedirs(layers_dir, exist_ok=True)

    # Run analysis
    result = analyse_image(img, layers_dir)

    # Generate reading
    conventions = load_conventions()
    reading = generate_reading(result['features'], conventions)

    # Build layer list for frontend (with URLs instead of file paths)
    layers_response = {}
    for layer_id, layer_info in result['layers'].items():
        layers_response[layer_id] = {
            'id': layer_id,
            'label': layer_info['label'],
            'type': layer_info['type'],
            'url': f'/layer/{image_id}/{layer_info["filename"]}',
        }
        # Include extra info for colour layers
        if 'hex' in layer_info:
            layers_response[layer_id]['hex'] = layer_info['hex']
        if 'percentage' in layer_info:
            layers_response[layer_id]['percentage'] = layer_info['percentage']

    # Store for export
    analyses[image_id] = {
        'result': result,
        'reading': reading,
        'image_dir': image_dir,
        'layers_dir': layers_dir,
    }

    return jsonify({
        'image_id': image_id,
        'original_url': f'/layer/{image_id}/{result["original_filename"]}',
        'dimensions': result['dimensions'],
        'layers': layers_response,
        'reading': reading,
        'features': _serialise_features(result['features']),
    })


@app.route('/layer/<image_id>/<filename>')
def serve_layer(image_id, filename):
    """Serve a layer image file."""
    layers_dir = os.path.join(UPLOAD_DIR, image_id, 'layers')
    return send_from_directory(layers_dir, filename)


@app.route('/export/<image_id>', methods=['POST'])
def export(image_id):
    """Export composite image with visible layers and annotations."""
    if image_id not in analyses:
        return jsonify({'error': 'No analysis found — analyse first'}), 404

    data = request.get_json()
    visible_layers = data.get('visible_layers', [])
    annotations = data.get('annotations', [])
    export_type = data.get('type', 'composite')  # 'composite' or 'layers_zip'

    analysis = analyses[image_id]
    layers_dir = analysis['layers_dir']
    result = analysis['result']

    if export_type == 'layers_zip':
        buffer = BytesIO()
        export_layers_zip(result['layers'], visible_layers, layers_dir, buffer)
        buffer.seek(0)
        return send_file(buffer, mimetype='application/zip',
                         as_attachment=True,
                         download_name=f'drawing_reader_layers_{image_id}.zip')

    # Composite export
    buffer = BytesIO()
    original_path = os.path.join(layers_dir, result['original_filename'])
    export_composite(
        original_path, visible_layers, result['layers'],
        layers_dir, annotations, buffer)
    buffer.seek(0)
    return send_file(buffer, mimetype='image/png',
                     as_attachment=True,
                     download_name=f'drawing_reader_{image_id}.png')


def _serialise_features(features: dict) -> dict:
    """Ensure all feature values are JSON-serialisable."""
    out = {}
    for k, v in features.items():
        if k in ('path', 'filename'):
            continue
        if isinstance(v, dict):
            out[k] = _serialise_features(v)
        elif isinstance(v, (list, tuple)):
            out[k] = [
                _serialise_features(item) if isinstance(item, dict) else item
                for item in v
            ]
        elif isinstance(v, float):
            out[k] = round(v, 4)
        else:
            out[k] = v
    return out


# ── Entry Point ────────────────────────────────────────────────────────────────

def open_browser():
    webbrowser.open('http://localhost:5001')


if __name__ == '__main__':
    threading.Timer(1.5, open_browser).start()
    print("\n  Drawing Reader is running at http://localhost:5001\n")
    app.run(host='127.0.0.1', port=5001, debug=False)

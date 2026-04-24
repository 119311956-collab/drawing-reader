"""
Export pipeline.

Composites visible layers and annotations into a final PNG,
or bundles individual layer PNGs into a ZIP.
"""

import os
import zipfile
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont


def export_composite(original_path: str, visible_layers: list,
                     all_layers: dict, layers_dir: str,
                     annotations: list, output) -> None:
    """
    Composite visible layers + annotations into a single PNG.

    output: file path string or BytesIO buffer.
    """
    base = Image.open(original_path).convert('RGBA')
    w, h = base.size

    # Start with a paper-white background
    canvas = Image.new('RGBA', (w, h), (245, 240, 232, 255))

    # Composite each visible layer in order
    for layer_id in visible_layers:
        if layer_id not in all_layers:
            continue
        layer_info = all_layers[layer_id]
        layer_path = os.path.join(layers_dir, layer_info['filename'])
        if not os.path.exists(layer_path):
            continue

        layer_img = Image.open(layer_path).convert('RGBA')
        # Resize to match base if needed (layers may be at analysis resolution)
        if layer_img.size != (w, h):
            layer_img = layer_img.resize((w, h), Image.NEAREST)

        canvas = Image.alpha_composite(canvas, layer_img)

    # Render annotations
    if annotations:
        ann_layer = _render_annotation_layer(w, h, annotations)
        canvas = Image.alpha_composite(canvas, ann_layer)

    # Save as RGB PNG
    result = canvas.convert('RGB')
    if isinstance(output, str):
        result.save(output)
    else:
        result.save(output, format='PNG')


def _render_annotation_layer(w: int, h: int, annotations: list) -> Image.Image:
    """Render all annotations onto a transparent RGBA layer."""
    layer = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    for ann in annotations:
        ann_type = ann.get('type', 'text')
        colour = ann.get('color', '#1c2b4a')

        if isinstance(colour, str) and colour.startswith('#'):
            r = int(colour[1:3], 16)
            g = int(colour[3:5], 16)
            b = int(colour[5:7], 16)
            fill = (r, g, b, 220)
        else:
            fill = (28, 43, 74, 220)

        if ann_type == 'text':
            _draw_text_annotation(draw, ann, w, h, fill)
        elif ann_type == 'line':
            _draw_line_annotation(draw, ann, w, h, fill)

    return layer


def _draw_text_annotation(draw: ImageDraw.Draw, ann: dict,
                          w: int, h: int, fill: tuple) -> None:
    x = int(ann.get('x', 0) * w)
    y = int(ann.get('y', 0) * h)
    text = ann.get('text', '')
    size = ann.get('size', 12)

    if not text:
        return

    font = _load_font(ann.get('font', 'monospace'), size)
    draw.text((x, y), text, font=font, fill=fill)


def _draw_line_annotation(draw: ImageDraw.Draw, ann: dict,
                          w: int, h: int, fill: tuple) -> None:
    x1 = int(ann.get('x1', 0) * w)
    y1 = int(ann.get('y1', 0) * h)
    x2 = int(ann.get('x2', 0) * w)
    y2 = int(ann.get('y2', 0) * h)
    line_width = ann.get('width', 2)
    line_type = ann.get('lineType', 'solid')

    if line_type == 'solid':
        draw.line([(x1, y1), (x2, y2)], fill=fill, width=line_width)
    elif line_type in ('dashed', 'dotted'):
        _draw_dashed_line(draw, x1, y1, x2, y2, fill, line_width, line_type)

    # Arrowheads
    arrows = ann.get('arrows', 'none')
    if arrows in ('end', 'both'):
        _draw_arrowhead(draw, x1, y1, x2, y2, fill, line_width)
    if arrows in ('start', 'both'):
        _draw_arrowhead(draw, x2, y2, x1, y1, fill, line_width)


def _draw_dashed_line(draw, x1, y1, x2, y2, fill, width, style):
    import math
    dx = x2 - x1
    dy = y2 - y1
    length = math.sqrt(dx * dx + dy * dy)
    if length < 1:
        return

    dash = 8 if style == 'dashed' else 3
    gap = 5 if style == 'dashed' else 4

    ux = dx / length
    uy = dy / length

    pos = 0
    drawing = True
    while pos < length:
        seg = dash if drawing else gap
        end_pos = min(pos + seg, length)

        if drawing:
            sx = x1 + ux * pos
            sy = y1 + uy * pos
            ex = x1 + ux * end_pos
            ey = y1 + uy * end_pos
            draw.line([(sx, sy), (ex, ey)], fill=fill, width=width)

        pos = end_pos
        drawing = not drawing


def _draw_arrowhead(draw, x1, y1, x2, y2, fill, width):
    import math
    dx = x2 - x1
    dy = y2 - y1
    length = math.sqrt(dx * dx + dy * dy)
    if length < 1:
        return

    ux = dx / length
    uy = dy / length

    arrow_len = max(8, width * 4)
    arrow_width = max(4, width * 2.5)

    # Arrow tip is at (x2, y2)
    base_x = x2 - ux * arrow_len
    base_y = y2 - uy * arrow_len

    perp_x = -uy * arrow_width
    perp_y = ux * arrow_width

    points = [
        (x2, y2),
        (base_x + perp_x, base_y + perp_y),
        (base_x - perp_x, base_y - perp_y),
    ]
    draw.polygon(points, fill=fill)


def _load_font(font_name: str, size: int) -> ImageFont.FreeTypeFont:
    """Attempt to load a font, falling back gracefully."""
    font_map = {
        'monospace': ['cour.ttf', 'Courier New', 'consola.ttf'],
        'sans': ['arial.ttf', 'Arial', 'calibri.ttf'],
        'serif': ['times.ttf', 'Times New Roman', 'georgia.ttf'],
        'handwritten': ['segoesc.ttf', 'Segoe Script', 'comic.ttf'],
        'architectural': ['arial.ttf'],
    }

    candidates = font_map.get(font_name, font_map['monospace'])

    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            try:
                path = os.path.join('C:/Windows/Fonts', candidate)
                return ImageFont.truetype(path, size)
            except OSError:
                continue

    return ImageFont.load_default()


def export_layers_zip(all_layers: dict, visible_layers: list,
                      layers_dir: str, output) -> None:
    """Bundle visible layer PNGs into a ZIP file."""
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
        for layer_id in visible_layers:
            if layer_id not in all_layers:
                continue
            info = all_layers[layer_id]
            path = os.path.join(layers_dir, info['filename'])
            if os.path.exists(path):
                zf.write(path, info['filename'])

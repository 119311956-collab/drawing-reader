"""
Layer extraction pipeline.

Separates a drawing into its communicative strata:
  - Weight layers (heavy/medium/light/trace) via adaptive quartile thresholds
  - Colour layers (distinct instruments) via K-means clustering
  - Density map (where are marks concentrated?)

Each layer is returned as an RGBA PNG preserving original colour where
the layer is active, and transparent elsewhere.
"""

import cv2
import numpy as np
from PIL import Image
import os
import uuid


def to_numpy(image: Image.Image) -> np.ndarray:
    return np.array(image.convert('RGB'), dtype=np.uint8)


def to_pil(arr: np.ndarray) -> Image.Image:
    if arr.shape[2] == 4:
        return Image.fromarray(arr.astype(np.uint8), 'RGBA')
    return Image.fromarray(arr.astype(np.uint8), 'RGB')


def detect_paper_colour(img_rgb: np.ndarray) -> np.ndarray:
    """
    Detect paper/background colour by sampling the four corners.
    More robust than histogram mode for drawings that may have marks everywhere.
    """
    h, w = img_rgb.shape[:2]
    margin_y = max(1, int(h * 0.05))
    margin_x = max(1, int(w * 0.05))

    corners = [
        img_rgb[:margin_y, :margin_x],             # top-left
        img_rgb[:margin_y, w - margin_x:],          # top-right
        img_rgb[h - margin_y:, :margin_x],          # bottom-left
        img_rgb[h - margin_y:, w - margin_x:],      # bottom-right
    ]

    all_pixels = np.vstack([c.reshape(-1, 3) for c in corners])
    return np.median(all_pixels, axis=0).astype(np.uint8)


def compute_mark_distance(img_rgb: np.ndarray, paper: np.ndarray) -> np.ndarray:
    """
    Per-pixel Euclidean distance from paper colour in RGB space.
    Returns float32 array normalised to [0, 1].
    Pixels far from paper = strong marks; near paper = background.
    """
    diff = img_rgb.astype(np.float32) - paper.astype(np.float32)
    dist = np.sqrt(np.sum(diff ** 2, axis=2))
    max_dist = np.sqrt(3 * 255.0 ** 2)  # theoretical max
    return dist / max_dist


def separate_by_weight(img_rgb: np.ndarray, paper: np.ndarray,
                       output_dir: str) -> dict:
    """
    Separate marks into four weight strata using adaptive quartile thresholds.

    Returns dict with layer info and saved file paths.
    """
    distance = compute_mark_distance(img_rgb, paper)
    h, w = distance.shape

    # Identify mark pixels (above a noise threshold)
    noise_threshold = 0.04
    mark_mask = distance > noise_threshold
    mark_distances = distance[mark_mask]

    if len(mark_distances) == 0:
        return _empty_weight_result(output_dir, h, w)

    # Adaptive quartile thresholds
    q25 = np.percentile(mark_distances, 25)
    q50 = np.percentile(mark_distances, 50)
    q75 = np.percentile(mark_distances, 75)

    strata = {
        'trace':  (noise_threshold, q25),
        'light':  (q25, q50),
        'medium': (q50, q75),
        'heavy':  (q75, 1.0),
    }

    total_marks = np.count_nonzero(mark_mask)
    layers = {}

    for name, (lo, hi) in strata.items():
        mask = mark_mask & (distance >= lo) & (distance < hi)
        if name == 'heavy':
            mask = mark_mask & (distance >= lo)

        # Create RGBA image: original colour where active, transparent elsewhere
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[mask, :3] = img_rgb[mask]
        rgba[mask, 3] = 255

        filename = f"weight_{name}.png"
        path = os.path.join(output_dir, filename)
        to_pil(rgba).save(path)

        pixel_count = int(np.count_nonzero(mask))
        layers[f"weight_{name}"] = {
            'path': path,
            'filename': filename,
            'label': name.capitalize(),
            'type': 'weight',
            'pixel_count': pixel_count,
            'percentage': pixel_count / total_marks if total_marks > 0 else 0,
        }

    return layers


def _empty_weight_result(output_dir, h, w):
    layers = {}
    for name in ['trace', 'light', 'medium', 'heavy']:
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        filename = f"weight_{name}.png"
        path = os.path.join(output_dir, filename)
        to_pil(rgba).save(path)
        layers[f"weight_{name}"] = {
            'path': path, 'filename': filename,
            'label': name.capitalize(), 'type': 'weight',
            'pixel_count': 0, 'percentage': 0,
        }
    return layers


def separate_by_colour(img_rgb: np.ndarray, paper: np.ndarray,
                       output_dir: str, max_clusters: int = 5) -> dict:
    """
    Identify distinct colour instruments via K-means clustering.

    Merges perceptually similar clusters (deltaE < 20).
    Labels each cluster by hue/saturation analysis.
    """
    distance = compute_mark_distance(img_rgb, paper)
    h, w = img_rgb.shape[:2]

    mark_mask = distance > 0.06
    mark_pixels = img_rgb[mark_mask].astype(np.float32)

    if len(mark_pixels) < 50:
        return {}

    # Limit sample size for performance (max 50k pixels)
    if len(mark_pixels) > 50000:
        indices = np.random.RandomState(42).choice(
            len(mark_pixels), 50000, replace=False)
        sample = mark_pixels[indices]
    else:
        sample = mark_pixels

    # K-means clustering
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 0.2)
    k = min(max_clusters, max(2, len(sample) // 500))
    _, labels_flat, centres = cv2.kmeans(
        sample, k, None, criteria, 10, cv2.KMEANS_PP_CENTERS)

    centres = centres.astype(np.uint8)

    # Merge perceptually similar clusters
    merged = _merge_similar_clusters(centres, threshold=25.0)

    # Assign all mark pixels to nearest merged centre
    all_labels = _assign_to_centres(mark_pixels, merged)

    # Build layer for each cluster
    mark_indices = np.where(mark_mask.ravel())[0]
    total_marks = len(mark_pixels)
    layers = {}

    for i, centre in enumerate(merged):
        cluster_mask_flat = (all_labels == i)
        cluster_pixel_indices = mark_indices[cluster_mask_flat]

        mask_2d = np.zeros(h * w, dtype=bool)
        mask_2d[cluster_pixel_indices] = True
        mask_2d = mask_2d.reshape(h, w)

        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[mask_2d, :3] = img_rgb[mask_2d]
        rgba[mask_2d, 3] = 255

        label = _label_colour(centre)
        filename = f"colour_{i}_{label.lower().replace(' ', '_').replace('/', '_')}.png"
        path = os.path.join(output_dir, filename)
        to_pil(rgba).save(path)

        pixel_count = int(np.count_nonzero(mask_2d))

        # Compute centroid position (centre of mass)
        ys, xs = np.where(mask_2d)
        centroid_x = float(np.mean(xs) / w) if len(xs) > 0 else 0.5
        centroid_y = float(np.mean(ys) / h) if len(ys) > 0 else 0.5

        layers[f"colour_{i}"] = {
            'path': path,
            'filename': filename,
            'label': label,
            'type': 'colour',
            'rgb': [int(c) for c in centre],
            'hex': '#{:02x}{:02x}{:02x}'.format(*centre),
            'pixel_count': pixel_count,
            'percentage': pixel_count / total_marks if total_marks > 0 else 0,
            'centroid': {'x': centroid_x, 'y': centroid_y},
        }

    return layers


def _merge_similar_clusters(centres: np.ndarray, threshold: float) -> np.ndarray:
    """Merge cluster centres with Euclidean distance < threshold."""
    merged = []
    used = set()

    for i in range(len(centres)):
        if i in used:
            continue
        group = [centres[i].astype(np.float64)]
        used.add(i)
        for j in range(i + 1, len(centres)):
            if j in used:
                continue
            dist = np.linalg.norm(
                centres[i].astype(np.float64) - centres[j].astype(np.float64))
            if dist < threshold:
                group.append(centres[j].astype(np.float64))
                used.add(j)
        merged.append(np.mean(group, axis=0).astype(np.uint8))

    return np.array(merged)


def _assign_to_centres(pixels: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """Assign each pixel to its nearest cluster centre."""
    dists = np.array([
        np.linalg.norm(pixels - c.astype(np.float32), axis=1)
        for c in centres
    ])
    return np.argmin(dists, axis=0)


def _label_colour(rgb: np.ndarray) -> str:
    """Label a cluster centre by hue/saturation/value analysis."""
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])

    # Convert to HSV
    pixel = np.array([[[r, g, b]]], dtype=np.uint8)
    hsv = cv2.cvtColor(pixel, cv2.COLOR_RGB2HSV)[0, 0]
    h, s, v = int(hsv[0]), int(hsv[1]), int(hsv[2])

    # Low saturation = achromatic
    if s < 40:
        if v < 60:
            return "Black / graphite"
        elif v < 120:
            return "Dark grey"
        elif v < 180:
            return "Mid grey"
        else:
            return "Light grey"

    # Chromatic — classify by hue
    # OpenCV hue range is 0–179
    if h < 10 or h > 165:
        return "Red"
    elif h < 22:
        if s > 100:
            return "Orange / rust"
        return "Brown / sepia"
    elif h < 35:
        return "Brown / sepia"
    elif h < 50:
        return "Yellow"
    elif h < 80:
        return "Green"
    elif h < 105:
        return "Teal / cyan"
    elif h < 130:
        return "Blue"
    elif h < 145:
        return "Navy / dark blue"
    elif h < 165:
        return "Purple / violet"

    return "Unknown"


def compute_density_map(img_rgb: np.ndarray, paper: np.ndarray,
                        output_dir: str, cell_size: int = 32) -> dict:
    """
    Compute mark density heatmap.

    Returns density features (gradient direction, uniformity, etc.)
    plus the heatmap image path.
    """
    distance = compute_mark_distance(img_rgb, paper)
    h, w = distance.shape

    mark_mask = (distance > 0.04).astype(np.float32)

    # Block-mean density
    kernel = np.ones((cell_size, cell_size), np.float32) / (cell_size ** 2)
    density = cv2.filter2D(mark_mask, -1, kernel)

    # Smooth for visual output
    blur_size = cell_size * 3
    if blur_size % 2 == 0:
        blur_size += 1
    density_smooth = cv2.GaussianBlur(density, (blur_size, blur_size), 0)

    # Normalise
    d_min, d_max = density_smooth.min(), density_smooth.max()
    if d_max > d_min:
        density_norm = (density_smooth - d_min) / (d_max - d_min)
    else:
        density_norm = np.zeros_like(density_smooth)

    # Render heatmap (paper → rust gradient)
    paper_rgb = np.array([245, 240, 232], dtype=np.float32)
    rust_rgb = np.array([196, 98, 45], dtype=np.float32)

    heatmap = np.zeros((h, w, 4), dtype=np.uint8)
    for c in range(3):
        heatmap[:, :, c] = (
            paper_rgb[c] + (rust_rgb[c] - paper_rgb[c]) * density_norm
        ).astype(np.uint8)
    heatmap[:, :, 3] = (density_norm * 180).astype(np.uint8)  # semi-transparent

    filename = "density_heatmap.png"
    path = os.path.join(output_dir, filename)
    to_pil(heatmap).save(path)

    # Compute density features
    features = _compute_density_features(density_norm)
    features['path'] = path
    features['filename'] = filename

    return features


def _compute_density_features(density: np.ndarray) -> dict:
    """Extract spatial distribution features from density map."""
    h, w = density.shape

    half_h = h // 2
    half_w = w // 2

    top = density[:half_h, :].mean()
    bottom = density[half_h:, :].mean()
    left = density[:, :half_w].mean()
    right = density[:, half_w:].mean()

    # Centre vs periphery
    margin_h = h // 4
    margin_w = w // 4
    centre = density[margin_h:h - margin_h, margin_w:w - margin_w].mean()
    periphery_vals = np.concatenate([
        density[:margin_h, :].ravel(),
        density[h - margin_h:, :].ravel(),
        density[:, :margin_w].ravel(),
        density[:, w - margin_w:].ravel(),
    ])
    periphery = periphery_vals.mean() if len(periphery_vals) > 0 else 0

    overall = density.mean()

    # Uniformity: 1 - normalised std
    std = density.std()
    uniformity = 1.0 - min(1.0, std / (overall + 1e-6))

    # Cluster variance (how clumpy the density is)
    cluster_variance = float(std / (overall + 1e-6))

    return {
        'overall_density': float(overall),
        'top_bottom_ratio': float(top / (bottom + 1e-6)),
        'left_right_ratio': float(left / (right + 1e-6)),
        'centre_ratio': float(centre / (periphery + 1e-6)),
        'uniformity': float(uniformity),
        'cluster_variance': float(cluster_variance),
    }


def analyse_direction(img_rgb: np.ndarray) -> dict:
    """
    Analyse dominant mark direction using Sobel gradients.
    Returns ratios of horizontal/vertical/diagonal orientation.
    """
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)

    sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)

    magnitude = np.sqrt(sobel_x ** 2 + sobel_y ** 2)
    angle = np.arctan2(sobel_y, sobel_x) * 180.0 / np.pi  # degrees [-180, 180]

    # Only consider pixels with significant gradient
    threshold = np.percentile(magnitude, 70)
    significant = magnitude > threshold

    if np.count_nonzero(significant) == 0:
        return {'horizontal_ratio': 0.25, 'vertical_ratio': 0.25,
                'diagonal_ratio': 0.25, 'max_direction_ratio': 0.25}

    sig_angles = np.abs(angle[significant])  # [0, 180]

    # Classify: horizontal (0-22.5 or 157.5-180), vertical (67.5-112.5), diagonal (rest)
    horizontal = ((sig_angles < 22.5) | (sig_angles > 157.5)).sum()
    vertical = ((sig_angles > 67.5) & (sig_angles < 112.5)).sum()
    diagonal = len(sig_angles) - horizontal - vertical

    total = len(sig_angles)
    h_ratio = float(horizontal / total)
    v_ratio = float(vertical / total)
    d_ratio = float(diagonal / total)

    return {
        'horizontal_ratio': h_ratio,
        'vertical_ratio': v_ratio,
        'diagonal_ratio': d_ratio,
        'max_direction_ratio': max(h_ratio, v_ratio, d_ratio),
    }


def analyse_image(image: Image.Image, output_dir: str,
                  progress_callback=None) -> dict:
    """
    Full analysis pipeline. Extracts all layers and computes features.

    Returns:
        {
            'layers': {layer_id: layer_info},
            'features': {all extracted features},
            'density': {density features + heatmap path},
        }
    """
    def report(msg):
        if progress_callback:
            progress_callback(msg)

    os.makedirs(output_dir, exist_ok=True)

    # Downsample large images for analysis performance
    img = image.copy()
    max_dim = 2000
    w, h = img.size
    if max(w, h) > max_dim:
        scale = max_dim / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

    img_rgb = to_numpy(img)

    report("Detecting paper colour...")
    paper = detect_paper_colour(img_rgb)

    report("Separating weight layers...")
    weight_layers = separate_by_weight(img_rgb, paper, output_dir)

    report("Identifying colour instruments...")
    colour_layers = separate_by_colour(img_rgb, paper, output_dir)

    report("Computing density map...")
    density = compute_density_map(img_rgb, paper, output_dir)

    report("Analysing mark direction...")
    direction = analyse_direction(img_rgb)

    # Compile features
    weight_percentages = {
        k.replace('weight_', ''): v['percentage']
        for k, v in weight_layers.items()
    }

    heavy_pct = weight_percentages.get('heavy', 0)
    light_pct = weight_percentages.get('light', 0)
    trace_pct = weight_percentages.get('trace', 0)

    features = {
        'weight': weight_percentages,
        'heavy_to_light_ratio': heavy_pct / (light_pct + 1e-6),
        'trace_to_heavy_ratio': trace_pct / (heavy_pct + 1e-6),
        'cluster_count': len(colour_layers),
        'colour_clusters': [
            {'label': v['label'], 'hex': v.get('hex', '#000'),
             'percentage': v['percentage'],
             'centroid': v.get('centroid', {'x': 0.5, 'y': 0.5})}
            for v in colour_layers.values()
        ],
        **density,
        **direction,
    }

    # Combine all layers
    all_layers = {}
    all_layers.update(weight_layers)
    all_layers.update(colour_layers)
    all_layers['density_heatmap'] = {
        'path': density['path'],
        'filename': density['filename'],
        'label': 'Density heatmap',
        'type': 'density',
    }

    # Save original (resized) for display
    orig_filename = "original.png"
    orig_path = os.path.join(output_dir, orig_filename)
    img.save(orig_path)

    report("Analysis complete.")

    return {
        'layers': all_layers,
        'features': features,
        'original_path': orig_path,
        'original_filename': orig_filename,
        'dimensions': {'width': img.size[0], 'height': img.size[1]},
    }

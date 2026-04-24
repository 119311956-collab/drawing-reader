"""
Reading generation engine.

Takes extracted features from the layer pipeline and maps them to the
visual semiotics conventions knowledge base, producing a structured
interpretation with named uncertainty.

The output follows the VTS (Visual Thinking Strategies) structure:
  1. "What's going on?" — primary reading
  2. "What makes you say that?" — evidence
  3. "What more can we find?" — residual / deeper reading
"""

import json
import os
import random


def load_conventions(path: str = None) -> dict:
    if path is None:
        path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'conventions', 'semiotics.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def evaluate_condition(condition: str, features: dict) -> bool:
    """
    Evaluate a simple condition string against extracted features.

    Supports:
      "percentage > 0.15"
      "cluster_count >= 3"
      "heavy_to_light_ratio < 0.3"
      "overall_density >= 0.30"
      "has_anomaly"
      compound: "overall_density >= 0.08 AND overall_density < 0.30"
    """
    if ' AND ' in condition:
        parts = condition.split(' AND ')
        return all(evaluate_condition(p.strip(), features) for p in parts)

    tokens = condition.strip().split()

    if len(tokens) == 1:
        # Boolean flag
        return bool(features.get(tokens[0], False))

    if len(tokens) != 3:
        return False

    key, op, val_str = tokens

    try:
        threshold = float(val_str)
    except ValueError:
        return False

    # Resolve the key — may be nested in features['weight']
    actual = _resolve_key(key, features)
    if actual is None:
        return False

    if op == '>':
        return actual > threshold
    elif op == '<':
        return actual < threshold
    elif op == '>=':
        return actual >= threshold
    elif op == '<=':
        return actual <= threshold
    elif op == '==':
        return abs(actual - threshold) < 1e-6
    return False


def _resolve_key(key: str, features: dict):
    """Look up a key in the features dict, checking nested dicts."""
    if key in features:
        return features[key]

    # Check inside 'weight' sub-dict
    weight = features.get('weight', {})
    if key in weight:
        return weight[key]
    if key == 'percentage':
        # Ambiguous on its own — caller should use stratum-specific features
        return None

    return None


def _pick_text(texts: list) -> str:
    """Pick a random text variant to avoid repetition."""
    return random.choice(texts) if texts else ""


def _confidence_rank(conf: str) -> int:
    return {'very_high': 4, 'high': 3, 'medium': 2, 'low': 1}.get(conf, 0)


def _confidence_dots(conf: str) -> str:
    """Return filled/empty dot indicators for confidence level."""
    rank = _confidence_rank(conf)
    return '\u25cf' * rank + '\u25cb' * (3 - min(rank, 3))


def generate_reading(features: dict, conventions: dict = None) -> dict:
    """
    Generate a structured reading from extracted features.

    Returns:
        {
            'going_on': {
                'text': str,
                'confidence': str,
                'evidence_refs': [str]
            },
            'say_that': {
                'text': str,
                'features': [{'label': str, 'value': str}]
            },
            'find_more': {
                'text': str,
                'residuals': [str]
            }
        }
    """
    if conventions is None:
        conventions = load_conventions()

    # Collect all matching readings with confidence
    matches = []
    evidence = []

    # ── Weight readings ────────────────────────────────────────────────────
    weight_conv = conventions.get('weight', {})
    weight_features = features.get('weight', {})

    for stratum, info in weight_conv.get('strata', {}).items():
        pct = weight_features.get(stratum, 0)
        stratum_features = {'percentage': pct}

        for reading in info.get('readings', []):
            if evaluate_condition(reading['condition'], stratum_features):
                matches.append({
                    'text': _pick_text(reading['texts']),
                    'confidence': reading['confidence'],
                    'category': 'weight',
                    'detail': f"{stratum} marks: {pct:.0%} of all marks",
                })

    for reading in weight_conv.get('ratios', []):
        if evaluate_condition(reading['condition'], features):
            matches.append({
                'text': _pick_text(reading['texts']),
                'confidence': reading['confidence'],
                'category': 'weight_ratio',
                'detail': f"heavy:light ratio {features.get('heavy_to_light_ratio', 0):.1f}",
            })

    # ── Colour readings ────────────────────────────────────────────────────
    colour_conv = conventions.get('colour', {})

    # Instrument identification
    colour_clusters = features.get('colour_clusters', [])
    for cluster in colour_clusters:
        label = cluster.get('label', '')
        for inst_key, inst_info in colour_conv.get('instruments', {}).items():
            if _label_matches_instrument(label, inst_key):
                for reading in inst_info.get('readings', []):
                    matches.append({
                        'text': _pick_text(reading['texts']),
                        'confidence': reading['confidence'],
                        'category': 'colour',
                        'detail': f"{label}: {cluster.get('percentage', 0):.0%} of marks",
                    })
                break

    # Multi-instrument reading
    cluster_count = features.get('cluster_count', 0)
    for reading in colour_conv.get('multi_instrument', []):
        if evaluate_condition(reading['condition'],
                              {'cluster_count': cluster_count}):
            matches.append({
                'text': _pick_text(reading['texts']),
                'confidence': reading['confidence'],
                'category': 'instruments',
                'detail': f"{cluster_count} distinct instruments detected",
            })

    # ── Density readings ───────────────────────────────────────────────────
    density_conv = conventions.get('density', {})
    for pattern_name, pattern in density_conv.get('patterns', {}).items():
        if evaluate_condition(pattern['condition'], features):
            matches.append({
                'text': _pick_text(pattern['texts']),
                'confidence': pattern['confidence'],
                'category': 'density',
                'detail': f"density pattern: {pattern_name.replace('_', ' ')}",
            })

    # ── Overall density ────────────────────────────────────────────────────
    overall_density_conv = conventions.get('overall_mark_density', {})
    for level_name, level in overall_density_conv.items():
        if isinstance(level, dict) and 'condition' in level:
            if evaluate_condition(level['condition'], features):
                matches.append({
                    'text': _pick_text(level['texts']),
                    'confidence': level['confidence'],
                    'category': 'overall_density',
                    'detail': f"overall mark density: {features.get('overall_density', 0):.0%}",
                })

    # ── Direction readings ─────────────────────────────────────────────────
    direction_conv = conventions.get('direction', {})
    for dir_name, dir_info in direction_conv.get('dominant', {}).items():
        if evaluate_condition(dir_info['condition'], features):
            matches.append({
                'text': _pick_text(dir_info['texts']),
                'confidence': dir_info['confidence'],
                'category': 'direction',
                'detail': f"dominant direction: {dir_name}",
            })

    # ── Assemble VTS structure ─────────────────────────────────────────────

    # Sort by confidence (high first) for the primary reading
    matches.sort(key=lambda m: _confidence_rank(m['confidence']), reverse=True)

    # Primary reading: top 2-3 highest-confidence matches
    primary_matches = [m for m in matches if _confidence_rank(m['confidence']) >= 2][:3]
    residual_matches = [m for m in matches if m not in primary_matches]

    # Build "What's going on?"
    if primary_matches:
        going_on_text = ' '.join(m['text'] for m in primary_matches)
        going_on_conf = primary_matches[0]['confidence']
    else:
        going_on_text = ("This drawing resists a confident primary reading — "
                         "its conventions may be unfamiliar, or the drawing "
                         "may operate outside standard visual semiotics.")
        going_on_conf = 'low'

    # Build "What makes you say that?"
    evidence_items = []
    for m in primary_matches:
        evidence_items.append({
            'label': m['category'].replace('_', ' ').capitalize(),
            'value': m['detail'],
            'confidence': m['confidence'],
        })

    say_that_text = _build_evidence_text(primary_matches)

    # Build "What more can we find?"
    if residual_matches:
        find_more_text = ' '.join(m['text'] for m in residual_matches[:3])
        residual_details = [m['detail'] for m in residual_matches]
    else:
        find_more_text = ("The primary reading accounts for most of the "
                          "drawing's features. Further interpretation may "
                          "require contextual knowledge about the drawing's "
                          "subject or purpose.")
        residual_details = []

    return {
        'going_on': {
            'text': going_on_text,
            'confidence': going_on_conf,
            'confidence_dots': _confidence_dots(going_on_conf),
        },
        'say_that': {
            'text': say_that_text,
            'features': evidence_items,
        },
        'find_more': {
            'text': find_more_text,
            'residuals': residual_details,
        },
        'all_matches': [
            {
                'text': m['text'],
                'confidence': m['confidence'],
                'confidence_dots': _confidence_dots(m['confidence']),
                'category': m['category'],
                'detail': m['detail'],
            }
            for m in matches
        ],
    }


def _label_matches_instrument(label: str, instrument_key: str) -> bool:
    """Check if a colour cluster label matches a convention instrument key."""
    label_lower = label.lower()
    key_parts = instrument_key.lower().replace('_', ' ').split()

    for part in key_parts:
        if part in label_lower:
            return True
    return False


def _build_evidence_text(matches: list) -> str:
    """Build a readable evidence paragraph from matched readings."""
    if not matches:
        return "No strong evidence features were extracted."

    parts = []
    for m in matches:
        category = m['category'].replace('_', ' ')
        parts.append(f"In terms of {category}: {m['detail']}.")

    return ' '.join(parts)

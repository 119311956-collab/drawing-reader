/**
 * Panels — Layer toggles and reading display
 */

const Panels = {
  populateLayers(layers) {
    document.getElementById('layers-placeholder').classList.add('hidden');
    document.getElementById('layers-content').classList.remove('hidden');

    const weightContainer = document.getElementById('weight-layers');
    const colourContainer = document.getElementById('colour-layers');
    const densityContainer = document.getElementById('density-layers');

    weightContainer.innerHTML = '';
    colourContainer.innerHTML = '';
    densityContainer.innerHTML = '';

    // Sort weight layers in order: heavy, medium, light, trace
    const weightOrder = ['weight_heavy', 'weight_medium', 'weight_light', 'weight_trace'];

    for (const id of weightOrder) {
      if (layers[id]) {
        weightContainer.appendChild(this._createToggle(id, layers[id]));
      }
    }

    // Colour layers
    for (const [id, info] of Object.entries(layers)) {
      if (info.type === 'colour') {
        colourContainer.appendChild(this._createToggle(id, info));
      }
    }

    // Density
    for (const [id, info] of Object.entries(layers)) {
      if (info.type === 'density') {
        densityContainer.appendChild(this._createToggle(id, info));
      }
    }
  },

  _createToggle(layerId, info) {
    const label = document.createElement('label');
    label.className = 'layer-toggle';

    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = true;
    checkbox.addEventListener('change', () => {
      Canvas.toggleLayer(layerId, checkbox.checked);
    });

    label.appendChild(checkbox);

    // Colour swatch for colour layers
    if (info.hex) {
      const swatch = document.createElement('span');
      swatch.className = 'layer-swatch';
      swatch.style.background = info.hex;
      label.appendChild(swatch);
    }

    const name = document.createElement('span');
    name.textContent = info.label;
    label.appendChild(name);

    // Percentage
    if (info.percentage !== undefined) {
      const pct = document.createElement('span');
      pct.className = 'layer-pct';
      pct.textContent = (info.percentage * 100).toFixed(0) + '%';
      label.appendChild(pct);
    }

    return label;
  },

  populateReading(reading) {
    document.getElementById('reading-placeholder').classList.add('hidden');
    document.getElementById('reading-content').classList.remove('hidden');

    // "What's going on?"
    document.getElementById('r-going-on').textContent = reading.going_on.text;
    document.getElementById('r-going-on-conf').textContent =
      reading.going_on.confidence_dots + '  ' + reading.going_on.confidence;

    // "What makes you say that?"
    document.getElementById('r-say-that').textContent = reading.say_that.text;
    const evidenceList = document.getElementById('r-evidence');
    evidenceList.innerHTML = '';
    for (const ev of reading.say_that.features) {
      const li = document.createElement('li');
      li.innerHTML = `<span class="ev-label">${ev.label}</span>: ${ev.value}`;
      evidenceList.appendChild(li);
    }

    // "What more can we find?"
    document.getElementById('r-find-more').textContent = reading.find_more.text;

    // All observations
    const allContainer = document.getElementById('r-all-matches');
    allContainer.innerHTML = '';
    for (const match of reading.all_matches) {
      const div = document.createElement('div');
      div.className = 'match-item';
      div.innerHTML = `
        <div class="match-conf">${match.confidence_dots}</div>
        <div class="match-category">${match.category.replace(/_/g, ' ')}</div>
        <div class="match-text">${match.text}</div>
      `;
      allContainer.appendChild(div);
    }
  },
};

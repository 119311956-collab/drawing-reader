/**
 * Drawing Reader — Main Application State & Controller
 * IS6144 Portfolio
 */

const App = {
  imageId: null,
  analysisData: null,
  annotations: [],
  selectedAnnotation: null,

  // Current tool state
  tool: 'select',           // 'select' | 'text' | 'line'
  colour: '#1a1a1a',        // current instrument colour

  textProps: {
    font: 'IBM Plex Mono',
    size: 14,
    bold: false,
    italic: false,
  },

  lineProps: {
    type: 'solid',           // 'solid' | 'dashed' | 'dotted'
    width: 2,
    arrows: 'none',          // 'none' | 'start' | 'end' | 'both'
  },

  // Visible layers
  visibleLayers: new Set(),

  init() {
    this.bindEvents();
    this.setStatus('Ready — open a drawing to begin');
  },

  bindEvents() {
    // File open
    document.getElementById('btn-open').addEventListener('click', () => {
      document.getElementById('file-input').click();
    });
    document.getElementById('file-input').addEventListener('change', (e) => {
      if (e.target.files.length) this.uploadFile(e.target.files[0]);
    });

    // Drag and drop on canvas
    const container = document.getElementById('canvas-container');
    container.addEventListener('dragover', (e) => {
      e.preventDefault();
      container.classList.add('drag-over');
    });
    container.addEventListener('dragleave', () => {
      container.classList.remove('drag-over');
    });
    container.addEventListener('drop', (e) => {
      e.preventDefault();
      container.classList.remove('drag-over');
      if (e.dataTransfer.files.length) this.uploadFile(e.dataTransfer.files[0]);
    });

    // Export buttons
    document.getElementById('btn-export').addEventListener('click', () => this.exportImage('composite'));
    document.getElementById('btn-export-zip').addEventListener('click', () => this.exportImage('layers_zip'));

    // Tool buttons
    document.querySelectorAll('.tool-btn').forEach(btn => {
      btn.addEventListener('click', () => this.setTool(btn.dataset.tool));
    });

    // Text options
    document.getElementById('opt-font').addEventListener('change', (e) => {
      this.textProps.font = e.target.value;
    });
    document.getElementById('opt-size').addEventListener('change', (e) => {
      this.textProps.size = parseInt(e.target.value);
    });
    document.getElementById('opt-bold').addEventListener('click', (e) => {
      this.textProps.bold = !this.textProps.bold;
      e.currentTarget.classList.toggle('active', this.textProps.bold);
    });
    document.getElementById('opt-italic').addEventListener('click', (e) => {
      this.textProps.italic = !this.textProps.italic;
      e.currentTarget.classList.toggle('active', this.textProps.italic);
    });

    // Line options
    document.getElementById('opt-line-type').addEventListener('change', (e) => {
      this.lineProps.type = e.target.value;
    });
    document.getElementById('opt-line-width').addEventListener('change', (e) => {
      this.lineProps.width = parseInt(e.target.value);
    });
    document.getElementById('opt-arrows').addEventListener('change', (e) => {
      this.lineProps.arrows = e.target.value;
    });

    // Instrument swatches
    document.querySelectorAll('.swatch').forEach(swatch => {
      swatch.addEventListener('click', () => {
        document.querySelectorAll('.swatch').forEach(s => s.classList.remove('active'));
        swatch.classList.add('active');
        this.colour = swatch.dataset.colour;
      });
    });

    // Clear annotations
    document.getElementById('btn-clear-annotations').addEventListener('click', () => {
      Annotate.clearAll();
    });

    // Keyboard shortcuts
    document.addEventListener('keydown', (e) => {
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA') return;
      if (e.key === 'Delete' || e.key === 'Backspace') {
        Annotate.deleteSelected();
      } else if (e.key === 'Escape') {
        Annotate.deselect();
        Annotate.cancelPending();
      } else if (e.key === 'v' || e.key === 'V') {
        this.setTool('select');
      } else if (e.key === 't' || e.key === 'T') {
        this.setTool('text');
      } else if (e.key === 'l' || e.key === 'L') {
        this.setTool('line');
      }
    });
  },

  setTool(tool) {
    this.tool = tool;
    document.querySelectorAll('.tool-btn').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.tool === tool);
    });

    // Show/hide relevant options
    document.getElementById('text-options').classList.toggle('hidden', tool === 'line');
    document.getElementById('line-options').classList.toggle('hidden', tool !== 'line');

    // Update SVG cursor
    const svg = document.getElementById('annotation-svg');
    svg.classList.remove('tool-text', 'tool-line', 'tool-select');
    svg.classList.add('tool-' + tool);

    Annotate.cancelPending();
  },

  async uploadFile(file) {
    this.setStatus('Uploading...');

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch('/upload', { method: 'POST', body: formData });
      const data = await res.json();
      if (data.error) throw new Error(data.error);

      this.imageId = data.image_id;
      this.setStatus(`Uploaded: ${data.filename} (${data.width}×${data.height}px) — analysing...`);
      this.analyse();
    } catch (err) {
      this.setStatus('Upload failed: ' + err.message);
    }
  },

  async analyse() {
    if (!this.imageId) return;

    this.showLoading(true);
    Annotate.clearAll();

    try {
      const res = await fetch(`/analyse/${this.imageId}`, { method: 'POST' });
      const data = await res.json();
      if (data.error) throw new Error(data.error);

      this.analysisData = data;

      // Display results
      Canvas.loadImage(data.original_url, data.layers, data.dimensions);
      Panels.populateLayers(data.layers);
      Panels.populateReading(data.reading);

      // Enable exports
      document.getElementById('btn-export').disabled = false;
      document.getElementById('btn-export-zip').disabled = false;

      // Enable annotation SVG
      document.getElementById('annotation-svg').classList.add('active');

      this.setStatus('Analysis complete — toggle layers, add annotations, or export.');
    } catch (err) {
      this.setStatus('Analysis failed: ' + err.message);
    } finally {
      this.showLoading(false);
    }
  },

  async exportImage(type) {
    if (!this.imageId) return;

    const body = {
      type: type,
      visible_layers: Array.from(this.visibleLayers),
      annotations: this.annotations.map(a => a.data),
    };

    try {
      this.setStatus('Exporting...');
      const res = await fetch(`/export/${this.imageId}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = type === 'layers_zip'
        ? `drawing_reader_layers_${this.imageId}.zip`
        : `drawing_reader_${this.imageId}.png`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      this.setStatus('Exported successfully.');
    } catch (err) {
      this.setStatus('Export failed: ' + err.message);
    }
  },

  showLoading(show) {
    const bar = document.getElementById('loading-bar');
    bar.classList.toggle('hidden', !show);
    if (show) {
      const fill = document.getElementById('loading-fill');
      fill.style.width = '80%';
    }
  },

  setStatus(msg) {
    document.getElementById('status-text').textContent = msg;
  },
};

document.addEventListener('DOMContentLoaded', () => App.init());

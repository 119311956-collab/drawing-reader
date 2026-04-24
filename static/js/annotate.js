/**
 * Annotate — SVG text + line + select tools
 *
 * Text annotations: click to place → inline editor → commit as SVG <text>
 * Line annotations: click start → click end → SVG <line> with dash/arrow options
 * Select: click to select → drag to move → Delete to remove
 */

const Annotate = {
  _nextId: 0,
  _pendingLine: null,   // { startX, startY, previewEl }
  _pendingInput: null,  // DOM input element
  _dragState: null,     // { annIndex, startX, startY, origX, origY }

  init() {
    const svg = document.getElementById('annotation-svg');
    svg.addEventListener('mousedown', (e) => this._onMouseDown(e));
    svg.addEventListener('mousemove', (e) => this._onMouseMove(e));
    svg.addEventListener('mouseup', (e) => this._onMouseUp(e));
  },

  _onMouseDown(e) {
    if (e.button !== 0) return;
    const coords = Canvas.eventToImageCoords(e);

    if (App.tool === 'text') {
      this._startTextInput(e, coords);
    } else if (App.tool === 'line') {
      this._handleLineClick(coords);
    } else if (App.tool === 'select') {
      this._handleSelectDown(e, coords);
    }
  },

  _onMouseMove(e) {
    if (this._pendingLine) {
      const coords = Canvas.eventToImageCoords(e);
      this._pendingLine.previewEl.setAttribute('x2', coords.svgX);
      this._pendingLine.previewEl.setAttribute('y2', coords.svgY);
    }

    if (this._dragState) {
      const coords = Canvas.eventToImageCoords(e);
      const ds = this._dragState;
      const dx = coords.svgX - ds.startX;
      const dy = coords.svgY - ds.startY;

      const ann = App.annotations[ds.annIndex];
      if (!ann) return;

      if (ann.data.type === 'text') {
        const newX = ds.origX + dx;
        const newY = ds.origY + dy;
        ann.el.setAttribute('x', newX);
        ann.el.setAttribute('y', newY);
      } else if (ann.data.type === 'line') {
        ann.el.setAttribute('x1', ds.origX + dx);
        ann.el.setAttribute('y1', ds.origY + dy);
        ann.el.setAttribute('x2', ds.origX2 + dx);
        ann.el.setAttribute('y2', ds.origY2 + dy);
      }
    }
  },

  _onMouseUp(e) {
    if (this._dragState) {
      const ann = App.annotations[this._dragState.annIndex];
      if (ann) {
        // Update stored coordinates
        if (ann.data.type === 'text') {
          const x = parseFloat(ann.el.getAttribute('x'));
          const y = parseFloat(ann.el.getAttribute('y'));
          ann.data.x = x / Canvas.dimensions.width;
          ann.data.y = y / Canvas.dimensions.height;
        } else if (ann.data.type === 'line') {
          ann.data.x1 = parseFloat(ann.el.getAttribute('x1')) / Canvas.dimensions.width;
          ann.data.y1 = parseFloat(ann.el.getAttribute('y1')) / Canvas.dimensions.height;
          ann.data.x2 = parseFloat(ann.el.getAttribute('x2')) / Canvas.dimensions.width;
          ann.data.y2 = parseFloat(ann.el.getAttribute('y2')) / Canvas.dimensions.height;
        }
      }
      this._dragState = null;
    }
  },

  // ── Text Tool ───────────────────────────────────────────────

  _startTextInput(event, coords) {
    this.cancelPending();

    const container = document.getElementById('canvas-container');
    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'text-input-overlay';
    input.style.left = event.clientX - container.getBoundingClientRect().left + 'px';
    input.style.top = event.clientY - container.getBoundingClientRect().top + 'px';
    input.style.fontFamily = App.textProps.font;
    input.style.fontSize = App.textProps.size + 'px';
    input.style.color = App.colour;
    input.style.fontWeight = App.textProps.bold ? 'bold' : 'normal';
    input.style.fontStyle = App.textProps.italic ? 'italic' : 'normal';

    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        this._commitText(input, coords);
      } else if (e.key === 'Escape') {
        this.cancelPending();
      }
    });

    input.addEventListener('blur', () => {
      // Short delay to allow Enter to fire first
      setTimeout(() => {
        if (this._pendingInput === input) {
          this._commitText(input, coords);
        }
      }, 100);
    });

    container.appendChild(input);
    input.focus();
    this._pendingInput = input;
  },

  _commitText(input, coords) {
    const text = input.value.trim();
    this._pendingInput = null;
    input.remove();

    if (!text) return;

    const svg = document.getElementById('annotation-svg');
    const ns = 'http://www.w3.org/2000/svg';
    const el = document.createElementNS(ns, 'text');

    el.setAttribute('x', coords.svgX);
    el.setAttribute('y', coords.svgY);
    el.setAttribute('fill', App.colour);
    el.setAttribute('font-family', App.textProps.font);
    el.setAttribute('font-size', App.textProps.size);
    el.setAttribute('font-weight', App.textProps.bold ? 'bold' : 'normal');
    el.setAttribute('font-style', App.textProps.italic ? 'italic' : 'normal');
    el.setAttribute('class', 'ann-text');
    el.setAttribute('data-ann-id', this._nextId);
    el.textContent = text;

    svg.appendChild(el);

    const annData = {
      type: 'text',
      text: text,
      x: coords.x,
      y: coords.y,
      color: App.colour,
      font: App.textProps.font,
      size: App.textProps.size,
      bold: App.textProps.bold,
      italic: App.textProps.italic,
    };

    App.annotations.push({ id: this._nextId, el: el, data: annData });
    this._nextId++;

    App.setStatus(`Annotation added (${App.annotations.length} total)`);
  },

  // ── Line Tool ───────────────────────────────────────────────

  _handleLineClick(coords) {
    if (this._pendingLine) {
      // Second click — commit line
      this._commitLine(coords);
    } else {
      // First click — start line preview
      const svg = document.getElementById('annotation-svg');
      const ns = 'http://www.w3.org/2000/svg';
      const line = document.createElementNS(ns, 'line');

      line.setAttribute('x1', coords.svgX);
      line.setAttribute('y1', coords.svgY);
      line.setAttribute('x2', coords.svgX);
      line.setAttribute('y2', coords.svgY);
      line.setAttribute('stroke', App.colour);
      line.setAttribute('stroke-width', App.lineProps.width);
      line.setAttribute('stroke-opacity', '0.5');
      this._applyLineStyle(line);

      svg.appendChild(line);

      this._pendingLine = {
        startX: coords.svgX,
        startY: coords.svgY,
        startFracX: coords.x,
        startFracY: coords.y,
        previewEl: line,
      };
    }
  },

  _commitLine(coords) {
    const pending = this._pendingLine;
    if (!pending) return;

    // Remove preview
    pending.previewEl.remove();
    this._pendingLine = null;

    const svg = document.getElementById('annotation-svg');
    const ns = 'http://www.w3.org/2000/svg';
    const line = document.createElementNS(ns, 'line');

    line.setAttribute('x1', pending.startX);
    line.setAttribute('y1', pending.startY);
    line.setAttribute('x2', coords.svgX);
    line.setAttribute('y2', coords.svgY);
    line.setAttribute('stroke', App.colour);
    line.setAttribute('stroke-width', App.lineProps.width);
    line.setAttribute('class', 'ann-line');
    line.setAttribute('data-ann-id', this._nextId);

    this._applyLineStyle(line);
    this._applyArrows(line);

    svg.appendChild(line);

    const annData = {
      type: 'line',
      x1: pending.startFracX,
      y1: pending.startFracY,
      x2: coords.x,
      y2: coords.y,
      color: App.colour,
      lineType: App.lineProps.type,
      width: App.lineProps.width,
      arrows: App.lineProps.arrows,
    };

    App.annotations.push({ id: this._nextId, el: line, data: annData });
    this._nextId++;

    App.setStatus(`Line added (${App.annotations.length} annotations)`);
  },

  _applyLineStyle(line) {
    const type = App.lineProps.type;
    if (type === 'dashed') {
      line.setAttribute('stroke-dasharray', '8 5');
    } else if (type === 'dotted') {
      line.setAttribute('stroke-dasharray', '2 4');
    } else {
      line.removeAttribute('stroke-dasharray');
    }
  },

  _applyArrows(line) {
    const arrows = App.lineProps.arrows;
    const colourKey = App.colour.replace('#', '');

    if (arrows === 'end' || arrows === 'both') {
      line.setAttribute('marker-end', `url(#arrow-${colourKey})`);
    }
    if (arrows === 'start' || arrows === 'both') {
      line.setAttribute('marker-start', `url(#arrow-rev-${colourKey})`);
    }
  },

  // ── Select Tool ─────────────────────────────────────────────

  _handleSelectDown(event, coords) {
    // Hit-test annotations
    const target = event.target;
    const annId = target.getAttribute?.('data-ann-id');

    if (annId !== null && annId !== undefined) {
      // Found an annotation
      const idx = App.annotations.findIndex(a => a.id === parseInt(annId));
      if (idx >= 0) {
        this.select(idx);

        const ann = App.annotations[idx];
        if (ann.data.type === 'text') {
          this._dragState = {
            annIndex: idx,
            startX: coords.svgX,
            startY: coords.svgY,
            origX: parseFloat(ann.el.getAttribute('x')),
            origY: parseFloat(ann.el.getAttribute('y')),
          };
        } else if (ann.data.type === 'line') {
          this._dragState = {
            annIndex: idx,
            startX: coords.svgX,
            startY: coords.svgY,
            origX: parseFloat(ann.el.getAttribute('x1')),
            origY: parseFloat(ann.el.getAttribute('y1')),
            origX2: parseFloat(ann.el.getAttribute('x2')),
            origY2: parseFloat(ann.el.getAttribute('y2')),
          };
        }
        return;
      }
    }

    this.deselect();
  },

  select(index) {
    this.deselect();
    const ann = App.annotations[index];
    if (ann) {
      ann.el.classList.add('selected');
      App.selectedAnnotation = index;
    }
  },

  deselect() {
    if (App.selectedAnnotation !== null) {
      const ann = App.annotations[App.selectedAnnotation];
      if (ann) ann.el.classList.remove('selected');
      App.selectedAnnotation = null;
    }
  },

  deleteSelected() {
    if (App.selectedAnnotation === null) return;
    const ann = App.annotations[App.selectedAnnotation];
    if (ann) {
      ann.el.remove();
      App.annotations.splice(App.selectedAnnotation, 1);
      App.selectedAnnotation = null;
      App.setStatus(`Annotation removed (${App.annotations.length} remaining)`);
    }
  },

  clearAll() {
    for (const ann of App.annotations) {
      ann.el.remove();
    }
    App.annotations = [];
    App.selectedAnnotation = null;
    this.cancelPending();
    App.setStatus('Annotations cleared');
  },

  cancelPending() {
    if (this._pendingInput) {
      this._pendingInput.remove();
      this._pendingInput = null;
    }
    if (this._pendingLine) {
      this._pendingLine.previewEl.remove();
      this._pendingLine = null;
    }
  },
};

// Initialise after DOM ready
document.addEventListener('DOMContentLoaded', () => Annotate.init());

/**
 * Canvas — Image stack and layer compositing
 *
 * Manages the central display: base image + layer images stacked
 * with CSS visibility toggling.
 */

const Canvas = {
  imageStack: null,
  svg: null,
  dimensions: { width: 0, height: 0 },
  displayScale: 1,

  init() {
    this.imageStack = document.getElementById('image-stack');
    this.svg = document.getElementById('annotation-svg');
  },

  loadImage(originalUrl, layers, dimensions) {
    this.init();
    this.dimensions = dimensions;

    // Clear existing
    this.imageStack.innerHTML = '';
    document.getElementById('canvas-placeholder').classList.add('hidden');

    // Create base image
    const baseImg = document.createElement('img');
    baseImg.src = originalUrl;
    baseImg.id = 'base-image';
    baseImg.alt = 'Original drawing';
    baseImg.draggable = false;

    baseImg.onload = () => {
      // Calculate display scale
      const container = document.getElementById('canvas-container');
      const maxW = container.clientWidth - 20;
      const maxH = container.clientHeight - 20;
      const scale = Math.min(maxW / dimensions.width, maxH / dimensions.height, 1);
      this.displayScale = scale;

      const displayW = Math.round(dimensions.width * scale);
      const displayH = Math.round(dimensions.height * scale);

      // Size the image stack
      this.imageStack.style.width = displayW + 'px';
      this.imageStack.style.height = displayH + 'px';

      baseImg.style.width = displayW + 'px';
      baseImg.style.height = displayH + 'px';

      // Position and size SVG overlay
      this.svg.style.width = displayW + 'px';
      this.svg.style.height = displayH + 'px';
      this.svg.setAttribute('viewBox', `0 0 ${dimensions.width} ${dimensions.height}`);

      // Position SVG over the image stack
      const stackRect = this.imageStack.getBoundingClientRect();
      const containerRect = container.getBoundingClientRect();
      this.svg.style.left = (stackRect.left - containerRect.left) + 'px';
      this.svg.style.top = (stackRect.top - containerRect.top) + 'px';
    };

    this.imageStack.appendChild(baseImg);

    // Create layer images
    for (const [layerId, layerInfo] of Object.entries(layers)) {
      const layerImg = document.createElement('img');
      layerImg.src = layerInfo.url;
      layerImg.dataset.layerId = layerId;
      layerImg.alt = layerInfo.label;
      layerImg.draggable = false;
      layerImg.style.display = 'block'; // visible by default
      layerImg.className = 'layer-img';

      layerImg.onload = () => {
        const displayW = Math.round(this.dimensions.width * this.displayScale);
        const displayH = Math.round(this.dimensions.height * this.displayScale);
        layerImg.style.width = displayW + 'px';
        layerImg.style.height = displayH + 'px';
      };

      this.imageStack.appendChild(layerImg);
      App.visibleLayers.add(layerId);
    }
  },

  toggleLayer(layerId, visible) {
    const img = this.imageStack?.querySelector(`img[data-layer-id="${layerId}"]`);
    if (img) {
      img.style.display = visible ? 'block' : 'none';
    }

    if (visible) {
      App.visibleLayers.add(layerId);
    } else {
      App.visibleLayers.delete(layerId);
    }
  },

  /**
   * Convert a mouse event on the SVG to image-space coordinates (0–1 fractions).
   */
  eventToImageCoords(event) {
    const svg = this.svg;
    const pt = svg.createSVGPoint();
    pt.x = event.clientX;
    pt.y = event.clientY;
    const svgPt = pt.matrixTransform(svg.getScreenCTM().inverse());

    return {
      x: svgPt.x / this.dimensions.width,
      y: svgPt.y / this.dimensions.height,
      svgX: svgPt.x,
      svgY: svgPt.y,
    };
  },
};

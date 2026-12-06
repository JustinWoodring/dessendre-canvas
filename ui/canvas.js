(() => {
  'use strict';

  const { deck } = window.DessendreWorld;
  const { state, util: { ccall } } = window.Dessendre;
  const { slides, parts } = deck;
  const $ = id => document.getElementById(id);
  const presentation = $('canvas-presentation');
  const canvas = $('canvas');
  const previous = $('canvas-prev');
  const next = $('canvas-next');
  const fullscreen = $('canvas-fullscreen');
  const fullscreenStatus = $('canvas-fullscreen-status');
  const title = $('canvas-slide-title');
  const body = $('canvas-slide-body');
  const inspector = $('canvas-inspector');
  const list = $('canvas-component-list');
  const detail = $('canvas-component-detail');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const partIndex = new Map(parts.map((part, index) => [part.id, index]));
  const slideIndex = new Map(slides.map((slide, index) => [slide.id, index]));
  const partButtons = new Map();
  const engineKeys = new Set([
    'ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'ShiftLeft', 'ShiftRight',
    'KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyF', 'KeyE', 'KeyC', 'KeyT',
    'KeyM', 'KeyL', 'KeyR', 'KeyN',
  ]);
  let current = -1;
  let selected = -1;

  document.title = `${deck.title} · Dessendre Canvas`;
  $('canvas-cover-title').textContent = deck.title;
  $('canvas-cover-subtitle').textContent = deck.subtitle;
  $('canvas-cover-count').textContent = `${slides.length} ${slides.length === 1 ? 'slide' : 'slides'}`;
  $('canvas-deck-title').textContent = deck.title;
  $('gameControls').hidden = false;

  const boot = $('boot');
  new MutationObserver((_, observer) => {
    if (!boot.classList.contains('ready')) return;
    $('bootSub').textContent = 'Presentation ready.';
    observer.disconnect();
  }).observe(boot, { attributeFilter: ['class'] });

  function paragraph(text) {
    const p = document.createElement('p');
    p.textContent = text;
    return p;
  }

  function selectPart(index) {
    const button = partButtons.get(index);
    const target = button && index !== selected ? index : -1;
    if (target === selected) return;

    partButtons.get(selected)?.setAttribute('aria-pressed', 'false');
    selected = target;
    ccall('canvas_select', null, ['number'], [selected]);
    if (selected === -1) {
      detail.replaceChildren();
      return;
    }

    button.setAttribute('aria-pressed', 'true');
    const part = parts[selected];
    const heading = document.createElement('h3');
    heading.textContent = part.label;
    detail.replaceChildren(heading, paragraph(part.detail));
  }

  function renderParts(components) {
    const items = document.createDocumentFragment();
    partButtons.clear();
    for (const id of components) {
      const index = partIndex.get(id);
      const part = parts[index];
      const item = document.createElement('li');
      const button = document.createElement('button');
      const swatch = document.createElement('span');
      button.type = 'button';
      button.className = 'canvas-button';
      button.dataset.part = id;
      button.setAttribute('aria-pressed', 'false');
      swatch.className = 'canvas-swatch';
      swatch.setAttribute('aria-hidden', 'true');
      swatch.style.setProperty('--part-color', part.color);
      button.append(swatch, part.label);
      button.addEventListener('click', () => selectPart(index));
      item.append(button);
      items.append(item);
      partButtons.set(index, button);
    }
    list.replaceChildren(items);
    inspector.hidden = !components.length;
    canvas.toggleAttribute('data-pickable', !!components.length);
    $('canvas-stage-hint').textContent = components.length
      ? 'Select a part in the exhibit or from the list.'
      : '3D exhibit';
  }

  function showSlide(index, instant = false) {
    if (index < 0 || index >= slides.length || current === index) return;
    const slide = slides[index];
    if (selected !== -1) selectPart(-1);
    ccall('canvas_goto', null, ['number', 'number'], [index, +(instant || reducedMotion.matches)]);

    const first = current === -1;
    const focusWasInList = list.contains(document.activeElement);
    current = index;
    $('canvas-slide-eyebrow').textContent = slide.eyebrow;
    title.textContent = slide.title;
    body.replaceChildren(...slide.body.map(paragraph));
    renderParts(slide.components);
    $('canvas-slide-number').textContent = `${index + 1} / ${slides.length}`;
    $('canvas-progress-fill').style.width = `${100 * (index + 1) / slides.length}%`;
    previous.setAttribute('aria-disabled', String(index === 0));
    next.setAttribute('aria-disabled', String(index === slides.length - 1));
    if (focusWasInList) title.focus({ preventScroll: true });
    else if (!first) $('canvas-slide-announcement').textContent = `Slide ${index + 1} of ${slides.length}: ${slide.title}`;
  }

  function navigate(index) {
    if (index < 0 || index >= slides.length || current === index) return;
    history.pushState(null, '', `#${slides[index].id}`);
    showSlide(index);
  }

  function indexFromHash() {
    // Slide identifiers are ASCII slugs; the published links need no escaping.
    return slideIndex.get(location.hash.slice(1)) ?? 0;
  }

  function readHistory() {
    if (current !== -1) showSlide(indexFromHash());
  }

  previous.addEventListener('click', () => navigate(current - 1));
  next.addEventListener('click', () => navigate(current + 1));
  window.addEventListener('popstate', readHistory);
  window.addEventListener('hashchange', readHistory);

  // The shell registers this window capture listener ahead of the engine's access hotkeys.
  window.DessendreCanvas = {
    handleKey(event) {
      if (!state.started || event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target instanceof Element ? event.target : null;
      const editing = target?.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])');
      const interactive = target?.closest('button, a[href], summary, input, textarea, select, [contenteditable]:not([contenteditable="false"])');
      let destination;
      switch (event.key) {
        case 'PageUp':
        case 'ArrowLeft': destination = current - 1; break;
        case 'PageDown':
        case 'ArrowRight': destination = current + 1; break;
        case 'Home': destination = 0; break;
        case 'End': destination = slides.length - 1; break;
        case ' ': if (!interactive) destination = current + 1; break;
        case 'f':
        case 'F':
          if (!editing && !event.repeat && !fullscreen.hidden) {
            event.preventDefault();
            event.stopImmediatePropagation();
            fullscreen.click();
          }
          return;
      }

      if (destination !== undefined) {
        event.stopImmediatePropagation();
        if (editing || event.shiftKey) return;
        event.preventDefault();
        if (current !== -1 && !event.repeat) navigate(destination);
      } else if (engineKeys.has(event.code) || engineKeys.has(event.key) || /^Digit[1-9]$/.test(event.code)) {
        // Block walking and visit-only actions without disabling normal browser scrolling.
        event.stopImmediatePropagation();
      }
    },
  };

  // Stop the engine from taking pointer lock or capturing touch-look gestures.
  canvas.addEventListener('pointerdown', event => event.stopImmediatePropagation(), true);
  canvas.addEventListener('click', event => {
    event.stopImmediatePropagation();
    if (current === -1 || !partButtons.size || event.button !== 0) return;
    const { left, top, width, height } = canvas.getBoundingClientRect();
    if (!width || !height) return;
    const x = 2 * (event.clientX - left) / width - 1;
    const y = 1 - 2 * (event.clientY - top) / height;
    selectPart(ccall('canvas_pick', 'number', ['number', 'number', 'number'], [x, y, width / height]));
  }, true);

  if (document.fullscreenEnabled && typeof presentation.requestFullscreen === 'function') {
    fullscreen.hidden = false;
    document.addEventListener('fullscreenchange', () => {
      const active = document.fullscreenElement === presentation;
      fullscreen.setAttribute('aria-pressed', String(active));
      fullscreen.lastElementChild.textContent = active ? 'Exit fullscreen' : 'Fullscreen';
      fullscreenStatus.textContent = '';
    });
    fullscreen.addEventListener('click', async () => {
      fullscreenStatus.textContent = '';
      try {
        if (document.fullscreenElement === presentation) await document.exitFullscreen();
        else await presentation.requestFullscreen();
      } catch {
        fullscreenStatus.textContent = 'Could not change fullscreen mode.';
      }
    });
  }

  // Dessendre resizes on window events; the stage can resize on its own with layout or fullscreen.
  new ResizeObserver(() => {
    if (state.ready) window.dispatchEvent(new Event('resize'));
  }).observe(canvas);

  window.addEventListener('atelier:entered', () => {
    const index = indexFromHash();
    const hash = `#${slides[index].id}`;
    if (location.hash !== hash) history.replaceState(null, '', hash);
    showSlide(index, true);
    canvas.tabIndex = -1;
    canvas.setAttribute('aria-label', '3D exhibit');
    document.body.classList.add('canvas-presenting');
    presentation.inert = false;
    title.focus({ preventScroll: true });
  }, { once: true });
})();

(() => {
  'use strict';

  const { deck } = window.DessendreWorld;
  const { state, util: { ccall } } = window.Dessendre;
  const { slides, parts } = deck;
  const $ = id => document.getElementById(id);
  const presentation = $('canvas-presentation');
  const copy = $('canvas-copy');
  const canvas = $('canvas');
  const previous = $('canvas-prev');
  const next = $('canvas-next');
  const replay = $('canvas-replay');
  const fullscreen = $('canvas-fullscreen');
  const fullscreenStatus = $('canvas-fullscreen-status');
  const title = $('canvas-slide-title');
  const body = $('canvas-slide-body');
  const links = $('canvas-slide-links');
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
  const standalone = window.parent === window;
  const preview = !standalone && new URLSearchParams(location.search).get('editor-preview');
  const editor = typeof preview === 'string' && /^[0-9a-f-]{36}$/i.test(preview) ? setupEditor(preview) : null;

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

  function renderParts(components = []) {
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
      swatch.style.setProperty('--part-color', part.color ?? (part.shape === 'gltf' ? '#ffffff' : '#5d6478'));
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
    const demo = partIndex.get(slide.demo?.part);
    const hasDemo = parts[demo]?.shape === 'gltf';
    if (current === -1) syncMotion();
    ccall('canvas_goto', null, ['number', 'number'], [index, +(instant || reducedMotion.matches)]);
    ccall('canvas_set_demo', null, ['number', 'number'], [hasDemo ? demo : -1, slide.demo?.still ?? 0]);

    const first = current === -1;
    const restoreFocus = list.contains(document.activeElement) ||
      ((!hasDemo || editor) && document.activeElement === replay);
    current = index;
    presentation.dataset.notes = slide.notes ?? deck.notes ?? 'left';
    $('canvas-slide-eyebrow').textContent = slide.eyebrow;
    title.textContent = slide.title;
    body.replaceChildren(...slide.body.map(paragraph));
    renderLinks(slide.links);
    renderParts(slide.components);
    replay.hidden = !hasDemo || !!editor;
    const inScene = (slide.panels ?? []).flatMap(panel => (panel.text ?? panel.alt).split('\n'));
    $('canvas-scene').textContent = inScene.length ? `In the exhibit: ${inScene.join(', ')}.` : '';
    // The copy settles in as the camera arrives.
    copy.classList.remove('canvas-copy-in');
    void copy.offsetWidth;
    copy.classList.add('canvas-copy-in');
    $('canvas-slide-number').textContent = `${index + 1} / ${slides.length}`;
    $('canvas-progress-fill').style.width = `${100 * (index + 1) / slides.length}%`;
    previous.setAttribute('aria-disabled', String(index === 0));
    next.setAttribute('aria-disabled', String(index === slides.length - 1));
    if (restoreFocus) title.focus({ preventScroll: true });
    else if (!first) $('canvas-slide-announcement').textContent = `Slide ${index + 1} of ${slides.length}: ${slide.title}`;
  }

  function renderLinks(items = []) {
    // External links belong to standalone sites, not sandboxed Library previews.
    links.hidden = !standalone || !items.length;
    if (links.hidden) {
      links.replaceChildren();
      return;
    }
    links.replaceChildren(...items.map(({ label, url }) => {
      const li = document.createElement('li');
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      const arrow = document.createElement('span');
      arrow.textContent = '↗';
      arrow.setAttribute('aria-hidden', 'true');
      anchor.append(label, arrow);
      li.append(anchor);
      return li;
    }));
  }

  function navigate(index) {
    if (editor) return;
    if (index < 0 || index >= slides.length || current === index) return;
    history.pushState(null, '', `#${slides[index].id}`);
    showSlide(index);
  }

  function indexFromHash() {
    // Slide identifiers are ASCII slugs; the published links need no escaping.
    return slideIndex.get(location.hash.slice(1)) ?? 0;
  }

  function readHistory() {
    if (current === -1) return;
    if (editor) {
      if (location.hash !== `#${slides[current].id}`) history.replaceState(null, '', `#${slides[current].id}`);
    } else showSlide(indexFromHash());
  }

  function syncMotion() {
    const reduced = reducedMotion.matches;
    ccall('canvas_set_reduced_motion', null, ['number'], [+reduced]);
    replay.setAttribute('aria-disabled', String(reduced));
    replay.title = reduced ? 'Animation is paused by your reduced motion preference' : '';
  }

  reducedMotion.addEventListener('change', () => {
    if (current !== -1) syncMotion();
  });
  replay.addEventListener('click', () => {
    if (!replay.hidden && !reducedMotion.matches) ccall('canvas_replay', null, [], []);
  });

  previous.addEventListener('click', () => navigate(current - 1));
  next.addEventListener('click', () => navigate(current + 1));
  window.addEventListener('popstate', readHistory);
  window.addEventListener('hashchange', readHistory);

  // The shell registers this window capture listener ahead of the engine's access hotkeys.
  window.DessendreCanvas = {
    handleKey(event) {
      if (!state.started || event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target instanceof Element ? event.target : null;
      if (editor) {
        if (editor.handleKey(event)) return;
        if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(event.key)) {
          event.stopImmediatePropagation();
          return;
        }
      }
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
  canvas.addEventListener('pointerdown', event => {
    event.stopImmediatePropagation();
    editor?.pick(event);
  }, true);
  canvas.addEventListener('click', event => {
    event.stopImmediatePropagation();
    if (editor || current === -1 || !partButtons.size || event.button !== 0) return;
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

  // Dessindre resizes on window events; the stage can resize on its own with layout or fullscreen.
  // The exhibit is framed for 16:9 and leans on the page for the view's real shape.
  function fitView() {
    if (!state.ready) return;
    const { width, height } = canvas.getBoundingClientRect();
    if (width && height) ccall('canvas_viewport', null, ['number'], [width / height]);
  }

  new ResizeObserver(() => {
    if (state.ready) window.dispatchEvent(new Event('resize'));
    fitView();
    editor?.paint();
  }).observe(canvas);

  const arrival = new MutationObserver(() => {
    if (!state.started) return;
    arrival.disconnect();
    const index = indexFromHash();
    const hash = `#${slides[index].id}`;
    if (location.hash !== hash) history.replaceState(null, '', hash);
    showSlide(index, true);
    canvas.tabIndex = -1;
    canvas.setAttribute('aria-label', '3D exhibit');
    document.body.classList.add('canvas-presenting');
    presentation.inert = false;
    fitView();
    if (editor) editor.ready();
    else title.focus({ preventScroll: true });
  });
  arrival.observe($('menu'), { attributeFilter: ['style'] });

  if (preview) {
    window.addEventListener('load', () => window.Dessendre.start(), { once: true });
  }

  function setupEditor(token) {
    const box = $('canvas-edit-box');
    const move = $('canvas-edit-move');
    const resize = $('canvas-edit-resize');
    const numeric = Array(8).fill('number');
    let selection = null, drag = null, online = false, savedPanelSizes;

    const add = (a, b) => a.map((n, i) => n + b[i]);
    const sub = (a, b) => a.map((n, i) => n - b[i]);
    const mul = (a, f) => a.map(n => n * f);
    const dot = (a, b) => a.reduce((sum, n, i) => sum + n * b[i], 0);
    const unit = a => mul(a, 1 / Math.hypot(...a));
    const cross = ([x, y, z], [a, b, c]) => [y * c - z * b, z * a - x * c, x * b - y * a];
    const read = ({ kind, index }, field, count) => Array.from({length: count}, (_, i) =>
      ccall('canvas_editor_read', 'number', numeric.slice(0, 3), [kind, index, field + i]));
    const apply = ({ kind, index }, at, size) =>
      ccall('canvas_editor_update', null, numeric, [kind, index, ...at, ...size]);
    const tell = (type, data) => parent.postMessage({ type: `canvas-editor-${type}`, token, ...data }, '*');
    const validVec = (value, n) => Array.isArray(value) && value.length === n && value.every(Number.isFinite);
    const validTarget = (item) => item && (item.kind === 0 || item.kind === 1) &&
      Number.isInteger(item.index) && item.index >= 0 &&
      item.index < (item.kind ? savedPanelSizes.length : parts.length);

    function cameraView() {
      const { eye, look } = slides[current].camera;
      const front = unit(sub(look, eye));
      const right = unit(cross(front, [0, 1, 0]));
      const up = cross(right, front);
      const { left, top, width, height } = canvas.getBoundingClientRect();
      // Match canvas_viewport and the perspective used by native picking.
      const tangent = Math.min(Math.tan(42.5 * Math.PI / 180),
        Math.tan(25 * Math.PI / 180) * Math.max(1, (16 / 9) * height / width));
      const focal = height / (2 * tangent);
      return { eye, front, right, up, left, top, width, height, focal };
    }

    function project(point, view) {
      const delta = sub(point, view.eye);
      const depth = dot(delta, view.front);
      if (depth <= .05) return null;
      return [view.width / 2 + dot(delta, view.right) * view.focal / depth,
        view.height / 2 - dot(delta, view.up) * view.focal / depth];
    }

    function paint() {
      if (!selection || !online) { box.hidden = true; return; }
      const view = cameraView();
      const at = read(selection, 0, 3), size = mul(read(selection, 3, 3), .5);
      const corners = [];
      if (selection.kind) {
        const normal = read(selection, 6, 3);
        if (dot(normal, sub(view.eye, at)) <= 0) { box.hidden = true; return; }
        const across = unit(cross(Math.abs(normal[1]) > .985 ? [0, 0, 1] : [0, 1, 0], normal));
        const upward = cross(normal, across);
        for (const x of [-size[0], size[0]]) for (const y of [-size[1], size[1]]) {
          corners.push(add(at, add(mul(across, x), mul(upward, y))));
        }
      } else {
        for (const x of [-size[0], size[0]]) for (const y of [-size[1], size[1]])
          for (const z of [-size[2], size[2]]) corners.push(add(at, [x, y, z]));
      }
      const projected = corners.map(point => project(point, view));
      if (!projected.every(Boolean)) { box.hidden = true; return; }
      const xs = projected.map(p => p[0]), ys = projected.map(p => p[1]);
      const limits = (xs, extent) => {
        const a = Math.min(...xs) - 5, b = Math.max(...xs) + 5;
        const padding = Math.max(0, 36 - (b - a)) / 2;
        return [Math.max(18, a - padding), Math.min(extent - 18, b + padding)];
      };
      const [left, right] = limits(xs, view.width), [top, bottom] = limits(ys, view.height);
      if (right <= left || bottom <= top) { box.hidden = true; return; }
      Object.assign(box.style, { left: `${left}px`, top: `${top}px`, width: `${right - left}px`, height: `${bottom - top}px` });
      box.hidden = false;
    }

    function select(item) {
      selection = item;
      tell('select', { selection });
      paint();
    }

    function begin(event, mode) {
      if (!online || !selection || drag || !event.isPrimary || event.button !== 0) return;
      const view = cameraView();
      const at = read(selection, 0, 3), size = read(selection, 3, 3);
      const centre = project(at, view);
      if (!centre) return;
      const ratio = selection.kind ? size[0] / savedPanelSizes[selection.index] : 1;
      const arm = [event.clientX - view.left - centre[0], event.clientY - view.top - centre[1]];
      const target = event.currentTarget;
      drag = { target, pointer: event.pointerId, mode, at, size, view, ratio, arm,
        x: event.clientX, y: event.clientY, result: null };
      target.setPointerCapture(event.pointerId);
      canvas.toggleAttribute('data-dragging', true);
      if (target === canvas) event.preventDefault();
    }

    function change(action, selection, dx, dy) {
      const { at, size, view, ratio, mode, arm } = action;
      if (mode === 'move') {
        const worldPerPixel = dot(sub(at, view.eye), view.front) / view.focal;
        const delta = mul(add(mul(view.right, dx), mul(view.up, -dy)), worldPerPixel);
        apply(selection, add(at, delta), selection.kind ? [ratio, 0, 0] : size);
        return { mode, delta };
      }
      let factor = 1 + (dx * arm[0] + dy * arm[1]) / Math.max(64, dot(arm, arm));
      if (selection.kind) {
        const display = (slides[current].panels[selection.index].displayScale ?? 1) * ratio;
        factor = Math.min(20 / display, Math.max(.05 / display, factor));
      } else {
        factor = Math.min(40 / Math.max(...size), Math.max(.02 / Math.min(...size), factor));
      }
      apply(selection, at, selection.kind ? [ratio * factor, 0, 0] : mul(size, factor));
      return { mode, factor };
    }

    function end(event, commit) {
      if (!drag || event.pointerId !== drag.pointer) return;
      const { target, pointer, result, at, size, ratio } = drag;
      drag = null;
      canvas.removeAttribute('data-dragging');
      if (target.hasPointerCapture(pointer)) target.releasePointerCapture(pointer);
      if (commit && result) tell('change', { selection, ...result });
      else if (result) {
        apply(selection, at, selection.kind ? [ratio, 0, 0] : size);
        paint();
      }
    }

    for (const target of [canvas, move, resize]) {
      target.addEventListener('pointermove', event => {
        if (drag?.pointer !== event.pointerId) return;
        const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
        if (!drag.result && Math.hypot(dx, dy) < 3) return;
        drag.result = change(drag, selection, dx, dy);
        paint();
      });
      target.addEventListener('pointerup', event => end(event, true));
      target.addEventListener('pointercancel', event => end(event, false));
      target.addEventListener('lostpointercapture', event => end(event, false));
    }
    move.addEventListener('pointerdown', event => begin(event, 'move'));
    resize.addEventListener('pointerdown', event => begin(event, 'resize'));

    window.addEventListener('message', event => {
      const message = event.data;
      if (!online || drag || event.source !== parent || message?.token !== token ||
          message.type !== 'canvas-editor-state' || !Array.isArray(message.parts) || !Array.isArray(message.panels)) return;
      for (const [kind, items] of [[0, message.parts], [1, message.panels]]) {
        const count = kind ? savedPanelSizes.length : parts.length;
        if (items.length !== count) continue;
        items.forEach((item, index) => {
          if (!validVec(item?.at, 3)) return;
          if (kind ? Number.isFinite(item.scale) && item.scale > 0 : validVec(item.size, 3)) {
            apply({ kind, index }, item.at, kind ? [item.scale, 0, 0] : item.size);
          }
        });
      }
      selection = validTarget(message.selection) ? message.selection : null;
      paint();
    });

    return {
      paint,
      ready() {
        savedPanelSizes = (slides[current].panels ?? []).map((_, index) => read({ kind: 1, index }, 3, 1)[0]);
        online = true;
        presentation.dataset.editor = '';
        $('canvas-stage-hint').textContent = 'Select and drag an object. Pull its corner handle to resize.';
        tell('ready');
      },
      pick(event) {
        if (!online || drag || !event.isPrimary || event.button !== 0) return;
        const { left, top, width, height } = canvas.getBoundingClientRect();
        const x = 2 * (event.clientX - left) / width - 1, y = 1 - 2 * (event.clientY - top) / height;
        const index = ccall('canvas_editor_pick', 'number', numeric.slice(0, 3), [x, y, width / height]);
        select(index === -1 ? null : index >= 0 ? { kind: 0, index } : { kind: 1, index: -2 - index });
        if (selection) begin(event, 'move');
      },
      handleKey(event) {
        const direction = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
        if (!direction || !selection || drag || ![move, resize].includes(event.target)) return false;
        event.preventDefault();
        event.stopImmediatePropagation();
        const at = read(selection, 0, 3), size = read(selection, 3, 3);
        const ratio = selection.kind ? size[0] / savedPanelSizes[selection.index] : 1;
        const isMove = event.target === move;
        tell('change', { selection, ...change({ at, size, ratio, view: cameraView(), arm: [120, -120],
          mode: isMove ? 'move' : 'resize' }, selection, direction[0] * 12, direction[1] * 12) });
        paint();
        return true;
      },
    };
  }
})();

// Client-side filtering for the records table. Works from URL parameters too.
(function () {
  var table = document.querySelector('[data-records]');
  if (!table) return;
  var rows = Array.prototype.slice.call(table.querySelectorAll('tbody tr'));
  var form = document.querySelector('[data-filters]');
  var count = document.querySelector('[data-count]');
  var params = new URLSearchParams(window.location.search);

  function fill() {
    ['q', 'type', 'group', 'depth', 'domain'].forEach(function (key) {
      var el = form.elements[key];
      if (el && params.get(key)) el.value = params.get(key);
    });
    if (form.elements.unexpected && params.get('unexpected') === '1') form.elements.unexpected.checked = true;
  }

  function apply() {
    var q = (form.elements.q.value || '').trim().toLowerCase();
    var type = form.elements.type.value;
    var group = form.elements.group.value;
    var depth = form.elements.depth.value;
    var category = '';
    var domain = form.elements.domain.value;
    var unexpected = form.elements.unexpected.checked;
    var shown = 0;
    rows.forEach(function (row) {
      var d = row.dataset;
      var ok = true;
      if (q && d.text.indexOf(q) === -1) ok = false;
      if (type && d.type !== type) ok = false;
      if (group && (' ' + d.groups + ' ').indexOf(' ' + group + ' ') === -1) ok = false;
      if (depth && d.depth !== depth) ok = false;
      if (category && d.category !== category) ok = false;
      if (domain && d.domain !== domain) ok = false;
      if (unexpected && d.unexpected !== '1') ok = false;
      row.hidden = !ok;
      if (ok) shown += 1;
    });
    if (count) count.textContent = shown + ' of ' + rows.length + ' benefits' + ((q || type || group || depth || category || domain || unexpected) ? ', filtered' : '');
    form.classList.toggle('filtered', !!(q || type || group || depth || category || domain || unexpected));
    var next = new URLSearchParams(window.location.search);
    ['q', 'type', 'group', 'depth', 'domain', 'unexpected'].forEach(function (k) { next.delete(k); });
    if (q) next.set('q', q);
    if (type) next.set('type', type);
    if (group) next.set('group', group);
    if (depth) next.set('depth', depth);
    if (category) next.set(category);
    if (domain) next.set('domain', domain);
    if (unexpected) next.set('unexpected', '1');
    var qs = next.toString();
    history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : ''));
  }

  fill();
  apply();
  form.addEventListener('input', apply);
  form.addEventListener('change', apply);
  form.addEventListener('submit', function (e) { e.preventDefault(); apply(); });
  var reset = form.querySelector('[data-reset]');
  if (reset) reset.addEventListener('click', function () { form.reset(); apply(); });
})();

// A benefit page returns to the list that the reader came from.
(function () {
  try {
    if (document.querySelector('[data-explorer]')) {
      var remember = function () { sessionStorage.setItem('aibd-last-list', window.location.pathname.replace(/[^/]*$/, '') + 'benefits.html' + window.location.search); };
      window.addEventListener('pagehide', remember);
      document.addEventListener('click', function (e) { if (e.target.closest('a[href*="benefit/"]')) remember(); });
      return;
    }
    var back = document.querySelector('[data-back-to-list]');
    var last = sessionStorage.getItem('aibd-last-list');
    if (back && last) { back.href = last; back.textContent = last.indexOf('?') !== -1 ? '← Back to results' : '← All benefits'; }
  } catch (error) {}
})();

// The home page search box sends the query to the records page.
(function () {
  var search = document.querySelector('[data-search]');
  if (!search || document.querySelector('[data-explorer]')) return;
  search.addEventListener('submit', function (e) {
    e.preventDefault();
    var q = search.elements.q.value.trim();
    window.location.href = search.dataset.search + (q ? '?q=' + encodeURIComponent(q) : '');
  });
})();

// The benefit legend opens from the information symbol beside its heading.
(function () {
  const button = document.querySelector('[data-legend-trigger]');
  const dialog = document.getElementById('benefit-legend');
  if (!button || !dialog) return;

  let returnTrigger = button;
  function openLegend(trigger) {
    returnTrigger = trigger;
    if (typeof dialog.showModal !== 'function') {
      window.location.href = dialog.querySelector('.benefit-legend-method a').href;
      return;
    }
    if ('showPopover' in HTMLElement.prototype) {
      document.querySelectorAll('.door-place-info:popover-open').forEach(panel => panel.hidePopover());
    }
    dialog.showModal();
    dialog.querySelector('.door-key-body').scrollTop = 0;
  }
  button.addEventListener('click', () => openLegend(button));
  document.addEventListener('click', event => { const trigger = event.target.closest('[data-rating-guide]'); if (trigger) openLegend(trigger); });
  dialog.querySelector('[data-legend-close]').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => returnTrigger.focus({ preventScroll: true }));
  function outside(event) {
    const bounds = dialog.getBoundingClientRect();
    return event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom;
  }
  let pressedOutside = false;
  dialog.addEventListener('pointerdown', event => { pressedOutside = event.target === dialog && outside(event); });
  dialog.addEventListener('click', event => {
    if (pressedOutside && event.target === dialog && outside(event)) dialog.close();
    pressedOutside = false;
  });
})();

// Geographic details open on hover, keyboard focus, or a tap.
(function () {
  const triggers = [...document.querySelectorAll('[data-place-trigger]')];
  if (!triggers.length || !('showPopover' in HTMLElement.prototype)) return;
  let active = null;
  let closeTimer;
  let pinned = false;
  let restoringFocus = false;

  function place(button, panel) {
    const anchor = button.getBoundingClientRect();
    const viewport = window.visualViewport;
    const left = viewport?.offsetLeft || 0;
    const top = viewport?.offsetTop || 0;
    const width = viewport?.width || document.documentElement.clientWidth;
    const height = viewport?.height || window.innerHeight;
    const gap = 6, edge = 12;
    if (anchor.bottom < top || anchor.top > top + height) {
      panel.hidePopover();
      return;
    }
    panel.style.maxWidth = `${width - edge * 2}px`;
    panel.style.maxHeight = `${height - edge * 2}px`;
    const box = panel.getBoundingClientRect();
    const below = top + height - anchor.bottom - gap - edge;
    const above = anchor.top - top - gap - edge;
    const useBelow = box.height <= below || below >= above;
    const available = Math.max(64, useBelow ? below : above);
    panel.style.maxHeight = `${available}px`;
    const actual = panel.getBoundingClientRect();
    panel.style.left = `${Math.max(left + edge, Math.min(anchor.left + (anchor.width - actual.width) / 2, left + width - edge - actual.width))}px`;
    panel.style.top = `${Math.max(top + edge, useBelow ? anchor.bottom + gap : anchor.top - gap - actual.height)}px`;
  }

  function show(button) {
    clearTimeout(closeTimer);
    const panel = document.getElementById(button.getAttribute('popovertarget'));
    if (active && active.button !== button) {
      active.panel.hidePopover();
      pinned = false;
    }
    active = { button, panel };
    if (!panel.matches(':popover-open')) panel.showPopover();
    place(button, panel);
    button.setAttribute('aria-expanded', 'true');
  }

  function scheduleClose() {
    clearTimeout(closeTimer);
    closeTimer = setTimeout(() => {
      if (!active || pinned) return;
      if (active.button.matches(':hover, :focus-visible') || active.panel.matches(':hover') || active.panel.contains(document.activeElement)) return;
      active.panel.hidePopover();
    }, 180);
  }

  triggers.forEach((button) => {
    const panel = document.getElementById(button.getAttribute('popovertarget'));
    button.addEventListener('pointerenter', (event) => {
      if (event.pointerType === 'mouse') show(button);
    });
    button.addEventListener('pointerleave', scheduleClose);
    button.addEventListener('focus', () => {
      if (!restoringFocus && button.matches(':focus-visible')) show(button);
    });
    button.addEventListener('blur', scheduleClose);
    button.addEventListener('click', (event) => {
      event.preventDefault();
      if (active?.button === button && pinned && panel.matches(':popover-open')) {
        panel.hidePopover();
      } else {
        show(button);
        pinned = true;
      }
    });
    panel.addEventListener('pointerenter', () => clearTimeout(closeTimer));
    panel.addEventListener('pointerleave', scheduleClose);
    panel.addEventListener('toggle', () => {
      const open = panel.matches(':popover-open');
      button.setAttribute('aria-expanded', String(open));
      if (!open && active?.panel === panel) {
        active = null;
        pinned = false;
      }
    });
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || !active) return;
    event.preventDefault();
    const closing = active;
    active = null;
    pinned = false;
    restoringFocus = true;
    closing.panel.hidePopover();
    closing.button.setAttribute('aria-expanded', 'false');
    closing.button.focus({ preventScroll: true });
    requestAnimationFrame(() => { restoringFocus = false; });
  });
  const reposition = () => {
    if (active?.panel.matches(':popover-open')) place(active.button, active.panel);
  };
  window.addEventListener('resize', reposition, { passive: true });
  window.addEventListener('scroll', reposition, { passive: true });
  window.visualViewport?.addEventListener('resize', reposition, { passive: true });
  window.visualViewport?.addEventListener('scroll', reposition, { passive: true });
})();

// Views tailored to tasks (R1): presets choose record panels and table columns; Custom remembers the reader's own choice.
(function () {
  var PANELS = ['who', 'system', 'evidence', 'replication', 'compare', 'provenance'];
  var COLS = ['system', 'depth', 'groups', 'sources', 'domain', 'location', 'echoes'];
  var PRESETS = {
    everything: { panels: PANELS, cols: COLS },
    deployer: { panels: ['who', 'system', 'compare', 'replication'], cols: ['system', 'depth', 'groups', 'domain', 'echoes'] },
    assessor: { panels: ['who', 'system', 'replication', 'evidence'], cols: ['system', 'depth', 'groups', 'echoes'] },
    researcher: { panels: ['evidence', 'provenance', 'replication', 'who'], cols: ['system', 'sources', 'echoes', 'domain'] },
    policymaker: { panels: ['who', 'evidence', 'compare'], cols: ['depth', 'groups', 'location', 'domain'] },
    journalist: { panels: ['evidence', 'system', 'provenance'], cols: ['system', 'location', 'sources'] }
  };
  var KEY = 'aibd.view';
  var select = document.querySelector('[data-view]');
  if (!select) return;
  var button = document.querySelector('[data-customize]');
  var panel = document.querySelector('[data-customize-panel]');
  var params = new URLSearchParams(window.location.search);

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { return null; }
  }
  function save(state) {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {}
  }
  function apply(state) {
    PANELS.forEach(function (p) {
      var on = state.panels.indexOf(p) !== -1;
      document.querySelectorAll('[data-panel="' + p + '"]').forEach(function (el) { el.hidden = !on; });
      var box = document.querySelector('[data-toggle-panel="' + p + '"]');
      if (box) box.checked = on;
    });
    COLS.forEach(function (c) {
      var on = state.cols.indexOf(c) !== -1;
      document.querySelectorAll('[data-col="' + c + '"]').forEach(function (el) { el.hidden = !on; });
      var box = document.querySelector('[data-toggle-col="' + c + '"]');
      if (box) box.checked = on;
    });
    select.value = state.name;
    document.body.dataset.view = state.name;
  }
  function fromPreset(name) {
    var p = PRESETS[name] || PRESETS.everything;
    return { name: PRESETS[name] ? name : 'everything', panels: p.panels.slice(), cols: p.cols.slice() };
  }
  function current() {
    var fromUrl = params.get('view');
    if (fromUrl && PRESETS[fromUrl]) return fromPreset(fromUrl);
    var stored = load();
    if (stored && stored.panels && stored.cols) return stored;
    return fromPreset('everything');
  }
  var state = current();
  apply(state);
  save(state);

  select.addEventListener('change', function () {
    if (select.value === 'custom') {
      state.name = 'custom';
      if (panel) { panel.hidden = false; }
    } else {
      if (panel) { panel.hidden = true; }
      state = fromPreset(select.value);
    }
    apply(state); save(state);
    var next = new URLSearchParams(window.location.search);
    if (state.name === 'everything' || state.name === 'custom') next.delete('view'); else next.set('view', state.name);
    var qs = next.toString();
    history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : ''));
  });
  if (button && panel) {
    button.addEventListener('click', function () {
      panel.hidden = !panel.hidden;
      button.setAttribute('aria-expanded', String(!panel.hidden));
    });
    var closer = panel.querySelector('[data-customize-close]');
    if (closer) closer.addEventListener('click', function () { panel.hidden = true; });
    panel.addEventListener('change', function (e) {
      var t = e.target;
      if (t.matches('[data-toggle-panel]')) {
        var p = t.getAttribute('data-toggle-panel');
        state.panels = state.panels.filter(function (x) { return x !== p; });
        if (t.checked) state.panels.push(p);
      } else if (t.matches('[data-toggle-col]')) {
        var c = t.getAttribute('data-toggle-col');
        state.cols = state.cols.filter(function (x) { return x !== c; });
        if (t.checked) state.cols.push(c);
      } else {
        return;
      }
      state.name = 'custom';
      apply(state); save(state);
    });
  }
})();


// Product chrome: chart hover card, theme toggle, keyboard search, segmented view control.
(function () {
  var tip = document.querySelector('[data-tip]');
  function bindTips(root) {
    if (!tip) return;
    (root || document).querySelectorAll('.soundings .mark, [data-tip-title]').forEach(function (mark) {
      if (mark.dataset.tipBound) return;
      mark.dataset.tipBound = '1';
      function show(e) {
        tip.innerHTML = '<b></b><div class="row meta"></div><div class="row sub"></div>';
        tip.querySelector('b').textContent = mark.dataset.tipTitle || '';
        tip.querySelector('.meta').textContent = mark.dataset.tipMeta || '';
        tip.querySelector('.sub').textContent = mark.dataset.tipSub || '';
        tip.classList.add('on'); tip.setAttribute('aria-hidden', 'false');
        move(e);
      }
      function move(e) {
        var x = e.clientX + 14, y = e.clientY + 14;
        var w = tip.offsetWidth, h = tip.offsetHeight;
        if (x + w > window.innerWidth - 12) x = e.clientX - w - 14;
        if (y + h > window.innerHeight - 12) y = e.clientY - h - 14;
        tip.style.left = x + 'px'; tip.style.top = y + 'px';
      }
      function hide() { tip.classList.remove('on'); tip.setAttribute('aria-hidden', 'true'); }
      mark.addEventListener('mouseenter', show);
      mark.addEventListener('mousemove', move);
      mark.addEventListener('mouseleave', hide);
      mark.addEventListener('focus', function () { var r = mark.getBoundingClientRect(); show({clientX: r.right, clientY: r.top}); });
      mark.addEventListener('blur', hide);
    });
  }
  window.aibdBindTips = bindTips;
  bindTips(document);
  var input = document.querySelector('[data-search-input]');
  if (input) {
    document.addEventListener('keydown', function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); input.focus(); input.select(); }
      if (e.key === '/' && (e.metaKey || e.ctrlKey) && document.activeElement && ['INPUT', 'TEXTAREA', 'SELECT'].indexOf(document.activeElement.tagName) === -1) { e.preventDefault(); input.focus(); }
    });
  }
  var seg = document.querySelector('[data-view-seg]');
  var select = document.querySelector('[data-view]');
  if (seg && select) {
    function paint() {
      seg.querySelectorAll('[data-view-btn]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-view-btn') === select.value)); });
    }
    seg.addEventListener('click', function (e) {
      var b = e.target.closest('[data-view-btn]');
      if (!b) return;
      select.value = b.getAttribute('data-view-btn');
      select.dispatchEvent(new Event('change', { bubbles: true }));
      paint();
    });
    new MutationObserver(paint).observe(select, { attributes: true, attributeFilter: ['value'] });
    paint();
    setTimeout(paint, 0);
  }
})();


function reduced() { return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches; }

// Shelf: the benefits a reader keeps, in localStorage, on every page. On the benefits page it is
// a patch bay: a jack at the left of each row, cables that join the plugged benefits in the order
// they were plugged, and a loose cable with a short reach. Near the jacks it follows the hand from
// the last plugged benefit until it snaps into the next one. Farther off it slips from the hand and
// hangs from that benefit with its plug at its end, so a reader who goes to press Compare drags no
// cable across the page.
(function () {
  var KEY = 'aibd-shelf';
  var sharedIds = null;
  function readAddress(address) { sharedIds = address.has('compare') && window.AIBDExplorer ? window.AIBDExplorer.caseIds(address.get('compare')) : null; }
  readAddress(new URLSearchParams(window.location.search));
  function ids() { if (sharedIds !== null) return sharedIds.slice(); try { var v = JSON.parse(window.localStorage.getItem(KEY) || '[]'); return Array.isArray(v) ? v : []; } catch (e) { return []; } }
  function save(list) { if (sharedIds !== null) { sharedIds = list.slice(); return; } try { window.localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) {} }
  var lastCleared = [], lastJack = null, lastJackAt = 0;
  var shelf = window.aibdShelf = {
    ids: ids,
    readAddress: readAddress,
    has: function (id) { return ids().indexOf(id) !== -1; },
    toggle: function (id) { var list = ids(), i = list.indexOf(id); if (i === -1) list.push(id); else list.splice(i, 1); save(list); return i === -1; },
    clear: function () { save([]); }
  };
  // The order of the plugged benefits is their order down the page; benefits not on the page keep
  // their plug order after them. Jacks, cables and the comparison's columns all follow it.
  function ordered() {
    var list = ids(), canvas = document.querySelector('[data-explorer] .explorer-canvas');
    if (!canvas || list.length < 2) return list;
    var place = {};
    Array.prototype.forEach.call(canvas.querySelectorAll('ol.results li[data-row]:not([hidden])'), function (li, i) { place[li.getAttribute('data-id')] = i; });
    return list.slice().sort(function (a, b) {
      var pa = a in place ? place[a] : Infinity, pb = b in place ? place[b] : Infinity;
      return pa === pb ? list.indexOf(a) - list.indexOf(b) : pa - pb;
    });
  }
  shelf.ordered = ordered;

  // The cables: one SVG over the explorer's canvas, redrawn whenever the list, the shelf or the
  // page's size changes. A wire leaves the foot of a plugged benefit's number and enters the next
  // plugged jack from above, so that no cable wraps a number. Between neighbors it drops straight
  // down. Past unplugged rows it steps into the margin and runs down beside them. The margin is
  // narrow, so a cable never runs under the page's edge stripe, nor over the open filters or the
  // comparison.
  var canvas = document.querySelector('[data-explorer] .explorer-canvas');
  var SVG = 'http://www.w3.org/2000/svg';
  var layer = null, cables = null, flow = null, lead = null, plug = null, leadFrom = null, pointer = null, frame = 0, pointerType = 'mouse';
  var REACH = 96, leadEnd = null, leadHeld = false, gliding = false, overRows = false;
  function layerReady() {
    if (!canvas) return false;
    if (!layer) {
      layer = document.createElementNS(SVG, 'svg'); layer.setAttribute('class', 'patch-cables'); layer.setAttribute('aria-hidden', 'true'); layer.setAttribute('focusable', 'false');
      cables = document.createElementNS(SVG, 'path'); cables.setAttribute('class', 'cable'); layer.appendChild(cables);
      // The light that runs along the cables once two benefits are joined.
      flow = document.createElementNS(SVG, 'path'); flow.setAttribute('class', 'flow'); layer.appendChild(flow);
      lead = document.createElementNS(SVG, 'path'); lead.setAttribute('class', 'lead'); layer.appendChild(lead);
      // The plug at the end of the loose cable, drawn while the cable hangs.
      plug = document.createElementNS(SVG, 'g'); plug.setAttribute('class', 'plug');
      [[-2.6, 0, 5.2, 8.5, 1.7], [-0.7, 8.5, 1.4, 3.6, 0.7]].forEach(function (box) {
        var part = document.createElementNS(SVG, 'rect');
        part.setAttribute('x', box[0]); part.setAttribute('y', box[1]); part.setAttribute('width', box[2]); part.setAttribute('height', box[3]); part.setAttribute('rx', box[4]);
        plug.appendChild(part);
      });
      layer.appendChild(plug);
      canvas.appendChild(layer);
    }
    return true;
  }
  function jackOf(id) {
    var b = canvas.querySelector('ol.results li[data-row]:not([hidden]) .case-select[data-keep="' + String(id).replace(/["\\]/g, '') + '"]');
    return b && b.getClientRects().length ? b : null;
  }
  // From the middle of a line of the heading's face to the middle of its capitals, in pixels: the
  // line's own middle lies lower, at about the middle of the small letters. Measured once per face.
  var lifts = {}, pen = null;
  function capitalsLift(heading) {
    var face = window.getComputedStyle(heading);
    var font = face.fontStyle + ' ' + face.fontWeight + ' ' + face.fontSize + ' ' + face.fontFamily;
    if (lifts[font] !== undefined && document.fonts && document.fonts.status === 'loaded') return lifts[font];
    pen = pen || document.createElement('canvas').getContext('2d');
    if (!pen) return 0;
    pen.font = font;
    var capital = pen.measureText('H');
    if (typeof capital.fontBoundingBoxAscent !== 'number') return 0;
    var lift = (capital.fontBoundingBoxAscent - capital.fontBoundingBoxDescent) / 2 - capital.actualBoundingBoxAscent / 2;
    return (lifts[font] = isFinite(lift) ? lift : 0);
  }
  function centre(el, origin) { var r = el.getBoundingClientRect(); return { x: r.left + r.width / 2 - origin.left, y: r.top + r.height / 2 - origin.top }; }
  function curve(a, b, bow) {
    return 'M' + a.x.toFixed(1) + ' ' + a.y.toFixed(1) + 'C' + (a.x - bow).toFixed(1) + ' ' + a.y.toFixed(1) + ' ' + (b.x - bow).toFixed(1) + ' ' + b.y.toFixed(1) + ' ' + b.x.toFixed(1) + ' ' + b.y.toFixed(1);
  }
  // The foot of a benefit's number, from which its wire leaves; the jack itself where no number shows.
  function footOf(jack, origin) {
    var row = jack.closest('li'), number = row && row.querySelector('.case-no');
    var r = (number && number.getClientRects().length ? number : jack).getBoundingClientRect();
    return { x: r.left + r.width / 2 - origin.left, y: r.bottom - origin.top + 1.5 };
  }
  function nextRow(row) {
    var next = row;
    do { next = next.nextElementSibling; } while (next && (next.hidden || !next.getClientRects().length));
    return next;
  }
  function wire(from, to, step) {
    function n(v) { return v.toFixed(1); }
    if (!step) return 'M' + n(from.x) + ' ' + n(from.y) + 'L' + n(to.x) + ' ' + n(to.y);
    var bend = 13, left = Math.min(from.x, to.x) - step;
    return 'M' + n(from.x) + ' ' + n(from.y)
      + 'C' + n(from.x) + ' ' + n(from.y + bend * 0.6) + ' ' + n(left) + ' ' + n(from.y + bend * 0.4) + ' ' + n(left) + ' ' + n(from.y + bend)
      + 'L' + n(left) + ' ' + n(to.y - bend)
      + 'C' + n(left) + ' ' + n(to.y - bend * 0.4) + ' ' + n(to.x) + ' ' + n(to.y - bend * 0.6) + ' ' + n(to.x) + ' ' + n(to.y);
  }
  function draw() {
    frame = 0;
    if (!layerReady() || !canvas.getClientRects().length) return;
    var ex = canvas.closest('[data-explorer]');
    var origin = canvas.getBoundingClientRect();
    var tabular = ex.classList.contains('tabular');
    if (!tabular) {
      var lineHeight = null, lift = 0, seats = [];
      // Measure every row first and write afterwards, so the page is laid out once.
      Array.prototype.forEach.call(canvas.querySelectorAll('ol.results li[data-row]:not([hidden])'), function (li) {
        var jack = li.querySelector('.case-select'), heading = li.querySelector('h3');
        if (!jack || !heading) return;
        if (lineHeight === null) { lineHeight = parseFloat(window.getComputedStyle(heading).lineHeight) || heading.getBoundingClientRect().height; lift = capitalsLift(heading); }
        // The jack stands at the middle of the heading's capitals, which lies above the middle of its line.
        var rowTop = li.getBoundingClientRect().top;
        var middle = heading.getBoundingClientRect().top + lineHeight / 2 + lift - rowTop;
        // The benefit's number stands at the foot of the row. The lead runs from under the jack to just above it.
        var number = li.querySelector('.case-no');
        var reach = number && number.getClientRects().length ? number.getBoundingClientRect().top - rowTop - middle - 9.5 : 0;
        seats.push([jack, middle, Math.max(0, reach)]);
      });
      seats.forEach(function (seat) {
        seat[0].style.top = seat[1].toFixed(1) + 'px';
        seat[0].style.setProperty('--lead', seat[2].toFixed(1) + 'px');
      });
    }
    var jacks = tabular ? [] : ordered().map(jackOf).filter(Boolean);
    var points = jacks.map(function (b) { return centre(b, origin); });
    var wall = window.innerWidth > 480 ? Math.max(1, (window.innerWidth - 1320) / 2) + 44 : 0;
    ['lists', 'shelf'].forEach(function (name) {
      var panel = ex.querySelector('[data-tool-panel="' + name + '"]');
      if (!panel || panel.hidden) return;
      var r = panel.getBoundingClientRect();
      if (r.width && r.right <= origin.left + 1) wall = Math.max(wall, r.right + 4);
    });
    function room(x) { return Math.max(3, x + origin.left - wall - (wall ? 4 : 10)); }
    var d = '';
    for (var i = 1; i < jacks.length; i++) {
      var row = jacks[i - 1].closest('li'), foot = footOf(jacks[i - 1], origin), top = jacks[i].getBoundingClientRect();
      var head = { x: points[i].x, y: top.top - origin.top - 1 };
      if (Math.abs(foot.x - head.x) < 1.5) foot.x = head.x;
      // A straight drop needs a clear column: the next row must be the next plugged one, and on a
      // narrow screen the row's marks must not stand under its number.
      var straight = nextRow(row) === jacks[i].closest('li') || head.y - foot.y < 40;
      var marks = straight && row.querySelector('.d'), m = marks && marks.getBoundingClientRect();
      if (m && m.height && m.left - origin.left < foot.x + 6 && m.right - origin.left > foot.x - 6 && m.bottom - origin.top > foot.y + 4 && m.top - origin.top < head.y) straight = head.y - foot.y < 40;
      d += wire(foot, head, straight ? 0 : Math.min(room(Math.min(foot.x, head.x)), 15));
    }
    cables.setAttribute('d', d);
    flow.setAttribute('d', d);
    var loose = '', hangs = false;
    var from = leadFrom ? jackOf(leadFrom) : null;
    if (from) {
      var p = footOf(from, origin), q = pointer ? { x: pointer.x - origin.left, y: pointer.y - origin.top } : null;
      // In the hand: the pointer is over the rows and within reach of the column of jacks.
      var held = Boolean(q) && overRows && Math.abs(q.x - p.x) <= REACH;
      var rest = { x: p.x - Math.min(7, room(p.x)), y: p.y + 11 };
      var target = held ? q : rest;
      if (!leadEnd) { leadEnd = { x: p.x, y: p.y }; gliding = true; }
      if (held !== leadHeld) { leadHeld = held; gliding = true; }
      if (gliding) {
        var dx = target.x - leadEnd.x, dy = target.y - leadEnd.y;
        if (Math.abs(dx) + Math.abs(dy) < 0.9) { leadEnd = { x: target.x, y: target.y }; gliding = false; }
        else { leadEnd = { x: leadEnd.x + dx * 0.36, y: leadEnd.y + dy * 0.36 }; frame = window.requestAnimationFrame(draw); }
      } else leadEnd = { x: target.x, y: target.y };
      var span = Math.abs(leadEnd.x - p.x) + Math.abs(leadEnd.y - p.y);
      loose = curve(p, leadEnd, Math.min(room(p.x), 5 + span * 0.2));
      hangs = !held;
      if (hangs) plug.setAttribute('transform', 'translate(' + leadEnd.x.toFixed(1) + ' ' + leadEnd.y.toFixed(1) + ') rotate(24)');
    } else { leadEnd = null; leadHeld = false; gliding = false; }
    lead.setAttribute('d', loose);
    layer.classList.toggle('live', Boolean(loose));
    layer.classList.toggle('hangs', hangs);
  }
  function redraw() { if (canvas && !frame) frame = window.requestAnimationFrame(draw); }
  function follow(e) {
    pointer = { x: e.clientX, y: e.clientY };
    var over = e.target && e.target.closest ? e.target : null, rows = canvas.querySelector('ol.results'), r = rows && rows.getBoundingClientRect();
    overRows = Boolean(r && e.clientY >= r.top - 20 && e.clientY <= r.bottom + 20 && !(over && over.closest('[data-case-controls], .mode-banner, .mode-tabs-wrap, dialog')));
    redraw();
  }
  function pickUp(id, e) {
    if (!canvas || pointerType !== 'mouse' || reduced()) return;
    if (!leadFrom) { document.addEventListener('pointermove', follow); window.addEventListener('scroll', redraw, { passive: true }); }
    // A press with the mouse leaves the cable in the hand at the jack. A press from the keyboard leaves it hanging.
    var byHand = Boolean(e && (e.clientX || e.clientY));
    pointer = byHand ? { x: e.clientX, y: e.clientY } : null; overRows = byHand;
    leadFrom = id; leadEnd = null; redraw();
  }
  function putDown() {
    if (!leadFrom) return;
    leadFrom = null; pointer = null; leadEnd = null;
    document.removeEventListener('pointermove', follow); window.removeEventListener('scroll', redraw);
    redraw();
  }
  shelf.putDown = putDown;
  if (canvas) {
    document.addEventListener('pointerdown', function (e) { pointerType = e.pointerType || 'mouse'; }, true);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') putDown(); });
    window.addEventListener('blur', putDown);
    window.addEventListener('resize', redraw, { passive: true });
    if (window.ResizeObserver) new ResizeObserver(redraw).observe(canvas);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(redraw);
  }

  function paint() {
    var list = ordered(), n = list.length;
    document.querySelectorAll('[data-shelf-link]').forEach(function (a) { a.textContent = n ? (a.hasAttribute('data-shelf-optional') ? 'Open the comparison (' + n + ')' : 'Compare (' + n + ')') : 'Compare'; if (a.hasAttribute('data-shelf-optional')) a.hidden = !n; });
    document.querySelectorAll('[data-keep]').forEach(function (b) {
      var id = b.getAttribute('data-keep'), at = list.indexOf(id), on = at !== -1;
      var label = on ? b.getAttribute('data-kept-label') || 'Selected' : b.getAttribute('data-keep-label') || 'Compare';
      b.textContent = label; b.title = label; b.setAttribute('aria-pressed', String(on));
      // In a list, the button names its benefit by the heading of its row, and a plugged jack carries its number.
      var row = !b.closest('[data-compare]') && b.closest('[data-row], [data-collection-row], [data-dv-row]');
      if (row && on) b.setAttribute('data-plug', String(at + 1)); else b.removeAttribute('data-plug');
      var heading = row && row.querySelector('h3');
      var headline = heading ? heading.textContent.replace(/\s+/g, ' ').trim() : '';
      if (b.hasAttribute('data-jack')) { b.removeAttribute('aria-pressed'); return; }
      b.setAttribute('aria-label', headline ? label + ': ' + headline : label + (/\b(benefit|case|record)\b/i.test(label) ? '' : ' benefit') + ' № ' + id.replace('AIBD-', '') + (b.closest('[data-compare]') ? ' from the comparison' : ''));
    });
    document.querySelectorAll('ol.results').forEach(function (l) {
      Array.prototype.forEach.call(l.children, function (li) { if (li.hasAttribute('data-row')) li.classList.toggle('kept', list.indexOf(li.getAttribute('data-id')) !== -1); });
    });
    // Two plugged benefits close the circuit: their numbers light and light runs along the cable.
    document.querySelectorAll('[data-explorer]').forEach(function (ex) { ex.classList.toggle('patched', n > 1); });
    document.querySelectorAll('[data-shelf-count]').forEach(function (s) { s.textContent = String(n); });
    document.querySelectorAll('[data-shelf-words]').forEach(function (s) { s.textContent = n ? n + (n === 1 ? ' benefit plugged in' : ' benefits plugged in') : 'Nothing plugged in yet'; });
    document.querySelectorAll('[data-compare-open]').forEach(function (b) { b.hidden = false; b.toggleAttribute('data-shelf-empty', !n); });
    redraw();
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-keep]');
    if (b) {
      var comparison = b.closest('[data-compare]'), table = b.closest('.case-table'), keptId = b.getAttribute('data-keep');
      // A second tap on the same jack within a moment unplugs everything; Undo brings it back.
      var now = Date.now();
      if (b.classList.contains('case-select') && lastJack === b && now - lastJackAt < 420) {
        lastJack = null; lastCleared = ids(); shelf.clear(); paint(); putDown();
        document.querySelectorAll('[data-shelf-undo]').forEach(function (u) { u.hidden = !lastCleared.length; });
        if (window.aibdApply) window.aibdApply();
        return;
      }
      lastJack = b; lastJackAt = now;
      var plugged = shelf.toggle(keptId); paint();
      if (plugged && b.classList.contains('case-select') && b.closest('ol.results')) pickUp(keptId, e); else putDown();
      if (window.aibdApply) window.aibdApply();
      if (!b.isConnected) {
        var replacement = table && Array.from(table.querySelectorAll('[data-keep]')).find(function (button) { return button.getAttribute('data-keep') === keptId; });
        var target = replacement || (comparison && comparison.childElementCount ? comparison : document.querySelector('[data-compare-open]'));
        if (target) target.focus({ preventScroll: true });
      }
      return;
    }
    putDown();
    if (e.target.closest('[data-shelf-clear]')) { lastCleared = ids(); shelf.clear(); paint(); document.querySelectorAll('[data-shelf-undo]').forEach(function (u) { u.hidden = !lastCleared.length; }); if (window.aibdApply) window.aibdApply(); return; }
    if (e.target.closest('[data-shelf-restore]')) { save(lastCleared); lastCleared = []; paint(); document.querySelectorAll('[data-shelf-undo]').forEach(function (u) { u.hidden = true; }); if (window.aibdApply) window.aibdApply(); }
  });
  shelf.paint = paint;
  shelf.redraw = redraw;
  window.addEventListener('storage', function (event) {
    if (event.key !== KEY && event.key !== null) return;
    lastCleared = [];
    paint();
    document.querySelectorAll('[data-shelf-undo]').forEach(function (element) { element.hidden = true; });
    if (window.aibdApply) window.aibdApply();
  });
  paint();
})();

// The door forwards any explorer address (a tool, a query, a filter) to the cases page.
// A Mode alone changes only the look, so the door keeps it.
(function () {
  if (!document.querySelector('[data-door]')) return;
  var params = new URLSearchParams(window.location.search);
  params.delete('mode');
  params.delete('m');
  if (params.toString()) window.location.replace('benefits.html' + window.location.search);
})();

// Modes: the system's own menu in the masthead. Choosing changes the look in place. The address
// keeps the Mode, and every link and search on the page carries it on, so that a shared link opens in it.
// The wordmark alone leaves the Mode behind: it returns the reader to the home page with no Mode.
(function () {
  var root = document.documentElement;
  function current() { return root.getAttribute('data-mode') || ''; }
  // Addresses carry a Mode's letter; the document carries its slug.
  function letterOf(mode) { return (window.aibdModeLetters || {})[mode] || mode; }
  function withMode(href, next) {
    var url = new URL(href, window.location.href);
    if (url.origin !== window.location.origin || !/\.html$|\/$/.test(url.pathname)) return null;
    url.searchParams.delete('mode');
    if (next) url.searchParams.set('m', letterOf(next)); else url.searchParams.delete('m');
    return url;
  }
  function carryForms(mode) {
    document.querySelectorAll('form[method="get"], form:not([method])').forEach(function (form) {
      var input = form.querySelector('input[type="hidden"][name="m"]');
      if (!mode) { if (input) input.remove(); return; }
      if (!input) { input = document.createElement('input'); input.type = 'hidden'; input.name = 'm'; form.appendChild(input); }
      input.value = letterOf(mode);
    });
  }
  var select = document.querySelector('[data-mode-select]');
  // On the list "see every benefit" stands for no Mode. Elsewhere the menu rests on "I want to…".
  var onList = root.hasAttribute('data-list');
  function show(mode) {
    if (!select) return;
    var value = mode || (onList ? 'all' : '');
    select.value = value;
    if (select.value !== value) select.value = onList ? 'all' : '';
  }
  // A Mode's chart stays hidden once the reader hides it, Mode by Mode.
  function chartsOff() { try { return (localStorage.getItem('aibd-charts-off') || '').split(' ').filter(Boolean); } catch (e) { return []; } }
  function markChart(mode) { if (mode && chartsOff().indexOf(mode) !== -1) root.setAttribute('data-widget-off', ''); else root.removeAttribute('data-widget-off'); }
  window.aibdChartOff = function (mode, off) {
    var list = chartsOff().filter(function (m) { return m !== mode; });
    if (off) list.push(mode);
    try { localStorage.setItem('aibd-charts-off', list.join(' ')); } catch (e) {}
    markChart(mode);
  };
  function choose(mode) {
    if (mode) root.setAttribute('data-mode', mode); else root.removeAttribute('data-mode');
    markChart(mode);
    var url = withMode(window.location.href, mode);
    if (url) history.replaceState(history.state, '', url.pathname + url.search + url.hash);
    carryForms(mode);
    show(mode);
    if (window.aibdApply) window.aibdApply();
  }
  window.aibdMode = choose;
  show(current());
  carryForms(current());
  var typed = false, typeTimer = null;
  function act() {
    // The last line of the menu opens the downloads: in place on the list, else on the list's page.
    if (select.value === 'data') {
      if (onList && window.aibdOpenTool) { window.aibdOpenTool('data'); show(current()); return; }
      var panel = new URL(select.getAttribute('data-list'), window.location.href);
      panel.searchParams.set('open', 'data');
      window.location.assign(panel.href);
      return;
    }
    var mode = select.value === 'all' ? '' : select.value;
    // Away from the list a task opens the list in its view.
    if (!onList) {
      var list = new URL(select.getAttribute('data-list'), window.location.href);
      if (mode) list.searchParams.set('m', letterOf(mode));
      window.location.assign(list.href);
      return;
    }
    choose(mode);
  }
  if (select) {
    select.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { typed = false; clearTimeout(typeTimer); act(); return; }
      if (e.key.length === 1 || /^(Arrow|Home$|End$|Page)/.test(e.key)) typed = true;
    });
    select.addEventListener('blur', function () { if (typed) { typed = false; clearTimeout(typeTimer); act(); } });
    select.addEventListener('change', function () {
      if (!typed) { act(); return; }
      clearTimeout(typeTimer);
      typeTimer = setTimeout(function () { typed = false; act(); }, 700);
    });
  }
  document.addEventListener('click', function (e) {
    // The clear mark beside the task turns the Mode off without loading a page.
    // A keyboard press hands the focus to the menu, since the mark itself disappears.
    if (e.target.closest('[data-mode-off]')) { choose(''); if (select && e.detail === 0) select.focus({ preventScroll: true }); return; }
    var mode = current();
    if (!mode) return;
    var link = e.target.closest('a[href]');
    if (!link || link.target === '_blank' || link.hasAttribute('download') || link.closest('.wordmark')) return;
    var href = link.getAttribute('href');
    if (!href || href.charAt(0) === '#' || /^(mailto|tel|javascript):/i.test(href)) return;
    var url = withMode(link.href, mode);
    var given = new URL(link.href).searchParams;
    if (url && !given.get('m') && !given.get('mode')) link.href = url.href;
  }, true);
})();

// Fructus: amounts as reported or in US dollars. The choice is remembered on this device.
(function () {
  var root = document.documentElement;
  var buttons = document.querySelectorAll('[data-usd-choice]');
  if (!buttons.length) return;
  function paint() {
    var usd = root.hasAttribute('data-usd');
    buttons.forEach(function (b) { b.setAttribute('aria-pressed', String((b.getAttribute('data-usd-choice') === 'usd') === usd)); });
  }
  paint();
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-usd-choice]');
    if (!b) return;
    var usd = b.getAttribute('data-usd-choice') === 'usd';
    if (usd) root.setAttribute('data-usd', ''); else root.removeAttribute('data-usd');
    try { localStorage.setItem('aibd-usd', usd ? '1' : '0'); } catch (err) {}
    paint();
  });
})();

// Faceted explorer on the cases page: every facet recounts against the other active filters.
// The page ships its first rows; browse.json brings every benefit's filter values and
// row markup, and a row is built only when a reader reaches it.
(function () {
  var ex = document.querySelector('[data-explorer]');
  if (!ex) return;
  var KEYS = ['kind', 'group', 'depth', 'policy', 'sector', 'country', 'made', 'unexpected', 'evidence', 'claim', 'developer', 'deployer', 'broad', 'status', 'stage', 'comparison', 'later', 'learns', 'independent', 'lens', 'origin', 'region', 'madeRegion', 'since', 'soon', 'sense', 'tries', 'lag', 'year', 'party', 'age', 'say', 'share', 'named', 'makerNamed', 'depthPersonal', 'depthOrganizational', 'depthSocietal', 'reach', 'lasting', 'often', 'unrated', 'side', 'change', 'cost', 'gap', 'language', 'certainty', 'design', 'week', 'remedy', 'impact', 'likelihood', 'word'];
  var LABELS = { lens: '', group: 'beneficiary', broad: 'broad benefit', depth: 'depth', policy: 'policy area', sector: 'sector', country: 'country', unexpected: 'unexpected', evidence: 'evidence', claim: 'claim', developer: 'developer', deployer: 'deployer', made: 'made in', status: 'status', stage: 'stage of use', kind: 'kind', comparison: 'comparison', later: 'later outcome', learns: 'learns from data', independent: '', origin: '', region: 'region', madeRegion: 'maker’s region', since: 'latest report', soon: 'how soon', sense: 'which way', tries: 'tried elsewhere', lag: 'claim to check', year: 'year', party: 'source by', age: 'latest report', say: 'final say', share: 'who got a share', named: 'named', makerNamed: 'maker', depthPersonal: 'depth for a person', depthOrganizational: 'depth for an organization', depthSocietal: 'depth for society', reach: 'reach', lasting: 'duration', often: 'frequency', unrated: 'no magnitude', side: 'whom it helps', change: 'change', cost: 'kind of cost', gap: 'left out', language: 'language', certainty: 'certainty', design: 'how tested', week: 'week', remedy: 'harm answered', impact: 'impact, of 20', likelihood: 'likelihood, of 10', word: 'word of purpose' };
  // Values that no filter button names, so that a chip can still say what it means.
  var VALUE_LABELS = { origin: { home: 'Made at home', abroad: 'Made abroad', unstated: 'Maker’s country not stated' }, since: { same: 'Same year or earlier', '1': 'A year later', '2': 'Two years later', '3to5': 'Three to five years later', over5: 'More than five years later', none: 'No later date' }, soon: { seconds: 'Under a minute', minutes: 'A minute to under an hour', hours: 'An hour to under a day', days: 'A day to under a week', weeks: 'A week or more', none: 'No stated time' }, sense: { ahead: 'Ahead of the event', after: 'After the first sign', sooner: 'Sooner than before' }, tries: { one: 'One other setting', two: 'Two other settings', three: 'Three other settings', four: 'Four or more other settings' }, lag: { first: 'An independent source came first', same: 'Checked the same day', month: 'Checked within a month', year: 'Checked within a year', '3years': 'Checked one to three years later', over3: 'Checked more than three years later' }, year: { le2019: '2019 or earlier', '2020': '2020 to 2021', '2022': '2022 to 2023', '2024': '2024', '2025': '2025', '2026': '2026' }, party: { makers: 'The makers’ claim', deployer: 'The deployer’s account', evaluator: 'The evaluator’s account', beneficiary: 'The beneficiary’s account', none: 'No source by the parties' }, age: { under1: 'Under a year since the latest report', '1to2': 'One to two years since the latest report', '2to5': 'Two to five years since the latest report', '5to10': 'Five to ten years since the latest report', over10: 'Ten years or more since the latest report' }, say: { person: 'A person decided', system: 'The system acted', unstated: 'Final say not stated' }, share: { '1': 'Mainly to groups already better off', '2': 'Groups that it missed are listed', '3': 'Shared alike', '4': 'Reached a disadvantaged group', '5': 'Narrowed a measured gap', none: 'Not placed' }, named: { maker: 'Maker named', system: 'System named', version: 'Model version named' }, makerNamed: { yes: 'Maker named', no: 'Maker not named' }, depthPersonal: { 'n/a': 'Not rated for a person' }, depthOrganizational: { 'n/a': 'Not rated for an organization' }, depthSocietal: { 'n/a': 'Not rated for society' }, reach: { none: 'No reach band' }, lasting: { none: 'No duration band' }, often: { none: 'No frequency band' }, unrated: { test: 'Shown in a test, not yet received', groups: 'The sources compare no groups', inputs: 'An input of the size is not documented', other: 'No magnitude, another reason', none: 'Has a magnitude' }, side: { courts: 'Courts and tribunals', parties: 'Parties to a case', police: 'Police, prosecutors and enforcement', custody: 'Prisons, probation and pretrial release', people: 'People seeking justice', officials: 'Officials and legal work' }, change: { down75: 'Cut by three quarters or more', down50: 'Cut by half to three quarters', down25: 'Cut by a quarter to a half', down: 'Cut by less than a quarter', same: 'Unchanged', up: 'Up by less than a third', up33: 'Up by a third to double', up2: 'Doubled or more' }, cost: { money: 'Costs money', time: 'Costs time and workload', errors: 'Costs errors and false alarms', privacy: 'Costs privacy', environment: 'Costs energy', safety: 'Risks harm', jobs: 'Costs jobs and skills', access: 'Costs access and fairness', other: 'Another kind of cost' }, gap: { comparison: 'No comparison', later: 'Nothing later known', share: 'No distribution band', independent: 'No independent source', learns: 'Learning from data not shown', system: 'System not named', cost: 'No cost stated' } };
  var PANELS = ['lists', 'shelf', 'briefs', 'submit', 'method', 'data'];
  var PAGE = 40;
  var explorerCore = window.AIBDExplorer, search = window.AIBDSearch;
  var compareData = null, compareLoading = false, compareFailed = false;
  var compareStatus = ex.querySelector('[data-compare-status]');
  var compareMessage = ex.querySelector('[data-compare-message]');
  var compareRetry = ex.querySelector('[data-compare-retry]');
  var controls = ex.querySelector('[data-case-controls]');
  if (controls) {
    var barHeight = function () { document.documentElement.style.setProperty('--toolbar-h', controls.offsetHeight + 'px'); };
    barHeight();
    if (window.ResizeObserver) new ResizeObserver(barHeight).observe(controls); else window.addEventListener('resize', barHeight);
  }
  // On phones the open filters keep their own head and foot in view, and the keyboard focus stops clear of both.
  var filterHead = ex.querySelector('.explorer-filters > .panel-head'), filterFoot = ex.querySelector('.explorer-filters > .panel-foot');
  if (filterHead && filterFoot) {
    var filterChrome = function () {
      document.documentElement.style.setProperty('--filters-head-h', filterHead.offsetHeight + 'px');
      document.documentElement.style.setProperty('--filters-foot-h', filterFoot.offsetHeight + 'px');
    };
    filterChrome();
    if (window.ResizeObserver) { var chromeSize = new ResizeObserver(filterChrome); chromeSize.observe(filterHead); chromeSize.observe(filterFoot); } else window.addEventListener('resize', filterChrome);
  }
  var roleSelect = ex.querySelector('[data-case-role]');
  var options = ex.querySelector('[data-case-options]');
  var optionsState = ex.querySelector('[data-case-options-state]');
  var resultList = ex.querySelector('ol.results:not([data-results-more])');
  var moreList = ex.querySelector('[data-results-more]');
  var moreBox = ex.querySelector('[data-more-matches]');
  var moreButton = ex.querySelector('[data-more-rows]');
  var moreMoreButton = ex.querySelector('[data-more-rows-more]');
  var count = ex.querySelector('[data-count]');
  var q = document.querySelector('[data-search-input]');
  var searchNote = ex.querySelector('[data-search-note]');
  var searchStatus = ex.querySelector('[data-search-status]');
  var searchRetry = ex.querySelector('[data-search-retry]');
  var fromInput = ex.querySelector('[data-date-from]'), toInput = ex.querySelector('[data-date-to]');

  function paintOptionsState() {
    if (!optionsState) return;
    optionsState.textContent = '';
    optionsState.hidden = true;
  }
  function focusControl(target) {
    if (!target) return;
    var disclosure = target.closest('[data-case-options]');
    if (disclosure && !disclosure.open) target = disclosure.querySelector('summary');
    if (target) target.focus({ preventScroll: true });
  }
  if (options) {
    options.addEventListener('keydown', function (event) {
      if (event.key !== 'Escape' || !options.open) return;
      options.open = false;
      focusControl(options.querySelector('summary'));
      event.preventDefault();
    });
    document.addEventListener('click', function (event) { if (options.open && !options.contains(event.target)) options.open = false; });
    options.addEventListener('focusout', function (event) { if (options.open && event.relatedTarget && !options.contains(event.relatedTarget)) options.open = false; });
  }

  // Panels: filters stay beside the list; the others replace it.
  var initialAddress = new URLSearchParams(window.location.search);
  var filtersOpen = initialAddress.get('filters') === '1' || initialAddress.get('open') === 'lists';
  function readTool(address) {
    var tool = (address.get('open') || '').split(',').filter(function (k) { return PANELS.indexOf(k) !== -1; })[0] || null;
    return tool === 'lists' ? null : tool;
  }
  var openTool = readTool(initialAddress), listPlace = null, toolsPainted = false;
  function applyTools() {
    PANELS.forEach(function (k) {
      var on = k === 'lists' ? filtersOpen : k === openTool;
      var panel = ex.querySelector('[data-tool-panel="' + k + '"]');
      if (panel) panel.hidden = !on;
    });
    ex.classList.toggle('filters-open', filtersOpen);
    // Compare is a view of its own: the list stands aside while it is open and returns to its place after.
    var comparing = openTool === 'shelf', wasComparing = ex.classList.contains('shelf-open');
    var sheetTop = ex.getBoundingClientRect().top + window.scrollY;
    if (comparing && !wasComparing) { listPlace = window.scrollY; if (window.aibdShelf && window.aibdShelf.putDown) window.aibdShelf.putDown(); }
    ex.classList.toggle('shelf-open', comparing);
    if (comparing && !wasComparing) window.scrollTo(0, Math.min(listPlace, sheetTop));
    // The button that opened the comparison has left the page with the toolbar, so the comparison's name takes the focus.
    if (comparing && !wasComparing && toolsPainted) { var compareName = ex.querySelector('#case-comparison .panel-name'); if (compareName) compareName.focus({ preventScroll: true }); }
    toolsPainted = true;
    if (!comparing && wasComparing && listPlace !== null) { window.scrollTo(0, listPlace); listPlace = null; }
    if (window.aibdShelf && window.aibdShelf.redraw) window.aibdShelf.redraw();
    paintOptionsState();
    ex.querySelectorAll('[data-open-tool]').forEach(function (b) {
      var on = b.getAttribute('data-open-tool') === 'lists' ? filtersOpen : (b.getAttribute('data-open-tool') || null) === openTool;
      b.classList.toggle('on', on);
      if (b.hasAttribute('aria-expanded')) b.setAttribute('aria-expanded', String(on));
    });
  }
  ex.addEventListener('click', function (e) {
    if (e.target.closest('[data-filter-close]')) {
      filtersOpen = false; applyTools(); apply();
      var head = document.getElementById('cases');
      if (head && head.getBoundingClientRect().top < 0) head.scrollIntoView({ block: 'start' });
      focusControl(ex.querySelector('[data-open-tool=lists]'));
      return;
    }
    var c = e.target.closest('[data-tool-close]');
    if (c) {
      e.preventDefault();
      var previousTool = openTool;
      openTool = null; applyTools(); apply(true);
      focusControl(previousTool === 'shelf' ? ex.querySelector('[data-compare-open]') : ex.querySelector('[data-open-tool=lists]'));
      if (previousTool !== 'shelf' && (controls || ex).getBoundingClientRect().top < 0) (controls || ex).scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth', block: 'start' });
    }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || e.defaultPrevented || !openTool || document.querySelector('dialog[open]')) return;
    if (options && options.open) return;
    var previousTool = openTool;
    openTool = null; applyTools(); apply(true);
    focusControl(previousTool === 'shelf' ? ex.querySelector('[data-compare-open]') : ex.querySelector('[data-open-tool=lists]'));
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || !filtersOpen || e.defaultPrevented) return;
    var panel = ex.querySelector('[data-tool-panel="lists"]');
    if (!panel || panel.hidden) return;
    filtersOpen = false; applyTools(); apply(true); focusControl(ex.querySelector('[data-open-tool=lists]'));
  });

  // Sort: a menu whose every order has its own icon.
  var SORTS = { 'match:desc': 'Best match', 'depth:desc': 'Depth: high to low', 'depth:asc': 'Depth: low to high', 'date:desc': 'Date: newest first', 'date:asc': 'Date: oldest first', 'evidence:desc': 'Evidence: strongest first', 'evidence:asc': 'Evidence: weakest first', 'magnitude:desc': 'Magnitude: high to low', 'magnitude:asc': 'Magnitude: low to high' };
  var sortMenu = ex.querySelector('[data-sort-menu]');
  var sortButton = ex.querySelector('[data-sort-button]');
  var sortList = ex.querySelector('[data-sort-list]');
  var sortIcon = ex.querySelector('[data-sort-icon]');
  var sortLabel = ex.querySelector('[data-sort-label]');
  var sortState = { key: null, dir: 1 }, sortExplicit = false;
  function sortChoice(searching) { return sortState.key ? sortState.key + ':' + (sortState.dir === 1 ? 'desc' : 'asc') : searching ? 'match:desc' : 'date:desc'; }
  function paintSort(searching) {
    var choice = sortChoice(searching);
    if (sortLabel) sortLabel.textContent = SORTS[choice];
    if (sortIcon) sortIcon.setAttribute('href', '#sort-' + choice.replace(':', '-'));
    if (sortList) sortList.querySelectorAll('[data-sort-option]').forEach(function (option) {
      var value = option.getAttribute('data-sort-option');
      if (value === 'match:desc') option.hidden = !searching;
      option.setAttribute('aria-pressed', String(value === choice));
    });
  }
  function closeSort(focus) {
    if (!sortList || sortList.hidden) return;
    sortList.hidden = true; sortButton.setAttribute('aria-expanded', 'false');
    if (focus) sortButton.focus({ preventScroll: true });
  }
  if (sortButton && sortList) {
    sortButton.addEventListener('click', function () {
      var open = sortList.hidden;
      sortList.hidden = !open; sortButton.setAttribute('aria-expanded', String(open));
      if (open) { var on = sortList.querySelector('[aria-pressed=true]:not([hidden])') || sortList.querySelector('[data-sort-option]:not([hidden])'); if (on) on.focus({ preventScroll: true }); }
    });
    sortList.addEventListener('click', function (e) {
      var option = e.target.closest('[data-sort-option]'); if (!option) return;
      var parts = option.getAttribute('data-sort-option').split(':');
      if (parts[0] === 'match') sortState = { key: null, dir: 1 }; else sortState = { key: parts[0], dir: parts[1] === 'asc' ? -1 : 1 };
      sortExplicit = parts[0] !== 'match';
      sortItems(); closeSort(true); apply();
    });
    sortMenu.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !sortList.hidden) { e.preventDefault(); closeSort(true); return; }
      if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && !sortList.hidden) {
        e.preventDefault();
        var all = Array.from(sortList.querySelectorAll('[data-sort-option]:not([hidden])')), at = all.indexOf(document.activeElement);
        var next = all[(at + (e.key === 'ArrowDown' ? 1 : all.length - 1)) % all.length] || all[0];
        if (next) next.focus({ preventScroll: true });
      }
    });
    document.addEventListener('click', function (e) { if (!sortMenu.contains(e.target)) closeSort(false); });
    sortMenu.addEventListener('focusout', function (e) { if (e.relatedTarget && !sortMenu.contains(e.relatedTarget)) closeSort(false); });
  }

  // Rows: one item per benefit, its element built on first display.
  var items = [], byId = Object.create(null), baseCounts = Object.create(null), ready = false;
  KEYS.forEach(function (key) { baseCounts[key] = Object.create(null); });
  var initialRows = Object.create(null);
  resultList.querySelectorAll('[data-row]').forEach(function (row) { initialRows[row.dataset.id] = row; });
  function element(item) {
    if (!item.el) {
      var holder = document.createElement('template');
      holder.innerHTML = item.html;
      item.el = holder.content.firstElementChild;
    }
    return item.el;
  }
  function sortItems() {
    var key = sortState.key || 'date';
    items.sort(function (a, b) { return search.compareRows(a.data, b.data, key, sortState.dir, sortExplicit); });
  }

  // Search runs in a worker, so that typing never waits for it.
  var worker = null, local = null, searchSeq = 0, searchResult = null, searchFailed = false, showMoreMatches = false;
  function localSearch() {
    if (local) return;
    local = { index: search.createIndex(), loading: null };
    var address = new URLSearchParams(ex.dataset.searchWorker.split('?')[1] || '');
    function get(name, tier) { return fetch(name + '?v=' + (address.get(tier) || '1')).then(function (r) { if (!r.ok) throw new Error('Search request failed'); return r.json(); }).then(function (data) { local.index.add(data, tier); }); }
    local.loading = get('search-main.json', 'main').then(function () { return get('search-more.json', 'more'); }).catch(function () { searchFailed = true; apply(); });
  }
  function startSearch() {
    if (worker || local) return;
    try {
      worker = new Worker(ex.dataset.searchWorker);
      worker.onmessage = function (event) {
        var result = event.data;
        if (result.seq !== searchSeq) return;
        result.text = pendingText;
        searchFailed = Boolean(result.failed);
        searchResult = result;
        apply();
      };
      worker.onerror = function () { worker = null; localSearch(); runSearch(pendingText); };
    } catch (error) { worker = null; localSearch(); }
  }
  var pendingText = '';
  function runSearch(text) {
    startSearch();
    pendingText = text; searchSeq += 1;
    if (worker) { worker.postMessage({ seq: searchSeq, q: text }); return; }
    var seq = searchSeq;
    local.loading.then(function () {
      if (seq !== searchSeq) return;
      var result = local.index.query(text, { explain: 400 });
      result.text = text; searchResult = result; apply();
    });
  }
  if (q) q.addEventListener('focus', startSearch, { once: true });
  if (searchRetry) searchRetry.addEventListener('click', function () {
    if (worker) worker.terminate();
    worker = null; local = null; searchFailed = false; searchResult = null; pendingText = ''; apply();
  });

  function paintSearchMatch(item, explanation) {
    var row = element(item), line = row.querySelector('.search-match');
    if (!explanation) { if (line) line.hidden = true; return; }
    if (!line) {
      line = document.createElement('p'); line.className = 'search-match';
      (row.querySelector('.case-result') || row).appendChild(line);
    }
    line.hidden = false;
    var label = document.createElement('strong'); label.textContent = explanation.label + ': ';
    line.replaceChildren(label, document.createTextNode(explanation.text));
  }

  // "Read as" lists the person each Mode serves. Choosing one turns that Mode on, and the
  // Mode's own fields do the reading; the old reading lines are gone.
  var READERS = { buyer: 'emptor', regulator: 'policymakers', insurer: 'fructus', reporter: 'querist' };
  // Every list opens with the benefits reported last, until the reader chooses an order. The Mode for
  // the biggest benefits is the one exception: it opens biggest first.
  var MODE_SORT = { nilometer: ['magnitude', 1] };
  function defaultSort() {
    var mode = document.documentElement.getAttribute('data-mode') || '';
    if (MODE_SORT[mode]) sortState = { key: MODE_SORT[mode][0], dir: MODE_SORT[mode][1] };
    else sortState = { key: null, dir: 1 };
    sortItems();
  }
  function syncReader() {
    if (!roleSelect) return;
    var mode = document.documentElement.getAttribute('data-mode') || '';
    roleSelect.value = mode;
    if (roleSelect.value !== mode) roleSelect.value = '';
  }
  function paintCompareStatus() {
    var needed = Boolean(openTool === 'shelf' && window.aibdShelf && window.aibdShelf.ids().length);
    if (compareStatus) compareStatus.hidden = !needed || (!compareLoading && !compareFailed);
    if (compareMessage) compareMessage.textContent = compareFailed ? 'Details for this view could not load.' : 'Loading the details…';
    if (compareRetry) { compareRetry.hidden = !compareFailed; compareRetry.disabled = compareLoading; }
    var box = ex.querySelector('[data-compare]');
    if (box) box.setAttribute('aria-busy', String(needed && compareLoading));
  }
  function loadCompare() {
    if (compareData || compareLoading || compareFailed) return;
    compareLoading = true;
    paintCompareStatus();
    fetch('compare.json').then(function (response) {
      if (!response.ok) throw new Error('The details could not be loaded');
      return response.json();
    }).then(function (data) {
      compareData = data; compareLoading = false;
      apply();
      if (openTool === 'shelf' && window.aibdRenderCompare) window.aibdRenderCompare();
      paintCompareStatus();
    }).catch(function () {
      compareLoading = false; compareFailed = true; paintCompareStatus();
    });
  }
  if (compareRetry) compareRetry.addEventListener('click', function () {
    compareFailed = false; loadCompare();
    focusControl(ex.querySelector('[data-compare-open]'));
  });
  if (roleSelect) roleSelect.addEventListener('change', function () {
    if (window.aibdMode) window.aibdMode(roleSelect.value); else syncReader();
  });

  // Filters.
  var active = {}, dateFrom = '', dateTo = '';
  function readFilters(p) {
    KEYS.forEach(function (k) { var v = p.get(k); active[k] = {}; if (v) v.split('|').forEach(function (x) { active[k][x] = true; }); });
    active.independent = p.get('independent') === 'yes' ? { yes: true } : {};
    if (q) q.value = p.get('q') || '';
    dateFrom = explorerCore.validDate(p.get('from')); dateTo = explorerCore.validDate(p.get('to_date'));
    if (fromInput) fromInput.value = dateFrom; if (toInput) toInput.value = dateTo;
    if ((dateFrom || dateTo) && fromInput) fromInput.closest('details').open = true;
  }
  function readSort(address) {
    var requested = (address.get('sort') || '').split(':');
    var key = requested[0] === 'year' ? 'date' : requested[0];
    sortExplicit = ['depth', 'date', 'evidence', 'magnitude'].indexOf(key) !== -1;
    if (sortExplicit) { sortState = { key: key, dir: requested[1] === 'asc' ? -1 : 1 }; sortItems(); }
    else defaultSort();
  }
  var buttons = [], buttonData = new WeakMap();
  function collectButtons() {
    buttons = Array.prototype.slice.call(ex.querySelectorAll('[data-facet]'));
    buttons.forEach(function (button) {
      if (!buttonData.has(button)) buttonData.set(button, {
        key: button.dataset.facet, value: button.dataset.value, badge: button.querySelector('[data-n]'),
        panel: button.closest('[data-tool-panel]') ? button.closest('[data-tool-panel]').getAttribute('data-tool-panel') : null,
        count: null, on: null
      });
    });
  }
  collectButtons();
  [fromInput, toInput].forEach(function (input) {
    if (input) input.addEventListener('change', function () { dateFrom = explorerCore.validDate(fromInput.value); dateTo = explorerCore.validDate(toInput.value); apply(true); });
  });
  ex.querySelectorAll('[data-facet-search]').forEach(function (input) {
    input.addEventListener('input', function () {
      var group = input.closest('[data-facet-group]'), term = search.normalize(input.value), found = 0;
      var names = FINDER_NAMES[term] || [];
      group.querySelectorAll('[data-facet]').forEach(function (option) {
        var value = search.normalize(option.dataset.value);
        option.hidden = Boolean(term) && (' ' + value).indexOf(' ' + term) === -1 && names.indexOf(value) === -1;
        if (!option.hidden) found++;
      });
      var empty = group.querySelector('[data-facet-empty]'); if (empty) empty.hidden = !!found;
    });
  });

  var FINDER_NAMES = {
    uk: ['united kingdom'], britain: ['united kingdom'], 'great britain': ['united kingdom'], england: ['united kingdom'], scotland: ['united kingdom'], wales: ['united kingdom'],
    us: ['united states'], usa: ['united states'], america: ['united states'], uae: ['united arab emirates'], drc: ['democratic republic of the congo'],
    korea: ['south korea'], holland: ['netherlands'], turkey: ['turkiye'], czech: ['czechia']
  };

  // Copy link and downloads. The message line stays in the page as a status region,
  // so that screen readers announce each message; a quiet message is read but not shown.
  var feedbackBox = ex.querySelector('[data-explorer-feedback]'), feedbackTimer = null;
  function feedback(message, quiet) {
    if (!feedbackBox) return;
    feedbackBox.classList.toggle('visually-hidden', Boolean(quiet));
    feedbackBox.textContent = message;
    clearTimeout(feedbackTimer);
    if (message && !quiet) feedbackTimer = setTimeout(function () { feedbackBox.textContent = ''; }, 5000);
  }
  var shareButton = ex.querySelector('[data-share-results]');
  if (shareButton) shareButton.addEventListener('click', function () {
    apply();
    var shared = new URL(window.location.href); shared.searchParams.delete('filters');
    var address = shared.href, fallback = ex.querySelector('[data-share-address]'), input = ex.querySelector('[data-share-input]');
    function showAddress() { if (fallback && input) { fallback.hidden = false; input.value = address; input.focus(); input.select(); } feedback('The link is ready to copy.'); }
    function copied() {
      var label = shareButton.textContent; shareButton.textContent = 'Copied';
      feedback('Link copied.', true);
      setTimeout(function () { shareButton.textContent = label; if (feedbackBox && feedbackBox.textContent === 'Link copied.') feedback(''); }, 2000);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(address).then(copied).catch(showAddress);
    else showAddress();
  });
  function download(name, type, body) {
    var address = URL.createObjectURL(new Blob([body], { type: type })), link = document.createElement('a');
    link.href = address; link.download = name; document.body.appendChild(link); link.click(); link.remove(); setTimeout(function () { URL.revokeObjectURL(address); }, 10000);
  }
  var statusNames = { reported: 'Realized', tested: 'Tested', intended: 'Intended', mixed: 'Partly realized', unclear: 'Unclear' };
  var evidenceNames = { found: 'Found by a body with authority', studied: 'Independently studied', reported: 'Independently reported', claimed: 'Claimed by the parties' };
  var selection = [];
  ex.querySelectorAll('[data-export-results]').forEach(function (button) { button.addEventListener('click', function () {
    var chosen = selection.slice(), ids = new Set(chosen.map(function (item) { return item.id; })), query = window.location.href;
    if (!ready || (q && q.value.trim() && !searchResult)) { feedback('The benefits are still loading. Try again in a moment.'); return; }
    if (!chosen.length) { feedback('No benefits match these filters.'); return; }
    var now = new Date(), today = now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(now.getDate()).padStart(2, '0');
    var filename = 'aibd-' + chosen.length + '-benefits-' + today;
    // The broad benefits are written out by name, as the filter shows them.
    var broadLabel = {};
    Array.prototype.forEach.call(document.querySelectorAll('[data-facet="broad"][data-value]'), function (b) { var v = b.querySelector('.v'); broadLabel[b.dataset.value] = (v || b).textContent.trim(); });
    var broadNames = function (keys) { return String(keys || '').split('|').filter(Boolean).map(function (k) { return broadLabel[k] || k; }).join('; '); };
    if (button.dataset.exportResults === 'csv') {
      var lines = chosen.map(function (item) { var d = item.data; return [d.id, d.headline, statusNames[d.status] || d.status, d.dateShown || d.date, d.dateBasis, d.country.split('|').join('; '), d.sector, broadNames(d.broad), d.depth, d.claim || evidenceNames[d.evidence] || d.evidence, d.sources, d.result || '', new URL('benefit/' + d.id + '.html', window.location.href).href]; });
      download(filename + '.csv', 'text/csv;charset=utf-8', explorerCore.csv(['ID', 'Benefit', 'Benefit status', 'Date', 'Date basis', 'Countries', 'Sector', 'Broad benefits', 'Depth', 'Evidence', 'Sources', 'Reported measure', 'Link'], lines));
      feedback(chosen.length + ' benefits downloaded as CSV.'); return;
    }
    button.disabled = true; feedback('Preparing the selected benefits…');
    // Each benefit's own file holds it in full. The bulk files live only in the archive.
    function each() {
      var list = chosen.map(function (item) { return item.id; }), out = [], next = 0;
      function worker() {
        if (next >= list.length) return Promise.resolve();
        var id = list[next++];
        return fetch('benefit/' + id + '.json').then(function (response) { if (!response.ok) throw new Error('Download unavailable'); return response.json(); }).then(function (record) {
          out.push(record);
          if (list.length > 50 && out.length % 25 === 0) feedback('Preparing ' + out.length.toLocaleString('en-US') + ' of ' + list.length.toLocaleString('en-US') + ' benefits…');
          return worker();
        });
      }
      return Promise.all([0, 1, 2, 3, 4, 5, 6, 7].map(worker)).then(function () { return out; });
    }
    var source = each();
    source.then(function (data) {
      var records = Array.isArray(data) ? data : data.records;
      if (!Array.isArray(records)) throw new Error('Unexpected data format');
      var picked = records.filter(function (record) { return ids.has(record.id); });
      if (picked.length !== ids.size) throw new Error('The published data is updating');
      var order = new Map(chosen.map(function (item, index) { return [item.id, index]; }));
      picked.sort(function (a, b) { return order.get(a.id) - order.get(b.id); });
      download(filename + '.json', 'application/json', JSON.stringify({ exported_at: new Date().toISOString(), view: query, records: picked }, null, 2) + '\n');
      feedback(picked.length + ' benefits downloaded as JSON.');
    }).catch(function () { feedback('The benefits could not be downloaded. Please try again.'); }).finally(function () { button.disabled = false; });
  }); });

  // Returning to the list restores how far the reader had read.
  var limit = PAGE, moreLimit = PAGE;
  var returnPosition = history.state && history.state.aibdExplorer;
  if (returnPosition && returnPosition.url !== window.location.href) returnPosition = null;
  if (returnPosition) { limit = returnPosition.limit || PAGE; showMoreMatches = Boolean(returnPosition.more); }
  function rememberPosition() {
    var state = Object.assign({}, history.state || {});
    state.aibdExplorer = { url: window.location.href, y: window.scrollY, limit: limit, more: showMoreMatches };
    history.replaceState(state, '', window.location.href);
  }
  window.addEventListener('pagehide', rememberPosition);
  ex.addEventListener('click', function (event) {
    var link = event.target.closest('a[href]');
    if (link && new URL(link.href, window.location.href).pathname !== window.location.pathname) rememberPosition();
  });

  // A year or month overlaps a range when any of its days falls inside it.
  function overlaps(shown, from, to) {
    if (!shown) return false;
    var start = shown.length === 4 ? shown + '-01-01' : shown.length === 7 ? shown + '-01' : shown;
    var end = shown.length === 4 ? shown + '-12-31' : shown.length === 7 ? shown + '-31' : shown;
    return (!from || end >= from) && (!to || start <= to);
  }
  function hasAny(obj) { for (var k in obj) if (Object.prototype.hasOwnProperty.call(obj, k)) return true; return false; }
  // The rows that stay in place are left alone, so that a focused row keeps the
  // keyboard focus while more rows load; only the rows after them are replaced.
  function mount(list, visible) {
    var current = list.children, keep = 0;
    while (keep < current.length && keep < visible.length && visible[keep].el === current[keep]) keep++;
    if (keep === current.length && keep === visible.length) return;
    var last = keep ? current[keep - 1] : null;
    if (last) { while (last.nextSibling) last.nextSibling.remove(); } else list.replaceChildren();
    var fragment = document.createDocumentFragment();
    visible.slice(keep).forEach(function (item) { var row = element(item); row.hidden = false; fragment.appendChild(row); });
    list.appendChild(fragment);
    if (window.aibdBindTips) window.aibdBindTips(list);
    if (window.aibdShelf) window.aibdShelf.paint();
  }
  // A status region keeps its element and changes only its words, so that a
  // screen reader announces each new message once.
  function setStatus(region, text) { if (region && region.textContent !== text) region.textContent = text; }
  var lastText = null;
  var wantWhole = function () { return false; };
  var shownMode = document.documentElement.getAttribute('data-mode') || '';
  window.aibdApply = function () {
    var mode = document.documentElement.getAttribute('data-mode') || '';
    if (mode !== shownMode) { active.lens = {}; shownMode = mode; }
    if (wantWhole()) return;
    if (!sortExplicit) defaultSort();
    apply();
  };
  function apply(push) {
    syncReader();
    if (!ready) return;
    var text = q ? q.value.trim() : '';
    if (text !== lastText) { limit = lastText === null ? limit : PAGE; moreLimit = PAGE; if (lastText !== null) showMoreMatches = false; lastText = text; }
    var result = text && searchResult && searchResult.text === text ? searchResult : null;
    // With nothing in the key fields, wait for the details before saying that nothing matches.
    if (result && !result.main.length && !result.more.length && result.tiers && !result.tiers.more && !result.failed) result = null;
    if (text && !result && !searchFailed) {
      if (pendingText !== text || !searchSeq) runSearch(text);
      if (count) count.textContent = 'Searching…';
      resultList.setAttribute('aria-busy', 'true');
      return;
    }
    resultList.setAttribute('aria-busy', 'false');
    ex.classList.remove('awaiting');
    if (searchStatus) searchStatus.hidden = !(text && searchFailed);
    var activeKeys = KEYS.filter(function (key) { return hasAny(active[key]); });
    var datedFilter = !!(dateFrom || dateTo);
    var filtered = Boolean(text || activeKeys.length || datedFilter);
    var dateError = ex.querySelector('[data-date-error]');
    if (dateError) {
      var wrongRange = Boolean(dateFrom && dateTo && dateFrom > dateTo);
      setStatus(dateError, wrongRange ? 'The second date cannot be earlier than the first.' : '');
      [fromInput, toInput].forEach(function (input) {
        if (!input) return;
        if (wrongRange) { input.setAttribute('aria-invalid', 'true'); input.setAttribute('aria-describedby', dateError.id); }
        else { input.removeAttribute('aria-invalid'); input.removeAttribute('aria-describedby'); }
      });
    }
    var ownKeys = activeKeys.filter(function (key) { return key !== 'independent'; });
    var clear = ex.querySelector('[data-clear]');
    var clearable = (text ? 1 : 0) + (datedFilter ? 1 : 0) + ownKeys.reduce(function (total, key) { return total + Object.keys(active[key]).length; }, 0);
    if (clear) clear.hidden = clearable < 2;
    var mainRank = result ? new Map(result.main.map(function (id, i) { return [id, i]; })) : null;
    var moreRank = result ? new Map(result.more.map(function (id, i) { return [id, i]; })) : null;
    // Each Mode shows only the benefits that carry its field.
    var mode = document.documentElement.getAttribute('data-mode');
    var only = !!mode;
    var pool = only ? items.filter(function (item) { return (' ' + (item.data.modes || '') + ' ').indexOf(' ' + mode + ' ') !== -1; }) : items;
    var matched = [], moreMatched = [], facetCounts = baseCounts;
    if (filtered || only) { facetCounts = Object.create(null); KEYS.forEach(function (key) { facetCounts[key] = Object.create(null); }); }
    var detailsOnly = Boolean(result && !result.main.length && result.more.length);
    pool.forEach(function (item) {
      item.failed = null;
      if ((dateFrom || dateTo) && !overlaps(item.data.dateShown || item.data.date, dateFrom, dateTo)) return;
      var tier = 'main';
      if (text && result) tier = mainRank.has(item.id) ? 'main' : moreRank.has(item.id) ? 'more' : null;
      else if (text) tier = null;
      if (!tier) return;
      var failed = activeKeys.filter(function (key) { return !item.facets[key].some(function (value) { return active[key][value]; }); });
      item.failed = failed;
      if (!failed.length) (tier === 'main' ? matched : moreMatched).push(item);
      var counted = tier === 'main' || detailsOnly || showMoreMatches;
      if ((filtered || only) && counted && failed.length <= 1) KEYS.forEach(function (key) {
        if (failed.length && failed[0] !== key) return;
        item.facets[key].forEach(function (value) { facetCounts[key][value] = (facetCounts[key][value] || 0) + 1; });
      });
    });
    if (detailsOnly) { matched = moreMatched; moreMatched = []; mainRank = moreRank; }
    // While searching, and until the reader chooses a sort, the closest matches come first.
    if (result && !sortState.key) {
      var undone = function (item) { return item.data.later === 'reversed' || item.data.later === 'withdrawn' || item.data.later === 'declined' || item.data.later === 'undelivered' ? 1 : 0; };
      matched.sort(function (a, b) { return undone(a) - undone(b) || mainRank.get(a.id) - mainRank.get(b.id); });
      moreMatched.sort(function (a, b) { return moreRank.get(a.id) - moreRank.get(b.id); });
    }
    paintSort(Boolean(text));
    var shown = matched.length;
    selection = matched.concat(showMoreMatches ? moreMatched : []);
    var visible = matched.slice(0, limit);
    var explanations = result ? result.explanations || {} : {};
    visible.forEach(function (item) { paintSearchMatch(item, explanations[item.id]); });
    mount(resultList, visible);
    resultList.hidden = false;
    if (moreButton) {
      moreButton.hidden = shown <= limit;
      moreButton.textContent = 'Show ' + Math.min(PAGE, shown - limit) + ' more';
    }
    if (moreBox) {
      moreBox.hidden = !moreMatched.length || showMoreMatches;
      var moreText = moreBox.querySelector('[data-more-matches-text]');
      if (moreText) moreText.textContent = moreMatched.length.toLocaleString('en-US') + (moreMatched.length === 1 ? ' more benefit contains' : ' more benefits contain') + ' “' + text + '” in their details.';
    }
    if (moreList) {
      var moreVisible = showMoreMatches ? moreMatched.slice(0, moreLimit) : [];
      moreVisible.forEach(function (item) { paintSearchMatch(item, explanations[item.id]); });
      mount(moreList, moreVisible);
      moreList.hidden = !moreVisible.length;
      if (moreMoreButton) { moreMoreButton.hidden = !showMoreMatches || moreMatched.length <= moreLimit; moreMoreButton.textContent = 'Show ' + Math.min(PAGE, moreMatched.length - moreLimit) + ' more'; }
    }
    if (searchNote) {
      var note = '';
      if (result && result.corrected) note = 'Showing results for “' + result.corrected + '”.';
      if (detailsOnly) note += (note ? ' ' : '') + 'No benefit is about “' + (result.corrected || text) + '”. These contain it in their details.';
      setStatus(searchNote, note);
    }
    var empty = ex.querySelector('[data-empty]');
    if (empty) {
      empty.hidden = shown > 0;
      var emptyText = empty.querySelector('[data-empty-text]'), emptyClear = empty.querySelector('[data-clear-all]');
      var onlySearch = text && !ownKeys.length && !datedFilter;
      if (emptyText) emptyText.textContent = dateFrom && dateTo && dateFrom > dateTo ? 'The second date is earlier than the first.' : text ? 'No benefits match “' + text + '”' + (ownKeys.length || datedFilter || active.independent.yes ? ' with these filters.' : '.') : 'No benefits match.';
      if (emptyClear) emptyClear.textContent = onlySearch && !active.independent.yes ? 'Clear the search' : 'Clear the filters';
    }
    var claimsNote = ex.querySelector('[data-claims-note]');
    if (claimsNote) {
      var hiddenClaims = active.independent.yes ? (facetCounts.independent && facetCounts.independent.no) || 0 : 0;
      setStatus(claimsNote.querySelector('[data-claims-text]'), hiddenClaims ? ', ' + hiddenClaims.toLocaleString('en-US') + ' hidden that only the parties support.' : '');
      var showClaims = claimsNote.querySelector('[data-claims-show]');
      if (showClaims && showClaims.hidden !== !hiddenClaims) showClaims.hidden = !hiddenClaims;
    }
    if (openTool === 'shelf' && window.aibdRenderCompare) window.aibdRenderCompare();
    paintCompareStatus();
    buttons.forEach(function (b) {
      var info = buttonData.get(b), k = info.key, v = info.value, n = (facetCounts[k] && facetCounts[k][v]) || 0;
      if (info.panel && info.panel !== openTool && !(info.panel === 'lists' && filtersOpen)) return;
      var on = !!(active[k] && active[k][v]);
      if (info.count === n && info.on === on) return;
      if (info.badge) info.badge.textContent = n.toLocaleString('en-US');
      b.classList.toggle('on', on);
      b.setAttribute(b.getAttribute('role') === 'switch' ? 'aria-checked' : 'aria-pressed', String(on));
      b.classList.toggle('zero', n === 0 && !on);
      if (b.tagName === 'BUTTON' && b.getAttribute('role') !== 'switch') b.disabled = n === 0 && !on;
      info.count = n; info.on = on;
    });
    paintModeView(matched, pool, facetCounts);
    if (count) {
      var n = function (x) { return x.toLocaleString('en-US'); };
      count.textContent = filtered ? n(shown) + ' of ' + n(pool.length) + ' benefits' : n(pool.length) + ' benefits';
      count.hidden = false;
      var mirror = ex.querySelector('[data-count-mirror]'); if (mirror) mirror.textContent = n(shown) + ' of ' + n(pool.length) + ' benefits';
      var short = ex.querySelector('[data-count-short]'); if (short) short.textContent = n(shown);
    }
    KEYS.forEach(function (k) { if (hasAny(active[k])) { var g = ex.querySelector('[data-facet-group="' + k + '"]'); if (g) { g.removeAttribute('data-collapsed'); if (g.tagName === 'DETAILS') g.open = true; var outer = g.parentElement && g.parentElement.closest('[data-more-filters]'); if (outer) outer.open = true; var h = g.querySelector('[data-facet-head]'); if (h) h.setAttribute('aria-expanded', 'true'); } } });
    var activeBox = ex.querySelector('[data-active]');
    if (activeBox) {
      activeBox.innerHTML = '';
      var any = false;
      KEYS.forEach(function (k) {
        if (k === 'independent') return;
        Object.keys(active[k]).forEach(function (v) {
          any = true;
          var b = document.createElement('button');
          b.type = 'button'; b.className = 'active-chip';
          b.setAttribute('data-remove-facet', k); b.setAttribute('data-remove-value', v);
          var kk = document.createElement('span'); kk.className = 'k'; kk.textContent = LABELS[k] ? LABELS[k] + ' ' : '';
          var btn = ex.querySelector('[data-facet="' + k + '"][data-value="' + v.replace(/"/g, '\\"') + '"] .v');
          var named = btn ? btn.textContent : (VALUE_LABELS[k] && VALUE_LABELS[k][v]) || v;
          var vv = document.createElement('span'); vv.className = 'val'; vv.textContent = named;
          var xx = document.createElement('span'); xx.className = 'x'; xx.textContent = ' ×';
          b.setAttribute('aria-label', 'Remove ' + (LABELS[k] ? LABELS[k] + ' ' : '') + named);
          b.appendChild(kk); b.appendChild(vv); b.appendChild(xx);
          activeBox.appendChild(b);
        });
      });
      if (text) {
        any = true;
        var t = document.createElement('button'); t.type = 'button'; t.className = 'active-chip'; t.dataset.clearSearch = '';
        t.setAttribute('aria-label', 'Clear the search for ' + text);
        t.textContent = '“' + text + '” ×';
        activeBox.appendChild(t);
      }
      if (datedFilter) {
        any = true; var dates = document.createElement('button'); dates.type = 'button'; dates.className = 'active-chip'; dates.dataset.clearDates = ''; dates.textContent = (dateFrom || 'Any start') + ' to ' + (dateTo || 'any end') + ' ×'; activeBox.appendChild(dates);
      }
      activeBox.hidden = !any;
      var filterNumber = ex.querySelector('[data-filter-number]');
      if (filterNumber) { var selections = activeKeys.reduce(function (total, key) { return key === 'independent' ? total : total + Object.keys(active[key]).length; }, 0) + (datedFilter ? 1 : 0); filterNumber.textContent = selections; filterNumber.hidden = !selections; }
    }
    var next = new URLSearchParams();
    if (q && q.value.trim()) next.set('q', q.value.trim());
    KEYS.forEach(function (k) { if (k === 'independent') return; var vs = Object.keys(active[k]); if (vs.length) next.set(k, vs.join('|')); });
    if (active.independent.yes) next.set('independent', 'yes');
    if (openTool) next.set('open', openTool);
    if (filtersOpen) next.set('filters', '1');
    if (dateFrom) next.set('from', dateFrom); if (dateTo) next.set('to_date', dateTo);
    if (openTool === 'shelf') { next.set('compare', (window.aibdShelf ? window.aibdShelf.ids() : []).join(',')); if (selectedComparisonFields) next.set('fields', selectedComparisonFields.join(',')); }
    if (openTool === 'submit') ['case', 'contribution'].forEach(function (key) { if (initialAddress.has(key)) next.set(key, initialAddress.get(key)); });
    // Only a sort that the reader chose goes into the address; a Mode's or a reading option's order
    // follows from its own parameter.
    if (sortState.key && sortExplicit) next.set('sort', sortState.key + ':' + (sortState.dir === 1 ? 'desc' : 'asc'));
    if (document.documentElement.getAttribute('data-mode')) next.set('m', (window.aibdModeLetters || {})[document.documentElement.getAttribute('data-mode')] || document.documentElement.getAttribute('data-mode'));
    var qs = next.toString();
    var url = window.location.pathname + (qs ? '?' + qs : '') + window.location.hash;
    if (url !== window.location.pathname + window.location.search + window.location.hash) {
      if (push) history.pushState(null, '', url); else history.replaceState(history.state, '', url);
    }
    if (returnPosition) {
      var returnY = returnPosition.y; returnPosition = null;
      window.requestAnimationFrame(function () { window.scrollTo(0, returnY); });
    }
  }

  function pairOf(el) {
    var parts = el.getAttribute('data-pair').split('|'), a = parts[0].split(/:(.*)/), c = parts[1].split(/:(.*)/);
    return { k1: a[0], v1: a[1], k2: c[0], v2: c[1] };
  }
  ex.addEventListener('click', function (e) {
    // A cell of a grid, a route or a figure of the Countries table presses two keys at once,
    // replacing both, so that the list is exactly what the figure counts.
    var pb = e.target.closest('[data-pair]');
    if (pb && ex.contains(pb)) {
      var pr = pairOf(pb);
      if (active[pr.k1][pr.v1] && active[pr.k2][pr.v2]) { delete active[pr.k1][pr.v1]; delete active[pr.k2][pr.v2]; }
      else { active[pr.k1] = {}; active[pr.k1][pr.v1] = true; active[pr.k2] = {}; active[pr.k2][pr.v2] = true; }
      limit = PAGE; apply(true);
      return;
    }
    var b = e.target.closest('[data-facet]'); if (!b || !ex.contains(b)) return;
    var k = b.dataset.facet, v = b.dataset.value;
    if (active[k][v]) delete active[k][v]; else active[k][v] = true;
    limit = PAGE; apply(true);
    var head = document.getElementById('cases');
    if (head && !b.closest('[data-tool-panel=lists]') && !b.closest('.mode-widget') && head.getBoundingClientRect().top < 0) head.scrollIntoView({ block: 'start' });
  });
  ex.addEventListener('click', function (e) {
    if (e.target.closest('[data-claims-show]')) { active.independent = {}; limit = PAGE; apply(true); return; }
    if (e.target.closest('[data-more-matches-show]')) { showMoreMatches = true; apply(); var first = moreList && moreList.querySelector('h3 a'); if (first) first.focus({ preventScroll: true }); return; }
    if (e.target.closest('[data-clear-search]')) { if (q) q.value = ''; limit = PAGE; apply(true); focusControl(q); return; }
  });
  function clearAll() {
    ex.querySelectorAll('[data-facet-search]').forEach(function (input) { if (input.value) { input.value = ''; input.dispatchEvent(new Event('input')); } });
    KEYS.forEach(function (k) { active[k] = {}; }); active.independent = {}; if (q) q.value = ''; dateFrom = ''; dateTo = ''; if (fromInput) fromInput.value = ''; if (toInput) toInput.value = ''; limit = PAGE; apply(true); }
  ex.addEventListener('click', function (e) {
    if (e.target.closest('[data-clear-all], [data-filter-reset], [data-clear]')) { clearAll(); return; }
    if (e.target.closest('[data-clear-dates]')) { dateFrom = ''; dateTo = ''; fromInput.value = ''; toInput.value = ''; limit = PAGE; apply(true); return; }
    var o = e.target.closest('[data-open-tool]');
    if (o) {
      e.preventDefault();
      if (options && options.contains(o)) options.open = false;
      var requested = o.getAttribute('data-open-tool') || null;
      if (requested === 'shelf' && openTool !== 'shelf' && window.aibdShelf && !window.aibdShelf.ids().length) { feedback('Plug in at least two benefits first.'); return; }
      if (requested === 'lists') filtersOpen = !filtersOpen; else openTool = openTool === requested && requested === 'shelf' ? null : requested;
      applyTools(); apply(requested !== 'lists');
      if (requested !== 'lists' && openTool) { var panel = ex.querySelector('[data-tool-panel="' + openTool + '"]'); if (panel) scrollToPanel(panel); }
      // On a phone the open filters sit above the list; bring them into view when the reader is below.
      if (requested === 'lists' && filtersOpen && window.matchMedia('(max-width: 700px)').matches) { var fp = ex.querySelector('[data-tool-panel="lists"]'); if (fp && fp.getBoundingClientRect().top < 0) fp.scrollIntoView({ block: 'start' }); }
    }
  });
  function scrollToPanel(panel) {
    // The comparison takes the list's place, and opening it has already brought its bar into view.
    if (panel.getAttribute('data-tool-panel') === 'shelf') return;
    var r = panel.getBoundingClientRect(), under = controls ? controls.getBoundingClientRect().bottom : 0;
    if (r.top < under || r.top > window.innerHeight * 0.6) panel.scrollIntoView({ behavior: reduced() ? 'auto' : 'smooth', block: 'start' });
  }
  // The masthead's Data opens the downloads without loading the page again.
  window.aibdOpenTool = function (name) {
    openTool = name; applyTools(); apply(true);
    var panel = ex.querySelector('[data-tool-panel="' + name + '"]');
    if (!panel) return;
    scrollToPanel(panel);
    var heading = panel.querySelector('h2[tabindex="-1"]') || panel.querySelector('.panel-name[tabindex="-1"]');
    if (heading) heading.focus({ preventScroll: true });
  };
  ex.addEventListener('click', function (e) {
    var head = e.target.closest('[data-facet-head]');
    if (head) { var g = head.closest('[data-facet-group]'); var open = g.hasAttribute('data-collapsed'); if (open) g.removeAttribute('data-collapsed'); else g.setAttribute('data-collapsed', ''); head.setAttribute('aria-expanded', String(open)); return; }
    var chip = e.target.closest('[data-remove-facet]');
    if (chip) {
      var position = Array.prototype.indexOf.call(chip.parentNode.children, chip);
      delete active[chip.getAttribute('data-remove-facet')][chip.getAttribute('data-remove-value')];
      limit = PAGE; apply(true);
      var chips = ex.querySelectorAll('[data-active] .active-chip');
      focusControl(chips[Math.min(position, chips.length - 1)] || ex.querySelector('[data-open-tool=lists]'));
      return;
    }
    var more = e.target.closest('[data-more]');
    if (more) {
      var group = more.closest('[data-facet-group]');
      var box = group.querySelector('.facet-more');
      box.hidden = !box.hidden;
      more.textContent = box.hidden ? 'More…' : 'Fewer';
    }
  });
  ex.querySelectorAll('[data-facet-group]').forEach(function (group) {
    var box = group.querySelector('.facet-more');
    var key = group.getAttribute('data-facet-group');
    if (box && box.querySelector('[data-facet]') && Object.keys(active[key] || {}).some(function (v) { return !!box.querySelector('[data-facet][data-value="' + v.replace(/"/g, '\\"') + '"]'); })) {
      box.hidden = false;
      var t = group.querySelector('[data-more]'); if (t) t.textContent = 'Fewer';
    }
  });
  var queryTimer;
  var typingPause = window.matchMedia && window.matchMedia('(pointer: coarse)').matches ? 250 : 120;
  if (q) q.addEventListener('input', function () { leaveComparison(); clearTimeout(queryTimer); queryTimer = setTimeout(function () { apply(); }, typingPause); });
  // A search or a Mode chosen while the comparison is open belongs to the list, so the list returns.
  function leaveComparison() { if (openTool !== 'shelf') return; openTool = null; listPlace = null; applyTools(); }
  new MutationObserver(function () { if (openTool === 'shelf') { leaveComparison(); apply(true); } }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-mode'] });
  // The slopegraph's lines turn from the common start to each benefit's end once their width is known.
  function paintSlopes() {
    ex.querySelectorAll('[data-slopes]').forEach(function (box) {
      var lines = box.querySelector('.slopes-lines');
      if (!lines || !lines.clientWidth) return;
      var width = lines.clientWidth, same = parseFloat(box.getAttribute('data-same')) || 0;
      lines.querySelectorAll('.slope').forEach(function (line) {
        var dy = (parseFloat(line.getAttribute('data-y')) || 0) - same;
        line.style.top = same + 'px';
        line.style.width = Math.hypot(width, dy) + 'px';
        line.style.transform = 'rotate(' + Math.atan2(dy, width) + 'rad)';
      });
    });
  }
  if (window.ResizeObserver) { var slopeSize = new ResizeObserver(paintSlopes); ex.querySelectorAll('[data-slopes] .slopes-lines').forEach(function (el) { slopeSize.observe(el); }); } else window.addEventListener('resize', paintSlopes);
  window.aibdPaintSlopes = paintSlopes;
  // A word of purpose, pressed, becomes the search.
  ex.addEventListener('click', function (event) {
    var word = event.target.closest('[data-search-word]');
    if (!word || !q) return;
    q.value = word.getAttribute('data-search-word');
    q.dispatchEvent(new Event('input', { bubbles: true }));
    q.focus({ preventScroll: true });
  });
  function grow() { limit += PAGE; apply(); }
  if (moreButton) moreButton.addEventListener('click', function () {
    var first = limit;
    grow();
    var link = resultList.children[first] && resultList.children[first].querySelector('h3 a');
    if (link) link.focus({ preventScroll: true });
  });
  if (moreMoreButton) moreMoreButton.addEventListener('click', function () { moreLimit += PAGE; apply(); });
  // Further rows load as the reader nears the end of the list. They wait while the
  // keyboard focus is in the list or on its button, so that Tab reaches the end of the page.
  function keyboardInList() {
    var focused = document.activeElement;
    if (!focused || !(resultList.contains(focused) || focused === moreButton)) return false;
    try { return focused.matches(':focus-visible'); } catch (error) { return true; }
  }
  if (moreButton && 'IntersectionObserver' in window) new IntersectionObserver(function (entries) {
    if (entries.some(function (entry) { return entry.isIntersecting; }) && !moreButton.hidden && !keyboardInList()) grow();
  }, { rootMargin: '600px 0px' }).observe(moreButton);
  var mast = document.querySelector('[data-search-input]');
  if (mast) {
    mast.closest('form').addEventListener('submit', function (e) {
      e.preventDefault();
      clearTimeout(queryTimer); apply(true);
      var head = document.getElementById('cases'); if (head && head.getBoundingClientRect().top < 0) head.scrollIntoView({ block: 'start' });
    }, true);
  }
  window.addEventListener('popstate', function () {
    var p = new URLSearchParams(window.location.search);
    openTool = readTool(p);
    filtersOpen = p.get('filters') === '1' || p.get('open') === 'lists';
    if (window.aibdShelf) { window.aibdShelf.readAddress(p); window.aibdShelf.paint(); }
    readFilters(p);
    if (typeof readComparisonFields === 'function') { selectedComparisonFields = readComparisonFields(p); paintComparisonFields(); }
    readSort(p);
    applyTools(); apply();
  });

  // Comparison fields.
  var comparisonFieldsKey = 'aibd-comparison-fields';
  var defaultComparisonFields = ['summary', 'system', 'developer', 'country', 'date', 'depth', 'confidence', 'certainty', 'comparison', 'later'];
  var fieldsDialog = document.getElementById('comparison-fields');
  var fieldsButton = ex.querySelector('[data-compare-fields-open]');
  var fieldCheckboxes = fieldsDialog ? Array.from(fieldsDialog.querySelectorAll('[data-compare-field]')) : [];
  var knownComparisonFields = fieldCheckboxes.map(function (checkbox) { return checkbox.value; });
  function readComparisonFields(address) {
    address = address || new URLSearchParams(window.location.search);
    if (address.has('fields')) { var linked = address.get('fields').split(',').filter(function (key) { return knownComparisonFields.indexOf(key) !== -1; }); if (linked.length) return Array.from(new Set(linked)); }
    try {
      var saved = JSON.parse(localStorage.getItem(comparisonFieldsKey));
      var chosen = Array.isArray(saved) ? knownComparisonFields.filter(function (key) { return saved.indexOf(key) !== -1; }) : [];
      return chosen.length ? chosen : defaultComparisonFields.slice();
    } catch (error) { return defaultComparisonFields.slice(); }
  }
  var selectedComparisonFields = readComparisonFields();
  function paintComparisonFields() {
    fieldCheckboxes.forEach(function (checkbox) {
      checkbox.checked = selectedComparisonFields.indexOf(checkbox.value) !== -1;
      checkbox.disabled = checkbox.checked && selectedComparisonFields.length === 1;
    });
  }
  if (fieldsDialog && fieldsButton) {
    paintComparisonFields();
    fieldsButton.addEventListener('click', function () { fieldsDialog.showModal(); });
    fieldsDialog.querySelector('[data-compare-fields-close]').addEventListener('click', function () { fieldsDialog.close(); });
    fieldsDialog.addEventListener('cancel', function (event) { event.preventDefault(); fieldsDialog.close(); });
    fieldsDialog.addEventListener('close', function () {
      var target = fieldsButton.getClientRects().length ? fieldsButton : ex.querySelector('[data-compare-open]');
      if (target) target.focus({ preventScroll: true });
    });
    fieldsDialog.addEventListener('change', function (event) {
      if (!event.target.matches('[data-compare-field]')) return;
      var chosen = fieldCheckboxes.filter(function (checkbox) { return checkbox.checked; }).map(function (checkbox) { return checkbox.value; });
      if (chosen.length) selectedComparisonFields = chosen;
      paintComparisonFields();
      try { localStorage.setItem(comparisonFieldsKey, JSON.stringify(selectedComparisonFields)); } catch (error) {}
      if (window.aibdRenderCompare) window.aibdRenderCompare();
      apply();
    });
    window.addEventListener('storage', function (event) {
      if (event.key !== comparisonFieldsKey && event.key !== null) return;
      selectedComparisonFields = readComparisonFields(); paintComparisonFields();
      if (openTool === 'shelf' && window.aibdRenderCompare) window.aibdRenderCompare();
    });
  }
  // The comparison: one column for each plugged benefit under a row of jacks that the cable joins,
  // and one row for each chosen field. A row whose columns all say the same thing steps back.
  var differencesOnly = false;
  var cues = (function () { var holder = ex.querySelector('[data-cues]'); try { return holder ? JSON.parse(holder.textContent) : {}; } catch (error) { return {}; } })();
  var differencesButton = ex.querySelector('[data-compare-differences]'), sameNote = ex.querySelector('[data-compare-same]');
  var compareHead = ex.querySelector('[data-compare-head]');
  function fitComparison() {
    if (compareHead && compareHead.offsetHeight) document.documentElement.style.setProperty('--compare-head-h', compareHead.offsetHeight + 'px');
    var box = ex.querySelector('[data-compare]'), table = box && box.querySelector('table.compare');
    if (!table) { if (box) box.classList.remove('wide'); return; }
    // On a narrow screen one benefit at a time stands beside the names of the fields, and a swipe brings the next.
    var field = table.querySelector('th.f');
    if (window.matchMedia('(max-width: 760px)').matches && field) box.style.setProperty('--comparison-case-min', Math.max(190, box.clientWidth - field.offsetWidth) + 'px');
    else box.style.removeProperty('--comparison-case-min');
    // More columns than the sheet has room for: the table scrolls inside its own frame.
    box.classList.remove('wide');
    box.classList.toggle('wide', table.offsetWidth > box.clientWidth + 1);
  }
  if (compareHead && window.ResizeObserver) new ResizeObserver(fitComparison).observe(compareHead);
  window.addEventListener('resize', fitComparison, { passive: true });
  function paintDifferences(same, rows, columns) {
    var table = ex.querySelector('[data-compare] table.compare');
    if (table) table.classList.toggle('differences', differencesOnly && columns > 1);
    if (differencesButton) {
      differencesButton.disabled = columns < 2 || !same;
      differencesButton.setAttribute('aria-pressed', String(differencesOnly && columns > 1 && same > 0));
    }
    if (sameNote) {
      var hidden = differencesOnly && columns > 1 ? same : 0;
      sameNote.hidden = !hidden;
      sameNote.textContent = hidden ? (hidden === rows ? 'These benefits say the same in every chosen field.' : hidden === 1 ? 'One field is the same for all of them and is put away.' : hidden + ' fields are the same for all of them and are put away.') : '';
    }
  }
  if (differencesButton) differencesButton.addEventListener('click', function () { differencesOnly = !differencesOnly; if (window.aibdRenderCompare) window.aibdRenderCompare(); });
  var linkButton = ex.querySelector('[data-compare-link]');
  if (linkButton) linkButton.addEventListener('click', function () {
    apply();
    var address = window.location.href, label = linkButton.textContent;
    function done(text) { linkButton.textContent = text; setTimeout(function () { linkButton.textContent = label; }, 2000); }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(address).then(function () { done('Copied'); }).catch(function () { window.prompt('Link to this comparison', address); });
    else window.prompt('Link to this comparison', address);
  });
  window.aibdRenderCompare = function () {
    var box = ex.querySelector('[data-compare]'); if (!box) return;
    var ids = window.aibdShelf ? (window.aibdShelf.ordered ? window.aibdShelf.ordered() : window.aibdShelf.ids()) : [];
    if (!ids.length) { box.innerHTML = '<p class="note comparison-empty">Nothing is plugged in. In the list, press the circle at the left of a benefit to plug it in.</p>'; paintDifferences(0, 0, 0); fitComparison(); return; }
    if (!compareData) { loadCompare(); return; }
    var GW = { personal: 'a person', organizational: 'an organization', societal: 'society' };
    var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (ch) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]; }); };
    var cap = function (s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); };
    var none = function (text) { return '<span class="cmp-none">' + esc(text) + '</span>'; };
    var part = function (name, text) { return '<span class="cmp-k">' + name + '</span><span class="cmp-v">' + esc(text) + '</span>'; };
    // The cues: a flag beside a country and a mark beside a maker, from the maps that the page carries.
    var flag = function (name) { var file = cues.flags && cues.flags[name]; return file ? '<img class="flag" src="flags/' + esc(file) + '" alt="" width="18" height="12" loading="lazy" decoding="async">' : ''; };
    var mark = function (name) {
        var file = cues.logos && (cues.logos[name] || cues.logos[String(name || '').split(/\s*[(,;]| per | with | and | for the /)[0].trim()]);
        return file ? '<img class="maker-mark" src="logos/' + esc(file) + '" alt="" height="16" loading="lazy" decoding="async">' : '';
    };
    var pips = function (n) { var out = '<span class="cmp-pips" aria-hidden="true">'; for (var i = 1; i <= 5; i++) out += '<i' + (i <= n ? ' class="on"' : '') + '></i>'; return out + '</span>'; };
    var fields = [
      ['summary', 'In one line', function (c) { return esc(c.sum); }],
      ['system', 'System', function (c) { return esc(c.sysf || c.sys); }],
      ['developer', 'Developer', function (c) { return c.dev ? mark(c.dev) + esc(c.dev) + (c.devc ? '<span class="cmp-sub">' + flag(c.devc) + esc(c.devc) + '</span>' : '') : none('Not stated'); }],
      ['deployer', 'Used by', function (c) { return c.depf || c.dep_name ? esc(c.depf || c.dep_name) : none('Not stated'); }],
      ['country', 'Country', function (c) { return c.countries && c.countries.length ? c.countries.map(function (name) { return '<span class="cmp-line">' + flag(name) + esc(name) + '</span>'; }).join('') : c.c ? esc(c.c) : none('Not stated'); }],
      ['date', 'Date', function (c) { return esc(c.d); }],
      ['sector', 'Sector', function (c) { return esc(c.sec); }],
      ['broad', 'Broad benefit', function (c) { return c.cat ? esc(c.cat) : none('Not assigned'); }],
      ['depth', 'Depth', function (c) { return Object.keys(c.dep).map(function (g) { var n = c.dep[g]; return '<span class="cmp-line">' + (n === null ? none('Not rated') : pips(n) + '<span class="cmp-n">' + n + '</span>') + ' for ' + GW[g] + '</span>'; }).join(''); }],
      ['confidence', 'Evidence', function (c) { return esc(c.claim || cap(c.conf)); }],
      ['certainty', 'Certainty', function (c) { return c.cert && c.cert !== 'not rated' ? esc(cap(c.cert)) + (c.design ? '<span class="cmp-sub">' + esc(cap(c.design)) + '</span>' : '') : none('Not rated'); }],
      ['comparison', 'Comparison', function (c) { return c.cmp ? part('Against', c.cmp) + (c.before ? part('Before', c.before) : '') + (c.after ? part('After', c.after) : '') + (c.basis ? part('Basis', cap(c.basis)) : '') : none('No source gives a comparison.'); }],
      ['later', 'Later outcome', function (c) { return c.later ? esc(c.later) : none('Nothing later found'); }],
      ['status', 'Status', function (c) { return esc(c.status || 'Not assessed'); }],
      ['value', 'Value as stated', function (c) { return c.val ? esc(c.val) : none('No value stated'); }]
    ];
    var cases = ids.filter(function (id) { return compareData[id]; });
    var gone = ids.filter(function (id) { return !compareData[id]; });
    var last = cases.length - 1;
    var html = '<table class="compare" style="--n:' + cases.length + '"><caption class="visually-hidden">Comparison of the plugged benefits</caption><thead><tr><th class="f" scope="col"><span class="visually-hidden">Field</span></th>' + cases.map(function (id, i) {
      var no = esc(id.replace('AIBD-', ''));
      return '<th scope="col" class="col' + (i === 0 ? ' first' : '') + (i === last ? ' last' : '') + '"><span class="col-plug"><button type="button" class="col-jack" data-keep="' + esc(id) + '" data-keep-label="Plug in" data-kept-label="Unplug" data-jack tabindex="-1" aria-hidden="true">Unplug</button><small class="col-no">№ ' + no + '</small><button type="button" class="textbtn col-out" data-keep="' + esc(id) + '" data-keep-label="Plug in" data-kept-label="Unplug" aria-label="Unplug benefit ' + no + ' from the comparison" aria-pressed="true">Unplug</button></span><a href="benefit/' + esc(id) + '.html">' + esc(compareData[id].h) + '</a></th>';
    }).join('') + '</tr></thead><tbody>';
    var same = 0, rows = 0;
    fields.filter(function (field) { return selectedComparisonFields.indexOf(field[0]) !== -1; }).forEach(function (f) {
      var cells = cases.map(function (id) { return f[2](compareData[id]); });
      var alike = cells.length > 1 && cells.every(function (cell) { return cell === cells[0]; });
      rows += 1; if (alike) same += 1;
      html += '<tr data-comparison-field="' + f[0] + '"' + (alike ? ' class="same"' : '') + '><th class="f" scope="row">' + f[1] + '</th>' + cells.map(function (cell) { return '<td>' + cell + '</td>'; }).join('') + '</tr>';
    });
    box.innerHTML = (cases.length ? html + '</tbody></table>' : '') + (gone.length ? '<p class="note">' + gone.map(function (id) { return '<a href="benefit/' + esc(id) + '.html">№ ' + esc(id.replace('AIBD-', '')) + '</a>'; }).join(', ') + (gone.length === 1 ? ' is' : ' are') + ' no longer in the database.</p>' : '');
    paintDifferences(same, rows, cases.length);
    fitComparison();
  };

  // A Mode's view: a chart whose bars filter the list, or a map. Each bar's length follows its
  // count among the benefits now listed; the map fills the countries of those benefits.
  function currentView() {
    var mode = document.documentElement.getAttribute('data-mode');
    return mode ? ex.querySelector('.mode-banner-' + mode) : null;
  }
  var maps = Object.create(null);
  function loadMap(box) {
    var src = box.getAttribute('data-src');
    if (maps[src]) return maps[src];
    maps[src] = fetch(src).then(function (r) { if (!r.ok) throw new Error('Map failed'); return r.text(); });
    return maps[src];
  }
  // The map: every country shaded by its count of benefits, by one measure at a time; the
  // routes measure draws a line from each maker's country to the countries where its systems
  // were used. Countries are filter buttons, and keyboard users reach them with Tab.
  var LINE_WIDTH = function (n) { return n >= 10 ? 3 : n >= 5 ? 2.2 : n >= 2 ? 1.5 : 0.9; };
  function anchorOf(canvas, name) {
    var shape = canvas.querySelector('[data-country="' + name.replace(/"/g, '\\"') + '"]');
    if (!shape) return null;
    var x = shape.getAttribute('data-cx') || shape.getAttribute('cx'), y = shape.getAttribute('data-cy') || shape.getAttribute('cy');
    return x && y ? { x: parseFloat(x), y: parseFloat(y) } : null;
  }
  function routePath(a, b) {
    var x2 = b.x; if (Math.abs(x2 - a.x) > 480) x2 += x2 > a.x ? -960 : 960;
    var dx = x2 - a.x, dy = b.y - a.y, len = Math.sqrt(dx * dx + dy * dy) || 1;
    var bow = Math.min(60, Math.max(8, len * 0.12));
    var cx = (a.x + x2) / 2 + (dy / len) * bow, cy = (a.y + b.y) / 2 - (dx / len) * bow;
    var d = 'M' + a.x.toFixed(1) + ' ' + a.y.toFixed(1) + ' Q' + cx.toFixed(1) + ' ' + cy.toFixed(1) + ' ' + x2.toFixed(1) + ' ' + b.y.toFixed(1);
    if (x2 === b.x) return [d];
    var shift = x2 > b.x ? -960 : 960;
    return [d, 'M' + (a.x + shift).toFixed(1) + ' ' + a.y.toFixed(1) + ' Q' + (cx + shift).toFixed(1) + ' ' + cy.toFixed(1) + ' ' + b.x.toFixed(1) + ' ' + b.y.toFixed(1)];
  }
  function drawRoutes(box, canvas, view) {
    var svg = canvas.querySelector('svg'); if (!svg) return Object.create(null);
    var counts = (view._pairCounts && view._pairCounts['made|country']) || Object.create(null);
    var threshold = window.matchMedia('(max-width: 600px)').matches ? 3 : 2;
    var chosen = [], touched = Object.create(null), all = 0;
    Object.keys(counts).forEach(function (key) {
      var parts = key.split('|'), from = parts[0], to = parts[1], n = counts[key];
      if (!n || from === to || from === 'Unstated' || to === 'Unstated') return;
      all++;
      var on = !!(active.made[from] && active.country[to]);
      var touching = !!(active.made[from] || active.country[to] || active.country[from] || active.made[to]);
      if (n >= threshold || on || touching) { chosen.push({ from: from, to: to, n: n, on: on }); touched[from] = true; touched[to] = true; }
    });
    chosen.sort(function (a, b) { return a.n - b.n; });
    var signature = chosen.map(function (r) { return r.from + '>' + r.to + ':' + r.n + (r.on ? '*' : ''); }).join(',');
    var layer = svg.querySelector('.routes-layer');
    if (!layer) {
      layer = document.createElementNS('http://www.w3.org/2000/svg', 'g'); layer.setAttribute('class', 'routes-layer');
      ['route-casings', 'routes', 'route-dots', 'route-hits'].forEach(function (c) { var g = document.createElementNS('http://www.w3.org/2000/svg', 'g'); g.setAttribute('class', c); layer.appendChild(g); });
      svg.appendChild(layer);
    }
    if (layer.getAttribute('data-signature') !== signature) {
      var groups = layer.children, casings = groups[0], lines = groups[1], dots = groups[2], hits = groups[3];
      casings.textContent = ''; lines.textContent = ''; dots.textContent = ''; hits.textContent = '';
      var dotted = Object.create(null);
      chosen.forEach(function (r) {
        var a = anchorOf(canvas, r.from), b = anchorOf(canvas, r.to); if (!a || !b) return;
        var w = LINE_WIDTH(r.n);
        routePath(a, b).forEach(function (d) {
          var casing = document.createElementNS('http://www.w3.org/2000/svg', 'path'); casing.setAttribute('d', d); casing.setAttribute('class', 'route-casing'); casing.style.strokeWidth = (w + 1.6) + 'px'; casings.appendChild(casing);
          var line = document.createElementNS('http://www.w3.org/2000/svg', 'path'); line.setAttribute('d', d); line.setAttribute('class', 'route' + (r.on ? ' on' : '')); line.style.strokeWidth = w + 'px';
          lines.appendChild(line);
          // A wide, invisible twin takes the pointer and the keyboard, since the line itself is a hairline.
          var hit = document.createElementNS('http://www.w3.org/2000/svg', 'path'); hit.setAttribute('d', d); hit.setAttribute('class', 'route-hit' + (r.on ? ' on' : ''));
          hit.setAttribute('data-pair', 'made:' + r.from + '|country:' + r.to); hit.setAttribute('tabindex', '0'); hit.setAttribute('role', 'button'); hit.setAttribute('aria-pressed', String(r.on));
          var title = document.createElementNS('http://www.w3.org/2000/svg', 'title'); title.textContent = r.from + ' to ' + r.to + ': ' + r.n + (r.n === 1 ? ' benefit' : ' benefits'); hit.appendChild(title); hit.setAttribute('aria-label', title.textContent);
          hits.appendChild(hit);
        });
        if (!dotted[r.from]) { dotted[r.from] = true; var dot = document.createElementNS('http://www.w3.org/2000/svg', 'circle'); dot.setAttribute('cx', a.x); dot.setAttribute('cy', a.y); dot.setAttribute('r', '2.6'); dot.setAttribute('class', 'route-dot'); dots.appendChild(dot); }
      });
      layer.setAttribute('data-signature', signature);
    }
    layer.classList.toggle('has-on', chosen.some(function (r) { return r.on; }));
    var shown = box.querySelector('[data-routes-shown]');
    if (shown) {
      var text = 'Showing ' + chosen.length + (chosen.length === 1 ? ' route' : ' routes') + ' with ' + threshold + ' or more benefits among the benefits listed; ' + all + ' in all.';
      if (shown.textContent !== text) shown.textContent = text;
    }
    return touched;
  }
  function paintMap(box, matched, pool, view) {
    var canvas = box.querySelector('[data-mode-map-canvas]');
    if (!canvas.firstChild) {
      if (box.dataset.loading) return;
      box.dataset.loading = '1';
      loadMap(box).then(function (svg) {
        canvas.innerHTML = svg;
        var drawn = canvas.querySelector('svg');
        drawn.setAttribute('focusable', 'false');
        apply();
      }).catch(function () { delete box.dataset.loading; });
      return;
    }
    var measure = box.dataset.measure || 'country', routes = measure === 'routes', marks = measure === 'marks', abroad = measure === 'abroad';
    var countKey = routes || marks || abroad ? 'country' : measure;
    var counts = Object.create(null), open = Object.create(null);
    var crossed = function (item) { return !abroad || item.facets.origin.indexOf('abroad') !== -1; };
    pool.forEach(function (item) { if (!crossed(item)) return; item.facets[countKey].forEach(function (c) { if (c !== 'Unstated') open[c] = true; }); });
    matched.forEach(function (item) { if (!crossed(item)) return; item.facets[countKey].forEach(function (c) { if (c !== 'Unstated') counts[c] = (counts[c] || 0) + 1; }); });
    var breaks = (box.getAttribute('data-map-breaks-' + (abroad ? 'abroad' : countKey)) || '1 2 3 4 5').split(' ').map(Number);
    var perStep = [0, 0, 0, 0, 0, 0];
    var touched = routes ? drawRoutes(box, canvas, view) : null;
    if (box.querySelector('[data-pins-data]') && !canvas.querySelector('.pins-layer')) buildMarks(box, canvas.querySelector('svg'), true);
    paintMarks(box, canvas, matched, marks);
    canvas.querySelectorAll('[data-country]').forEach(function (shape) {
      var name = shape.getAttribute('data-country'), n = counts[name] || 0, step = 0;
      if (routes) step = touched[name] ? 1 : 0;
      else if (marks) step = 0;
      else if (n) { for (var i = 0; i < breaks.length; i++) if (n >= breaks[i]) step = i + 1; perStep[step]++; }
      if (shape.getAttribute('data-step') !== String(step)) shape.setAttribute('data-step', String(step));
      var on = !!active[countKey][name];
      shape.classList.toggle('on', on);
      var text = name + (n ? ': ' + n + (n === 1 ? ' benefit' : ' benefits') + (countKey === 'made' ? ' made here' : ' used here') : '');
      var title = shape.querySelector('title');
      if (title && title.textContent !== text) title.textContent = text;
      if (open[name]) {
        shape.setAttribute('data-facet', countKey); shape.setAttribute('data-value', name);
        shape.setAttribute('tabindex', '0'); shape.setAttribute('role', 'button'); shape.setAttribute('aria-pressed', String(on)); shape.setAttribute('aria-label', text);
      } else {
        ['data-facet', 'data-value', 'tabindex', 'role', 'aria-pressed', 'aria-label'].forEach(function (a) { shape.removeAttribute(a); });
      }
    });
    box.querySelectorAll('[data-map-key]').forEach(function (key) { key.hidden = key.getAttribute('data-map-key') !== measure; });
    box.querySelectorAll('[data-map-key="' + (abroad ? 'abroad' : countKey) + '"] [data-kn]').forEach(function (kn) {
      var text = '(' + perStep[parseInt(kn.getAttribute('data-kn'), 10)] + ')';
      if (kn.textContent !== text) kn.textContent = text;
    });
    var label = routes ? 'Map of the routes from each maker’s country to the countries where its systems were used' : marks ? 'Map with one mark for each benefit at the place where it happened' : abroad ? 'Map of the countries where systems from abroad were used, shaded by the number of benefits' : countKey === 'made' ? 'Map of the countries where the makers are based, shaded by the number of benefits' : 'Map of the countries where the benefits happened, shaded by the number of benefits';
    if (canvas.getAttribute('aria-label') !== label) canvas.setAttribute('aria-label', label);
  }
  // Pair buttons count two keys at once, against the other filters, as the single keys do.
  function paintPairs(view, pool, facetCounts) {
    var pairs = view._pairs;
    if (!pairs) {
      pairs = [];
      view.querySelectorAll('[data-pair]').forEach(function (el) {
        var pr = pairOf(el);
        pairs.push({ el: el, k1: pr.k1, v1: pr.v1, k2: pr.k2, v2: pr.v2, badge: el.querySelector('[data-n]'), n: null, on: null, bars: el.closest('.mode-bars') });
      });
      view._pairs = pairs;
    }
    var combos = Object.create(null);
    pairs.forEach(function (p) { combos[p.k1 + '|' + p.k2] = true; });
    if (view.querySelector('[data-mode-map]')) combos['made|country'] = true;
    var pairCounts = Object.create(null);
    Object.keys(combos).forEach(function (combo) {
      var ks = combo.split('|'), k1 = ks[0], k2 = ks[1], out = pairCounts[combo] = Object.create(null);
      pool.forEach(function (item) {
        if (!item.failed) return;
        for (var i = 0; i < item.failed.length; i++) if (item.failed[i] !== k1 && item.failed[i] !== k2) return;
        item.facets[k1].forEach(function (a) { item.facets[k2].forEach(function (b) { var key = a + '|' + b; out[key] = (out[key] || 0) + 1; }); });
      });
    });
    view._pairCounts = pairCounts;
    var tops = new Map();
    pairs.forEach(function (p) { p.next = pairCounts[p.k1 + '|' + p.k2][p.v1 + '|' + p.v2] || 0; if (p.bars) tops.set(p.bars, Math.max(tops.get(p.bars) || 0, p.next)); });
    pairs.forEach(function (p) {
      var n = p.next, on = !!(active[p.k1][p.v1] && active[p.k2][p.v2]);
      if (p.n !== n || p.on !== on) {
        if (p.badge) p.badge.textContent = n.toLocaleString('en-US');
        p.el.classList.toggle('on', on); p.el.setAttribute('aria-pressed', String(on));
        p.el.classList.toggle('zero', n === 0 && !on);
        if (p.el.tagName === 'BUTTON') p.el.disabled = n === 0 && !on;
        if (!p.el.hasAttribute('data-no-step')) p.el.setAttribute('data-step', n === 0 ? '0' : n < 3 ? '1' : n < 10 ? '2' : n < 30 ? '3' : n < 100 ? '4' : '5');
        // A mark that is drawn from its count (a strip of figures) takes the count as a style variable.
        if (p.el.style.getPropertyValue('--n') !== '') p.el.style.setProperty('--n', n);
        p.n = n; p.on = on;
      }
      if (p.bars) { var top = tops.get(p.bars); p.el.style.setProperty('--share', top ? (n / top).toFixed(3) : '0'); }
    });
    // A grid's All column and its totals count against every filter but the grid's own two keys,
    // so that pressing one cell leaves the row's All and the column's total as they were.
    function countBut(k1, k2, key, value) {
      var n = 0;
      pool.forEach(function (item) {
        if (!item.failed) return;
        for (var i = 0; i < item.failed.length; i++) if (item.failed[i] !== k1 && item.failed[i] !== k2) return;
        if (item.facets[key].indexOf(value) !== -1) n++;
      });
      return n;
    }
    function setText(el, n) { var t = n.toLocaleString('en-US'); if (el && el.textContent !== t) el.textContent = t; }
    function stepOf(n) { return n === 0 ? '0' : n < 3 ? '1' : n < 10 ? '2' : n < 30 ? '3' : n < 100 ? '4' : '5'; }
    view.querySelectorAll('table.grid').forEach(function (table) {
      var rowKey = table.getAttribute('data-row-key'), colKey = table.getAttribute('data-col-key'), mixed = table.hasAttribute('data-col-sum');
      var grand = 0;
      table.querySelectorAll('tbody tr').forEach(function (tr) {
        var cells = tr.querySelectorAll('td.cell button');
        var all = tr.querySelector('[data-grid-all]');
        if (all) {
          var first = cells[0] ? pairOf(cells[0]) : null;
          var n = first ? countBut(first.k1, first.k2, first.k1, first.v1) : ((facetCounts[rowKey] && facetCounts[rowKey][all.dataset.value]) || 0);
          setText(all.querySelector('[data-n]'), n); all.classList.toggle('zero', n === 0 && !all.classList.contains('on')); all.disabled = n === 0 && !all.classList.contains('on');
          grand += n;
        }
        var rowSum = tr.querySelector('[data-row-sum]');
        if (rowSum) {
          var sum = 0;
          cells.forEach(function (cell) { var k = cell.dataset.facet, v = cell.dataset.value, c = (facetCounts[k] && facetCounts[k][v]) || 0; sum += c; if (!cell.hasAttribute('data-no-step')) cell.setAttribute('data-step', stepOf(c)); });
          setText(rowSum, sum); grand += sum;
        }
      });
      table.querySelectorAll('[data-col-total]').forEach(function (cell, i) {
        var n = 0;
        if (mixed) {
          table.querySelectorAll('tbody tr').forEach(function (tr) { var b = tr.querySelectorAll('td.cell button')[i]; if (b) n += parseInt((b.querySelector('[data-n]') || b).textContent.replace(/,/g, ''), 10) || 0; });
        } else {
          n = countBut(rowKey, colKey, colKey, cell.getAttribute('data-col-total'));
        }
        setText(cell, n);
      });
      var total = table.querySelector('[data-grid-total]');
      if (total) setText(total, grand);
    });
    // Stacks: each lane's length is its total against the largest lane, each band its share of the lane.
    view.querySelectorAll('[data-stack]').forEach(function (stack) {
      var lanes = Array.prototype.slice.call(stack.querySelectorAll('[data-stack-lane]')), totals = [], top = 0;
      lanes.forEach(function (lane) {
        var sum = 0;
        lane.querySelectorAll('.stack-seg').forEach(function (seg) { sum += parseInt((seg.querySelector('[data-n]') || seg).textContent.replace(/,/g, ''), 10) || 0; });
        totals.push(sum); if (sum > top) top = sum;
      });
      lanes.forEach(function (lane, i) {
        lane.style.setProperty('--lane', top ? (totals[i] / top).toFixed(3) : '0');
        lane.querySelectorAll('.stack-seg').forEach(function (seg) { var n = parseInt((seg.querySelector('[data-n]') || seg).textContent.replace(/,/g, ''), 10) || 0; seg.style.setProperty('--seg', totals[i] ? (n / totals[i]).toFixed(4) : '0'); seg.classList.toggle('zero', n === 0); });
        var t = lane.querySelector('[data-stack-total]'); if (t) setText(t, totals[i]);
      });
    });
    // Proportions: one bar or column whose bands are shares of the whole.
    view.querySelectorAll('[data-proportion]').forEach(function (bar) {
      var segs = bar.querySelectorAll('.proportion-seg'), sum = 0;
      segs.forEach(function (seg) { sum += (facetCounts[seg.dataset.facet] && facetCounts[seg.dataset.facet][seg.dataset.value]) || 0; });
      segs.forEach(function (seg) { var n = (facetCounts[seg.dataset.facet] && facetCounts[seg.dataset.facet][seg.dataset.value]) || 0; seg.style.setProperty('--seg', sum ? (n / sum).toFixed(4) : '0'); seg.classList.toggle('zero', n === 0); });
    });
    // On phones the hidden columns of the Countries table read as a grey line under the name.
    view.querySelectorAll('[data-mirror]').forEach(function (m) {
      var row = m.closest('tr'), which = m.getAttribute('data-mirror');
      var cell = which === 'made' ? row.querySelector('[data-facet="made"] [data-n]') : row.querySelector('[data-pair$="' + (which === 'independent' ? 'independent:yes' : 'origin:home') + '"] [data-n]');
      if (cell && m.textContent !== cell.textContent) m.textContent = cell.textContent;
    });
  }
  // One mark per benefit, drawn once from the data the view carries; shapes come from a symbol
  // sheet (Amicus) or are plain dots (Viator), and each mark opens its benefit.
  function buildMarks(box, drawn, dots) {
    var data = [];
    try { data = JSON.parse(box.querySelector('[data-pins-data]').textContent); } catch (e) { data = []; }
    var layer = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    layer.setAttribute('class', 'pins-layer');
    data.forEach(function (p) {
      var a = document.createElementNS('http://www.w3.org/2000/svg', 'a');
      a.setAttribute('href', 'benefit/' + p.id + '.html');
      a.setAttribute('class', 'pin pin-' + p.side);
      a.setAttribute('data-pin-id', p.id);
      a.setAttribute('transform', 'translate(' + p.x + ' ' + p.y + ')');
      var hit = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
      hit.setAttribute('r', '8'); hit.setAttribute('class', 'pin-hit');
      var title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
      title.textContent = p.title + ' (' + p.place + ')';
      // A mark's name is its benefit and place, for readers that do not take it from the title.
      a.setAttribute('aria-label', title.textContent);
      a.appendChild(title); a.appendChild(hit);
      if (dots) {
        var dot = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        dot.setAttribute('r', '3.2'); dot.setAttribute('class', 'mark-dot');
        a.appendChild(dot);
      } else {
        var use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
        use.setAttribute('href', '#pin-' + p.side); use.setAttribute('x', '-7'); use.setAttribute('y', '-7'); use.setAttribute('width', '14'); use.setAttribute('height', '14');
        a.appendChild(use);
      }
      layer.appendChild(a);
    });
    drawn.appendChild(layer);
    return layer;
  }
  function paintMarks(box, canvas, matched, visible) {
    var layer = canvas.querySelector('.pins-layer');
    if (!layer) return;
    layer.classList.toggle('hidden', !visible);
    var on = Object.create(null), perSide = Object.create(null);
    matched.forEach(function (item) { on[item.id] = true; });
    layer.querySelectorAll('[data-pin-id]').forEach(function (pin) {
      var shown = visible && !!on[pin.getAttribute('data-pin-id')];
      pin.classList.toggle('off', !shown);
      pin.setAttribute('tabindex', shown ? '0' : '-1');
      if (shown) { var side = pin.getAttribute('class').replace(/.*pin-(\w+).*/, '$1'); perSide[side] = (perSide[side] || 0) + 1; }
    });
    box.querySelectorAll('[data-side-n]').forEach(function (kn) { var t = '(' + (perSide[kn.getAttribute('data-side-n')] || 0) + ')'; if (kn.textContent !== t) kn.textContent = t; });
  }
  function paintPins(box, matched) {
    var canvas = box.querySelector('[data-mode-map-canvas]');
    if (!canvas.firstChild) {
      if (box.dataset.loading) return;
      box.dataset.loading = '1';
      loadMap(box).then(function (svg) {
        canvas.innerHTML = svg;
        var drawn = canvas.querySelector('svg');
        drawn.setAttribute('focusable', 'false');
        drawn.querySelectorAll('[data-country]').forEach(function (shape) { shape.removeAttribute('data-step'); });
        buildMarks(box, drawn, false);
        apply();
      }).catch(function () { delete box.dataset.loading; });
      return;
    }
    paintMarks(box, canvas, matched, true);
  }
  // Obelus's band: one column for each benefit of the Mode, in the list's order, and one line
  // for each fact. A fact that the sources give is a filled square, and one that they leave
  // out is a hole. The benefits outside the current list fade.
  var bandState = null;
  function paintBand(canvas, matched, pool) {
    if (matched) bandState = { matched: matched, pool: pool };
    if (!bandState) return;
    var keys = (canvas.getAttribute('data-gap-band') || '').split(' ');
    var box = canvas.getBoundingClientRect();
    if (!box.width || !box.height) return;
    var ratio = window.devicePixelRatio || 1, w = Math.round(box.width * ratio), h = Math.round(box.height * ratio);
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
    var pen = canvas.getContext('2d');
    if (!pen) return;
    pen.clearRect(0, 0, w, h);
    var on = {};
    bandState.matched.forEach(function (item) { on[item.id] = true; });
    var n = bandState.pool.length || 1, cw = w / n, rh = h / keys.length, gap = Math.max(1, Math.round(3 * ratio));
    pen.fillStyle = window.getComputedStyle(canvas).color;
    bandState.pool.forEach(function (item, i) {
      var holes = (item.facets && item.facets.gap) || [];
      pen.globalAlpha = on[item.id] ? 1 : 0.14;
      for (var r = 0; r < keys.length; r++) {
        if (holes.indexOf(keys[r]) === -1) pen.fillRect(i * cw, r * rh + gap / 2, cw > 3 * ratio ? cw - ratio : cw, rh - gap);
      }
    });
    pen.globalAlpha = 1;
  }
  window.addEventListener('resize', function () { var band = document.querySelector('.mode-view:not([hidden]) [data-gap-band]'); if (band && band.offsetParent) paintBand(band); });
  function paintModeView(matched, pool, facetCounts) {
    var view = currentView();
    if (!view) return;
    var hidden = document.documentElement.hasAttribute('data-widget-off');
    var toggle = view.querySelector('[data-widget-toggle]');
    if (toggle) toggle.setAttribute('aria-expanded', String(!hidden));
    if (hidden) return;
    view.querySelectorAll('.mode-bars').forEach(function (bars) {
      var list = bars.querySelectorAll('.mode-bar[data-facet], .level[data-facet], [data-share-bar][data-facet]'), top = 0, counts = [];
      list.forEach(function (bar) {
        var n = (facetCounts[bar.dataset.facet] && facetCounts[bar.dataset.facet][bar.dataset.value]) || 0;
        counts.push(n); if (n > top) top = n;
      });
      list.forEach(function (bar, i) { bar.style.setProperty('--share', top ? (counts[i] / top).toFixed(3) : '0'); });
    });
    paintPairs(view, pool, facetCounts);
    if (view.querySelector('[data-slopes]')) paintSlopes();
    var strips = view.querySelectorAll('[data-mode-strip]');
    if (strips.length) {
      var on = {};
      matched.forEach(function (item) { on[item.id] = true; });
      strips.forEach(function (strip) {
        strip.querySelectorAll('[data-strip-id]').forEach(function (dot) { dot.classList.toggle('off', !on[dot.getAttribute('data-strip-id')]); });
      });
    }
    var band = view.querySelector('[data-gap-band]');
    if (band) paintBand(band, matched, pool);
    var box = view.querySelector('[data-mode-map]');
    if (box) paintMap(box, matched, pool, view);
    var pins = view.querySelector('[data-mode-pins]');
    if (pins) paintPins(pins, matched);
  }
  function storedChoice(key, mode) { try { return (JSON.parse(localStorage.getItem(key) || '{}') || {})[mode] || ''; } catch (e) { return ''; } }
  function storeChoice(key, mode, value) { try { var all = JSON.parse(localStorage.getItem(key) || '{}') || {}; all[mode] = value; localStorage.setItem(key, JSON.stringify(all)); } catch (e) {} }
  function setMeasure(box, measure, remember) {
    box.dataset.measure = measure;
    box.querySelectorAll('[data-map-measure]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-map-measure') === measure)); });
    var view = box.closest('.mode-view');
    var table = view && view.querySelector('[data-mode-table]'), list = view && view.querySelector('[data-mode-routes]');
    if (table) table.hidden = measure === 'routes';
    if (list) list.hidden = measure !== 'routes';
    if (remember) storeChoice('aibd-map-measure', document.documentElement.getAttribute('data-mode') || '', measure);
  }
  function setFold(holder, open, remember) {
    holder.toggleAttribute('data-open', open);
    var button = holder.querySelector('[data-table-fold]');
    if (button) { button.setAttribute('aria-expanded', String(open)); button.textContent = button.getAttribute(open ? 'data-fold-open' : 'data-fold-closed'); }
    if (remember) storeChoice('aibd-table-open', (document.documentElement.getAttribute('data-mode') || '') + ':' + (holder.getAttribute('data-mode-table') || holder.getAttribute('data-mode-routes') || ''), open ? '1' : '');
  }
  (function () {
    var mode = document.documentElement.getAttribute('data-mode') || '';
    ex.querySelectorAll('[data-mode-map]').forEach(function (box) {
      var kept = storedChoice('aibd-map-measure', mode);
      if (kept && box.querySelector('[data-map-measure="' + kept + '"]')) setMeasure(box, kept, false);
    });
    ex.querySelectorAll('[data-mode-table], [data-mode-routes]').forEach(function (holder) {
      if (storedChoice('aibd-table-open', mode + ':' + (holder.getAttribute('data-mode-table') || holder.getAttribute('data-mode-routes') || ''))) setFold(holder, true, false);
    });
  })();
  ex.addEventListener('click', function (e) {
    var brief = e.target.closest('[data-brief-print]');
    if (brief) {
      // The brief prints the benefits now listed: title, who confirmed it, sector and date.
      document.documentElement.setAttribute('data-brief', '');
      var leave = function () { document.documentElement.removeAttribute('data-brief'); window.removeEventListener('afterprint', leave); };
      window.addEventListener('afterprint', leave);
      window.print();
      return;
    }
    var toggle = e.target.closest('[data-widget-toggle]');
    if (toggle) {
      var off = !document.documentElement.hasAttribute('data-widget-off');
      if (window.aibdChartOff) window.aibdChartOff(toggle.getAttribute('data-widget-toggle'), off);
      apply();
      return;
    }
    var measure = e.target.closest('[data-map-measure]');
    if (measure) { setMeasure(measure.closest('[data-mode-map]'), measure.getAttribute('data-map-measure'), true); apply(); return; }
    var fold = e.target.closest('[data-table-fold]');
    if (fold) { var holder = fold.closest('[data-mode-table], [data-mode-routes]'); setFold(holder, !holder.hasAttribute('data-open'), true); }
  });
  // Each chart, grid or table is one stop for Tab. Inside it the arrow keys move between the
  // buttons, Home and End reach the first and the last, and the last button used keeps the stop.
  function roving(group) {
    function stops() { return Array.prototype.filter.call(group.querySelectorAll('button, [data-pin-id]'), function (b) { return !b.disabled && !b.hidden && !b.closest('[hidden]') && !b.closest('[data-folded]:not([data-open] [data-folded])'); }); }
    function mark(current) { stops().forEach(function (b) { b.setAttribute('tabindex', b === current ? '0' : '-1'); }); }
    var all = stops();
    if (!all.length) return;
    mark(all[0]);
    group.addEventListener('focusin', function (e) { var b = e.target.closest('button, [data-pin-id]'); if (b && group.contains(b)) mark(b); });
    group.addEventListener('keydown', function (e) {
      var keys = ['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp', 'Home', 'End'];
      if (keys.indexOf(e.key) === -1) return;
      var b = e.target.closest('button, [data-pin-id]'); if (!b || !group.contains(b)) return;
      var list = stops(), i = list.indexOf(b), next = null;
      if (e.key === 'Home') next = list[0];
      else if (e.key === 'End') next = list[list.length - 1];
      else if (e.key === 'ArrowRight') next = list[Math.min(i + 1, list.length - 1)];
      else if (e.key === 'ArrowLeft') next = list[Math.max(i - 1, 0)];
      else {
        var cell = b.closest('td, th'), row = b.closest('tr');
        if (cell && row) {
          var rows = Array.prototype.filter.call(row.closest('table').querySelectorAll('tr'), function (r) { return !r.hidden && !r.closest('[hidden]') && (!r.hasAttribute('data-folded') || r.closest('[data-open]')); });
          var r = rows.indexOf(row) + (e.key === 'ArrowDown' ? 1 : -1);
          while (r >= 0 && r < rows.length) {
            var target = rows[r].cells[cell.cellIndex] && rows[r].cells[cell.cellIndex].querySelector('button:not([disabled])');
            if (target) { next = target; break; }
            r += e.key === 'ArrowDown' ? 1 : -1;
          }
        } else next = list[e.key === 'ArrowDown' ? Math.min(i + 1, list.length - 1) : Math.max(i - 1, 0)];
      }
      if (next && next !== b) { e.preventDefault(); mark(next); next.focus(); }
    });
  }
  ex.querySelectorAll('.mode-chart, .mode-grid, .mode-table, .mode-strip').forEach(roving);
  // Enter and Space press a country or a route on the map, as they press a button.
  ex.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    var t = e.target;
    if (!(t instanceof SVGElement) || !(t.hasAttribute('data-facet') || t.hasAttribute('data-pair'))) return;
    e.preventDefault();
    t.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  });

  // Start: read the address, then fetch every benefit's filter values and rows.
  readFilters(initialAddress);
  // An old address that named a reading role opens the Mode that took its place.
  var oldRole = initialAddress.get('role');
  if (oldRole && READERS[oldRole] && !document.documentElement.getAttribute('data-mode') && window.aibdMode) window.aibdMode(READERS[oldRole]);
  readSort(initialAddress);
  applyTools();
  if (q && q.value.trim()) { startSearch(); runSearch(q.value.trim()); }
  var failedNote = function () {
    var note = document.createElement('p'); note.className = 'note';
    note.innerHTML = 'The tools of this page could not load. <a href="all-benefits.html">Read all benefits</a> on one page.';
    ex.querySelector('.explorer-canvas').prepend(note);
  };
  // A page opened in a Mode loads only that Mode's benefits; the full list follows
  // only when the reader turns to another Mode or none.
  var parts = JSON.parse(ex.dataset.browseModes || '{}');
  var partMode = document.documentElement.getAttribute('data-mode') || '';
  var first = parts[partMode] && (initialAddress.get('open') || '') !== 'random' ? 'browse-' + partMode + '.json?v=' + parts[partMode] : ex.dataset.browse;
  if (first === ex.dataset.browse) partMode = '';
  var wholeLoading = null;
  function take(data) {
    var keys = data.keys;
    data.rows.forEach(function (values, at) {
      var row = Object.create(null);
      keys.forEach(function (key, i) { row[key] = values[i]; });
      if (byId[row.id]) return;
      var facets = Object.create(null);
      KEYS.forEach(function (key) {
        facets[key] = Array.from(new Set(String(row[key] == null ? '' : row[key]).split('|')));
        facets[key].forEach(function (value) { baseCounts[key][value] = (baseCounts[key][value] || 0) + 1; });
      });
      var item = { id: row.id, data: row, facets: facets, rank: data.ranks ? data.ranks[at] : at, html: data.html[at], el: initialRows[row.id] || null };
      items.push(item); byId[item.id] = item;
    });
  }
  function getJSON(url, early) {
    return (early || fetch(url)).then(function (response) { if (!response.ok) throw new Error('Browse data failed'); return response.json(); });
  }
  // Called before each repaint: with only one Mode's benefits loaded, any other view waits for the rest.
  wantWhole = function () {
    if (!partMode || document.documentElement.getAttribute('data-mode') === partMode) return false;
    if (!wholeLoading) {
      ex.classList.add('awaiting');
      wholeLoading = getJSON(ex.dataset.browse).then(function (data) {
        take(data); partMode = ''; if (sortExplicit) sortItems(); else defaultSort(); apply();
      }).catch(function () { ex.classList.remove('awaiting'); failedNote(); });
    }
    return true;
  };
  // The page head started this download; take it over rather than start a second one.
  var early = window.AIBDBrowse && window.AIBDBrowse.url === first ? window.AIBDBrowse.response : null;
  if (window.AIBDBrowse) window.AIBDBrowse = null;
  getJSON(first, early).then(function (data) {
    take(data);
    if ((initialAddress.get('open') || '') === 'random' && items.length) { window.location.replace('benefit/' + items[Math.floor(Math.random() * items.length)].id + '.html'); return; }
    KEYS.forEach(function (key) {
      Object.keys(active[key] || {}).forEach(function (value) {
        if (baseCounts[key][value]) return;
        var match = Object.keys(baseCounts[key]).filter(function (known) { return known.toLowerCase() === value.toLowerCase(); })[0];
        if (match) { delete active[key][value]; active[key][match] = true; }
      });
    });
    sortItems();
    ready = true;
    if (!wantWhole()) apply();
    ex.setAttribute('data-ready', '');
    if (window.location.search.length > 1 && !(history.state && history.state.aibdExplorer) && openTool) {
      var panel = ex.querySelector('[data-tool-panel="' + openTool + '"]');
      if (panel) window.requestAnimationFrame(function () {
        panel.scrollIntoView({ block: 'start' });
        // A link to the downloads brings the keyboard to their heading.
        var heading = openTool === 'data' && panel.querySelector('h2[tabindex="-1"]');
        if (heading && (!document.activeElement || document.activeElement === document.body)) heading.focus({ preventScroll: true });
      });
    }
  }).catch(function () { ex.classList.remove('awaiting'); failedNote(); });
})();

// Table: click a column head to sort; click again to reverse.
(function () {
  var table = document.querySelector('table.records');
  if (!table) return;
  var heads = Array.prototype.slice.call(table.querySelectorAll('th[data-sort]'));
  heads.forEach(function (th, idx) {
    th.setAttribute('role', 'button'); th.tabIndex = 0;
    var col = Array.prototype.indexOf.call(th.parentNode.children, th);
    function go() {
      var dir = th.getAttribute('aria-sort') === 'ascending' ? 'descending' : 'ascending';
      heads.forEach(function (h) { h.removeAttribute('aria-sort'); });
      th.setAttribute('aria-sort', dir);
      var body = table.tBodies[0];
      var rows = Array.prototype.slice.call(body.rows);
      function key(row) { var c = row.cells[col]; var v = c.dataset.sort !== undefined ? c.dataset.sort : c.textContent.trim(); var n = parseFloat(v); return isNaN(n) || !/^-?[\d.]+$/.test(v) ? v.toLowerCase() : n; }
      rows.sort(function (a, b) { var x = key(a), y = key(b); if (typeof x === 'number' && typeof y === 'number') return x - y; return String(x).localeCompare(String(y)); });
      if (dir === 'descending') rows.reverse();
      rows.forEach(function (r) { body.appendChild(r); });
    }
    th.addEventListener('click', go);
    th.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
  });
})();

// A row's globe: a press opens the list of its countries, and a press elsewhere closes it.
document.addEventListener('click', function (e) {
  var hit = e.target.closest ? e.target.closest('[data-countries]') : null;
  document.querySelectorAll('[data-countries].open').forEach(function (el) {
    if (el !== hit) { el.classList.remove('open'); el.querySelector('.countries-toggle').setAttribute('aria-expanded', 'false'); }
  });
  if (!hit || !e.target.closest('.countries-toggle')) return;
  var open = !hit.classList.contains('open');
  hit.classList.toggle('open', open);
  hit.querySelector('.countries-toggle').setAttribute('aria-expanded', String(open));
});

// The logo's name can be selected with a drag and copied. A link's text does not take a
// selection from a drag, so the link gives up its address while the mouse button is down;
// a plain click still follows it.
(function () {
  var link = document.querySelector('a.wordmark, a.wordmark-home');
  if (!link || !link.querySelector('.wordmark-text')) return;
  var address = null;
  link.addEventListener('pointerdown', function (event) {
    if (event.pointerType !== 'mouse' || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    address = link.getAttribute('href');
    link.removeAttribute('href');
  });
  var release = function (follow) {
    if (address === null) return;
    var go = address;
    address = null;
    setTimeout(function () {
      link.setAttribute('href', go);
      if (follow && !String(window.getSelection())) window.location.href = go;
    }, 0);
  };
  window.addEventListener('pointerup', function () { release(true); });
  window.addEventListener('pointercancel', function () { release(false); });
})();

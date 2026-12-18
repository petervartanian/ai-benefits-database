document.addEventListener('DOMContentLoaded', () => {
  const article = document.querySelector('.about');
  const list = article.querySelector('.about-claims');
  const notes = [...article.querySelectorAll('.about-note')];
  const wideScreen = window.matchMedia('(min-width: 1000px)');
  const printMedia = window.matchMedia('print');
  const expandedNotes = new Set();
  const buttonFor = (note) => article.querySelector(`.about-note-toggle[aria-controls="${note.id}"]`);
  const linkFor = (note) => article.querySelector(`.about-note-link[href="#${note.id}"]`);
  let positionFrame;
  const leaderSvg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  leaderSvg.classList.add('about-note-leaders');
  leaderSvg.setAttribute('aria-hidden', 'true');
  leaderSvg.setAttribute('focusable', 'false');
  const leaderPaths = new Map(notes.map((note) => {
    const path = document.createElementNS(leaderSvg.namespaceURI, 'path');
    path.dataset.note = note.id;
    leaderSvg.append(path);
    return [note, path];
  }));
  article.prepend(leaderSvg);
  const outlinePaths = new Map(notes.map((note) => {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.classList.add('about-note-outline');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    const path = document.createElementNS(svg.namespaceURI, 'path');
    svg.append(path);
    note.prepend(svg);
    return [note, path];
  }));
  const sculptNote = (note) => {
    const w = note.clientWidth;
    const h = note.clientHeight;
    const path = outlinePaths.get(note);
    path.parentElement.setAttribute('viewBox', `0 0 ${w} ${h}`);
    if (wideScreen.matches) {
      const y = parseFloat(note.style.getPropertyValue('--about-note-leader-top'));
      path.setAttribute('d', `M -8 ${y} C -3 ${y - 2} 0 ${y - 5} 0 ${y - 12} C 0 4 5 -1 18 0 C ${w * 0.45} -5 ${w - 20} -6 ${w - 5} 8 C ${w + 12} 25 ${w + 4} ${h * 0.45} ${w + 5} ${h - 22} C ${w + 6} ${h + 4} ${w - 20} ${h + 3} ${w - 44} ${h + 3} C 70 ${h + 5} 10 ${h + 4} 2 ${h - 10} C -5 ${h - 28} -3 ${y + 20} 0 ${y + 12} C 0 ${y + 5} -3 ${y + 2} -8 ${y} Z`);
    } else {
      const x = parseFloat(note.style.getPropertyValue('--about-note-inline-x'));
      path.setAttribute('d', `M ${x} -8 C ${x + 2} -3 ${x + 5} 0 ${x + 12} 0 C ${w - 22} -4 ${w + 5} 0 ${w + 6} 20 C ${w + 12} ${h * 0.45} ${w + 4} ${h - 8} ${w - 10} ${h - 2} C ${w * 0.65} ${h + 5} 25 ${h + 5} 8 ${h - 3} C -5 ${h - 13} -4 35 0 14 C 2 -3 18 -3 ${x - 12} 0 C ${x - 5} 0 ${x - 2} -3 ${x} -8 Z`);
    }
  };

  const positionNotes = () => {
    if (printMedia.matches) return;
    if (!wideScreen.matches) {
      notes.filter((note) => !note.hidden).forEach((note) => {
        const reference = buttonFor(note).getBoundingClientRect();
        const box = note.getBoundingClientRect();
        note.style.setProperty('--about-note-inline-x', `${Math.max(20, Math.min(box.width - 28, reference.left + reference.width / 2 - box.left - 1))}px`);
        note.style.setProperty('--about-note-stem-height', `${Math.max(0, box.top - reference.bottom - 12)}px`);
        sculptNote(note);
      });
      article.dataset.noteShapes = 'sculpted';
      return;
    }
    list.style.removeProperty('--about-note-overflow');
    const listBox = list.getBoundingClientRect();
    const articleBox = article.getBoundingClientRect();
    let nextTop = 0;
    let lastBottom = 0;
    notes.forEach((note) => {
      const reference = linkFor(note).getBoundingClientRect();
      const marker = note.querySelector('.about-note-marker').getBoundingClientRect();
      const markerOffset = marker.top + marker.height / 2 - note.getBoundingClientRect().top;
      const target = Math.round(reference.top + reference.height / 2 - markerOffset - listBox.top);
      const top = Math.max(target, nextTop);
      note.style.top = `${top}px`;
      const markerBox = linkFor(note).getBoundingClientRect();
      const noteBox = note.getBoundingClientRect();
      const leaderGap = parseFloat(getComputedStyle(document.documentElement).fontSize) / 2;
      const noteMarker = note.querySelector('.about-note-marker').getBoundingClientRect();
      const noteStyle = getComputedStyle(note);
      const borderLeft = parseFloat(noteStyle.borderLeftWidth);
      const borderTop = parseFloat(noteStyle.borderTopWidth);
      const localTipY = noteMarker.top + noteMarker.height / 2 - noteBox.top - borderTop;
      note.style.setProperty('--about-note-leader-top', `${localTipY}px`);
      sculptNote(note);
      const startX = markerBox.right + leaderGap - articleBox.left;
      const startY = markerBox.top + markerBox.height / 2 - articleBox.top;
      const bendX = Math.max(startX, listBox.right + leaderGap - articleBox.left);
      const endX = noteBox.left + borderLeft - 8 - articleBox.left;
      const endY = noteBox.top + borderTop + localTipY - articleBox.top;
      const bend = Math.max(0, (endX - bendX) / 2);
      leaderPaths.get(note).setAttribute('d', `M ${startX} ${startY} H ${bendX} C ${bendX + bend} ${startY} ${endX - bend} ${endY} ${endX} ${endY}`);
      lastBottom = top + noteBox.height;
      nextTop = lastBottom + 14;
    });
    const contentHeight = list.getBoundingClientRect().height;
    list.style.setProperty('--about-note-overflow', `${Math.max(0, Math.ceil(lastBottom - contentHeight))}px`);
    article.dataset.noteShapes = 'sculpted';
  };
  const queuePosition = () => {
    cancelAnimationFrame(positionFrame);
    positionFrame = requestAnimationFrame(positionNotes);
  };
  const syncNote = (note) => {
    const expanded = expandedNotes.has(note.id);
    const button = buttonFor(note);
    note.hidden = !wideScreen.matches && !expanded;
    // The toggle keeps one name, the note's own; aria-expanded tells whether the note is open.
    button.setAttribute('aria-expanded', String(expanded));
    queuePosition();
  };
  const syncLayout = () => {
    const active = document.activeElement;
    article.dataset.noteLayout = wideScreen.matches ? 'margin' : 'inline';
    list.style.removeProperty('--about-note-overflow');
    notes.forEach((note) => {
      const button = buttonFor(note);
      const link = linkFor(note);
      note.style.removeProperty('top');
      note.style.removeProperty('--about-note-leader-width');
      note.style.removeProperty('--about-note-leader-top');
      note.style.removeProperty('--about-note-inline-x');
      note.style.removeProperty('--about-note-stem-height');
      note.closest('li').style.removeProperty('--about-note-clearance');
      if (!wideScreen.matches && note.contains(active)) expandedNotes.add(note.id);
      syncNote(note);
      if (wideScreen.matches && active === button) link.focus({ preventScroll: true });
      if (!wideScreen.matches && active === link) button.focus({ preventScroll: true });
    });
    queuePosition();
  };
  notes.forEach((note) => {
    const button = buttonFor(note);
    button.addEventListener('click', () => {
      if (expandedNotes.has(note.id)) expandedNotes.delete(note.id);
      else expandedNotes.add(note.id);
      syncNote(note);
    });
    note.addEventListener('keydown', (event) => {
      if (event.key !== 'Escape' || wideScreen.matches) return;
      event.preventDefault();
      expandedNotes.delete(note.id);
      syncNote(note);
      button.focus({ preventScroll: true });
    });
  });
  const openLinkedNote = () => {
    const note = notes.find((item) => `#${item.id}` === window.location.hash);
    if (!note) return;
    expandedNotes.add(note.id);
    syncNote(note);
    queuePosition();
    requestAnimationFrame(() => {
      note.scrollIntoView({ block: 'nearest' });
      note.focus({ preventScroll: true });
    });
  };
  wideScreen.addEventListener('change', syncLayout);
  printMedia.addEventListener('change', queuePosition);
  window.addEventListener('afterprint', queuePosition);
  window.addEventListener('resize', queuePosition, { passive: true });
  window.addEventListener('hashchange', openLinkedNote);
  if ('ResizeObserver' in window) {
    const observer = new ResizeObserver(queuePosition);
    article.querySelectorAll('.about-claim, .about-note-body').forEach((item) => observer.observe(item));
  }
  document.fonts.ready.then(queuePosition);
  syncLayout();
  openLinkedNote();
});

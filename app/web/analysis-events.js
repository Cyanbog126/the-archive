function toggleAnaYear(year, shiftKey = false) {
  const f = anaState();
  if (!Number.isInteger(year) || year <= 0) return;
  if (shiftKey && f.yearMin != null && f.yearMax != null) {
    f.yearMin = Math.min(f.yearMin, year);
    f.yearMax = Math.max(f.yearMax, year);
  } else if (f.yearMin == null || f.yearMax == null) {
    f.yearMin = f.yearMax = year;
  } else if (f.yearMin === f.yearMax) {
    if (f.yearMin === year) { f.yearMin = f.yearMax = null; }
    else { const a = f.yearMin; f.yearMin = Math.min(a, year); f.yearMax = Math.max(a, year); }
  } else {
    f.yearMin = f.yearMax = year;
  }
  render();
}
function clearAnaFilters() {
  const f = anaState();
  f.yearMin = f.yearMax = null;
  f.maker = f.label = f.series = f.director = null;
  f.actresses.clear();
  f.tags.clear();
  f.runtime = f.added = f.sub = f.watch = null;
  f.tagFilter = '';
  if (state.q) clearSearch();
}
function jumpAnalysisToLibrary() {
  const f = anaState();
  state.libSub = f.sub || null;
  state.libWatch = f.watch || null;
  state.libMaker = f.maker || null;
  state.libLabel = f.label || null;
  state.libSeries = f.series || null;
  state.libDirector = f.director || null;
  state.libTags = new Set(f.tags);
  state.libYearMin = f.yearMin != null && f.yearMax != null ? f.yearMin : null;
  state.libYearMax = f.yearMin != null && f.yearMax != null ? f.yearMax : null;
  state.libRuntime = Array.isArray(f.runtime) ? [...f.runtime] : null;
  state.libAdded = f.added || null;
  state.libTagDrawer = false;
  libPickActs([...f.actresses]);
  state.tab = 'library';
  try { localStorage.setItem('shelf-tab', 'library'); } catch (err) {}
  render(0);
  window.scrollTo(0, 0);
}

let anaYearDrag = null, anaSuppressYearClick = false;
function anaClick(e) {
  if (state.tab !== 'analysis') return false;
  const f = anaState();
  const jump = e.target.closest('[data-ana-jump]');
  if (jump) { if (!jump.disabled) jumpAnalysisToLibrary(); return true; }
  const clear = e.target.closest('[data-ana-clear]');
  if (clear) { clearAnaFilters(); render(); return true; }
  const rm = e.target.closest('[data-ana-rm]');
  if (rm) {
    const k = rm.dataset.anaRm, val = rm.dataset.anaRmVal;
    if (k === 'year') { f.yearMin = f.yearMax = null; }
    else if (k === 'maker') f.maker = null;
    else if (k === 'label') f.label = null;
    else if (k === 'series') f.series = null;
    else if (k === 'director') f.director = null;
    else if (k === 'actress') f.actresses.delete(val);
    else if (k === 'tag') f.tags.delete(val);
    else if (k === 'runtime') f.runtime = null;
    else if (k === 'added') f.added = null;
    else if (k === 'sub') f.sub = null;
    else if (k === 'watch') f.watch = null;
    else if (k === 'q') {
      const qEl = document.getElementById('q');
      if (qEl) qEl.value = '';
      searchFor(''); return true;
    }
    render(); return true;
  }
  const yr = e.target.closest('[data-ana-year]');
  if (yr) {
    if (anaSuppressYearClick) { anaSuppressYearClick = false; return true; }
    toggleAnaYear(Number(yr.dataset.anaYear), !!e.shiftKey);
    return true;
  }
  const myCell = e.target.closest('[data-ana-my-maker]');
  if (myCell) {
    const m = myCell.dataset.anaMyMaker, y = Number(myCell.dataset.anaMyYear);
    if (f.maker === m && f.yearMin === y && f.yearMax === y) {
      f.maker = null; f.yearMin = f.yearMax = null;
    } else {
      f.maker = m; f.yearMin = f.yearMax = y;
    }
    render(); return true;
  }
  const pair = e.target.closest('[data-ana-pair-a]');
  if (pair) {
    const a = pair.dataset.anaPairA, b = pair.dataset.anaPairB;
    if (f.actresses.has(a) && f.actresses.has(b)) { f.actresses.delete(a); f.actresses.delete(b); }
    else { f.actresses.add(a); f.actresses.add(b); }
    render(); return true;
  }
  const maker = e.target.closest('[data-ana-maker]');
  if (maker) { f.maker = f.maker === maker.dataset.anaMaker ? null : maker.dataset.anaMaker; render(); return true; }
  const act = e.target.closest('[data-ana-actress]');
  if (act) {
    const a = act.dataset.anaActress;
    if (f.actresses.has(a)) f.actresses.delete(a); else f.actresses.add(a);
    render(); return true;
  }
  const tag = e.target.closest('[data-ana-tag]');
  if (tag) {
    const g = tag.dataset.anaTag;
    if (f.tags.has(g)) f.tags.delete(g); else f.tags.add(g);
    render(); return true;
  }
  const dir = e.target.closest('[data-ana-director]');
  if (dir) { f.director = f.director === dir.dataset.anaDirector ? null : dir.dataset.anaDirector; render(); return true; }
  const lbl = e.target.closest('[data-ana-label]');
  if (lbl) { f.label = f.label === lbl.dataset.anaLabel ? null : lbl.dataset.anaLabel; render(); return true; }
  const rt = e.target.closest('[data-ana-runtime]');
  if (rt) {
    if (rt.disabled) return true;
    const b = ANA_RT_BINS.find(x => x.id === rt.dataset.anaRuntime);
    if (b) {
      const same = Array.isArray(f.runtime) && f.runtime[0] === b.min && f.runtime[1] === b.max;
      f.runtime = same ? null : [b.min, b.max];
      render();
    }
    return true;
  }
  const added = e.target.closest('[data-ana-added]');
  if (added) { f.added = f.added === added.dataset.anaAdded ? null : added.dataset.anaAdded; render(); return true; }
  const addedMode = e.target.closest('[data-ana-added-mode]');
  if (addedMode) { f.addedMode = addedMode.dataset.anaAddedMode === 'day' ? 'day' : 'month'; render(); return true; }
  const sub = e.target.closest('[data-ana-sub]');
  if (sub) { if (!sub.disabled) { f.sub = f.sub === sub.dataset.anaSub ? null : sub.dataset.anaSub; render(); } return true; }
  const watch = e.target.closest('[data-ana-watch]');
  if (watch) { if (!watch.disabled) { f.watch = f.watch === watch.dataset.anaWatch ? null : watch.dataset.anaWatch; render(); } return true; }
  const uwSort = e.target.closest('[data-ana-unwatched-sort]');
  if (uwSort) { f.unwatchedSort = uwSort.dataset.anaUnwatchedSort === 'rate' ? 'rate' : 'count'; render(); return true; }
  const rTab = e.target.closest('[data-ana-rating-tab]');
  if (rTab) { if (!rTab.disabled) { f.ratingTab = rTab.dataset.anaRatingTab; render(); } return true; }
  const exp = e.target.closest('[data-ana-expand]');
  if (exp) { const k = exp.dataset.anaExpand; f.expanded[k] = !f.expanded[k]; render(); return true; }
  return false;
}
function setupAnaYearDrag() {
  const host = document.getElementById('view');
  if (!host || typeof host.addEventListener !== 'function') return;
  const yearAtClientX = (box, clientX) => {
    const cols = [...box.querySelectorAll('[data-ana-year]')];
    if (!cols.length) return null;
    const rect = box.getBoundingClientRect();
    if (!rect || rect.width <= 0) return null;
    const frac = Math.max(0, Math.min(0.999999, (clientX - rect.left) / rect.width));
    const idx = Math.floor(frac * cols.length);
    return Number(cols[idx].dataset.anaYear) || null;
  };
  const paintPreview = (box, a, b) => {
    const lo = Math.min(a, b), hi = Math.max(a, b);
    for (const el of box.querySelectorAll('[data-ana-year]')) {
      const y = Number(el.dataset.anaYear);
      el.classList.toggle('preview', y >= lo && y <= hi);
    }
    const status = box.closest('.ana-card')?.querySelector('.ana-drag-status');
    if (status) status.textContent = lo === hi ? `選取年份：${lo}` : `拖曳區間：${lo}–${hi}（放開套用）`;
  };
  const clearPreview = box => {
    if (!box) return;
    for (const el of box.querySelectorAll('.preview')) el.classList.remove('preview');
    const status = box.closest('.ana-card')?.querySelector('.ana-drag-status');
    if (status) status.textContent = '';
  };
  host.addEventListener('pointerdown', e => {
    if (state.tab !== 'analysis') return;
    if (e.button != null && e.button !== 0) return;
    const col = e.target.closest?.('.ana-year-bars [data-ana-year]');
    if (!col) return;
    const box = col.closest('.ana-year-bars');
    if (!box) return;
    const y = Number(col.dataset.anaYear);
    if (!y) return;
    anaYearDrag = { start: y, cur: y, moved: false, box, pointerId: e.pointerId };
  });
  document.addEventListener('pointermove', e => {
    if (!anaYearDrag || (anaYearDrag.pointerId != null && e.pointerId != null && e.pointerId !== anaYearDrag.pointerId)) return;
    const y = yearAtClientX(anaYearDrag.box, e.clientX);
    if (!y) return;
    if (y !== anaYearDrag.cur) {
      anaYearDrag.moved = true;
      anaYearDrag.cur = y;
      paintPreview(anaYearDrag.box, anaYearDrag.start, anaYearDrag.cur);
    }
  });
  const finishDrag = cancel => {
    if (!anaYearDrag) return;
    const d = anaYearDrag;
    anaYearDrag = null;
    clearPreview(d.box);
    if (!cancel && d.moved) {
      const f = anaState();
      f.yearMin = Math.min(d.start, d.cur);
      f.yearMax = Math.max(d.start, d.cur);
      anaSuppressYearClick = true;
      setTimeout(() => { anaSuppressYearClick = false; }, 0);
      render();
    }
  };
  document.addEventListener('pointerup', () => finishDrag(false));
  document.addEventListener('pointercancel', () => finishDrag(true));
}
setupAnaYearDrag();
// </analysis>

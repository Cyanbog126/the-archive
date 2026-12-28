// code: a title, or her:NAME for the page of an actress (her.js). draw: drawn from the shelf of 片庫 (true) or from hers (her:NAME).
// places: how far down each open level was, by the length of the stack there. row: the codes of 片庫 as they stood when he opened a title there
const detailState = { open: false, code: null, sourceTab: 'library', stack: [], trigger: null, draw: false, places: [], row: null };
const lbState = { open: false, images: [], idx: 0, code: '', trigger: null };
let overlayDepth = 0, unwindPending = 0, unwindTimer = null;
function syncBodyScroll() {
  if (!document.body?.style) return;
  const locked = !!document.querySelector?.('.player') || detailState.open || lbState.open || !!editor?.box.open;
  document.body.style.overflow = locked ? 'hidden' : '';
}
function pushOverlayState(payload) {
  try {
    if (typeof history !== 'undefined' && typeof history.pushState === 'function') {
      overlayDepth++;
      history.pushState({ ...payload, depth: overlayDepth }, '');
    }
  } catch (e) {}
}
function unwindOverlayHistory(steps) {
  const n = Math.min(steps, overlayDepth);
  if (n <= 0) return;
  overlayDepth -= n;
  try {
    if (typeof history !== 'undefined' && typeof history.go === 'function') {
      unwindPending++;
      clearTimeout(unwindTimer);
      unwindTimer = setTimeout(() => { unwindPending = 0; }, 300);
      history.go(-n);
    }
  } catch (e) { unwindPending = Math.max(0, unwindPending - 1); }
}
function hideLightboxUI() {
  if (!lbState.open) return;
  const trig = lbState.trigger;
  lbState.open = false; lbState.images = []; lbState.idx = 0; lbState.code = ''; lbState.trigger = null;
  const el = document.getElementById('lightbox');
  if (el) { el.hidden = true; el.innerHTML = ''; }
  syncBodyScroll();
  if (trig && trig.isConnected !== false) trig.focus?.();
}
function hideDetailUI(fold = true) {
  if (lbState.open) hideLightboxUI();
  if (!detailState.open) return;
  cancelPlayPoll();  // whoever closes the title does not wait for its film any more
  const trig = detailState.trigger, putBack = fold ? foldJacket(detailState.code) : dropJacket;
  if (detailState.code) delete detailWatchMsg[detailState.code];
  detailState.open = false; detailState.code = null; detailState.stack = []; detailState.trigger = null; detailState.draw = false; detailState.places = []; detailState.row = null;
  const el = document.getElementById('detail-overlay');
  stripEnd();
  if (el) { el.hidden = true; el.innerHTML = ''; }
  syncBodyScroll();
  if (trig && trig.isConnected !== false) trig.focus?.();
  putBack();
}
const OPEN_SHEET = '.detail-sheet:not([aria-hidden])';  // the page he looks at. On the phone the titles beside it lie in the same overlay, hidden from readers (swipe.js)
function renderDetailOverlay(resetScroll = true) {
  const el = document.getElementById('detail-overlay');
  if (!el || !detailState.open || !detailState.code) return;
  const place = resetScroll ? null : sheetPlace(), pressable = () => [...el.querySelectorAll(`${OPEN_SHEET} :is(button, a)`)];
  const held = !resetScroll && el.contains?.(document.activeElement) ? pressable().indexOf(document.activeElement) : null;  // -1: the sheet itself
  const who = herOf(detailState.code);
  if (who) herAsk(who);
  const { code, sourceTab, stack, draw } = detailState;
  const html = who ? renderHer(who, stack) : renderDetailSheet(code, sourceTab, stack, draw, flipRow());
  if (!stripDraw(html)) el.innerHTML = html;  // swipe.js: on the phone the titles of 片庫 beside this one lie next to it
  el.hidden = false;
  stripAlign();
  if (place) putSheet(place);
  if (held !== null) (pressable()[held] || el.querySelector(OPEN_SHEET))?.focus?.({ preventScroll: true });
  syncBodyScroll();
}
// How far down he is in the open page, and how far along on her shelf
const sheetPlace = () => ({ sheet: document.querySelector(`${OPEN_SHEET} .detail-body`)?.scrollTop || 0, along: document.querySelector('.her-shelf')?.scrollLeft || 0 });
function putSheet(place, root = document) {
  const body = root.querySelector(`${OPEN_SHEET} .detail-body`), shelf = root.querySelector('.her-shelf');
  if (body && place?.sheet) body.scrollTop = place.sheet;
  if (shelf && place?.along) shelf.scrollLeft = place.along;
}
// The keyboard goes to the new page, or, on the way back, to what had led to the page he comes from
function focusSheet(from) {
  const host = document.getElementById('detail-overlay'), links = from ? [...host.querySelectorAll('[data-detail-code], [data-detail-similar], [data-detail-actress]')] : [];
  const link = links.find(({ dataset: d }) => (d.detailCode || d.detailSimilar || herKey(d.detailActress)) === from);
  if (link) link.focus({ preventScroll: true }); else host?.querySelector(OPEN_SHEET)?.focus?.({ preventScroll: true });
}
// The page he came from is a step back, not one more on top of it
function goDetail(code, opts) {
  if (detailState.stack.at(-2) === code) detailStepBack();
  else if (detailState.code !== code) openDetail(code, opts);
}
function openDetail(code, opts = {}) {
  if (!code) return;
  const host = document.getElementById('detail-overlay'), start = opts.flip ? null : jacketOf(opts.trigger), push = opts.pushHistory !== false && !opts.again;
  const { open: wasOpen, code: from, stack: was } = detailState, putBack = opts.back && herOf(code) ? foldJacket(from) : null;
  if (push) keepPlace();  // in the entry he leaves: going back finds it, or a browser that loads that entry anew one day
  if (push || opts.again) detailState.places[opts.again ? was.length - 1 : was.length] = sheetPlace();  // again: her shelf is on the screen just now
  const still = start && wasOpen && host?.contains(opts.trigger) ? takeStill(host, sheetPlace()) : null;
  if (!wasOpen) detailState.sourceTab = (opts.sourceTab || state.tab) === 'analysis' ? 'analysis' : 'library';
  if (!wasOpen || opts.again && was.length === 1) detailState.trigger = opts.trigger || null;
  detailState.stack = opts.stack ? [...opts.stack] : !wasOpen ? [code] : opts.again ? [...was.slice(0, -1), code] : from === code ? was : [...was, code];
  if (!wasOpen || opts.again) detailState.row = opts.row || (state.tab === 'library' && detailState.sourceTab === 'library' && libOrder.includes(detailState.stack[0]) ? libOrder : null);
  Object.assign(detailState, { open: true, code, draw: opts.draw || false });
  renderDetailOverlay(true);
  putSheet(opts.place);
  const entry = { overlay: 'detail', code, ...sheetEntry() };
  if (push) pushOverlayState(entry);
  if (opts.again) { try { history.replaceState?.({ ...entry, depth: overlayDepth }, ''); } catch (e) {} }
  focusSheet(opts.back ? from : null);
  if (putBack) putBack(); else unfoldJacket(start, opts.trigger, detailState.draw, still);
}
// What an entry of the history keeps of the open page, and what opening it again needs
const sheetEntry = () => ({ stack: [...detailState.stack], sourceTab: detailState.sourceTab, draw: detailState.draw, row: detailState.row });
const sheetAgain = st => ({ pushHistory: false, stack: st.stack || [st.code], sourceTab: st.sourceTab, draw: st.draw, row: Array.isArray(st.row) && st.row.includes(st.stack?.[0]) ? st.row.filter(titleKnown) : null });
const titleKnown = code => !!(byCode[code] || D.library_meta?.[code] || (D.library || []).some(r => r.code === code));
// --- 上一部／下一部 ---
// ← → (main.js), the two buttons in the head and the strip on the phone (swipe.js) go along the titles as they stood in 片庫 when he opened the first one: what he
// marks on the way may change that list, the order here stays. One page takes the place of the other, so going back leads straight to 片庫.
// 相似作品 and the page of an actress lie on top of it and have no neighbours.
const flipRow = () => (detailState.stack.length === 1 ? detailState.row : null);
const flipTo = d => { const row = detailState.open && flipRow(), at = row ? row.indexOf(detailState.code) : -1; return at < 0 ? null : row[at + d] || null; };
const FLIP = { ms: 180, px: 24, heldMs: 125 };  // heldMs: a key held down turns one page in this time. Safari takes only 100 changes of its history in ten seconds
let flippedAt = -Infinity;
function flipDetail(d, { calm = false } = {}) {  // calm: without the little slide. -> whether there was one
  const code = flipTo(d), host = document.getElementById('detail-overlay');
  if (!code) return false;
  const held = document.activeElement?.closest?.('[data-detail-flip]')?.dataset.detailFlip;  // one of the two buttons has the keyboard
  cancelPlayPoll();  // the film he has just left may still wait for its disk
  delete detailWatchMsg[detailState.code];
  openDetail(code, { again: true, flip: true, row: detailState.row, draw: detailState.draw, trigger: libShow(code) });
  const button = held && host.querySelector(`${OPEN_SHEET} [data-detail-flip="${held}"]`);
  if (button && !button.disabled) button.focus({ preventScroll: true });
  if (!calm && !lessMotion()) host.querySelector(`${OPEN_SHEET} .detail-body`)?.animate?.([{ transform: `translateX(${d * FLIP.px}px)`, opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: FLIP.ms, easing: 'ease-out' });
  return true;
}
function flipKey(e) {  // ← →; -> whether the key was for this
  if (e.repeat && e.timeStamp - flippedAt < FLIP.heldMs) return true;
  flippedAt = e.timeStamp;
  return flipDetail(e.key === 'ArrowRight' ? 1 : -1, { calm: e.repeat });
}
// </flip>
function closeDetail(opts = {}) {
  if (!detailState.open && !lbState.open) return;
  const popHistory = opts.popHistory !== false;
  hideDetailUI(opts.fold !== false);
  if (popHistory && overlayDepth > 0) unwindOverlayHistory(overlayDepth);
}
function refreshDetail() {
  if (detailState.open) renderDetailOverlay(false);
}
// Whether what is open tells how far he watched one of these titles
const detailShows = codes => detailState.open && (codes.has(detailState.code) || !!herOf(detailState.code) && herTitles(herOf(detailState.code)).some(r => codes.has(r.code)));
// Her page once more, only to look at: the title drawn from her shelf is on its way back to it
function showHerShelf(name) {
  const host = document.getElementById('detail-overlay'), stack = detailState.stack.slice(0, -1);
  host.innerHTML = renderHer(name, stack);
  putSheet(detailState.places[stack.length]);
  const sheet = host.querySelector('.detail-sheet');
  if (sheet) sheet.inert = true;
}
function detailStepBack() {
  if (!detailState.open) return;
  if (detailState.stack.length <= 1) { closeDetail(); return; }
  if (overlayDepth > 1 && typeof history !== 'undefined' && typeof history.back === 'function') {
    history.back();
  } else {
    detailState.stack.pop();
    Object.assign(detailState, { code: detailState.stack.at(-1), draw: false });
    renderDetailOverlay(true);
    putSheet(detailState.places[detailState.stack.length]);
  }
}
function applyDetailFilter(kind, value) {
  if (!value) return;
  const analysis = detailState.sourceTab === 'analysis';
  closeDetail({ fold: false });  // the shelf is about to change, so there is no slot to go back to
  if (analysis) {
    const f = anaState();
    state.tab = 'analysis';
    if (kind === 'tag') f.tags.add(value);
    else if (kind === 'maker') f.maker = value;
    else if (kind === 'label') f.label = value;
    else if (kind === 'series') f.series = value;
    else if (kind === 'director') f.director = value;
    render(0);
    window.scrollTo(0, 0);
  } else {
    state.tab = 'library';
    if (kind === 'tag') state.libTags.add(value);
    else if (kind === 'maker') state.libMaker = value;
    else if (kind === 'label') state.libLabel = value;
    else if (kind === 'series') state.libSeries = value;
    else if (kind === 'director') state.libDirector = value;
    render(0);
    toListTop();
  }
}
function renderLightbox() {
  const el = document.getElementById('lightbox');
  if (!el || !lbState.open || !lbState.images.length) return;
  const total = lbState.images.length;
  const idx = Math.max(0, Math.min(total - 1, lbState.idx));
  lbState.idx = idx;
  const item = lbState.images[idx];
  const hasNav = total > 1, atStart = idx === 0, atEnd = idx === total - 1;
  el.innerHTML = `<div class="lb-bar">
      <div class="lb-meta"><span class="lb-counter">${idx + 1} / ${total}</span><span class="lb-code">${esc(lbState.code)}</span></div>
      <button type="button" class="lb-close" data-lb-close="1" aria-label="關閉圖片檢視">✕</button>
    </div>
    <div class="lb-stage" data-lb-stage="1">
      ${hasNav ? `<button type="button" class="lb-nav lb-prev" data-lb-nav="-1" aria-label="上一張"${atStart ? ' disabled' : ''}>‹</button>` : ''}
      <span class="lb-spinner">載入中…</span>
      <img class="lb-img lb-loading" src="${esc(item.full)}" alt="${esc(lbState.code)} 劇照 ${idx + 1} / ${total}">
      ${hasNav ? `<button type="button" class="lb-nav lb-next" data-lb-nav="1" aria-label="下一張"${atEnd ? ' disabled' : ''}>›</button>` : ''}
    </div>
    ${hasNav ? `<div class="lb-foot"><button type="button" class="lb-nav" data-lb-nav="-1"${atStart ? ' disabled' : ''}>‹ 上一張</button><button type="button" class="lb-nav" data-lb-nav="1"${atEnd ? ' disabled' : ''}>下一張 ›</button></div>` : ''}`;
  el.hidden = false;
  const img = el.querySelector('.lb-img'), spin = el.querySelector('.lb-spinner');
  if (img) {
    let small = !item.thumb || item.thumb === item.full;  // the small picture has had its turn
    const done = () => { img.classList?.remove('lb-loading'); if (spin) spin.hidden = true; };
    img.addEventListener?.('load', done, { once: true });
    img.addEventListener?.('error', () => {
      if (small) { done(); return; }
      small = true; img.src = item.thumb;
    });
    if (img.complete && img.naturalWidth > 0) done();
  }
  syncBodyScroll();
}
function openLightbox(images, startIdx = 0, code = '', opts = {}) {
  if (!images || !images.length || isOuting()) return;  // the block of colour takes no pointer, but the keyboard gets to it
  const pushHistory = opts.pushHistory !== false;
  if (pushHistory) keepPlace();
  lbState.open = true;
  lbState.images = images;
  lbState.idx = Math.max(0, Math.min(images.length - 1, Number(startIdx) || 0));
  lbState.code = code;
  lbState.trigger = opts.trigger || null;
  renderLightbox();
  if (pushHistory) {
    pushOverlayState({ overlay: 'lightbox', code, idx: lbState.idx, coverOnly: !!opts.coverOnly, ...sheetEntry() });
  }
  document.getElementById('lightbox')?.querySelector('.lb-close')?.focus?.();
}
function stepLightbox(delta) {
  if (!lbState.open || !lbState.images.length) return false;
  const next = lbState.idx + delta;
  if (next < 0 || next >= lbState.images.length) return false;
  lbState.idx = next;
  renderLightbox();
  return true;
}
function closeLightbox(opts = {}) {
  if (!lbState.open) return;
  const popHistory = opts.popHistory !== false;
  hideLightboxUI();
  if (popHistory && overlayDepth > detailState.stack.length) unwindOverlayHistory(1);
}
function handleOverlayPopstate(e) {
  if (unwindPending > 0) { unwindPending--; return; }
  const st = e?.state;
  if (editor?.box.open && (editor.back() || st?.overlay)) return;  // two steps back at once: what lies under it goes too
  if (st?.overlay === 'edit') { history.back(); return; }
  closePlayer({ popHistory: false });
  if (st?.player) { history.back(); return; }  // forwards to a film that was closed: it does not start by itself
  if (st && st.overlay === 'lightbox') {
    if (!detailState.open || detailState.code !== st.code) {
      openDetail(st.code, sheetAgain(st));
    }
    overlayDepth = st.depth || (detailState.stack.length + 1);
    const { t } = detailRecord(st.code);
    const imgs = st.coverOnly
      ? ((t.cover || t.thumb) ? [{ full: t.cover || t.thumb, thumb: t.thumb || t.cover }] : [])
      : galleryImages(t);
    if (imgs.length) openLightbox(imgs, st.idx || 0, st.code, { pushHistory: false, coverOnly: !!st.coverOnly });
    else hideLightboxUI();
    return;
  }
  if (st && st.overlay === 'detail') {
    if (lbState.open) hideLightboxUI();
    overlayDepth = st.depth || (st.stack ? st.stack.length : 1);
    if (!detailState.open || detailState.code !== st.code) {
      cancelPlayPoll();
      const stack = st.stack || [st.code], place = detailState.places[stack.length] || st.place, back = detailState.open && stack.length < detailState.stack.length;
      openDetail(st.code, { ...sheetAgain(st), place, back });
    }
    return;
  }
  overlayDepth = 0;
  hideDetailUI();
}
if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
  window.addEventListener('popstate', handleOverlayPopstate);
}
// The page was loaded again while a title was open: its place in the history is still there, so going back keeps working
function reopenOverlay(place) {
  const st = history.state;
  if (st?.overlay === 'edit') { history.back(); return; }
  if (st?.player) { history.back(); return; }  // the film is gone: to what it was opened from
  if (!st?.overlay) return;
  const known = herOf(st.code) ? herKnown(herOf(st.code)) : titleKnown(st.code);
  if (!known || !Array.isArray(st.stack)) { try { history.replaceState({}, ''); } catch (e) {} return; }  // gone since: a plain page, or going back to it would open an empty sheet
  handleOverlayPopstate({ state: st });
  putSheet(place);
}
const detailHost = document.getElementById('detail-overlay');
if (detailHost && typeof detailHost.addEventListener === 'function') {
  detailHost.addEventListener('click', e => {
    if (e.target === detailHost) { closeDetail(); return; }
    if (herClick(e) || copiesClick(e) || sameClick(e)) return;
    const cls = e.target.closest?.('[data-detail-close]');
    if (cls) { closeDetail(); return; }
    const back = e.target.closest?.('[data-detail-back]');
    if (back) { detailStepBack(); return; }
    const copy = e.target.closest?.('[data-detail-copy]');
    if (copy) {
      copyCode(copy.dataset.detailCopy);
      return;
    }
    const p = e.target.closest?.('[data-play-lib]');
    if (p) { playLibrary(p); return; }
    const o = e.target.closest?.('[data-open-lib]');
    if (o) { openOnComputer(o); return; }
    if (e.target.closest?.('[data-draw-again]')) { drawTitle(true); return; }
    const flip = e.target.closest?.('[data-detail-flip]');
    if (flip) { flipDetail(Number(flip.dataset.detailFlip)); return; }
    const dw = e.target.closest?.('[data-detail-watched]');
    if (dw) {
      const code = dw.dataset.detailWatched || detailState.code;
      if (code) detailSetWatch(code, 'watched', !WATCH[code]?.watched);
      return;
    }
    const dr = e.target.closest?.('[data-detail-rating]');
    if (dr) {
      const code = detailState.code, n = Number(dr.dataset.detailRating);
      if (code && Number.isInteger(n) && n >= 0 && n <= 5) {
        const cur = num(WATCH[code]?.rating);
        detailSetWatch(code, 'rating', n === 0 ? 0 : (cur === n ? 0 : n));
      }
      return;
    }
    const facet = e.target.closest?.('[data-detail-facet]');
    if (facet) { applyDetailFilter(facet.dataset.detailFacet, facet.dataset.detailVal); return; }
    const act = e.target.closest?.('[data-detail-actress]');
    if (act) { openHer(act.dataset.detailActress); return; }
    const tag = e.target.closest?.('[data-detail-tag]');
    if (tag) { applyDetailFilter('tag', tag.dataset.detailTag); return; }
    const gal = e.target.closest?.('[data-gal-idx]');
    if (gal) {
      const { t } = detailRecord(detailState.code);
      openLightbox(galleryImages(t), Number(gal.dataset.galIdx), detailState.code, { trigger: gal });
      return;
    }
    const cov = e.target.closest?.('[data-lb-cover]');
    if (cov) {
      const { t } = detailRecord(detailState.code);
      const src = t.cover || t.thumb;
      if (src) openLightbox([{ full: src, thumb: t.thumb || src }], 0, detailState.code, { trigger: cov, coverOnly: true });
      return;
    }
    const sim = e.target.closest?.('[data-detail-similar]');
    if (sim) { openDetail(sim.dataset.detailSimilar); return; }
  });
}
if (detailHost && typeof detailHost.addEventListener === 'function') {  // the small card beside a spine on her shelf
  for (const type of ['mouseover', 'mouseleave', 'focusin']) detailHost.addEventListener(type, peekSpine);
  detailHost.addEventListener('scroll', peekScrolled, true);
}
const lbHost = document.getElementById('lightbox');
if (lbHost && typeof lbHost.addEventListener === 'function') {
  lbHost.addEventListener('click', e => {
    const cls = e.target.closest?.('[data-lb-close]');
    if (cls) { closeLightbox(); return; }
    const nav = e.target.closest?.('[data-lb-nav]');
    if (nav) { if (!nav.disabled) stepLightbox(Number(nav.dataset.lbNav)); return; }
    if (e.target === lbHost || e.target.dataset?.lbStage === '1') closeLightbox();
  });
  let touchX = null, touchY = null, touchDragging = false;
  lbHost.addEventListener('touchstart', e => {
    if (!e.touches || e.touches.length !== 1) { touchX = null; return; }
    touchX = e.touches[0].clientX; touchY = e.touches[0].clientY; touchDragging = false;
  }, { passive: true });
  lbHost.addEventListener('touchmove', e => {
    if (touchX == null || !e.touches || e.touches.length !== 1) return;
    const dx = e.touches[0].clientX - touchX, dy = e.touches[0].clientY - touchY;
    if (Math.abs(dx) > 12 && Math.abs(dx) > Math.abs(dy) * 1.2) {
      touchDragging = true;
      const img = lbHost.querySelector('.lb-img');
      if (img) img.style.transform = `translateX(${Math.max(-120, Math.min(120, dx * 0.45))}px)`;
    }
  }, { passive: true });
  lbHost.addEventListener('touchend', e => {
    const img = lbHost.querySelector('.lb-img');
    if (img) img.style.transform = '';
    if (touchX == null || !e.changedTouches || !e.changedTouches.length) { touchX = null; return; }
    const dx = e.changedTouches[0].clientX - touchX, dy = e.changedTouches[0].clientY - touchY;
    touchX = null; touchY = null;
    if (Math.abs(dx) >= 40 && Math.abs(dx) > Math.abs(dy) * 1.2) {
      stepLightbox(dx < 0 ? 1 : -1);
    }
  }, { passive: true });
  lbHost.addEventListener('touchcancel', () => {
    touchX = null; touchY = null; touchDragging = false;
    const img = lbHost.querySelector('.lb-img');
    if (img) img.style.transform = '';
  }, { passive: true });
}
// </detail>

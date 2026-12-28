const openFromNav = e => { const b = e.target.closest('.tab[data-tab]'); if (b) openTab(b.dataset.tab); };
document.querySelector('nav').addEventListener('click', openFromNav);
document.getElementById('subnav').addEventListener('click', openFromNav);
document.getElementById('view').addEventListener('click', e => {
  if (settingsClick(e) || copiesClick(e)) return;
  const o = e.target.closest('[data-open-lib]');
  if (o) { openOnComputer(o); return; }
  const p = e.target.closest('[data-play-lib]');
  if (p) { playLibrary(p); return; }
  const det = e.target.closest('[data-detail-code]');
  if (det) { openDetail(det.dataset.detailCode, { sourceTab: state.tab, trigger: det }); return; }
  if (libClick(e)) return;
  if (anaClick(e)) return;
  const person = e.target.closest('.card.person[data-name]');
  if (person && opensHer(e, person)) { openHer(person.dataset.name, person.querySelector('.person-name')); return; }
  const c = e.target.closest('.chip'); if (!c) return;
  if (c.dataset.sort) { state.sort = c.dataset.sort; render(); return; }
  if (c.dataset.ptag !== undefined) { state.ptag = state.ptag === c.dataset.ptag ? null : c.dataset.ptag || null; render(); return; }
});
document.getElementById('q').addEventListener('input', whenTyped(typeSearch));
document.getElementById('q').addEventListener('compositionend', typeSearch);
// 注音: the letters on the way to a character are no words yet, and searching for them emptied the page. The character is there at compositionend; Safari may send one more input after it.
function whenTyped(typed) { return e => { if (!e.isComposing) typed(e); }; }
function typeSearch(e) {
  if (e.target.value) document.documentElement.dataset.search = '1';  // a filter in use keeps the box open on the phone
  searchFor(e.target.value);
}
for (const type of ['mouseover', 'mouseleave', 'focusin']) document.getElementById('view').addEventListener(type, peekSpine);
document.getElementById('q-open').addEventListener('click', () => setSearch(true));
document.getElementById('q-close').addEventListener('click', () => setSearch(false));
document.getElementById('view').addEventListener('change', settingsChange);
document.getElementById('view').addEventListener('submit', settingsSubmit);
// Filtering the actress or tag list only hides rows: a re-render would take the cursor out of the box
document.getElementById('view').addEventListener('input', whenTyped(filterRows));
document.getElementById('view').addEventListener('compositionend', filterRows);
function filterRows(e) {
  if (linksInput(e)) return;
  if (e.target.classList.contains('lib-filter')) {
    state.libFilter = e.target.value;
    document.querySelectorAll('.lib-actor[data-lib-name]').forEach(row => {
      row.hidden = !libFilterMatch(row.dataset.libSearch || row.dataset.libName, e.target.value);
    });
    return;
  }
  if (e.target.classList.contains('lib-tag-filter')) {
    state.libTagFilter = e.target.value;
    let shown = 0;
    document.querySelectorAll('.lib-tag-row[data-lib-tag-search]').forEach(row => {
      const hide = !libFilterMatch(row.dataset.libTagSearch, e.target.value);
      row.hidden = hide;
      if (!hide) shown++;
    });
    const empty = document.querySelector('.lib-tag-no-match');
    if (empty) empty.hidden = shown > 0;
    return;
  }
  if (e.target.classList.contains('ana-tag-filter')) {
    const f = anaState();
    f.tagFilter = e.target.value;
    const qStr = String(e.target.value || '').trim(), exp = !!f.expanded.tags;
    let shown = 0;
    document.querySelectorAll('.ana-hbar[data-ana-tag-search]').forEach(btn => {
      const rank = Number(btn.dataset.anaRank) || 0;
      const hide = qStr ? !matchTagQuery(btn.dataset.anaTagSearch, qStr) : (!exp && rank >= ANA_TOP_LIMIT);
      btn.hidden = hide;
      if (!hide) shown++;
    });
    const empty = document.querySelector('.ana-tag-no-match');
    if (empty) empty.hidden = shown > 0;
    const more = document.querySelector('[data-ana-expand="tags"]');
    if (more) more.hidden = !!qStr;
  }
}
window.addEventListener('resize', syncBar);
// "/" jumps to the search box (not while typing somewhere); Esc in the box clears it
// The player on the keyboard: up and down for the volume, left and right by 15 seconds. Listens in the capture phase: once the video
// itself has focus, Chrome's built-in controls take the arrow keys before a bubbling listener sees them and jump by their own step
// (about 111 s in a film of 2 h 40 min).
const PLAYER_SEEK_S = 15, PLAYER_VOL_STEP = 0.1;
const PLAYER_KEYS = {
  ArrowUp: v => { v.muted = false; v.volume = Math.min(1, Math.round((v.volume + PLAYER_VOL_STEP) * 10) / 10); },
  ArrowDown: v => { v.volume = Math.max(0, Math.round((v.volume - PLAYER_VOL_STEP) * 10) / 10); },
  ArrowRight: v => { v.currentTime = Math.min(Number.isFinite(v.duration) ? v.duration : Infinity, v.currentTime + PLAYER_SEEK_S); },
  ArrowLeft: v => { v.currentTime = Math.max(0, v.currentTime - PLAYER_SEEK_S); },
};
document.addEventListener('keydown', e => {
  // a choice he has just made in the player keeps the focus, but the arrow keys go on moving the picture (space opens it again)
  const typing = !e.target.closest?.('.player select') && e.target.closest?.('input, textarea, select, [contenteditable="true"]');
  const playing = document.querySelector('.player video');
  if (playing && PLAYER_KEYS[e.key] && !typing && !e.metaKey && !e.ctrlKey && !e.altKey && !e.shiftKey) {
    e.preventDefault(); e.stopPropagation(); PLAYER_KEYS[e.key](playing);
  }
}, true);
document.addEventListener('keydown', e => {
  if (editor?.box.open) return;  // while it saves, no box in it has the focus
  const typing = e.target.closest && e.target.closest('input, textarea, select, [contenteditable="true"]');
  const playerOpen = !!document.querySelector('.player');
  if (lbState.open && !playerOpen && !typing && !e.metaKey && !e.ctrlKey && !e.altKey) {
    if (e.key === 'ArrowLeft') { e.preventDefault(); stepLightbox(-1); return; }
    if (e.key === 'ArrowRight') { e.preventDefault(); stepLightbox(1); return; }
  }
  if (detailState.open && !lbState.open && !playerOpen && !typing && /^Arrow(Left|Right)$/.test(e.key) && !e.metaKey && !e.ctrlKey && !e.altKey && !e.shiftKey) {
    if (flipKey(e)) e.preventDefault();
    return;
  }
  if (e.key === 'End' && !typing && !playerOpen && !detailState.open && !lbState.open) fillDown(Infinity);  // the browser goes there next
  if (e.key === '/' && !typing && !playerOpen && !detailState.open && !lbState.open && !e.metaKey && !e.ctrlKey && !e.altKey) {
    e.preventDefault(); setSearch(true); return;
  }
  if (e.key === 'Escape' && !e.isComposing) {
    if (playerOpen) { if (e.uncovered || !closePlayerMore()) closePlayer(); return; }  // uncovered: pressed on the block of 外出模式
    const openMenu = document.querySelector('details.menu[open]');
    if (openMenu) { openMenu.open = false; openMenu.querySelector('summary').focus(); return; }
    if (lbState.open) { closeLightbox(); return; }
    if (detailState.open) { closeDetail(); return; }
    if (e.target.id === 'q' && e.target.value) { e.target.value = ''; searchFor(''); return; }
    if (e.target.classList?.contains('lib-tag-filter') && e.target.value) {
      e.target.value = ''; e.target.dispatchEvent(new Event('input', { bubbles: true })); return;
    }
    if (e.target.classList?.contains('lib-filter') && e.target.value) {
      e.target.value = ''; e.target.dispatchEvent(new Event('input', { bubbles: true })); return;
    }
    if (e.target.classList?.contains('ana-tag-filter') && e.target.value) {
      e.target.value = ''; e.target.dispatchEvent(new Event('input', { bubbles: true })); return;
    }
    setTagDrawer(false);  // or the one with the actresses on the phone
  }
});
const view = document.getElementById('view');
for (const [type, fn] of [['scroll', stripScrolled], ['pointerdown', stripDown], ['wheel', stripDown]]) detailHost.addEventListener(type, fn, { passive: true });
window.addEventListener('resize', stripTurned);
// A choice in the line that stays or in the drawer of tags starts a new list, also half-way down: show its beginning.
// He is taken there before the press is handled (capture), so the new list is drawn for the top.
const STARTS_LIST = '.page-tools .menu-list button, [data-lib-tag], [data-lib-clear-tags-only]';
view.addEventListener('click', e => { if (e.target.closest?.(STARTS_LIST)) toListTop(); }, true);
try { history.scrollRestoration = 'manual'; } catch (e) {}  // the page finds its place by itself, the browser would go to where it was before the last press
const place = recallPlace();
if (!startWanted()) { if (state.tab === 'start') state.tab = 'library'; } else if (state.tab !== 'start') { state.tab = 'start'; place.y = 0; }
if (isOuting() && hiddenOut(state.tab)) { state.tab = 'library'; place.y = 0; }
render(place.y);
if (place.y) goDown(place.y);
reopenOverlay(place);
keepPlace();
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') keepPlace(); });
for (const leaving of ['beforeunload', 'pagehide']) window.addEventListener(leaving, keepPlace);  // at pagehide it is too late for Chrome, and iOS has no beforeunload
let moved = false;  // by himself, since the page is there
for (const hand of ['wheel', 'touchstart', 'pointerdown', 'keydown']) window.addEventListener(hand, () => { moved = true; }, { once: true, passive: true, capture: true });
// What the server knows comes later and makes cards longer (a line of stars), also above his place
loadWatch().then(() => { if (place.y && !moved && window.scrollY !== place.y) goDown(place.y); });
askJob();
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') { loadWatch(); askJob(); } else watchPlayer?.saveProgress();  // iOS may throw the page away from here on, without pagehide
});
if (PHONE) setInterval(() => { if (document.visibilityState === 'visible') askOutingAuto(); }, OUTING_ASK_MS);
window.addEventListener('pagehide', cancelPlayPoll);
window.addEventListener('pageshow', e => { if (e.persisted) loadWatch(); });
document.body.addEventListener('click', e => { if (e.target.closest('[data-fresh]')) { keepPlace(); location.reload(); } });
// 外觀: 深色（預設）-> 淺色 -> 跟系統. No saved value means dark; dataset.theme stays unset for it.
(() => {
  const btn = document.getElementById('theme-btn'), root = document.documentElement;
  const LABEL = { dark: '深色', light: '淺色', system: '跟系統' }, NEXT = { dark: 'light', light: 'system', system: 'dark' };
  const current = () => LABEL[root.dataset.theme] ? root.dataset.theme : 'dark';
  const show = () => { btn.textContent = '外觀：' + LABEL[current()]; btn.title = `外觀：${LABEL[current()]}（按一下換成${LABEL[NEXT[current()]]}）`; };
  btn.addEventListener('click', () => {
    const next = NEXT[current()];
    if (next === 'dark') delete root.dataset.theme; else root.dataset.theme = next;
    try { next === 'dark' ? localStorage.removeItem('shelf-theme') : localStorage.setItem('shelf-theme', next); } catch (e) {}
    show();
  });
  show();
})();

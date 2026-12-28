// <shelf> 書背: the jacket scans show back | spine | front, and the middle 41 of their 800 px are the real spine.
// coverFallback() drops scans of another shape, and the plain spine underneath shows instead.
// Every title stands once: under the actress picked at the side, else under the one with the most titles.
const LIB_VIEWS = { cover: '封面', spine: '書背' };
const LIB_PARTIAL = '#partial';  // the group in front when 看到一半 is the order
let shelfRows = [];  // the titles of 片庫 on screen; 抽一本 draws from them
let libOrder = [];  // their codes as they stand there, also where the long list is not drawn yet; ← → on the page of a title follow them
const libStand = groups => { libOrder = groups.flatMap(([, own]) => own.map(r => r.code)); return groups; };
try {
  const v = localStorage.getItem('shelf-lib-view'); if (Object.hasOwn(LIB_VIEWS, v)) state.libView = v;
} catch (e) {}
function libViewSwitch() {
  return `<div class="lib-view" role="group" aria-label="顯示方式">${Object.entries(LIB_VIEWS).map(([k, label]) =>
    `<button class="lib-view-btn lib-view-${k}" type="button" data-lib-view="${k}" aria-pressed="${(state.libView || 'cover') === k}" title="${label}">${label}</button>`).join('')}</div>`;
}
const libEdge = () => pinnedEdge() + (document.querySelector('.lib-group')?.offsetHeight || 0);  // by actress her name stays in sight too
// 封面／書背 show the same titles in another way, so what he is looking at stays where it is on the screen
function libKeepPlace(change) {
  const titles = () => [...document.querySelectorAll('.lib-main [data-detail-code]')].map(el => { const { top, bottom } = el.getBoundingClientRect(); return [el.dataset.detailCode, top, bottom]; });
  const edge = libEdge;
  const from = edge(), low = lowerEdge(), inSight = window.scrollY > listTop() ? titles().filter(([, top, bottom]) => bottom > from && top < low) : [];
  const seen = [...inSight.filter(([, top]) => top >= from), ...inSight.filter(([, top]) => top < from)];  // whole ones first; on a phone on its side there may be none
  change();
  const first = seen.find(([code]) => libOrder.includes(code));
  if (first) fillTo(libOrder.indexOf(first[0]) + 1);  // it may stand further down than the list is drawn yet
  const now = new Map(titles().reverse());  // a title stands once
  const kept = seen.find(([code]) => now.has(code));
  if (kept) goDown(window.scrollY + now.get(kept[0]) - Math.max(kept[1], edge())); else toListTop();
}
const libDraw = code => { fillTo(libOrder.indexOf(code) + 1); keepFree(); };  // + 1: 抽一本 stands first on the shelf
// He has gone on to this title on its page: the list behind comes along, so that closing the page finds it. -> its cover or spine
function libShow(code) {
  libDraw(code);
  const slot = jacketSlotOf(code), at = slot?.getBoundingClientRect?.();
  if (at && (at.top < libEdge() || at.bottom > lowerEdge())) slot.scrollIntoView({ block: 'center' });
  return slot;
}
function libSpine(r) {
  const t = libTitle(r), seen = seenOf(r), title = t.title_zh || t.title;
  const name = [r.code, title, seen === 'unseen' ? '' : LIB_WATCH_SEG[seen]].filter(Boolean).join('，');
  const foot = `<span class="spine-code" aria-hidden="true">${esc(r.code)}</span>`;
  return `<button class="spine" type="button" style="${tone(r.code)}" data-detail-code="${esc(r.code)}" aria-label="${esc(name)}">${foot}<span class="spine-title" aria-hidden="true">${esc(title)}</span>${t.cover ? `<img decoding="async" data-src="${esc(t.cover)}" data-fallback="" data-spine alt="">` : ''}${seenBar(seenPart(WATCH[r.code]))}</button>`;
}
// A window full of spines is some hundred whole scans, and a browser that is left to it fetches those of the next screens as well. So a spine gets its
// picture when it is in sight or nearly, a few at a time; one that has passed before its turn is left out. In 外出模式 the pictures are hidden and never in sight.
// Every picture that comes has the window painted anew, so none are fetched while the shelf rushes by: code and title are there meanwhile.
const SPINES_AT_ONCE = 12, SPINES_NEAR = '300px 0px', SPINES_RUSH = 1.5, SPINES_CALM_MS = 120, SPINE_WAIT_MS = 10_000;  // RUSH: pixels in a millisecond; WAIT: a host that says nothing keeps a place no longer
const spineWait = new Set();
let spinesComing = 0, spinesRush = 0, spinesAt = [0, 0];  // spinesRush: the timer that ends it
function spineLoad(img) {
  const src = img.dataset.src;
  spineWait.delete(img);
  if (!src) return;
  spineEye?.unobserve(img);
  delete img.dataset.src;
  spinesComing++;
  const ends = new AbortController(), done = () => { if (ends.signal.aborted) return; ends.abort(); clearTimeout(late); spinesComing--; spineNext(); };
  const late = setTimeout(done, SPINE_WAIT_MS);
  for (const type of ['load', 'error']) img.addEventListener(type, done, { signal: ends.signal });
  img.src = src;
}
function spinesMoved() {
  const [y, t] = spinesAt, now = performance.now();
  spinesAt = [window.scrollY, now];
  if (Math.abs(window.scrollY - y) < SPINES_RUSH * (now - t)) return;
  clearTimeout(spinesRush);
  spinesRush = setTimeout(() => { spinesRush = 0; spineNext(); }, SPINES_CALM_MS);
}
window.addEventListener('scroll', spinesMoved, { passive: true });
function spineNext() {
  for (const img of spineWait) {
    if (isOuting() || spinesRush || spinesComing >= SPINES_AT_ONCE) return;  // 外出模式 may have come on a moment ago, before the observer has seen it
    if (img.isConnected) spineLoad(img); else spineWait.delete(img);
  }
}
const spineEye = typeof IntersectionObserver === 'function' ? new IntersectionObserver(seen => {
  for (const { target, isIntersecting } of seen) if (isIntersecting) spineWait.add(target); else spineWait.delete(target);
  spineNext();
}, { rootMargin: SPINES_NEAR }) : null;
if (spineEye) new MutationObserver(records => {
  for (const { addedNodes } of records) for (const el of addedNodes) el.querySelectorAll?.('img[data-src]').forEach(img => spineEye.observe(img));
}).observe(document.body, { childList: true, subtree: true });
// As in the list at the side
const shelfOrder = (owned, turn) => (x, y) => (y === LIB_PARTIAL) - (x === LIB_PARTIAL) || libGroupRank(x) - libGroupRank(y) ||
  turn * ((owned[y] || 0) - (owned[x] || 0)) || x.localeCompare(y, 'ja');
function shelfCard(g, rows, cls = 'shelf-name') {
  const half = g === LIB_PARTIAL, on = half ? state.libWatch === 'partial' : state.libAct === g, name = half ? LIB_WATCH_SEG.partial : libGroupName(g);
  const tip = on ? '回到全部' : `只看 ${name}`, key = on ? '' : half ? 'partial' : g;
  return `<button class="${cls}" type="button" ${half ? 'data-lib-watch' : 'data-lib-act'}="${esc(key)}" data-shelf-group="${esc(g)}" title="${esc(tip)}"><b lang="${half ? 'zh-Hant' : 'ja'}">${esc(name)}</b><i>${rows.length}</i></button>`;
}
function libGrouped(rows, turn = 1) {  // -> [[group, its rows], ...]; turn -1 = the fewest titles first
  const groups = new Map(), halfFirst = libSortField() === 'watching';
  const [home, order] = [1, turn].map(t => shelfOrder(libOwned(), t));  // a title keeps its place under her when the order turns
  const groupOf = r => { const gs = libGroups(r.code); return halfFirst && seenOf(r) === 'partial' ? LIB_PARTIAL : gs.includes(state.libAct) ? state.libAct : [...gs].sort(home)[0]; };
  rows.forEach(r => { const g = groupOf(r); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(r); });
  return [...groups].sort(([x], [y]) => order(x, y));
}
// About as many spines as fill the window, so that it is full at once
const shelfScreen = () => Math.max(LIST_FIRST, Math.ceil(window.innerWidth / 22) * Math.ceil(window.innerHeight / 290));  // a window that is not there yet has no size
function libShelf(rows) {
  // Her name never stands alone at the end of a board: it travels with her first title
  const shelve = ([g, own]) => own.map((r, i) => () => i ? libSpine(r) : `<div class="shelf-start">${shelfCard(g, own)}${libSpine(r)}</div>`);
  const front = () => `${shelfDraw()}<div class="spine-peek" aria-hidden="true" hidden></div>`;
  return longList('shelf', [front, ...libStand(libGrouped(rows)).flatMap(shelve)], shelfScreen());
}
function libCovers(rows) {  // one grid, or by actress as on the shelf
  const byActress = ([g, own]) => own.map((r, i) => () => (i ? '' : `<h3 class="lib-group">${shelfCard(g, own, 'lib-group-name')}</h3>`) + libCard(r));
  const actress = libSortField() === 'actress', groups = libStand(actress ? libGrouped(rows, -libSortDir('actress')) : [['', rows]]);
  return longList('lib-grid', actress ? groups.flatMap(byActress) : rows.map(r => () => libCard(r)));
}
// A star or a new position concerns one title, so only its card or spine is drawn again. The picture on it moves over: nothing flickers.
function libSwap(el, r) {
  const box = document.createElement('div');
  box.innerHTML = el.classList.contains('spine') ? libSpine(r) : libCard(r);
  const now = box.firstElementChild, link = now.matches('[data-detail-code]') ? now : now.querySelector('[data-detail-code]');
  const had = el.querySelector('img'), img = now.querySelector('img');
  if (img && had) img.replaceWith(had); else img?.remove();  // none any more: it could not be loaded
  if (el.contains(detailState.trigger)) detailState.trigger = link;  // the page of the title is open and leads back to here
  if (el.contains(jacketSlot)) { jacketSlot = link; link.classList.add('jacket-away'); }
  const held = el.contains(document.activeElement) && [...el.querySelectorAll('button')].indexOf(document.activeElement);  // a spine is a button itself: -1
  el.replaceWith(now);
  if (held !== false) (now.querySelectorAll('button')[held] || link).focus({ preventScroll: true });
}
function libShowSeen(codes) {
  if (state.libWatch || libSortField() === 'watching') { render(); return; }  // here it also decides which titles stand in the list, and where
  const shown = new Map([...document.querySelectorAll('#view .lib-grid > .lib-card, #view .spine')].map(el => [el.dataset.code || el.dataset.detailCode, el]));
  for (const r of shelfRows.filter(r => codes.has(r.code))) {
    if (shown.has(r.code)) libSwap(shown.get(r.code), r);
    else if (!listRest.length) { render(); return; }  // should be there; while the list is still coming it is drawn with the news anyway
  }
  const count = libSeenCount(libInSub()), draw = document.querySelector('#view .shelf-draw'), peek = document.querySelector('#view .spine-peek');
  document.querySelectorAll('.page-tools [data-lib-watch]').forEach(b => { b.querySelector('i').textContent = count[b.dataset.libWatch]; });
  if (draw) draw.title = shelfDrawTip();
  if (peek) peek.dataset.code = '';  // written again when he points at a spine
}
// The mouse or the keyboard on a spine shows the front beside it; it never takes the pointer, so moving along the shelf keeps working.
const PEEK_GAP = 8;
function peekHtml(code) {
  const r = (D.library || []).find(x => x.code === code) || { code }, t = libTitle(r), picture = t.cover || t.thumb;
  const who = (t.actresses || []).map(a => a.kanji).filter(Boolean).slice(0, 3).join('、'), seen = seenText(WATCH[code]);
  return `${picture ? `<img${lazyOut()} class="${t.cover ? 'pl' : 'peek-small'}" src="${esc(picture)}"${t.cover ? ` data-fallback="${esc(t.thumb)}"` : ''} alt="">` : ''}<div class="peek-text"><b>${esc(code)}</b><span>${esc(t.title_zh || t.title || '（作品資料還沒查到）')}</span><small lang="ja">${esc(who)}</small><small>${esc([t.release, libSize(r)].filter(Boolean).join(' · '))}</small>${seen ? `<small class="peek-seen">${esc(seen)}</small>` : ''}</div>`;
}
function peekSpine(e) {
  const hers = e.currentTarget?.id === 'detail-overlay' && e.currentTarget, peek = (hers || document).querySelector('.spine-peek'); if (!peek) return;
  const spine = e.target.closest?.('.spine');
  const handedBack = e.type === 'focusin' && (!e.relatedTarget || !hers && e.relatedTarget.closest?.('#detail-overlay'));  // the detail page closed
  if (!spine || handedBack) { peek.hidden = true; return; }
  const code = spine.dataset.detailCode;
  if (peek.dataset.code !== code) { peek.dataset.code = code; peek.innerHTML = peekHtml(code); }
  peek.hidden = false;
  if (hers) placePeek(peek, spine); else placePeekOnShelf(peek, spine);
}
function placePeek(peek, spine) {  // on her page, beside the spine as it stands in the window
  const at = spine.getBoundingClientRect(), right = at.right + PEEK_GAP, fits = right + peek.offsetWidth <= window.innerWidth - PEEK_GAP;
  peek.style.left = `${fits ? right : Math.max(PEEK_GAP, at.left - PEEK_GAP - peek.offsetWidth)}px`;
  peek.style.top = `${Math.max(PEEK_GAP, Math.min(at.top, window.innerHeight - PEEK_GAP - peek.offsetHeight))}px`;
}
function peekScrolled(e) {  // her shelf has moved on under the card: it goes, or follows the spine that has the keyboard
  const peek = e.currentTarget.querySelector('.spine-peek'), held = document.activeElement?.closest?.('.her-shelf .spine');
  if (!peek || peek.hidden) return;
  if (held?.dataset.detailCode === peek.dataset.code) placePeek(peek, held); else peek.hidden = true;
}
function placePeekOnShelf(peek, spine) {
  const shelf = peek.parentElement, right = spine.offsetLeft + spine.offsetWidth + PEEK_GAP, fits = right + peek.offsetWidth <= shelf.clientWidth;
  const above = shelf.getBoundingClientRect().top, lowest = window.innerHeight - PEEK_GAP - peek.offsetHeight - above;  // in the window, and not under the lines that stay
  peek.style.left = `${fits ? right : Math.max(0, spine.offsetLeft - PEEK_GAP - peek.offsetWidth)}px`;
  peek.style.top = `${Math.max(Math.min(spine.offsetTop, lowest), pinnedEdge() + PEEK_GAP - above)}px`;
}
// 抽一本: one of the titles on screen he has not opened yet, and none twice before all had their turn
const drawn = new Set();
let drawnLast = null;
const drawPool = who => { const rows = who ? herTitles(who) : shelfRows, unseen = rows.filter(r => seenOf(r) === 'unseen'); return unseen.length ? unseen : rows; };  // who: from her shelf
const shelfDrawTip = who => `從架上還沒看過的 ${drawPool(who).length} 部裡隨機抽一本`;
const shelfDraw = who => drawPool(who).length ? `<button class="shelf-draw" type="button" data-lib-draw="1" title="${shelfDrawTip(who)}"><b>抽一本</b></button>` : '';
function pickDraw(who) {
  const pool = drawPool(who);
  if (!pool.length) return null;
  let left = pool.filter(r => !drawn.has(r.code));
  if (!left.length) { pool.forEach(r => drawn.delete(r.code)); left = pool.length > 1 ? pool.filter(r => r.code !== drawnLast) : pool; }
  drawnLast = left[Math.floor(Math.random() * left.length)].code;
  drawn.add(drawnLast);
  return drawnLast;
}
const DRAW_WAIT_MS = 400;  // for the picture of a spine further along the shelf; without it the page opens, only the spine does not move
const pictureComes = img => new Promise(done => { setTimeout(done, DRAW_WAIT_MS); for (const type of ['load', 'error']) img.addEventListener(type, done, { once: true }); });
async function drawTitle(again = false) {
  const before = detailState.code, from = again ? detailState.draw : herOf(before) ? before : true, who = herOf(from), code = pickDraw(who);
  const page = state.tab, left = () => detailState.code !== before || state.tab !== page;  // closed, or he has gone somewhere himself in the meantime
  const view = document.getElementById('view');
  if (!code) { alertBox('這裡沒有可以抽的影片'); return; }
  try {
    if (again) {
      cancelPlayPoll();  // the one before may still wait for its disk
      if (view) view.inert = true;  // its page is away until the next one opens: a press on the shelf behind would open one more between the two
      await putJacketBack();
      if (left()) return;
    }
    if (!who) libDraw(code);
    const spine = jacketSlotOf(code), picture = spine?.querySelector?.('img');
    if (picture && !jacketCalm()) spineLoad(picture);  // it flies out only with its picture
    spine?.scrollIntoView(who ? { block: 'nearest', inline: 'center' } : { block: 'center' });
    if (picture?.complete === false) await pictureComes(picture);
    if (left()) return;
    openDetail(code, { sourceTab: 'library', trigger: jacketSlotOf(code), draw: from, again });  // looked up again: the shelf may have been drawn anew meanwhile
  } finally { if (view) view.inert = false; }
}
// </shelf>

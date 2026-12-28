// <jacket> A jacket scan is back | spine | front. A pressed spine slides out of its slot, moves to the place of the cover on the
// detail page and unfolds there; closing the page folds it and puts it back. A pressed cover starts as the front.
// Without a real jacket, in 外出模式 or with reduced motion the page simply opens and closes.
const JACKET_PARTS = { spine: [379 / 800, 421 / 800], front: [421 / 800, 1] };
const JACKET_MS = { open: 520, draw: 1050, close: 360 };
const JACKET_RAISE = { px: 22, open: .22, draw: .45 };  // a spine first comes this far out of the shelf, for this part of the time
const JACKET_EASE = 'cubic-bezier(.35, 0, .15, 1)';
const JACKET_SCROLLED = 40;  // px: further down on the detail page its cover is no longer in place
let jacketHost = null, jacketSlot = null, jacketStill = null, jacketRun = 0;

const jacketCalm = () => lessMotion() || isOuting();
function jacketOf(el, cover) {  // cover: the open page has shown the same scan already, while the one in el may just have been drawn
  const own = el?.querySelector?.('img'), img = own && cover && cover.getAttribute('src') === (own.dataset.src || own.getAttribute('src')) ? cover : own;
  if (!img?.complete || !(img.naturalWidth >= 300) || jacketCalm()) return null;
  const shape = img.naturalWidth / img.naturalHeight, part = 'spine' in own.dataset ? 'spine' : own.classList.contains('pl') ? 'front' : null, at = own.parentElement ?? el;
  return part && shape > JACKET_SHAPE[0] && shape < JACKET_SHAPE[1] ? { part, src: img.src, code: el.dataset?.detailCode, at, box: at.getBoundingClientRect() } : null;
}
// Where the whole jacket has to be, so that its spine (or front) covers the one that was pressed
const jacketMove = (from, to, [start]) => { const s = from.height / to.height; return { s, x: from.left - to.left - s * start * to.width, y: from.top - to.top }; };
// Its place on her page, when that is the open one, else on the page behind
const jacketSlotOf = code => [...document.querySelectorAll('#detail-overlay .her-sheet [data-detail-code]'), ...document.querySelectorAll('#view [data-detail-code]')].find(e => e.dataset.detailCode === code) || null;
const jacketCover = () => document.getElementById('detail-overlay')?.querySelector(`${OPEN_SHEET} .detail-cover-spread`);

function buildJacket(start, to) {
  const host = document.createElement('div'), [a, b] = JACKET_PARTS[start.part];
  host.className = 'jacket';
  host.setAttribute('aria-hidden', 'true');
  Object.assign(host.style, { left: `${to.left}px`, top: `${to.top}px`, width: `${to.width}px`, height: `${to.height}px`, perspectiveOrigin: `${50 * (a + b)}% 50%` });
  host.style.setProperty('--spine-h', `${to.height}px`);
  host.style.setProperty('--jacket-grow', to.height / start.box.height);  // the label has the size it has on the shelf
  host.innerHTML = [['left', 0, a], ['hold', a, b], ['right', b, 1]].filter(([, from, till]) => till > from).map(([side, from, till]) =>
    `<span class="jacket-${side}" style="left:${100 * from}%;width:${100 * (till - from)}%"><img alt="" decoding="sync" src="${esc(start.src)}" style="left:${-from * to.width}px;width:${to.width}px"></span>`).join('') +
    (start.part === 'spine' ? `<b class="jacket-label" style="left:${100 * a}%;width:${100 * (b - a)}%"><span class="spine-code">${esc(start.code)}</span></b>` : '');
  document.body.append(host);
  return host;
}
function moveJacket(host, start, to, { ms, raise, reverse = false }) {
  const { s, x, y } = jacketMove(start.box, to, JACKET_PARTS[start.part]), pull = start.part === 'spine' ? raise : 0;
  const frames = (first, out, last) => pull ? [{ ...first, easing: 'ease-out' }, { ...out, offset: pull, easing: JACKET_EASE }, last] : [{ ...first, easing: JACKET_EASE }, last];
  const options = { duration: ms, fill: 'both', direction: reverse ? 'reverse' : 'normal' }, at = up => ({ transform: `translate(${x}px, ${y - up}px) scale(${s})` });
  const turn = (side, deg) => { const folded = { transform: `rotateY(${deg}deg)` }; host.querySelector(side)?.animate(frames(folded, folded, { transform: 'rotateY(0deg)' }), options); };
  host.querySelector('.jacket-label')?.animate([{ opacity: 1 }, { opacity: 0, offset: raise }, { opacity: 0 }], options);  // the label belongs to the shelf
  turn('.jacket-left', -90);
  turn('.jacket-right', 90);
  return host.animate(frames(at(0), at(JACKET_RAISE.px), { transform: 'translate(0px, 0px) scale(1)' }), options);
}
function dropJacket() {
  jacketRun++;
  jacketHost?.remove();
  jacketStill?.remove();
  jacketSlot?.classList.remove('jacket-away');
  jacketHost = jacketSlot = jacketStill = null;
  document.getElementById('detail-overlay')?.classList.remove('jacket-on', 'jacket-over');
}
// A spine pressed on her page: what is open now stays in sight, as it is, until the spine is out of it (her.css)
function takeStill(overlay, place) {
  const still = Object.assign(document.createElement('div'), { className: 'detail-overlay detail-still', inert: true });
  still.setAttribute('aria-hidden', 'true');
  still.append(...overlay.childNodes);
  overlay.after(still);
  putSheet(place, still);  // moved to another parent, what was scrolled starts at the top again
  return still;
}
async function unfoldJacket(start, slot, draw, still) {
  dropJacket();  // also when this page comes without one: what still flies belongs to the page he has just left
  const cover = jacketCover(), to = cover?.getBoundingClientRect();
  if (!start || !to?.width || !to.height) { still?.remove(); return; }
  const run = jacketRun, overlay = document.getElementById('detail-overlay'), ms = draw ? JACKET_MS.draw : JACKET_MS.open, raise = draw ? JACKET_RAISE.draw : JACKET_RAISE.open;
  for (const peek of [document.querySelector('.spine-peek'), still?.querySelector('.spine-peek')]) if (peek) peek.hidden = true;
  jacketHost = buildJacket(start, to);
  jacketSlot = start.at || slot;
  jacketStill = still || null;
  jacketSlot.classList.add('jacket-away');
  for (const el of [overlay, still]) el?.style.setProperty('--jacket-wait', `${start.part === 'spine' ? ms * raise : 0}ms`);  // the shelf stays in sight until the spine is out
  overlay.classList.add(still ? 'jacket-over' : 'jacket-on');
  await moveJacket(jacketHost, start, to, { ms, raise }).finished.catch(() => {});
  if (run !== jacketRun) return;
  jacketHost.remove();
  jacketStill?.remove();
  jacketHost = jacketStill = null;
  overlay.classList.remove('jacket-on', 'jacket-over');  // the slot stays empty as long as the page is open
}
// Call it while the detail page is still there; the function it returns does the way back once the page is gone.
function foldJacket(code) {
  const cover = jacketCover(), scrolled = sheetPlace().sheet;
  const from = cover?.getBoundingClientRect && scrolled < JACKET_SCROLLED ? cover.getBoundingClientRect() : null;
  return async () => {
    dropJacket();
    const slot = jacketSlotOf(code), start = from?.width ? jacketOf(slot, cover) : null;
    if (!start || start.box.bottom < 0 || start.box.top > window.innerHeight || start.box.right < 0 || start.box.left > window.innerWidth) return;
    const run = jacketRun;
    jacketHost = buildJacket(start, from);
    jacketSlot = start.at || slot;
    jacketSlot.classList.add('jacket-away');
    await moveJacket(jacketHost, start, from, { ms: JACKET_MS.close, raise: JACKET_RAISE.open, reverse: true }).finished.catch(() => {});
    if (run === jacketRun) dropJacket();
  };
}
// 再抽一本: the page steps aside while this one goes back, or shows her shelf again if it came from there; openDetail() brings out the next title
async function putJacketBack() {
  const { code, draw } = detailState, back = foldJacket(code), overlay = document.getElementById('detail-overlay'), who = herOf(draw);
  if (who) { showHerShelf(who); jacketSlotOf(code)?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); } else if (overlay) overlay.hidden = true;
  await back();
}
// </jacket>

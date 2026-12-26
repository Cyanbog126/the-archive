// <swipe> The page of a title opened from 片庫, on the phone.
// The titles before and after the open one (overlays.js flipRow) lie beside it in one long strip, each at its own place, and iOS moves the strip under
// the finger. Moved by the page it would jump: Safari draws what a page does 60 times a second, but its own scrolling as often as the
// screen can, up to 120. Where the strip comes to rest is the open title. No page changes its place in the document: the browser would build it anew,
// perhaps under his finger.
const STRIP = { gap: 16, waitMs: 600, restMs: 100 };  // px between two pages (detail.css); the first ones beside it wait until the cover has landed
let strip = null;  // { row, at, width, beside, fill, rest: timers, hand: he moves it, or was the last to, pages: place in the row -> { sheet, html } }
const stripTouch = () => typeof matchMedia === 'function' && matchMedia('(pointer: coarse)').matches;
const stripStep = () => detailHost.clientWidth + STRIP.gap;
const stripNear = () => Math.round(detailHost.scrollLeft / stripStep());
function stripEnd() {
  clearTimeout(strip?.fill);
  clearTimeout(strip?.rest);
  strip = null;
}
function stripPage(at, html) {
  detailHost.insertAdjacentHTML('beforeend', html);
  const sheet = detailHost.lastElementChild;
  sheet.style.setProperty('--at', at);
  strip.pages.get(at)?.sheet.remove();
  strip.pages.set(at, { sheet, html });
}
// For every drawing of the open page (overlays.js). -> whether it lies in the strip
function stripDraw(html) {
  const row = stripTouch() && flipRow(), at = row && row.length > 1 ? row.indexOf(detailState.code) : -1;
  if (strip && strip.row !== row) stripEnd();
  detailHost.classList.toggle('detail-strip', at >= 0);
  if (at < 0) { stripEnd(); return false; }
  const fresh = !strip;
  if (fresh) { strip = { row, beside: 1, pages: new Map() }; detailHost.innerHTML = `<i class="detail-track" style="--n:${row.length}"></i>`; } else if (at !== strip.at) strip.hand = false;  // a key or a button led to it: the strip follows
  strip.at = at;
  if (strip.pages.get(at)?.html !== html) stripPage(at, html);  // else he has come to a page that lay ready: it stays as it is
  for (const [i, { sheet }] of strip.pages) if (i === at) sheet.removeAttribute('aria-hidden'); else sheet.setAttribute('aria-hidden', 'true');
  clearTimeout(strip.fill);
  strip.fill = setTimeout(stripFill, fresh ? STRIP.waitMs : 0);
  return true;
}
// The strip shows the open title. What he moves himself is left alone: also when the page is drawn again meanwhile, say for the answer to 看過
function stripAlign() {
  if (!strip || strip.hand || !detailHost.clientWidth) return;
  strip.width = detailHost.clientWidth;
  stripStay(strip.at * stripStep());
}
function stripStay(x) {
  if (detailHost.scrollLeft !== x) detailHost.scrollLeft = x;
}
function stripFill() {
  if (!strip) return;
  clearTimeout(strip.fill);
  const { row, at, beside, pages } = strip, x = detailHost.scrollLeft;
  for (const [i, { sheet }] of pages) if (Math.abs(i - at) > beside) { sheet.remove(); pages.delete(i); }
  for (const i of [at + 1, at - 1, at + 2, at - 2]) {
    if (!row[i] || pages.has(i) || Math.abs(i - at) > beside) continue;
    stripPage(i, renderDetailSheet(row[i], detailState.sourceTab, [row[i]], detailState.draw, row));
    pages.get(i).sheet.setAttribute('aria-hidden', 'true');
  }
  stripStay(x);  // should the browser have followed one of the pages that came or went
}
function stripCome(at) {  // he has come to this page
  if (at === strip.at || !strip.pages.has(at)) return;
  const x = detailHost.scrollLeft, d = at - strip.at;
  Object.assign(strip, { at, beside: 2 });  // he goes through them: two swipes in quick succession find a page too
  flipDetail(d, { calm: true });
  stripStay(x);
}
const stripRest = () => stripCome(stripNear());
function stripScrolled() {
  if (!strip) return;
  stripTurned();
  if (!strip.hand) { stripAlign(); return; }  // the browser did it, after a turn of the phone
  const off = Math.abs(detailHost.scrollLeft - stripNear() * stripStep());
  clearTimeout(strip.rest);
  if (!off) stripRest(); else if (off <= 1) strip.rest = setTimeout(stripRest, STRIP.restMs);  // WebKit on the Mac may stop one px short. scrollend is no help: it also comes before the last bit
}
function stripDown(e) {
  if (!strip) return;
  stripTurned();
  if (strip.hand && e.type === 'pointerdown') stripRest();  // the next swipe begins before the last one has come to rest
  strip.hand = true;
  stripFill();  // also when he is quicker than the wait after opening
}
function stripTurned() {  // the phone. The bars of Safari change only the height
  if (!strip || detailHost.clientWidth === strip.width) return;
  strip.hand = false;
  stripAlign();
}
// </swipe>

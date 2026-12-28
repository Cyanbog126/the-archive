const D = JSON.parse(document.getElementById('data').textContent);
if (typeof disguise === 'object') disguise.learn(D);  // whom and what 外出模式 has to replace
// A big cover that fails falls back to the small picture: a 404, or FANZA's redirect to its 90px "now printing"
// placeholder (loads fine, so check the size). load/error don't bubble, so listen in capture.
// The shelf cuts the spine out of the middle, so it keeps only scans with a jacket's shape (800 x 538); others have none.
const JACKET_SHAPE = [1.46, 1.52];
function coverFallback(e) {
  const img = e.target;
  if (img.tagName !== 'IMG' || !('fallback' in img.dataset)) return;
  const shape = img.naturalWidth / img.naturalHeight, fits = !('spine' in img.dataset) || (shape > JACKET_SHAPE[0] && shape < JACKET_SHAPE[1]);
  if (e.type === 'load' && img.naturalWidth >= 300 && fits) return;
  const fb = img.dataset.fallback; delete img.dataset.fallback; img.classList.remove('pl');
  if (fb) img.src = fb; else img.remove();
}
document.addEventListener('error', coverFallback, true);
document.addEventListener('load', coverFallback, true);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = v => Number(v) || 0;  // never put a value from the data into the page raw
const safeUrl = u => /^https?:\/\//i.test(String(u ?? '')) ? esc(u) : '';  // anything else (javascript:, data:) is dropped
const isFc2 = code => /^FC2/i.test(code);
// JavDB lists FC2 titles without "PPV": FC2-PPV-1234567 -> FC2-1234567
const codeUrl = c => 'https://javdb.com/search?q=' + encodeURIComponent(String(c).replace(/^FC2-PPV-/i, 'FC2-')) + '&f=all';
const actUrl = n => 'https://javdb.com/search?q=' + encodeURIComponent(queryName(n)) + '&f=actor';
// The same matching of names as app/people.py: every part of 新名（旧名） counts
const nkey = s => String(s || '').toLowerCase().replace(/[ ・·　]/g, '');
const nameKeys = n => [nkey(n), ...String(n || '').split(/[（）()]/).map(nkey)].filter(Boolean);
// Every name she goes by, with the ones the user put together (app/aliases.py), and all of it with the readings, for searching
const herNames = a => [a.kanji, ...(a.also || []).flatMap(b => [b.name, b.now])].filter(Boolean);
const herWords = a => [...herNames(a), ...[a, ...(a.also || [])].flatMap(b => [b.kana, b.romaji])].filter(Boolean);
// Links remember the number, including after a change of lead. A unique heading can still serve as a shelf and chart label.
const herRef = a => a.id == null ? a.kanji : '@' + a.id;
const byPerson = new Map(), byHeading = new Map();
for (const a of D.actresses || []) {
  byPerson.set(herRef(a), a);
  for (const b of a.also || []) if (b.number || b.id) byPerson.set('@' + (b.number || b.id), a);
  if (!byHeading.has(a.kanji)) byHeading.set(a.kanji, []);
  byHeading.get(a.kanji).push(a);
}
const hasTwins = name => byHeading.get(name)?.length > 1;
const herGroup = a => hasTwins(a.kanji) ? herRef(a) : a.kanji;
const herLabel = key => {
  const a = byPerson.get(key);
  if (!a) return key;
  return hasTwins(a.kanji) ? a.kanji + ' · ' + a.codes[0] : a.kanji;
};
function isHer(a, name) {
  const who = byPerson.get(name) || byHeading.get(name)?.[0];
  return who ? herRef(a) === herRef(who) : herRef(a) === name || herNames(a).includes(name);
}
const queryName = n => String(n).split(/[（(]/)[0].trim() || String(n).trim();
// Whose picture a box holds, for 外出模式: disguise.js puts an invented one there (--of), and where that fails a plain colour shows (--tone, outing.css).
// The colour follows the name or code, so a title keeps it from page to page; the last step throws neighbours like ABC-101 and ABC-102 far apart.
const tone = key => { let h = 0; for (const c of nkey(key)) h = (h * 31 + c.codePointAt(0)) % 360; return `--tone:${h * 137 % 360};--of:&quot;${encodeURIComponent(key ?? '')}&quot;`; };
const isOuting = () => !!document.documentElement.classList?.contains('outing');
// For a picture that has to be there at once and so is not a lazy one: while it is hidden it has to be one, or it would be fetched all the same.
const lazyOut = () => isOuting() ? ' loading="lazy"' : '';
const face = (n, photo) => `<div class="face" style="${tone(n)}">${esc((n || '?')[0])}${photo ? `<img loading="lazy" src="${esc(photo)}" alt="" onerror="this.remove()">` : ''}</div>`;
const askRight = () => `請在 NAS 上讓編號 ${num(D.about?.account)} 的帳號可以讀取影片資料夾和裡面的檔案，再重新掃描。`;
// Why nothing was found in a folder: no right to read it is one reason, a wrong path or a disk that is away another
const unreadSays = () => num(D.about?.denied) ? `資料夾沒有權限讀。${askRight()}` : '資料夾讀不到。請看 NAS 的硬碟有沒有接上、Docker 設定檔裡的路徑對不對，再重新掃描。';
const emptySays = 'Docker 設定檔裡冒號前面的路徑打錯的話，看起來也會是空的。';
const lockedHtml = () => SERVER && num(D.about.locked) ? `<p class="note">有 ${num(D.about.locked)} 個影片檔沒有權限讀，現在播不了。${askRight()}</p>` : '';
const SERVER = !!D.about?.server, PC = SERVER ? ' NAS ' : '電腦';  // the program runs on a NAS (remote.py): there is no screen on which it could open anything
const PHONE = !!D.about?.phone;  // this page is on a phone: it looks, plays and marks, everything else is done at the computer
const DESK = SERVER ? '管理頁' : '電腦';  // where the settings are, as a phone is told
// Every change goes to the server. The header keeps other web pages from sending one: a browser asks first before it adds it.
const HEADERS = { 'Content-Type': 'application/json', 'X-Shelf': '1' };
if (SERVER && !PHONE) {  // the cookie alone does nothing there, see remote.py
  const key = () => { try { return localStorage.getItem('shelf-key') || ''; } catch { return ''; } };
  Object.defineProperty(HEADERS, 'X-Shelf-Key', { enumerable: true, get: key });  // read anew each time: he may have logged in again in another tab
  if (!key()) location.replace('/login');
}
// Everything the page asks goes through here: a NAS that does not know this browser any more sends it to the first page.
async function reach(path, options = {}) {
  const r = await fetch(path, { cache: 'no-store', headers: HEADERS, ...options });
  if (r.status === 401) location.href = '/login';
  return r;
}
const HTTP_SAYS = { 400: '內容不對', 403: '沒有權限', 404: '找不到', 409: '另一件事還沒做完' };
async function ask(path, body, options = {}) {  // -> { said } or { error }; neither when it was called off
  try {
    const r = await reach(path, { method: 'POST', body: JSON.stringify(body), ...options });
    const said = await r.json().catch(() => null);
    return r.ok && said ? { said } : { error: said?.error || HTTP_SAYS[r.status] || `沒有成功（${r.status}）` };
  } catch (e) {
    return e?.name === 'AbortError' ? {} : { error: SERVER ? '連不到程式，它在 NAS 上是不是停了？' : '連不到程式，電腦上的視窗是不是關掉了？' };
  }
}
async function send(path, body, options) {  // -> what the server says; null = it failed, and he has been told why
  const { said = null, error } = await ask(path, body, options);
  if (error) alertBox(error); else if (send.failed) document.getElementById('msg').hidden = true;  // it works now: the last complaint goes
  send.failed = !!error;
  return said;
}
const fillPart = (key, html) => { const el = document.querySelector(`[data-${key}]`); if (el) el.innerHTML = html; return el; };
function copyByHand(text) {  // a phone gets the page without https, and browsers keep navigator.clipboard from such pages
  const box = Object.assign(document.createElement('textarea'), { value: text, readOnly: true });
  box.style.cssText = 'position: fixed; top: 0; opacity: 0; font-size: 16px';  // smaller letters make iPhones zoom in
  document.body.append(box);
  box.select();
  const done = document.execCommand('copy');
  box.remove();
  return done ? Promise.resolve() : Promise.reject(new Error('copy'));
}
const copyCode = code => (navigator.clipboard ? navigator.clipboard.writeText(code) : copyByHand(code)).then(() => alertBox('已複製 ' + code), () => alertBox('複製失敗，瀏覽器不允許'));
const lessMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
function alertBox(msg) {
  const n = document.getElementById('msg'); n.textContent = msg; n.hidden = false;
  clearTimeout(alertBox.t); alertBox.t = setTimeout(() => { n.hidden = true; }, 6000);
}
const byCode = Object.fromEntries(D.titles.map(t => [t.code, t]));
// One control per choice instead of a row of pills: it shows the current value and lists the rest when pressed. on = not the default.
const menu = (key, label, now, body, on = false) =>
  `<details class="menu${on ? ' menu-on' : ''}" data-menu="${key}"><summary><span class="menu-label">${label}</span>${now ? `<b class="menu-now">${esc(now)}</b>` : ''}</summary><div class="menu-list">${body}</div></details>`;
const about = html => menu('about', '說明', '', `<div class="menu-text">${html}</div>`);
const pageTools = (...tools) => `<div class="page-tools">${tools.join('')}</div>`;
// A long list is drawn only as far as he can see and a little further: thousands of cards at once cost time with every press and every line he scrolls.
// The place of the rest is kept free, so that the scroll bar is as long as the whole list. A card is drawn when its turn comes, so it knows the latest that was seen.
const LIST_FIRST = 60, LIST_STEP = 60, LIST_AHEAD = 2;  // LIST_AHEAD: this many screens below the window are ready
let listRest = [], listDrawn = 0, listSoon = false;  // listRest: functions that draw what is still missing
function longList(name, cards, first = LIST_FIRST) {
  listRest = cards.slice(first);
  listDrawn = cards.length - listRest.length;
  return `<div class="${name}"${listRest.length ? ' data-more="1"' : ''}>${cards.slice(0, first).map(draw => draw()).join('')}</div>`;
}
const listGrid = () => document.querySelector('#view [data-more]');
function listReach(grid) {  // where the drawn part begins and ends in the window
  const { top } = grid.getBoundingClientRect(), end = grid.lastElementChild?.getBoundingClientRect().bottom ?? top;
  return { top, end, high: Math.max(0, end - top) };
}
function fillList(count = LIST_STEP) {  // the next ones
  const grid = listGrid(), part = grid ? listRest.slice(0, count) : [];
  listRest = grid ? listRest.slice(count) : [];
  listDrawn += part.length;
  grid?.insertAdjacentHTML('beforeend', part.map(draw => draw()).join(''));
  if (!listRest.length && grid) { delete grid.dataset.more; grid.style.minHeight = ''; }
}
const fillTo = i => { if (i >= listDrawn) fillList(Math.max(LIST_STEP, i + 1 - listDrawn)); };  // the card with this number is there afterwards
function fillDown(y) {  // down to this line of the window. As many at a time as should do, going by those that are there
  for (let grid; listRest.length && (grid = listGrid());) {
    const { end, high } = listReach(grid);
    if (end >= y) return;
    fillList(high ? Math.max(LIST_STEP, Math.ceil((y - end) * listDrawn / high)) : LIST_STEP);
  }
}
function keepFree() {
  const grid = listRest.length ? listGrid() : null, high = grid ? listReach(grid).high : 0;
  if (high) grid.style.minHeight = `${Math.round(high * (listDrawn + listRest.length) / listDrawn)}px`;
  return high > 0;
}
function fillLater() {  // after a page was drawn, and whenever he has moved
  if (listSoon || !listRest.length) return;
  const grid = listGrid(), low = () => window.innerHeight * (1 + LIST_AHEAD), reach = grid && listReach(grid);
  if (!reach?.high || reach.end >= low()) return;  // not in sight at all, or far enough
  listSoon = true;
  requestAnimationFrame(() => setTimeout(() => { listSoon = false; fillDown(low()); keepFree(); }));
}
window.addEventListener('scroll', fillLater, { passive: true });
window.addEventListener('resize', () => { keepFree(); fillLater(); });
function goDown(y) {  // down to where he was: the list has to reach that far first
  fillDown(y - window.scrollY + window.innerHeight);
  keepFree();
  window.scrollTo(0, y);
}
const state = {
  tab: 'library', q: '',
  libTags: new Set(), libTagDrawer: false, libTagFilter: '',
  libMaker: null, libLabel: null, libSeries: null, libDirector: null,
  libYearMin: null, libYearMax: null, libRuntime: null, libAdded: null, libExtraActs: new Set(),
};
try { const saved = localStorage.getItem('shelf-tab'); if (saved) state.tab = saved; } catch (e) {}  // checked against R in render()
document.getElementById('stats').textContent = [`片庫 ${num(D.stats.films)} 部`, `查到資料 ${num(D.stats.found)} 部`, D.stats.strays ? `認不出番號 ${num(D.stats.strays)} 個檔案` : ''].filter(Boolean).join(' · ');

// Tags count and filter by their Japanese name; the page shows the Chinese one with the Japanese as tooltip (app/data/genres_zh.tsv).
const GENRE_ZH = D.genre_zh || {};
const GENRE_ALIASES = D.genre_aliases || {};
const genreZh = g => GENRE_ZH[g] || g;
const genreAliases = g => GENRE_ALIASES[g] || [];
const genreSearchText = g => {
  const z = genreZh(g), al = genreAliases(g);
  return [g, z !== g ? z : '', ...al].filter(Boolean).join('|');
};
const PTAG_JA = Object.entries(D.person_tag_labels || {}).reduce((m, [ja, zh]) => { (m[zh] ||= []).push(ja); return m; }, {});

// For searching only: characters that are the same one in traditional, simplified and Japanese writing
const FOLD = Object.create(null);
for (const g of String(D.kanji_fold || '').split(' ')) {
  if (!g) continue;
  const chs = [...g];
  for (let i = 1; i < chs.length; i++) FOLD[chs[i]] = chs[0];
}
const foldKanji = s => String(s ?? '').normalize('NFKC').replace(/[^\x00-\x7F]/gu, c => FOLD[c] || c);
// Words separated by spaces must ALL match; each may hit any field. Hyphens, spaces and ・ are ignored on both sides, so abc123 finds ABC-123.
const qkey = s => foldKanji(s).toLowerCase().replace(/[-_\s・·　]/g, '');
const matchTagQuery = (haystack, query) => {
  const words = String(query || '').trim().split(/\s+/).map(qkey).filter(Boolean);
  if (!words.length) return true;
  const h = qkey(haystack);
  return words.every(w => h.includes(w));
};
function matchQ(...fields) {
  const words = foldKanji(state.q).trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const plain = fields.map(f => foldKanji(f).toLowerCase());
  const compact = plain.map(s => s.replace(/[-_\s・·　]/g, ''));
  return words.every(w => {
    const k = w.replace(/[-_\s・·　]/g, '');
    return plain.some(f => f.includes(w)) || (k && compact.some(f => f.includes(k)));
  });
}

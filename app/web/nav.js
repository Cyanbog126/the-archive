// The places; a place with several pages shows them in a line below the top bar.
const NAV_GROUPS = {
  library: { label: '片庫', pages: { library: '片庫', copies: '多個版本', missing: '未查到' } },
  actresses: { label: '女優', pages: { actresses: '女優' } },
  analysis: { label: '分析', pages: { analysis: '片庫分析' } },
  links: { label: '丟連結', pages: { links: '丟連結' } },
  settings: { label: '設定', pages: { settings: '設定', rename: '改名', grow: '擴充', help: '說明', start: '開始用' } },
};
if (PHONE) {
  delete NAV_GROUPS.settings;
  delete NAV_GROUPS.library.pages.missing;
  delete NAV_GROUPS.library.pages.copies;
  document.querySelector('nav .tab[data-group="settings"]').remove();
}
const PAGE_COUNT = {
  library: () => (D.library || []).length,
  copies: () => copiesFilms().length,
  missing: () => missingCount(),
  actresses: () => D.actresses.length,
};
const PAGE_WHEN = { copies: () => copiesFilms().length, missing: () => missingCount(), rename: () => (D.library || []).length, start: () => false };  // these only when there is something to say
const groupPages = group => Object.keys(NAV_GROUPS[group].pages).filter(page => !PAGE_WHEN[page] || PAGE_WHEN[page]() || state.tab === page);
const groupOf = page => Object.keys(NAV_GROUPS).find(group => page in NAV_GROUPS[group].pages);
let navLast = {};  // place -> page used last in it
try { navLast = JSON.parse(localStorage.getItem('shelf-nav') || '{}') || {}; } catch (e) {}
const lastPage = group => groupPages(group).includes(navLast[group]) ? navLast[group] : groupPages(group)[0];

// 外出模式: a collection of comics has no folders, downloads or settings (outing.css takes their buttons away)
const OUT_PAGES = ['library', 'actresses', 'analysis'], hiddenOut = page => !OUT_PAGES.includes(page);
// Switched by itself because he went to another window, often to copy what he wants to paste here: with the switch off he is on his page again, and what he
// had typed is still there. It is kept in the memory of this page only.
let leftPage = null;  // { page, typed: [[which box, what it said], …] }
const typedBoxes = () => [...document.querySelectorAll('#view :is(input:not([type="checkbox"], [type="radio"], [type="file"]), textarea)')];
const boxName = el => [el.form?.className, el.form?.dataset.film, el.form?.dataset.path, el.name, el.getAttribute('aria-label')].join('|');
function leaveHiddenPage(byItself = false) {
  document.getElementById('msg').hidden = true;  // it may name a file
  if (!hiddenOut(state.tab)) return;
  const left = byItself ? { page: state.tab, typed: typedBoxes().filter(el => el.value !== el.defaultValue).map(el => [boxName(el), el.value]) } : null;
  openTab('library');
  leftPage = left;
}
function returnToPage() {
  const left = leftPage;
  leftPage = null;
  if (!left || state.tab !== 'library') return;  // he went on by himself
  openTab(left.page);
  const boxes = typedBoxes();
  for (const [name, text] of left.typed) { const at = boxes.findIndex(el => boxName(el) === name); if (at >= 0) boxes.splice(at, 1)[0].value = text; }
}

// 離開時自動切換: the program keeps it for the computer and its phones; askJob() brings it to every page
let outingSaves = 0, outingSaving = 0;  // an answer that was asked for before the last press was kept says nothing any more
async function saveOutingAuto(on) {
  const n = ++outingSaves;
  outingSaving++;
  const said = await send('/api/settings', { outing: on });
  outingSaving--;
  if (n !== outingSaves) return;
  outingSaves++;
  globalThis.keepOutingAuto?.(said ? on : !on);
}
function hearOuting(on, saves) { if (saves === outingSaves && !outingSaving && typeof on === 'boolean') globalThis.keepOutingAuto?.(on); }

// A phone that lies open hears of the choice before it is left for the first time
const OUTING_ASK_MS = 20000;
async function askOutingAuto() {
  const saves = outingSaves;
  try {
    const r = await fetch('/api/status', { cache: 'no-store' }), said = r.ok && await r.json();
    if (said) hearOuting(said.outing, saves);
  } catch (e) {}  // the computer is off
}

const pageScroll = {};
function openTab(page) {
  if (isOuting() && hiddenOut(page)) page = 'library';  // the last page of a place may be one of them
  const again = page === state.tab;
  pageScroll[state.tab] = window.scrollY;
  cancelPlayPoll();
  closeDetail({ fold: false });
  state.tab = page;
  try { localStorage.setItem('shelf-tab', state.tab); } catch (err) {}
  const y = again ? 0 : pageScroll[page] || 0;
  render(y);
  window.scrollTo(0, y);
}
// Called by every render(): the page may also have been switched by a filter in the detail view or by 片庫分析.
function syncNav() {
  const here = groupOf(state.tab), root = document.documentElement;
  if (navLast[here] !== state.tab) {
    navLast = { ...navLast, [here]: state.tab };
    try { localStorage.setItem('shelf-nav', JSON.stringify(navLast)); } catch (e) {}
  }
  root.dataset.page = state.tab;
  root.dataset.group = here;
  document.querySelectorAll('nav .tab[data-group]').forEach(b => {
    const { group } = b.dataset;
    b.dataset.tab = lastPage(group);
    if (group === 'links') b.hidden = !linksOn;
    if (group === here) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  });
  document.getElementById('page-name').textContent = NAV_GROUPS[here].label;
  const pages = groupPages(here), sub = document.getElementById('subnav');
  sub.dataset.alone = pages.length > 1 ? '' : '1';
  sub.innerHTML = pages.map(page => {
    const count = PAGE_COUNT[page]?.(), text = NAV_GROUPS[here].pages[page] + (count ? `<i>${num(count)}</i>` : '');
    return pages.length > 1 ? `<button class="tab" type="button" data-tab="${page}"${page === state.tab ? ' aria-current="page"' : ''}>${text}</button>` : `<span>${text}</span>`;
  }).join('');
}
// The line that stays under the top bar: the pages with the tools beside them, or in a narrow window the tools alone. Called by every render().
const stays = el => el?.offsetHeight > 0 && getComputedStyle(el).position === 'sticky';
let barHeight = 0;
function syncBar() {
  const height = [document.getElementById('subnav'), document.querySelector('.page-tools')].find(stays)?.offsetHeight || 0;
  if (height !== barHeight) { barHeight = height; document.documentElement.style.setProperty('--bar-h', height + 'px'); }
}
const pinnedEdge = () => document.querySelector('header').offsetHeight + barHeight;
// The phone has a bar at the bottom too
const lowerEdge = () => { const bar = document.querySelector('header nav'); return bar && getComputedStyle(bar).position === 'fixed' ? bar.getBoundingClientRect().top : window.innerHeight; };
// Where a list begins: its tools have just reached the top bar. A new order or filter chosen further down goes back to there.
const listTop = () => { const pages = document.getElementById('subnav'); return stays(pages) ? 0 : pages?.offsetHeight || 0; };
function toListTop() { const top = listTop(); if (window.scrollY > top) window.scrollTo(0, top); }
// Words typed in the top bar, or taken away again, make another list too. 片庫分析 stays: they only narrow the charts in front of him.
const forgetPlaces = () => { for (const page of Object.keys(pageScroll)) if (page !== 'analysis') delete pageScroll[page]; };  // another search: their lists change as well
function searchFor(text) {
  if (text === state.q) return;  // Safari says a character twice, and letters he takes back were never searched for
  state.q = text;
  forgetPlaces();
  if (['settings', 'rename', 'grow', 'help', 'links', 'start'].includes(state.tab)) { openTab('library'); return; }  // nothing to find there
  if (state.tab !== 'analysis') toListTop();  // first, so that the new list is drawn for the top
  render();
}
function clearSearch() {  // on the way to a list that has nothing to do with the words
  state.q = '';
  forgetPlaces();
  document.getElementById('q').value = '';
  document.documentElement.dataset.search = '';
}
// Phone: the search box takes the place of the title. Closing it clears the filter, so no hidden filter stays on.
function setSearch(open) {
  const box = document.getElementById('q');
  document.documentElement.dataset.search = open ? '1' : '';
  if (open) { box.focus(); return; }
  if (!state.q && !box.value) return;
  box.value = '';
  searchFor('');
}
// --- the page is loaded again ---
// iOS throws away a page that waits in the background and loads it when he returns. What he had picked is kept in the entry of the history,
// beside the title that is open; localStorage has the rest anyway (order, view, 觀看 …). Kinds first: an older page may have written something else.
const PLACE_FITS = {
  text: v => typeof v === 'string',
  year: v => Number.isInteger(v),
  range: v => Array.isArray(v) && v.length === 2 && Number.isInteger(v[0]) && (v[1] === Infinity || Number.isInteger(v[1])),
  names: v => v instanceof Set && [...v].every(x => typeof x === 'string'),
  sort: v => Object.hasOwn(SORTS, v),
  watch: v => v === null || Object.hasOwn(LIB_WATCH_SEG, v),  // 分析 can hand over one that localStorage does not know
};
const PLACE_STATE = {
  text: ['q', 'libAct', 'libSub', 'libMaker', 'libLabel', 'libSeries', 'libDirector', 'libAdded', 'libFilter', 'ptag'],
  year: ['libYearMin', 'libYearMax'], range: ['libRuntime'], names: ['libTags', 'libExtraActs'], sort: ['sort'], watch: ['libWatch'],
};
const PLACE_ANALYSIS = {
  text: ['maker', 'label', 'series', 'director', 'added', 'sub', 'watch', 'addedMode', 'unwatchedSort', 'ratingTab', 'tagFilter'],
  year: ['yearMin', 'yearMax'], range: ['runtime'], names: ['actresses', 'tags'],
};
const placeKeys = kinds => Object.entries(kinds).flatMap(([kind, keys]) => keys.map(key => [key, PLACE_FITS[kind]]));
const placeTake = (from, kinds) => Object.fromEntries(placeKeys(kinds).map(([key]) => [key, from[key]]));
function placePut(to, kinds, kept) {
  for (const [key, fits] of placeKeys(kinds)) if (kept?.[key] !== undefined && fits(kept[key])) to[key] = kept[key];
}
function keepPlace() {
  const place = {
    tab: state.tab, y: window.scrollY, pages: pageScroll, ...sheetPlace(), shuffles,
    state: placeTake(state, PLACE_STATE), analysis: placeTake(anaState(), PLACE_ANALYSIS), expanded: { ...anaState().expanded },
  };
  try { history.replaceState({ ...history.state, place }, ''); } catch (e) {}
}
function recallPlace() {  // -> how far down he was
  const { place: kept, ...entry } = history.state || {};
  if (!kept || !Object.hasOwn(R, kept.tab)) return { y: 0 };
  try { history.replaceState(entry, ''); } catch (e) {}  // taken out first: should it ever break the page, the next try starts clean
  state.tab = kept.tab;
  placePut(state, PLACE_STATE, kept.state);
  placePut(anaState(), PLACE_ANALYSIS, kept.analysis);
  for (const [key, on] of Object.entries(kept.expanded || {})) if (typeof on === 'boolean') anaState().expanded[key] = on;
  for (const [page, y] of Object.entries(kept.pages || {})) if (num(y) > 0) pageScroll[page] = num(y);
  for (const [scope, ranks] of Object.entries(kept.shuffles || {})) if (ranks instanceof Map) shuffles[scope] = ranks;
  document.getElementById('q').value = state.q;
  if (state.q) document.documentElement.dataset.search = '1';
  return { y: num(kept.y), sheet: num(kept.sheet), along: num(kept.along) };
}

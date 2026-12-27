// <her> 女優頁: a card on 女優, or her name on a title, opens her own page in the sheet of a title, so going back and ✕ work alike.
// Her titles stand on one shelf in the order of release; below it what she made that he has not, out of the weekly file of r18.dev.
const HER_KEY = 'her:';  // her:@number (formerly her:NAME) stands where a title has its code
const HER_SHELF_LEAST = 8;  // fewer titles show their covers instead
const herOf = key => String(key ?? '').startsWith(HER_KEY) ? String(key).slice(HER_KEY.length) : '';
function herListed(name) {  // her record; a former name that two of them had once says nothing
  if (byPerson.has(name)) return byPerson.get(name);
  if (byHeading.has(name)) return hasTwins(name) ? undefined : byHeading.get(name)[0];
  const keys = nameKeys(name), same = D.actresses.filter(a => herNames(a).flatMap(nameKeys).some(k => keys.includes(k)));
  return same.length === 1 ? same[0] : undefined;
}
const herShown = name => herPerson(name)?.kanji || name;  // the page may have been opened under another of her names
const herKey = name => {
  const a = herListed(name);
  return HER_KEY + (a ? herRef(a) : name);
};
const herKnown = name => hasTwins(name) || !!herListed(name) || [...Object.values(D.library_meta || {}), ...AWAY.values()].some(t => (t.actresses || []).some(a => isHer(a, name)));
// The newest first; without a date it comes last. 合集 do not count, as in 片庫.
function herTitles(name) {
  if (hasTwins(name)) return [];
  const a = herListed(name);
  if (a) name = herRef(a);
  const when = r => String(libTitle(r).release || '');
  return (D.library || []).filter(r => libCastHas(libTitle(r), name)).sort((x, y) => when(y).localeCompare(when(x)) || x.code.localeCompare(y.code));
}
// --- what she made that he has not ---
const AWAY = new Map();  // code -> a title that is not in the library: what her list says, and all that is known (whole) once he has opened it
const herLacks = new Map();  // her link -> { rows, soon }, { error }, or {} while the answer is on its way
const HER_LISTS = { lacks: 10, soon: 4 }, HER_MORE = 60;  // so many lines first, and with each press
const today = () => { const d = new Date(), two = n => String(n).padStart(2, '0'); return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`; };
const herPerson = name => herListed(name) || [...AWAY.values()].flatMap(t => t.actresses).find(a => isHer(a, name));
function learnAway(titles) {
  for (const t of titles) if (!AWAY.get(t.code)?.whole) AWAY.set(t.code, t);
  if (typeof disguise === 'object') disguise.learn({ ...D, away: [...AWAY.values()] });
}
async function herAsk(name) {  // once for each of them, as long as the page is open
  if (hasTwins(name) || herLacks.has(name)) return;
  herLacks.set(name, {});
  const id = herPerson(name)?.id, shown = herShown(name);
  const { said, error } = await ask('/api/works', { name: shown, ...(typeof id === 'number' ? { id } : {}) });
  if (said) {
    const day = today(), rows = said.works.map(t => ({ ...t, actresses: [{ kanji: shown, id }] }));
    learnAway(rows);
    herLacks.set(name, { rows: rows.filter(t => t.release <= day), soon: rows.filter(t => t.release > day).reverse() });  // soon: the next one first
  } else herLacks.set(name, { error });
  if (herOf(detailState.code) === name) herFill(name);
  if (!said) herLacks.delete(name);  // the next look asks again
}
function herFill(name) {
  fillPart('her-sum', herSum(name));
  fillPart('her-lacks', herLacksHtml(name));
}
const herLine = t => `<div class="her-line"><button class="her-open" type="button" data-detail-code="${esc(t.code)}"><span class="her-pic" style="${tone(t.code)}">${t.thumb ? `<img loading="lazy" src="${esc(t.thumb)}" alt="">` : ''}</span>` +
  `<span class="her-code"><b>${esc(t.code)}</b><small>${esc(t.release)}</small></span><span class="her-title" lang="ja">${esc(t.title)}</span></button>` +
  `<button class="her-link" type="button" data-detail-copy="${esc(t.code)}" title="複製番號">複製</button></div>`;
function herList(name, key, title, small, rows) {
  if (!rows?.length) return '';
  const shown = state.herShown?.[`${key}:${name}`] || HER_LISTS[key], left = rows.length - shown;
  return `<section class="detail-sec"><div class="detail-sec-head"><h3>${title} <small>${rows.length} 部${small}</small></h3></div><div class="her-lines">${rows.slice(0, shown).map(herLine).join('')}</div>` +
    `${left > 0 ? `<button class="her-link her-more" type="button" data-her-more="${key}">再看 ${Math.min(left, HER_MORE)} 部</button>` : ''}</section>`;
}
function herLacksHtml(name) {
  const { rows, soon, error } = herLacks.get(name) || {};
  if (error) return `<p class="her-note">${esc(error)}</p>`;
  if (!rows) return '<p class="her-note her-wait">正在找其他作品…</p>';
  return herList(name, 'lacks', '沒收到的', '，不含合集、精選和短片', rows) + herList(name, 'soon', '即將發售', '', soon);
}
function herSum(name) {
  const have = herTitles(name).length, lack = herLacks.get(name)?.rows?.length, together = Object.values(D.library_meta || {}).some(t => (t.actresses || []).some(a => isHer(a, name)));
  return (have ? `片庫 ${have} 部` : together ? '片庫裡只有合集' : '片庫裡還沒有') + (lack ? `<span> · </span>沒收到 ${lack} 部` : '');
}
async function openAway(code, trigger) {  // the list says little about it: the rest comes now
  const t = AWAY.get(code), from = detailState.code;
  if (!t.whole) {
    const said = await send('/api/work', { code, number: t.number });
    if (!said) return;
    AWAY.set(code, { ...said, release: t.release, number: t.number, whole: true });
    learnAway([]);
    if (detailState.code !== from) return;  // he has gone on
  }
  goDetail(code, { trigger });
}

// --- the page ---
const herPicture = t => t.cover ? `<img loading="lazy" class="pl" src="${esc(t.cover)}" data-fallback="${esc(t.thumb)}" alt="">` : t.thumb ? `<img loading="lazy" src="${esc(t.thumb)}" alt="">` : '';
const herHead = (name, stack) => `<div class="detail-head"><div class="detail-code-group">${detailBack(stack)}<h2 class="her-name" lang="ja">${esc(queryName(herShown(name)))}</h2></div>` +
  `<div class="detail-head-actions"><a class="detail-ext" href="${actUrl(herShown(name))}" target="_blank" rel="noopener">JavDB</a>` +
  `<button type="button" class="detail-close" data-detail-close="1" aria-label="關閉">✕</button></div></div>`;
function herHero(name, a) {
  const reading = [a?.kana, a?.romaji].filter(Boolean).join(' · '), names = [...herShown(name).split(/[（）()]/).slice(1), ...(a?.also || []).map(b => b.now || b.name)].filter(n => n && nkey(n) !== nkey(herShown(name)));
  const traits = (a?.person_tags || []).map(esc).join(' · ');
  return `<div class="her-hero">${face(herShown(name), a?.photo || knownActressPhoto(name))}<div class="her-text"><p class="her-sum" data-her-sum="1">${herSum(name)}</p>` +
    `${reading ? `<p class="reading">${esc(reading)}</p>` : ''}${names.length ? `<p class="reading" lang="ja">又名 ${esc([...new Set(names)].join('・'))}</p>` : ''}${traits ? `<p class="her-kept"><span class="tag-trait">${traits}</span></p>` : ''}</div></div>${aliasHtml(name, a)}`;
}
function herCover(r) {
  const t = libTitle(r);
  return `<button type="button" class="detail-sim-card" data-detail-code="${esc(r.code)}"><div class="detail-sim-cover" style="${tone(r.code)}">${herPicture(t) || `<div class="detail-sim-ph">${esc(r.code)}</div>`}` +
    `${seenBar(seenPart(WATCH[r.code]))}</div><div class="detail-sim-body"><div class="detail-sim-code"><span>${esc(r.code)}</span></div><div class="detail-sim-title">${esc(t.title_zh || t.title || '')}</div></div></button>`;
}
function herHave(name, rows) {
  if (!rows.length) return '';
  const section = (title, small, body, cls = '') => `<section class="detail-sec${cls}"><div class="detail-sec-head"><h3>${title}${small ? ` <small>${small}</small>` : ''}</h3>` +
    `<button class="her-link" type="button" data-her-library="1">在片庫只看她</button></div>${body}</section>`;
  if (rows.length < HER_SHELF_LEAST) return section('作品', '', `<div class="detail-sim-grid">${rows.map(herCover).join('')}</div>`, ' her-covers');
  const years = new Map();
  for (const r of rows) { const year = String(libTitle(r).release || '').match(/^\d{4}/)?.[0] || '沒有日期'; years.set(year, [...(years.get(year) || []), r]); }
  const board = [...years].map(([year, own]) => `<div class="her-year"><div class="her-row">${own.map(libSpine).join('')}</div><small>${year}</small></div>`).join('');
  return section('她的書架', '照發售日，新的在前', `<div class="her-board"><div class="her-shelf">${shelfDraw(name)}${board}</div><div class="spine-peek" aria-hidden="true" hidden></div></div>`);
}
function renderHer(name, stack = [herKey(name)]) {
  const body = hasTwins(name) ? twinsHtml(byHeading.get(name)) :
    `${herHero(name, herPerson(name))}${herHave(name, herTitles(name))}<div class="her-lacks" data-her-lacks="1">${herLacksHtml(name)}</div>`;
  return `<div class="detail-sheet her-sheet" role="dialog" aria-modal="true" aria-label="${esc(queryName(herShown(name)))}" tabindex="-1">${herHead(name, stack)}` +
    `<div class="detail-body">${body}</div></div>`;
}

// --- what he presses on it ---
const openHer = (name, trigger) => goDetail(herKey(name), { trigger, sourceTab: state.tab });
function herMore(name, key) {
  const id = `${key}:${name}`, before = state.herShown?.[id] || HER_LISTS[key];
  state.herShown = { ...state.herShown, [id]: before + HER_MORE };
  herFill(name);
  document.querySelector(`[data-her-lacks] [data-her-more="${key}"]`)?.closest('section').querySelectorAll('.her-open')[before]?.focus({ preventScroll: true });
}
function herInLibrary(name) {  // all other filters come off, so he finds as many as her page says
  clearSearch();
  libClearFilters();
  const a = herListed(name);
  libPickActs([a ? herGroup(a) : name]);
  delete pageScroll.library;
  openTab('library');
}
function herClick(e) {  // -> whether the press was for her page
  const at = sel => e.target.closest?.(sel), name = herOf(detailState.code), title = at('[data-detail-code]');
  if (title) { (AWAY.has(title.dataset.detailCode) ? openAway : (code, trigger) => goDetail(code, { trigger }))(title.dataset.detailCode, title); return true; }
  if (!name) return false;
  const more = at('[data-her-more]');
  if (more) { herMore(name, more.dataset.herMore); return true; }
  if (at('[data-her-library]')) herInLibrary(name);
  else if (at('[data-lib-draw]')) drawTitle();
  else return false;
  return true;
}
// </her>

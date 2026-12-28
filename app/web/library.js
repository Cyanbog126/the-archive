const LIB_SUB_BADGE = { external: '外掛中字', 'burned-in': '內嵌中字', none: '沒有中字' };
const LIB_SUB_SEG = { external: '外掛', 'burned-in': '內嵌', none: '無中字' };
// Covers mark only what is not usual here: with subtitles for nearly every title the few without are worth a mark, else those that have some
const LIB_SUB_USUAL = (rows => ['external', 'burned-in', 'none'].map(k => [k, rows.filter(r => r.subtitle_type === k).length]).sort((a, b) => b[1] - a[1])[0][0])(D.library || []);
const LIB_WATCH_SEG = { unseen: '未看', partial: '看到一半', watched: '看過' };
const libSubOf = r => LIB_SUB_BADGE[r.subtitle_type] ? r.subtitle_type : 'none';
const libTitle = r => byCode[r.code] || (D.library_meta && D.library_meta[r.code]) || { code: r.code, title: '', actresses: [], genres: [] };
const libWatchOf = e => e?.watched ? 'watched' : ((e?.part || 1) > 1 || (e?.pos || 0) >= 30) ? 'partial' : 'unseen';
// How far he got, the same everywhere: a bar at the foot of a cover or a spine (full = 看過) and the words beside it
const seenOf = r => libWatchOf(WATCH[r.code]);
const seenAt = r => seenOf(r) === 'partial' ? String(WATCH[r.code].updated || '') : '';  // when it was played last
const seenPart = e => ({ watched: 100, partial: e?.dur > 0 ? Math.min(100, 100 * e.pos / e.dur) : 0 })[libWatchOf(e)] || 0;
const seenText = e => ({ watched: '看過', partial: '看到一半' + (e?.pos ? ' ' + watchTime(e.pos) + (e.dur ? ' / ' + watchTime(e.dur) : '') : '') })[libWatchOf(e)] || '';
const seenBar = (part, attrs = 'aria-hidden="true"') => part ? `<span class="lib-progress" ${attrs}><span style="width:${esc(part)}%"></span></span>` : '';
const stripLatinDiacritics = s => String(s || '').replace(/[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]+/g, w => w.normalize('NFD').replace(/[\u0300-\u036f]/g, ''));
function libFilterMatch(haystack, query) {
  const words = String(query || '').trim().split(/\s+/).map(w => qkey(stripLatinDiacritics(w))).filter(Boolean);
  if (!words.length) return true;
  const h = qkey(haystack);
  return words.every(w => h.includes(w));
}
try { const k = localStorage.getItem('shelf-lib-watch'); if (Object.keys(LIB_WATCH_SEG).includes(k)) state.libWatch = k; } catch (e) {}
// [label, default direction, ascending comparator]; files of the same day keep the order of the scan (seq)
const LIB_SORTS = {
  actress: ['按女優', -1, null],  // covers in the groups of the shelf (libCovers), the newest first in each; the direction turns the groups round
  added: ['入庫', -1, (a, b) => String(a.date).localeCompare(String(b.date)) || (a.seq || 0) - (b.seq || 0)],
  release: ['發行', -1, (a, b) => String(libTitle(a).release || '').localeCompare(String(libTitle(b).release || ''))],
  code: ['番號', 1, (a, b) => a.code.localeCompare(b.code, 'en', { numeric: true })],
  size: ['大小', -1, (a, b) => (a.bytes || 0) - (b.bytes || 0)],
  watching: ['看到一半', -1, (a, b) => seenAt(a).localeCompare(seenAt(b)) || LIB_SORTS.added[2](a, b)],
  random: ['隨機', 1, (a, b) => shuffleRank('library', a.code) - shuffleRank('library', b.code)],
};
// What has nothing to compare stays last in both directions
const LIB_LAST = {
  release: r => libTitle(r).release ? 0 : 1,
  size: r => r.bytes ? 0 : 1,
  watching: r => seenOf(r) === 'partial' ? 0 : 1,
};
const libSortOff = k => k === 'actress' && state.libView === 'spine';  // the shelf stands by actress in every order
const libSortField = () => LIB_SORTS[state.libSort] && !libSortOff(state.libSort) ? state.libSort : 'added';
const libSortDir = field => (field === state.libSort && state.libDir) || LIB_SORTS[field][1];
try { const [f, d] = (localStorage.getItem('shelf-lib-sort') || '').split(':'); if (LIB_SORTS[f]) { state.libSort = f; state.libDir = Number(d) || 0; } } catch (e) {}
function libSorted(rows) {
  const field = libSortField() === 'actress' ? 'added' : libSortField(), cmp = LIB_SORTS[field][2], dir = libSortDir(field), last = LIB_LAST[field] || (() => 0);
  return [...rows].sort((a, b) => last(a) - last(b) || dir * cmp(a, b));
}
const libSize = r => r.bytes > 0 ? copySize(r.bytes) : '';
const missingParts = r => r?.missing?.length ? `少了第 ${r.missing.join('、')} 段` : '';
function libCard(r) {
  const t = libTitle(r), sub = libSubOf(r), split = r.code.lastIndexOf('-');
  const names = (t.actresses || []).map(herGroup).filter(Boolean);
  const isComp = !!(t.compilation || names.length >= 5);
  const whoHtml = isComp
    ? `<span class="lib-tag lib-tag-static" title="合集共演（共 ${names.length} 位女優，點封面看完整名單）">合集 · ${names.length} 位女優</span>`
    : names.map(n => `<button class="lib-tag" type="button" lang="ja" data-lib-act="${esc(n)}" title="只看 ${esc(herLabel(n))}">${esc(herLabel(n))}</button>`).join('');
  const entry = WATCH[r.code], watched = libWatchOf(entry);
  const seen = seenPart(entry);
  const flags = [r.missing ? `<span class="lib-flag">${esc(missingParts(r))}</span>` : '', sub === LIB_SUB_USUAL ? '' : `<span class="lib-flag lib-subs-${sub}">${LIB_SUB_BADGE[sub]}</span>`,
    watched === 'watched' ? '<span class="lib-flag">看過</span>' : ''].join('');
  const img = t.cover ? `<img loading="lazy" class="pl" src="${esc(t.cover)}" data-fallback="${esc(t.thumb)}" alt="">`
    : t.thumb ? `<img loading="lazy" src="${esc(t.thumb)}" alt="">` : '';
  const metaTitle = [t.release, libSize(r), t.maker].filter(Boolean).join(' · ');
  const facts = [t.release, libSize(r)].filter(Boolean).join(' · ');
  const metaHtml = [  // the maker is its own element, so a long one ends in … instead of vanishing
    facts ? `<span>${esc(facts)}</span>` : '',
    t.maker ? `<button type="button" class="meta-link${state.libMaker === t.maker ? ' meta-link-on' : ''}" data-lib-maker="${esc(t.maker)}" title="篩選片商：${esc(t.maker)}">${esc(t.maker)}</button>` : '',
  ].filter(Boolean).join('<span aria-hidden="true">·</span>');
  return `
    <article class="lib-card" data-code="${esc(r.code)}">
      <div class="lib-cover" style="${tone(r.code)}">
        <div class="lib-ph" aria-hidden="true"><span>${esc(split > 0 ? r.code.slice(0, split) : '')}</span><b>${esc(split > 0 ? r.code.slice(split + 1) : r.code)}</b></div>
        <button class="lib-cover-link" type="button" data-detail-code="${esc(r.code)}" aria-label="查看 ${esc(r.code)} 作品資料">${img}</button>
        ${flags ? `<div class="lib-flags">${flags}</div>` : ''}
        ${seenBar(seen, `role="progressbar" aria-label="觀看進度" aria-valuenow="${esc(Math.round(seen))}"`)}
      </div>
      <div class="lib-body">
        <div class="lib-head"><button class="lib-code" type="button" data-lib-copy="${esc(r.code)}" title="點擊複製番號">${esc(r.code)}</button>
          <time class="lib-date" datetime="${esc(r.date)}" title="${esc(r.date)} 加入片庫">${esc(String(r.date || '').slice(5).replace('-', '/'))}</time></div>
        <h3 class="lib-title" title="${esc(t.title)}"${t.title_zh ? '' : ' lang="ja"'}>${esc(t.title_zh || t.title || '（作品資料還沒查到）')}</h3>
        <div class="lib-tags">${whoHtml}</div>
        <div class="lib-meta" title="${esc(metaTitle)}">${metaHtml || '&nbsp;'}</div>
        ${entry?.rating > 0 ? `<span class="lib-rating" aria-label="${esc(entry.rating)} 星">${esc('★'.repeat(entry.rating))}</span>` : ''}
        <div class="lib-btns">${playButton(r, 'lib-open')}${folderButton(r, 'lib-open')}</div>
      </div>
    </article>`;
}
const libGroupRank = g => [LIB_FC2, LIB_COMP, LIB_NONE].indexOf(g) + 1;  // actresses first, then FC2, 合集, 未標女優
const libGroupName = g => ['', 'FC2', '合集', '未標女優'][libGroupRank(g)] || herLabel(g);
function libOwned() {
  const owned = {};
  (D.library || []).forEach(r => libGroups(r.code).forEach(g => { owned[g] = (owned[g] || 0) + 1; }));
  return owned;
}
const libGroupOrder = owned => (x, y) => libGroupRank(x) - libGroupRank(y) || owned[y] - owned[x] || x.localeCompare(y, 'ja');
function libSidebar(all, inSub) {
  const count = {}, pics = {}, actMeta = Object.create(null);
  all.forEach(r => libGroups(r.code).forEach(g => { count[g] = count[g] || 0; }));
  inSub.forEach(r => libGroups(r.code).forEach(g => { count[g] += 1; }));
  all.forEach(r => ((byCode[r.code] || {}).actresses || []).forEach(a => {
    if (!a?.kanji) return;
    const group = herGroup(a);
    if (a.photo && !pics[group]) pics[group] = a.photo;
    const m = actMeta[group] || (actMeta[group] = { romaji: new Set(), kana: new Set() });
    if (a.romaji) m.romaji.add(a.romaji);
    if (a.kana) m.kana.add(a.kana);
  }));
  const owned = libOwned(), groups = Object.keys(owned).sort(libGroupOrder(owned));
  const known = Object.fromEntries([herNames, a => [a.kanji]].flatMap(names => [...(D.actresses || [])].reverse().flatMap(a => names(a).flatMap(nameKeys).map(k => [k, a]))));  // her own name before the former one of another
  const splitParts = s => String(s || '').split(/[（）()]/).map(x => x.trim()).filter(Boolean);
  const searchOf = g => {
    if (libGroupRank(g)) return libGroupName(g);
    const a = byPerson.get(g) || nameKeys(g).map(k => known[k]).find(Boolean);
    const terms = new Set();
    const add = v => { const s = String(v || '').trim(); if (s) terms.add(s); };
    add(herLabel(g));
    splitParts(herLabel(g)).forEach(add);
    if (a) {
      add(a.kanji);
      splitParts(a.kanji).forEach(add);
      herWords(a).forEach(add);
    }
    if (actMeta[g]) {
      actMeta[g].romaji.forEach(add);
      actMeta[g].kana.forEach(add);
    }
    return [...terms].map(stripLatinDiacritics).join('|');
  };
  const avatar = g => { if (libGroupRank(g)) return `<span class="lib-mark" aria-hidden="true">${g === LIB_FC2 ? 'FC2' : g === LIB_COMP ? '合集' : '?'}</span>`;
    const a = byPerson.get(g) || nameKeys(g).map(k => known[k]).find(Boolean); return face(a ? a.kanji : g, (a && a.photo) || pics[g]); };
  const row = g => {
    const search = searchOf(g);
    const hide = !!state.libFilter && !libFilterMatch(search, state.libFilter);
    return `<button class="lib-actor${state.libAct === g ? ' lib-actor-on' : ''}${count[g] ? '' : ' lib-actor-zero'}" type="button" data-lib-act="${esc(g)}" data-lib-name="${esc(libGroupName(g))}" data-lib-search="${esc(search)}"${hide ? ' hidden' : ''}>${avatar(g)}<span class="lib-actor-name" lang="ja">${esc(libGroupName(g))}</span><i>${count[g]}</i></button>`;
  };
  return `<button class="lib-actor${state.libAct ? '' : ' lib-actor-on'}" type="button" data-lib-act=""><span class="lib-mark" aria-hidden="true">全</span><span class="lib-actor-name">全部</span><i>${inSub.length}</i></button>` + groups.map(row).join('');
}
function libTagDrawerRows(libTagTotal, libTagCount, selTagSet) {
  const libGenreZh = g => (D.genre_zh && D.genre_zh[g]) || g;
  const libGenreSearch = g => {
    const zh = libGenreZh(g), al = (D.genre_aliases && D.genre_aliases[g]) || [];
    return [g, zh !== g ? zh : '', ...al].filter(Boolean).join('|');
  };
  const allTags = Object.keys(libTagTotal).sort((a, b) => {
    const ca = libTagCount[a] || 0, cb = libTagCount[b] || 0;
    const aa = (ca > 0 || selTagSet.has(a)) ? 1 : 0, ab = (cb > 0 || selTagSet.has(b)) ? 1 : 0;
    return ab - aa || cb - ca || libTagTotal[b] - libTagTotal[a] || libGenreZh(a).localeCompare(libGenreZh(b), 'zh-Hant');
  });
  if (!allTags.length) return '<div class="empty">片庫裡目前沒有標籤資料</div>';
  let shown = 0;
  const rows = allTags.map(g => {
    const on = selTagSet.has(g), cnt = libTagCount[g] || 0, zero = !on && cnt === 0, zh = libGenreZh(g);
    const search = libGenreSearch(g);
    const hide = !!state.libTagFilter && !libFilterMatch(search, state.libTagFilter);
    if (!hide) shown++;
    return `<button class="lib-actor lib-tag-row${on ? ' lib-actor-on' : ''}${zero ? ' lib-actor-zero' : ''}" type="button" data-lib-tag="${esc(g)}" data-lib-tag-search="${esc(search)}" title="${esc(g)}" aria-pressed="${on}"${zero ? ' disabled' : ''}${hide ? ' hidden' : ''}>` +
      `<span class="lib-tag-check" aria-hidden="true">${on ? '✓' : ''}</span>` +
      `<span class="lib-tag-label"><span class="lib-actor-name">${esc(zh)}</span>${zh !== g ? `<small class="lib-tag-ja" lang="ja">${esc(g)}</small>` : ''}</span>` +
      `<i>${cnt}</i></button>`;
  }).join('');
  return rows + `<div class="empty lib-tag-no-match"${shown ? ' hidden' : ''}>沒有符合的標籤</div>`;
}
const libGenreZh = g => (D.genre_zh && D.genre_zh[g]) || g;
const libGenresSearch = gs => (gs || []).map(g => {
  const z = libGenreZh(g), al = (D.genre_aliases && D.genre_aliases[g]) || [];
  return [g, z !== g ? z : '', ...al].filter(Boolean).join(' | ');
}).join(' | ');
// Filters any title can meet. 觀看, 字幕 and 入庫 are not here: they need a file.
function libFacetMatch(t) {
  if (state.libMaker && t.maker !== state.libMaker) return false;
  if (state.libLabel && t.label !== state.libLabel) return false;
  if (state.libSeries && t.series !== state.libSeries) return false;
  if (state.libDirector && !(t.directors || []).includes(state.libDirector)) return false;
  if (state.libYearMin != null && state.libYearMax != null) {
    const year = Number((/^\d{4}/.exec(String(t.release || '')) || [])[0]) || 0;
    if (!year || year < state.libYearMin || year > state.libYearMax) return false;
  }
  const range = Array.isArray(state.libRuntime) && state.libRuntime.length === 2 ? state.libRuntime : null, minutes = Number(t.runtime) || 0;
  if (range && (!minutes || minutes < range[0] || minutes > range[1])) return false;
  if (![...(state.libExtraActs || [])].every(n => libCastHas(t, n))) return false;
  return [...(state.libTags || [])].every(g => (t.genres || []).includes(g));
}
const libCastHas = (t, name) => !t.compilation && (t.actresses || []).some(a => isHer(a, name));  // 合集 have a group of their own
// The women he wants to see. The first one stands at the side when her group there holds the very same titles (an FC2 title stands under FC2
// instead), else all of them are filters: no title of hers is lost on the way here from another page.
function libPickActs(names) {
  const [first, ...rest] = names, same = !!first && (D.library || []).every(r => libGroups(r.code).includes(first) === libCastHas(libTitle(r), first));
  state.libAct = same ? first : null;
  state.libExtraActs = new Set(same ? rest : names);
}
function libClearFilters() {
  Object.assign(state, { libAct: null, libSub: null, libWatch: null, libMaker: null, libLabel: null, libSeries: null, libDirector: null, libYearMin: null, libYearMax: null,
    libRuntime: null, libAdded: null, libTags: new Set(), libExtraActs: new Set(), libTagDrawer: false, libFilter: '' });
}
// The actress picked at the side and the words in the search box
function libSearchMatch(r) {
  const t = libTitle(r);
  if (state.libAct && !libGroups(r.code).includes(state.libAct)) return false;
  const who = (t.actresses || []).flatMap(herWords).flatMap(w => [w, stripLatinDiacritics(w)]).join(' ');
  return matchQ(r.code, t.title, t.title_zh, t.maker, t.label, t.series, (t.directors || []).join(' '), who, libGenresSearch(t.genres), (t.own_tags || []).join(' '), r.file);
}
const libInSub = () => (D.library || []).filter(r => !state.libSub || libSubOf(r) === state.libSub);
function libSeenCount(rows) {
  const count = { '': rows.length, unseen: 0, partial: 0, watched: 0 };
  rows.forEach(r => { count[libWatchOf(WATCH[r.code])]++; });
  return count;
}
function renderLibrary() {
  const all = D.library || [], n = all.length;
  if (!n) return libWelcome();
  const spines = state.libView === 'spine';
  if (state.libAct && !all.some(r => libGroups(r.code).includes(state.libAct))) state.libAct = null;
  const libTagTotal = Object.create(null);
  all.forEach(r => (libTitle(r).genres || []).forEach(g => { libTagTotal[g] = (libTagTotal[g] || 0) + 1; }));
  if (state.libTags) {
    for (const g of [...state.libTags]) if (!libTagTotal[g]) state.libTags.delete(g);
  }
  const selTags = state.libTags ? [...state.libTags] : [], selTagSet = new Set(selTags);
  const subCount = {};
  all.forEach(r => { const k = libSubOf(r); subCount[k] = (subCount[k] || 0) + 1; });
  if (state.libSub && !subCount[state.libSub]) state.libSub = null;
  const inSub = libInSub(), watchCount = libSeenCount(inSub);
  const inWatch = state.libWatch ? inSub.filter(r => libWatchOf(WATCH[r.code]) === state.libWatch) : inSub;
  const lMaker = state.libMaker || null, lLabel = state.libLabel || null, lDir = state.libDirector || null;
  const lYearMin = state.libYearMin ?? null, lYearMax = state.libYearMax ?? null;
  const lRt = Array.isArray(state.libRuntime) && state.libRuntime.length === 2 ? state.libRuntime : null;
  const lAdded = state.libAdded || null;
  const lExtraActs = state.libExtraActs?.size ? [...state.libExtraActs] : [];
  const inWatchTags = inWatch.filter(r => libFacetMatch(libTitle(r)) && (!lAdded || String(r.date || '').startsWith(lAdded)));
  const rows = libSorted(inWatchTags.filter(libSearchMatch));
  shelfRows = rows;
  libOrder = [];  // written by libShelf() or libCovers()
  const libTagCount = Object.create(null);
  rows.forEach(r => (libTitle(r).genres || []).forEach(g => { libTagCount[g] = (libTagCount[g] || 0) + 1; }));
  const totalLibTags = Object.keys(libTagTotal).length;
  const seg = (k, label, c) => `<button class="lib-seg${(state.libSub || '') === k ? ' lib-seg-on' : ''}" type="button" data-lib-sub="${k}" aria-pressed="${(state.libSub || '') === k}">${label}<i>${c}</i></button>`;
  const watchSeg = (k, label, c) => `<button class="lib-seg lib-watch-seg${(state.libWatch || '') === k ? ' lib-seg-on' : ''}" type="button" data-lib-watch="${esc(k)}" aria-pressed="${esc((state.libWatch || '') === k)}">${esc(label)}${seenBar({ partial: 50, watched: 100 }[k])}<i>${esc(c)}</i></button>`;
  const field = libSortField(), dir = libSortDir(field);
  const opts = Object.entries(LIB_SORTS).filter(([k]) => !libSortOff(k)).map(([k, [label]]) => `<button class="lib-opt${field === k ? ' lib-opt-on' : ''}" type="button" data-lib-sort="${k}" aria-pressed="${field === k}" title="${field === k && k !== 'random' ? '再按一次反向' : ('依' + label).replace('依按', '按') + '排序'}">${label}${field === k && k !== 'random' ? (dir < 0 ? ' ↓' : ' ↑') : ''}${field === k ? `<i>${k === 'random' ? '再按換順序' : '再按反向'}</i>` : ''}</button>`).join('');
  const tagBtnLabel = selTags.length === 0 ? '標籤' : selTags.length === 1 ? `<i class="tool-what">標籤：</i>${esc(libGenreZh(selTags[0]))}` : `標籤（${selTags.length}）`;
  const found = `<span class="lib-result${rows.length === n ? ' lib-result-all' : ''}"><b>${rows.length}</b> / ${n} 部</span>`;
  const who = state.libAct ? libGroupName(state.libAct) : '';
  const bar = `<div class="lib-top">${found}</div>` + pageTools(found,  // .lib-top: the phone only
      `<button class="lib-tool${who ? ' lib-tool-on' : ''}" type="button" data-lib-drawer="1"${who ? ` aria-label="女優：${esc(who)}"` : ''}><span>${esc(who || '女優')}</span></button>`,
      `<button class="lib-tool lib-tag-tool${selTags.length ? ' lib-tool-on' : ''}" type="button" data-lib-tag-drawer="toggle" aria-expanded="${!!state.libTagDrawer}"><span>${tagBtnLabel}</span></button>`,
      menu('watch', '觀看', LIB_WATCH_SEG[state.libWatch] || '全部', watchSeg('', '全部', watchCount['']) + Object.entries(LIB_WATCH_SEG).map(([k, label]) => watchSeg(k, label, watchCount[k])).join(''), !!state.libWatch),
      menu('sub', '字幕', LIB_SUB_SEG[state.libSub] || '全部', seg('', '全部', n) + Object.keys(LIB_SUB_SEG).filter(k => subCount[k]).map(k => seg(k, LIB_SUB_SEG[k], subCount[k])).join(''), !!state.libSub),
      menu('sort', '排序', LIB_SORTS[field][0] + (field === 'random' ? '' : dir < 0 ? ' ↓' : ' ↑'), opts), libViewSwitch());
  const lYearLabel = lYearMin != null && lYearMax != null ? (lYearMin === lYearMax ? `${lYearMin}` : `${lYearMin}–${lYearMax}`) : '';
  const lRtLabel = lRt ? (lRt[1] === Infinity ? `${lRt[0]}+ 分` : lRt[0] <= 1 ? `< ${lRt[1] + 1} 分` : `${lRt[0]}–${lRt[1]} 分`) : '';
  const libFacets = [
    lMaker && ['maker', '片商', lMaker],
    lLabel && ['label', '廠牌', lLabel],
    state.libSeries && ['series', '系列', state.libSeries],
    lDir && ['director', '導演', lDir],
    lYearLabel && ['year', '發行年', lYearLabel],
    lRtLabel && ['runtime', '片長', lRtLabel],
    lAdded && ['added', '入庫', lAdded],
  ].filter(Boolean);
  const tagSummary = (selTags.length || libFacets.length || lExtraActs.length) ? `<div class="lib-tag-summary" role="region" aria-label="已選片庫篩選">` +
    `<span class="tag-summary-label">${(libFacets.length || lExtraActs.length) ? '已選篩選（須同時符合）：' : '已選標籤（須同時符合）：'}</span>` +
    libFacets.map(([k, lbl, val]) => `<button class="chip on tag-sel facet-sel" type="button" data-lib-facet-remove="${k}" title="移除${lbl}篩選：${esc(val)}">${lbl}：${esc(val)} ✕</button>`).join('') +
    lExtraActs.map(name => `<button class="chip on tag-sel facet-sel" type="button" data-lib-extra-act-remove="${esc(name)}" title="移除女優篩選：${esc(herLabel(name))}">女優：${esc(herLabel(name))} ✕</button>`).join('') +
    selTags.map(g => `<button class="chip on tag-sel" type="button" data-lib-tag-remove="${esc(g)}" title="移除 ${esc(g)}">${esc(libGenreZh(g))} ✕</button>`).join('') +
    `<button class="chip tag-clear" type="button" data-lib-clear-tags="1">清除全部</button></div>` : '';
  const grid = !rows.length ? '<div class="empty">沒有符合的影片</div>' : spines ? libShelf(rows) : libCovers(rows);
  return `<div class="lib${state.libTagDrawer ? ' lib-tag-drawer-open' : ''}"><div class="lib-scrim" data-lib-scrim="1" aria-hidden="true"></div>
    <aside class="lib-side" aria-label="依女優篩選"><div class="lib-side-head"><h2 class="lib-heading">片庫 ${n} 部</h2>
      <input class="lib-filter" type="search" placeholder="篩選女優（姓名／別名／拼音）" aria-label="篩選女優名字" value="${esc(state.libFilter || '')}"></div>
      <nav class="lib-actors" aria-label="女優列表">${libSidebar(all, inWatchTags)}</nav></aside>
    <aside class="lib-tag-side" aria-label="依標籤篩選"><div class="lib-side-head">
      <div class="lib-tag-head-row"><h2 class="lib-heading">標籤篩選（${totalLibTags}）</h2>
        <button class="lib-drawer-close" type="button" data-lib-tag-drawer="close" aria-label="關閉標籤篩選">完成 ✕</button></div>
      <div class="lib-tag-head-meta"><span>${selTags.length ? `已選 ${selTags.length} 個 · 符合 ${rows.length} 部` : `可複選（須同時符合）· ${rows.length} 部`}</span>${selTags.length ? '<button class="ctl" type="button" data-lib-clear-tags-only="1">清除標籤</button>' : ''}</div>
      <input class="lib-tag-filter" type="search" placeholder="篩選標籤（中文、俗稱或日文）" aria-label="篩選片庫標籤" value="${esc(state.libTagFilter || '')}"></div>
      <div class="lib-actors lib-tag-list" role="group" aria-label="片庫標籤列表">${libTagDrawerRows(libTagTotal, libTagCount, selTagSet)}</div></aside>
    <section class="lib-main" aria-label="片庫作品">${bar}${ABOUT.offline && !isOuting() ? `<p class="note">有 ${num(ABOUT.offline)} 部影片暫時讀不到全部檔案，先保留上次的資料。${SERVER ? unreadSays() : '請確認硬碟或資料夾後重新掃描。'}</p>` : ''}${isOuting() ? '' : lockedHtml()}${weeklyHint()}${tagSummary}${grid}</section></div>`;
}
R.library = renderLibrary;
// Nothing to show yet: what to do about it
function libWelcome() {
  if (PHONE) return `<div class="empty welcome"><h2>片庫還是空的</h2><p>在${DESK}選好影片資料夾、掃描完，這裡就會出現。</p></div>`;
  const none = !(D.about?.folders || []).length;
  return `<div class="empty welcome"><h2>${none ? '還沒有片庫' : '資料夾裡還沒找到影片'}</h2><p>${none ? '選你放影片的資料夾，程式會認出番號，補上封面、書背、女優和標籤。掃描只看，不會動到任何檔案。' : SERVER && ABOUT.unreadable?.length ? unreadSays() : `看看設定裡的資料夾對不對，再掃描一次。${SERVER ? emptySays : ''}認不出番號的檔案在「未查到」。`}</p>${lockedHtml()}
    <button class="primary" type="button" data-go="${none ? 'start' : 'settings'}">${none ? '開始用' : '打開設定'}</button></div>`;
}
function setTagDrawer(open) {  // it lies beside the list, so the list stays as it is
  state.libTagDrawer = open;
  const lib = document.querySelector('.lib');
  lib?.classList.remove('lib-drawer-open');
  lib?.classList.toggle('lib-tag-drawer-open', open);
  document.querySelector('.lib-tag-tool')?.setAttribute?.('aria-expanded', String(open));
  const box = document.querySelector('.lib-tag-filter');
  if (!open && box?.value) { box.value = ''; filterRows({ target: box }); }
}
function libClick(e) {
  const act = e.target.closest('[data-lib-act]');
  if (act) { state.libAct = act.dataset.libAct || null; toListTop(); render(); return true; }
  const view = e.target.closest('[data-lib-view]');
  if (view) {
    if (!Object.hasOwn(LIB_VIEWS, view.dataset.libView)) return true;
    state.libView = view.dataset.libView;
    try { localStorage.setItem('shelf-lib-view', state.libView); } catch (err) {}
    libKeepPlace(() => render(0)); return true;
  }
  if (e.target.closest('[data-lib-draw]')) { drawTitle(); return true; }
  const sub = e.target.closest('[data-lib-sub]');
  if (sub) { state.libSub = sub.dataset.libSub || null; render(); return true; }
  const watch = e.target.closest('[data-lib-watch]');
  if (watch) {
    state.libWatch = watch.dataset.libWatch || null;
    try { localStorage.setItem('shelf-lib-watch', state.libWatch || ''); } catch (err) {}
    render(); return true;
  }
  const opt = e.target.closest('[data-lib-sort]');
  if (opt) {
    const k = opt.dataset.libSort, same = libSortField() === k;
    if (k === 'random') delete shuffles.library;  // pressed again = new order
    state.libDir = same && k !== 'random' ? -libSortDir(k) : 0;
    state.libSort = k;
    try { localStorage.setItem('shelf-lib-sort', k + ':' + state.libDir); } catch (err) {}
    render(); return true;
  }
  const copy = e.target.closest('[data-lib-copy]');
  if (copy) { copyCode(copy.dataset.libCopy); return true; }
  if (e.target.closest('[data-lib-scrim]')) { setTagDrawer(false); return true; }  // whichever drawer is open
  const tagDrawer = e.target.closest('[data-lib-tag-drawer]');
  if (tagDrawer) { setTagDrawer(tagDrawer.dataset.libTagDrawer !== 'close' && !state.libTagDrawer); return true; }
  const libTag = e.target.closest('[data-lib-tag]');
  if (libTag) {
    if (libTag.disabled) return true;
    const g = libTag.dataset.libTag;
    state.libTags ||= new Set();
    if (state.libTags.has(g)) state.libTags.delete(g); else state.libTags.add(g);
    render(); return true;
  }
  const libTagRm = e.target.closest('[data-lib-tag-remove]');
  if (libTagRm) { state.libTags?.delete(libTagRm.dataset.libTagRemove); render(); return true; }
  const libFacetRm = e.target.closest('[data-lib-facet-remove]');
  if (libFacetRm) {
    const k = libFacetRm.dataset.libFacetRemove;
    if (k === 'maker') state.libMaker = null;
    else if (k === 'label') state.libLabel = null;
    else if (k === 'series') state.libSeries = null;
    else if (k === 'director') state.libDirector = null;
    else if (k === 'year') { state.libYearMin = null; state.libYearMax = null; }
    else if (k === 'runtime') state.libRuntime = null;
    else if (k === 'added') state.libAdded = null;
    render(); return true;
  }
  const libExtraActRm = e.target.closest('[data-lib-extra-act-remove]');
  if (libExtraActRm) { state.libExtraActs?.delete(libExtraActRm.dataset.libExtraActRemove); render(); return true; }
  const libMaker = e.target.closest('[data-lib-maker]');
  if (libMaker) { state.libMaker = state.libMaker === libMaker.dataset.libMaker ? null : libMaker.dataset.libMaker; toListTop(); render(); return true; }
  const libLabel = e.target.closest('[data-lib-label]');
  if (libLabel) { state.libLabel = state.libLabel === libLabel.dataset.libLabel ? null : libLabel.dataset.libLabel; toListTop(); render(); return true; }
  const libDir = e.target.closest('[data-lib-director]');
  if (libDir) { state.libDirector = state.libDirector === libDir.dataset.libDirector ? null : libDir.dataset.libDirector; toListTop(); render(); return true; }
  const libClearOnly = e.target.closest('[data-lib-clear-tags-only]');
  if (libClearOnly) { state.libTags?.clear(); render(); return true; }
  const libClear = e.target.closest('[data-lib-clear-tags]');
  if (libClear) {
    state.libTags?.clear();
    state.libMaker = state.libLabel = state.libSeries = state.libDirector = null;
    state.libYearMin = state.libYearMax = state.libRuntime = state.libAdded = null;
    state.libExtraActs?.clear();
    render(); return true;
  }
  const drawer = e.target.closest('[data-lib-drawer]');
  if (drawer) {
    if (state.libTagDrawer) setTagDrawer(false);
    document.querySelector('.lib')?.classList.toggle('lib-drawer-open');
    return true;
  }
  return false;
}
function render(y = window.scrollY) {  // y: where he is going to stand, so a long list is drawn down to there
  if (!R[state.tab]) state.tab = 'library';  // saved by an older version of the page
  if (playPoll?.tab !== state.tab) cancelPlayPoll();  // he has gone to another page; the same one drawn again (a rating) leaves the film he waits for alone
  syncNav();
  const host = document.getElementById('view');
  const menuKey = document.activeElement?.closest?.('details.menu')?.dataset.menu;  // keep the keyboard on the menu just used
  const sideScroll = host.querySelector('.lib-actors:not(.lib-tag-list)')?.scrollTop;
  const libTagScroll = host.querySelector('.lib-tag-list')?.scrollTop;
  const matrixScroll = host.querySelector('.ana-matrix-scroll')?.scrollLeft;
  listRest = [];
  host.innerHTML = R[state.tab]();
  if (state.tab === 'start') showStart();
  if (listRest.length && y > 0) goDown(y);
  if (sideScroll) { const side = host.querySelector('.lib-actors:not(.lib-tag-list)'); if (side) side.scrollTop = sideScroll; }
  if (libTagScroll) { const lt = host.querySelector('.lib-tag-list'); if (lt) lt.scrollTop = libTagScroll; }
  if (matrixScroll) { const mx = host.querySelector('.ana-matrix-scroll'); if (mx) mx.scrollLeft = matrixScroll; }
  if (menuKey) host.querySelector(`details.menu[data-menu="${menuKey}"] > summary`)?.focus({ preventScroll: true });
  syncBar();
  keepFree();
  fillLater();
}

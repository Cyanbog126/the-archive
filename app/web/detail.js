// <detail>
const DMM_GAL_PAT = /^(v|vj|a):([a-zA-Z0-9_-]+):(\d+)$/;
function galleryImages(t) {
  const g = t?.gallery;
  if (!g) return [];
  if (typeof g === 'string') {
    const m = DMM_GAL_PAT.exec(g);
    if (!m) return [];
    const [, mode, stem, nStr] = m, n = Math.min(200, Number(nStr) || 0);
    const out = [];
    for (let i = 1; i <= n; i++) {
      if (mode === 'v') {
        // r18.dev lists only the 120x90 thumbnail for these titles; FANZA also has the 800px <stem>jp-<i>.jpg.
        // The lightbox falls back to the thumbnail if it does not.
        out.push({
          full: `https://pics.dmm.co.jp/digital/video/${stem}/${stem}jp-${i}.jpg`,
          thumb: `https://pics.dmm.co.jp/digital/video/${stem}/${stem}-${i}.jpg`,
        });
      } else if (mode === 'vj') {
        out.push({
          full: `https://pics.dmm.co.jp/digital/video/${stem}/${stem}jp-${i}.jpg`,
          thumb: `https://pics.dmm.co.jp/digital/video/${stem}/${stem}-${i}.jpg`,
        });
      } else {
        const p = String(i).padStart(3, '0');
        out.push({
          full: `https://pics.dmm.co.jp/digital/amateur/${stem}/${stem}jp-${p}.jpg`,
          thumb: `https://pics.dmm.co.jp/digital/amateur/${stem}/${stem}js-${p}.jpg`,
        });
      }
    }
    return out;
  }
  if (Array.isArray(g)) {
    const out = [];
    for (const item of g) {
      if (!Array.isArray(item) || !item[0]) continue;
      const f = /^https?:\/\//i.test(String(item[0])) ? String(item[0]) : '';
      const th = /^https?:\/\//i.test(String(item[1] || item[0])) ? String(item[1] || item[0]) : '';
      if (f) out.push({ full: f, thumb: th || f });
    }
    return out;
  }
  return [];
}
const SIMILAR_LIMIT = 10, SIMILAR_MAX_PER_ACTRESS = 4;
let _simCache = null;
function _simIndex() {
  const titles = D.titles || [];
  const sig = `${titles.length}:${titles[0]?.code || ''}:${titles[titles.length - 1]?.code || ''}`;
  if (_simCache && _simCache.sig === sig) return _simCache;
  const found = titles.filter(t => t.found);
  const N = found.length || 1, df = Object.create(null);
  for (const t of found) {
    const seen = new Set();
    for (const g of t.genres || []) seen.add('g:' + g);
    for (const g of t.own_tags || []) seen.add('f:' + g);
    for (const k of seen) df[k] = (df[k] || 0) + 1;
  }
  const common = new Set(Object.keys(df).filter(k => N > 2 && df[k] >= .9 * N));  // what nearly every film has makes no two of them alike
  const idf = k => Math.log((N + 1) / ((df[k] || 0) + 1)) + 1;
  const vecs = new Map(), actSets = new Map();
  for (const t of found) {
    const w = Object.create(null);
    let sq = 0;
    const seen = new Set();
    for (const g of t.genres || []) seen.add('g:' + g);
    for (const g of t.own_tags || []) seen.add('f:' + g);
    for (const k of common) seen.delete(k);
    for (const k of seen) { const v = idf(k); w[k] = v; sq += v * v; }
    vecs.set(t.code, { w, keys: [...seen], norm: Math.sqrt(sq) || 1 });
    const aKeys = new Set();
    for (const a of t.actresses || []) {
      for (const k of nameKeys(a.kanji || '')) aKeys.add(k);
    }
    actSets.set(t.code, aKeys);
  }
  _simCache = { sig, found, vecs, actSets };
  return _simCache;
}
function _scoreSimilar(target) {
  if (!target || !target.code || target.compilation) return [];
  const idx = _simIndex();
  const tv = idx.vecs.get(target.code) || { w: Object.create(null), keys: [], norm: 1 };
  const tActs = idx.actSets.get(target.code) || new Set((target.actresses || []).flatMap(a => nameKeys(a.kanji || '')));
  const tDirs = new Set(target.directors || []);
  const tMaker = target.maker || '', tLabel = target.label || '', fc2 = isFc2(target.code);
  const scored = [];
  for (const c of idx.found) {
    if (c.code === target.code) continue;
    let score = 0;
    const reasons = [];
    // 1. Shared tags (IDF-weighted cosine similarity, max 5.5)
    const cv = idx.vecs.get(c.code);
    if (tv.keys.length && cv && cv.keys.length) {
      let dot = 0, shared = 0;
      for (const k of tv.keys) {
        if (k in cv.w) { dot += tv.w[k] * cv.w[k]; shared++; }
      }
      if (dot > 0) {
        const cos = dot / (tv.norm * cv.norm);
        score += 5.5 * cos;
        reasons.push(`${shared} 同標籤`);
      }
    }
    // 2. Shared actresses (2.2 first + 0.8 each additional, max 3.8)
    let sharedActs = 0;
    if (tActs.size) {
      const cActs = idx.actSets.get(c.code);
      if (cActs && cActs.size) {
        for (const a of c.actresses || []) {
          if (nameKeys(a.kanji || '').some(k => tActs.has(k))) sharedActs++;
        }
      }
    }
    if (sharedActs > 0) {
      score += 2.2 + 0.8 * Math.min(sharedActs - 1, 2);
      reasons.unshift('同女優');
    }
    if (target.series && c.series === target.series) { score += 6; reasons.unshift('同系列'); }  // more than all tags alike
    // 3. Shared director(s) (+1.6)
    if (tDirs.size && (c.directors || []).some(d => tDirs.has(d))) {
      score += 1.6;
      reasons.push('同導演');
    }
    // 4. Shared label (+0.9) & maker (+0.5 alone, +0.2 when label already matched, +1.4 for FC2 seller)
    const sameLabel = Boolean(tLabel && c.label === tLabel);
    const sameMaker = Boolean(tMaker && c.maker === tMaker);
    if (sameLabel) { score += 0.9; reasons.push('同廠牌'); }
    if (sameMaker) {
      score += fc2 ? 1.4 : sameLabel ? 0.2 : 0.5;
      if (!sameLabel) reasons.push(fc2 ? '同賣家' : '同片商');
    }
    if (score > 0) scored.push({ title: c, score: Math.round(score * 10000) / 10000, reasons });
  }
  scored.sort((a, b) =>
    b.score - a.score ||
    String(b.title.release || '').localeCompare(String(a.title.release || '')) ||
    String(a.title.code).localeCompare(String(b.title.code)));
  return scored;
}
function _pickSimilar(scored, limit) {
  // Soft per-actress cap so one prolific actress doesn't crowd out cross-actress matches; backfill if needed.
  const picked = [], skipped = [], actCount = Object.create(null);
  for (const item of scored) {
    if (picked.length >= limit) break;
    const names = (item.title.actresses || []).map(a => a.kanji).filter(Boolean);
    const crowded = names.length > 0 && names.every(n => (actCount[n] || 0) >= SIMILAR_MAX_PER_ACTRESS);
    if (crowded) { skipped.push(item); continue; }
    picked.push(item);
    for (const n of names) actCount[n] = (actCount[n] || 0) + 1;
  }
  for (const item of skipped) {
    if (picked.length >= limit) break;
    picked.push(item);
  }
  return picked;
}
const similarTitles = (target, limit = SIMILAR_LIMIT) => _pickSimilar(_scoreSimilar(target), limit);
let _knownActMap = null;
function knownActressPhoto(name) {
  if (!name) return '';
  if (!_knownActMap) {
    _knownActMap = new Map();
    for (const a of D.actresses || []) {
      if (!a.photo) continue;
      for (const k of herNames(a).flatMap(nameKeys)) if (!_knownActMap.has(k)) _knownActMap.set(k, a.photo);
    }
  }
  for (const k of nameKeys(name)) {
    const p = _knownActMap.get(k);
    if (p) return p;
  }
  return '';
}
const DETAIL_CAST_PREVIEW = 8;
const detailWatchMsg = Object.create(null);
let detailWatchSeq = 0;
function syncWatchViews(code) {
  watchNews.add(code);
  showWatchNews();
}
async function detailSetWatch(code, action, value) {
  if (!code) return null;
  if (action !== 'rating' && action !== 'watched') return null;
  if (!(D.library || []).some(r => r.code === code)) return null;
  const key = `${code}:${action}`, seq = ++detailWatchSeq, entry = { pos: 0, dur: 0, watched: false, rating: 0, marks: [], ...WATCH[code] };
  detailWatchPending[key] = { seq, value, saved: detailWatchPending[key]?.saved ?? entry[action] };
  delete detailWatchMsg[code];
  WATCH[code] = { ...entry, [action]: value };
  syncWatchViews(code);
  const res = await saveWatch(code, action, { value });
  const latest = detailWatchPending[key], stillLatest = latest?.seq === seq;
  if (stillLatest) delete detailWatchPending[key];
  if (res?.ok) {
    syncWatchViews(code);
    return res;
  }
  if (stillLatest) {
    const now = WATCH[code] = { ...WATCH[code], [action]: latest.saved };
    if (!now.pos && !now.watched && !now.rating && !now.marks?.length) delete WATCH[code];  // as before he pressed
    const errMsg = res?.error ? `儲存失敗（${res.error}），已復原` : '儲存失敗，已復原（請確認伺服器連線）';
    detailWatchMsg[code] = errMsg;
    syncWatchViews(code);
    alertBox(errMsg);
  }
  return null;
}
function detailRecord(code) {
  const lib = (D.library || []).find(r => r.code === code) || null;
  const t = byCode[code] || (D.library_meta && D.library_meta[code]) || AWAY.get(code) || { code, title: '', actresses: [], genres: [] };
  return { code, t, lib };
}
// ← to the page before this one, a title or the page of an actress
const detailBack = stack => stack.length > 1 ? `<button type="button" class="detail-back" data-detail-back="1" aria-label="回到 ${esc(queryName(herOf(stack.at(-2)) || stack.at(-2)))}">←</button>` : '';
// ‹ 12 / 840 ›: the titles beside this one in 片庫 (overlays.js flipDetail)
function detailFlip(code, row) {
  const at = row ? row.indexOf(code) : -1, button = (d, label, key) => `<button type="button" class="detail-flip" data-detail-flip="${d}" aria-label="${label}" title="${label}（${key}）"${row[at + d] ? '' : ' disabled'}></button>`;
  return at < 0 ? '' : `<div class="detail-flip-group">${button(-1, '上一部', '←')}<span>${at + 1} / ${row.length}</span>${button(1, '下一部', '→')}</div>`;
}
function renderDetailSheet(code, sourceTab = 'library', stack = [code], draw = false, row = null) {
  const { t, lib } = detailRecord(code);
  const url = safeUrl(t.url) || codeUrl(code);
  const extLabel = !t.url ? 'JavDB' : isFc2(code) ? 'FC2 頁面' : '來源頁';
  const f = sourceTab === 'analysis' ? anaState() : { tags: state.libTags, maker: state.libMaker, label: state.libLabel, series: state.libSeries, director: state.libDirector };
  const activeTagSet = f.tags || new Set(), activeMaker = f.maker, activeLabel = f.label, activeDir = f.director;
  // Cover: full spread (t.cover) without right-crop, falling back to t.thumb
  const coverSrc = t.cover || t.thumb || '';
  const coverHtml = coverSrc
    ? `<button type="button" class="detail-cover-btn" style="${tone(code)}" data-lb-cover="1" aria-label="放大檢視封面"><img${lazyOut()} class="detail-cover${t.cover ? ' detail-cover-spread' : ''}" src="${esc(coverSrc)}"${t.cover && t.thumb ? ` data-fallback="${esc(t.thumb)}"` : ''} alt="${esc(code)} 封面"></button>`
    : `<div class="detail-cover-ph" style="${tone(code)}" aria-hidden="true">${esc(code)}</div>`;
  // Titles
  const titleHtml = t.title_zh
    ? `<h2 class="detail-title">${esc(t.title_zh)}</h2>${t.title && t.title !== t.title_zh ? `<p class="detail-title-ja" lang="ja">${esc(t.title)}</p>` : ''}`
    : t.title ? `<h2 class="detail-title" lang="ja">${esc(t.title)}</h2>` : '';
  // Library block (only if in D.library)
  let libHtml = '';
  if (lib) {
    const sub = libSubOf(lib);
    const entry = WATCH[code];
    const watched = libWatchOf(entry);
    const isWatched = !!entry?.watched;
    const rating = Math.min(5, Math.max(0, Math.round(num(entry?.rating))));
    const progress = watched === 'partial' && entry?.dur > 0 ? Math.min(100, 100 * entry.pos / entry.dur) : 0;
    const btns = playButton(lib, 'detail-play-btn')
      + (draw ? '<button class="detail-again-btn" type="button" data-draw-again="1" title="放回架上，換一本">再抽一本</button>' : '')
      + folderButton(lib, 'detail-finder-btn') + editButton(code);
    const pills = [
      `<span class="detail-pill detail-sub-${sub}">${LIB_SUB_BADGE[sub]}</span>`,
      watched === 'partial' ? `<span class="detail-pill detail-pill-watch">${esc(seenText(entry))}</span>` : '',
      lib.missing ? `<span class="detail-pill">${esc(missingParts(lib))}</span>` : '',
      lib.bytes > 0 ? `<span class="detail-pill">${esc(libSize(lib))}</span>` : '',
      lib.date ? `<span class="detail-pill">入庫 ${esc(lib.date)}</span>` : '',
      lib.others ? `<span class="detail-pill">另有 ${num(lib.others)} 個版本</span>` : '',
    ].filter(Boolean).join('');
    const watchCtl = `<div class="detail-watch-ctl">
      <button class="detail-watch-btn${isWatched ? ' on' : ''}" type="button" data-detail-watched="${esc(code)}" aria-pressed="${isWatched}" title="${isWatched ? '點擊改為未看' : '點擊標為看過'}">${isWatched ? '✓ 看過' : '標為看過'}</button>
      <div class="detail-stars" role="group" aria-label="評分${rating > 0 ? '（目前 ' + rating + ' 星）' : ''}" title="${rating > 0 ? '目前評分 ' + '★'.repeat(rating) + '（再點目前星數可清除）' : '點擊星數評分'}">${watchStars.map(n =>
        `<button class="detail-star${n <= rating ? ' on' : ''}" type="button" data-detail-rating="${n}" aria-label="${n} 星" aria-pressed="${n === rating}">${n <= rating ? '★' : '☆'}</button>`
      ).join('')}${rating > 0 ? `<button class="detail-star-clear" type="button" data-detail-rating="0" aria-label="清除評分">清除</button>` : ''}</div>
      <p class="detail-watch-status" role="status" aria-live="polite">${esc(detailWatchMsg[code] || '')}</p>
    </div>`;
    libHtml = `<div class="detail-lib">${btns ? `<div class="detail-lib-btns">${btns}</div>` : ''}<div class="detail-lib-meta">${pills}</div>${progress ? `<div class="detail-progress" role="progressbar" aria-label="觀看進度" aria-valuenow="${Math.round(progress)}"><span style="width:${progress}%"></span></div>` : ''}${watchCtl}</div>`;
  }
  // Metadata rows (omit empty rows!)
  const rows = [];
  if (t.release) rows.push(`<dt>發售日</dt><dd>${esc(t.release)}</dd>`);
  if (num(t.runtime) > 0) rows.push(`<dt>片長</dt><dd>${num(t.runtime)} 分鐘</dd>`);
  if (t.maker) {
    const lbl = isFc2(code) ? 'FC2 賣家' : '片商';
    rows.push(`<dt class="made-by">${lbl}</dt><dd class="made-by"><button type="button" class="detail-facet${activeMaker === t.maker ? ' on' : ''}" data-detail-facet="maker" data-detail-val="${esc(t.maker)}" title="篩選${lbl}：${esc(t.maker)}">${esc(t.maker)}</button></dd>`);
  }
  if (t.label) {
    rows.push(`<dt class="made-by">廠牌</dt><dd class="made-by"><button type="button" class="detail-facet${activeLabel === t.label ? ' on' : ''}" data-detail-facet="label" data-detail-val="${esc(t.label)}" title="篩選廠牌：${esc(t.label)}">${esc(t.label)}</button></dd>`);
  }
  if (t.series) {
    // Many series have one film here: a press would lead to nothing but the film he is looking at
    const held = (D.library || []).filter(r => byCode[r.code]?.series === t.series), others = held.some(r => r.code !== code);
    rows.push(`<dt class="made-by">系列</dt><dd class="made-by">${others
      ? `<button type="button" class="detail-facet${f.series === t.series ? ' on' : ''}" data-detail-facet="series" data-detail-val="${esc(t.series)}" title="篩選系列：${esc(t.series)}">${esc(t.series)}</button><span class="detail-held">${held.length} 部</span>`
      : `<span class="detail-series">${esc(t.series)}</span>`}</dd>`);
  }
  if (t.directors && t.directors.length) {
    rows.push(`<dt class="made-by">導演</dt><dd class="made-by">${t.directors.map(d => `<button type="button" class="detail-facet${activeDir === d ? ' on' : ''}" data-detail-facet="director" data-detail-val="${esc(d)}" title="篩選導演：${esc(d)}">${esc(d)}</button>`).join('')}</dd>`);
  }
  if (lib) rows.push(`<dt class="detail-file">檔案</dt><dd class="detail-file">${esc(lib.file)}</dd>`);
  const metaHtml = rows.length ? `<dl class="detail-dl">${rows.join('')}</dl>` : '';
  // Actresses: normal 1-4 actress titles keep avatar cards; large compilation casts use a compact collapsible list
  const actList = (t.actresses || []).filter(a => a && a.kanji);
  let actsHtml = '';
  if (actList.length) {
    if (t.compilation || actList.length >= 5) {
      const catalogActs = new Set();
      for (const ct of D.titles || []) {
        if (!ct.found) continue;
        for (const a of ct.actresses || []) if (a?.kanji) catalogActs.add(a.kanji);
      }
      const castChip = a => {
        const tip = [a.kanji, a.romaji].filter(Boolean).join(' · ');
        return catalogActs.has(a.kanji)
          ? `<button type="button" class="detail-cast-chip" data-detail-actress="${esc(a.kanji)}" lang="ja" title="${esc(tip)} 的頁面">${esc(a.kanji)}</button>`
          : `<span class="detail-cast-chip detail-cast-plain" lang="ja" title="${esc(tip)}">${esc(a.kanji)}</span>`;
      };
      const head = actList.slice(0, DETAIL_CAST_PREVIEW);
      const rest = actList.slice(DETAIL_CAST_PREVIEW);
      actsHtml = `<section class="detail-sec"><h3>女優 <small>共 ${actList.length} 位（合集）</small></h3>` +
        `<div class="detail-cast-compact">${head.map(castChip).join('')}</div>` +
        (rest.length ? `<details class="detail-cast-more"><summary>展開其餘 ${rest.length} 位女優（共 ${actList.length} 位）</summary><div class="detail-cast-compact">${rest.map(castChip).join('')}</div></details>` : '') +
        `</section>`;
    } else {
      actsHtml = `<section class="detail-sec"><h3>女優</h3><div class="detail-acts">${actList.map(a => {
        const sub = a.romaji || a.kana || '';
        return `<button type="button" class="detail-act-btn" data-detail-actress="${esc(a.kanji)}" title="${esc(a.kanji)} 的頁面">${face(a.kanji, a.photo || knownActressPhoto(a.kanji))}<span class="detail-act-text"><span class="detail-act-name" lang="ja">${esc(a.kanji)}</span>${sub ? `<span class="detail-act-sub">${esc(sub)}</span>` : ''}</span></button>`;
      }).join('')}</div></section>`;
    }
  }
  // Tags
  const gList = t.genres || [], fc2List = t.own_tags || [];
  const tagsHtml = (gList.length || fc2List.length) ? `<section class="detail-sec"><h3>標籤</h3><div class="detail-tags">${gList.map(g =>
    `<button type="button" class="chip${activeTagSet.has(g) ? ' on' : ''}" data-detail-tag="${esc(g)}" title="${esc(g)}">${esc(genreZh(g))}</button>`
  ).join('')}${fc2List.map(g => `<span class="tag tag-hdd" title="FC2 賣家自訂標籤">${esc(g)}</span>`).join('')}</div></section>` : '';
  // Gallery strip (thumbs only, lazy; full images load only in lightbox)
  const imgs = galleryImages(t);
  const galHtml = imgs.length ? `<section class="detail-sec"><h3>劇照預覽 <small>${imgs.length} 張 · 點擊放大</small></h3><div class="detail-gallery" role="list">${imgs.map((im, i) =>
    `<button type="button" class="detail-gal-item" role="listitem" data-gal-idx="${i}" aria-label="檢視第 ${i + 1} 張劇照（共 ${imgs.length} 張）"><img loading="lazy" decoding="async" src="${esc(im.thumb)}" alt=""></button>`
  ).join('')}</div></section>` : '';
  // Similar titles of the library
  const sims = similarTitles(t);
  let simHtml = '';
  if (sims.length) {
    const gridHtml = `<div class="detail-sim-grid">${sims.map(s => {
      const st = s.title;
      const scover = st.cover ? `<img loading="lazy" class="pl" src="${esc(st.cover)}" data-fallback="${esc(st.thumb)}" alt="">`
        : st.thumb ? `<img loading="lazy" src="${esc(st.thumb)}" alt="">`
        : `<div class="detail-sim-ph">${esc(st.code)}</div>`;
      const sacts = (st.actresses || []).map(a => a.kanji).filter(Boolean).join('、');
      return `<button type="button" class="detail-sim-card" data-detail-similar="${esc(st.code)}"><div class="detail-sim-cover" style="${tone(st.code)}">${scover}</div><div class="detail-sim-body"><div class="detail-sim-code"><span>${esc(st.code)}</span></div><div class="detail-sim-title">${esc(st.title_zh || st.title || '')}</div>${sacts ? `<div class="detail-sim-act" lang="ja">${esc(sacts)}</div>` : ''}<div class="detail-sim-why">${esc(s.reasons.slice(0, 3).join(' · '))}</div></div></button>`;
    }).join('')}</div>`;
    simHtml = `<section class="detail-sec"><h3>片庫裡的相似作品</h3>${gridHtml}</section>`;
  }
  // Header badges
  const badges = t.compilation ? '<span class="tag tag-hdd" title="5 人以上共演或 8 小時以上合集，不算在任何女優底下">合集</span>' : !lib ? '<span class="tag tag-hdd">沒收到</span>' : '';
  const flip = detailFlip(code, row);
  return `<div class="detail-sheet" role="dialog" aria-modal="true" aria-label="${esc(code)} 作品詳細資料" tabindex="-1">
    <div class="detail-head">
      <div class="detail-code-group">
        ${detailBack(stack)}
        <span class="detail-code">${esc(code)}</span>
        <button type="button" class="detail-copy" data-detail-copy="${esc(code)}" title="複製番號">複製</button>
        ${badges}
      </div>
      <div class="detail-head-actions">
        ${flip}
        <a class="detail-ext" href="${url}" target="_blank" rel="noopener">${esc(extLabel)}</a>
        <button type="button" class="detail-close" data-detail-close="1" aria-label="關閉詳細資料">✕</button>
      </div>
    </div>
    <div class="detail-body">
      <div class="detail-hero">
        <div class="detail-cover-wrap">${coverHtml}</div>
        <div class="detail-info">${titleHtml}${libHtml}${metaHtml}</div>
      </div>
      ${sameHtml(lib)}${lib?.copies ? `<section class="detail-sec copies-sec"><h3>${num(lib.copies.rows.length)} 個版本</h3>${copiesHtml(lib)}</section>` : ''}${actsHtml}${tagsHtml}${galHtml}${simHtml}
    </div>
  </div>`;
}

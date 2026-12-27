function anaSparklineSvg(series) {
  if (!series || series.length < 2) return '';
  const w = 140, h = 24, pad = 2;
  const maxC = series[series.length - 1].cum || 1;
  const pts = series.map((s, i) => {
    const x = pad + (i / (series.length - 1)) * (w - pad * 2);
    const y = h - pad - (s.cum / maxC) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const area = `${pad},${h - pad} ${pts.join(' ')} ${(w - pad).toFixed(1)},${h - pad}`;
  return `<svg class="ana-spark" viewBox="0 0 ${w} ${h}" aria-hidden="true">` +
    `<polygon points="${area}" fill="var(--accent-soft)"/>` +
    `<polyline points="${pts.join(' ')}" fill="none" stroke="var(--accent)" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>` +
    `</svg>`;
}
function renderAnaRankingCard(opts) {
  const { key, title, items, covered, total, activeCheck, dataAttr, countTitle, showFace, barClass, valueHtml, subNote, filterInput } = opts;
  const f = anaState();
  const exp = !!f.expanded[key];
  const qStr = filterInput ? String(f.tagFilter || '').trim() : '';
  const renderItems = filterInput ? items : (exp ? items : items.slice(0, ANA_TOP_LIMIT));
  const maxVal = items.length ? (opts.maxOf ? opts.maxOf(items[0]) : items[0].count) : 1;
  const covText = covered != null && covered < total ? `涵蓋 <b>${covered}</b> / ${total} 部 · ${items.length} 項` : `符合 <b>${total}</b> 部 · ${items.length} 項`;
  let shownCount = 0;
  const rows = renderItems.length ? renderItems.map((item, idx) => {
    const on = activeCheck(item);
    const val = opts.maxOf ? opts.maxOf(item) : item.count;
    const pctW = maxVal > 0 ? Math.max(2, (100 * val / maxVal)).toFixed(1) : '0';
    const display = opts.labelOf ? opts.labelOf(item) : showFace ? herLabel(item.name) : item.name;
    const tip = countTitle ? countTitle(item) : `${display}：${item.count} 部（${anaFormatPct(item.count, total)}）`;
    const faceHtml = showFace ? face(display, anaActressPhoto(item.name)) : '';
    const right = valueHtml ? valueHtml(item) : `<b>${item.count}</b> <small>${anaFormatPct(item.count, total)}</small>`;
    let extraAttr = '', hide = false;
    if (filterInput) {
      const search = genreSearchText(item.name);
      hide = qStr ? !matchTagQuery(search, qStr) : (!exp && idx >= ANA_TOP_LIMIT);
      extraAttr = ` data-ana-tag-search="${esc(search)}" data-ana-rank="${idx}"${hide ? ' hidden' : ''}`;
    }
    if (!hide) shownCount++;
    return `<button type="button" class="ana-hbar${on ? ' on' : ''}" ${dataAttr}="${esc(item.name)}"${extraAttr} aria-pressed="${on}" title="${esc(tip)}">` +
      `<span class="ana-hlab">${faceHtml}<span class="ana-hname">${esc(display)}</span></span>` +
      `<span class="ana-htrack" aria-hidden="true"><span class="ana-hfill${barClass ? ' ' + barClass : ''}" style="width:${pctW}%"></span></span>` +
      `<span class="ana-hnum">${right}</span></button>`;
  }).join('') + (filterInput ? `<div class="ana-empty ana-tag-no-match"${shownCount ? ' hidden' : ''}>沒有符合的標籤</div>` : '')
    : '<div class="ana-empty">目前篩選條件下沒有資料</div>';
  const filterHtml = filterInput && items.length
    ? `<input class="ana-tag-filter" type="search" placeholder="篩選標籤（中文、俗稱或日文）" aria-label="篩選分析標籤" value="${esc(f.tagFilter || '')}">` : '';
  const more = items.length > ANA_TOP_LIMIT
    ? `<button type="button" class="ana-expand" data-ana-expand="${esc(key)}" aria-expanded="${exp}"${qStr ? ' hidden' : ''}>${exp ? '收合' : `展開全部（${items.length}）`}</button>` : '';
  return `<section class="ana-card" aria-label="${esc(title)}">
    <div class="ana-head"><h3>${esc(title)}</h3><span class="ana-count-badge">${covText}</span></div>
    ${subNote ? `<p class="ana-sub">${esc(subNote)}</p>` : ''}${filterHtml}
    <div class="ana-hlist">${rows}</div>${more}</section>`;
}
function renderAnaFilterBar(agg, f) {
  const chips = [];
  if (f.yearMin != null && f.yearMax != null) {
    const lbl = f.yearMin === f.yearMax ? `${f.yearMin}` : `${f.yearMin}–${f.yearMax}`;
    chips.push(`<button type="button" class="chip on" data-ana-rm="year" title="移除發行年篩選">發行年：${esc(lbl)} ✕</button>`);
  }
  if (f.maker) chips.push(`<button type="button" class="chip on" data-ana-rm="maker" title="移除片商篩選">片商：${esc(f.maker)} ✕</button>`);
  if (f.label) chips.push(`<button type="button" class="chip on" data-ana-rm="label" title="移除廠牌篩選">廠牌：${esc(f.label)} ✕</button>`);
  if (f.series) chips.push(`<button type="button" class="chip on" data-ana-rm="series" title="移除系列篩選">系列：${esc(f.series)} ✕</button>`);
  if (f.director) chips.push(`<button type="button" class="chip on" data-ana-rm="director" title="移除導演篩選">導演：${esc(f.director)} ✕</button>`);
  for (const a of f.actresses) {
    chips.push(`<button type="button" class="chip on" data-ana-rm="actress" data-ana-rm-val="${esc(a)}" title="移除女優篩選">女優：${esc(herLabel(a))} ✕</button>`);
  }
  for (const g of f.tags) {
    chips.push(`<button type="button" class="chip on" data-ana-rm="tag" data-ana-rm-val="${esc(g)}" title="移除標籤：${esc(g)}">標籤：${esc(genreZh(g))} ✕</button>`);
  }
  if (f.runtime) chips.push(`<button type="button" class="chip on" data-ana-rm="runtime" title="移除片長篩選">片長：${esc(anaRtLabel(f.runtime))} ✕</button>`);
  if (f.added) chips.push(`<button type="button" class="chip on" data-ana-rm="added" title="移除入庫時間篩選">入庫：${esc(f.added)} ✕</button>`);
  if (f.sub) chips.push(`<button type="button" class="chip on" data-ana-rm="sub" title="移除字幕篩選">字幕：${esc(LIB_SUB_BADGE[f.sub] || f.sub)} ✕</button>`);
  if (f.watch) chips.push(`<button type="button" class="chip on" data-ana-rm="watch" title="移除觀看狀態篩選">觀看：${esc(LIB_WATCH_SEG[f.watch] || f.watch)} ✕</button>`);
  if (String(state.q || '').trim()) {
    chips.push(`<button type="button" class="chip on" data-ana-rm="q" title="清除頂部搜尋條件">搜尋：「${esc(String(state.q).trim())}」 ✕</button>`);
  }
  const active = chips.length > 0;
  const singleBtn = agg.matchedCount === 1
    ? `<button type="button" class="ana-detail-btn" data-detail-code="${esc(agg.matched[0].code)}">查看 ${esc(agg.matched[0].code)} 詳細 →</button>` : '';
  if (!active) {
    return `<div class="ana-bar" role="region" aria-label="交叉篩選工具列">
      <span class="ana-bar-hint">點任何長條、年份、熱圖格點或女優組合即可交叉篩選（AND 疊加）。</span>
      <div class="ana-bar-actions">${singleBtn}<button type="button" class="ana-jump ana-jump-quiet" data-ana-jump="1"${agg.matchedCount ? '' : ' disabled'}>在片庫檢視全部 ${agg.matchedCount} 部 →</button></div>
    </div>`;
  }
  return `<div class="ana-bar ana-bar-active" role="region" aria-label="已選分析篩選">
    <div class="ana-bar-chips"><span class="tag-summary-label">已選篩選：</span>${chips.join('')}<button type="button" class="chip tag-clear" data-ana-clear="1">清除全部</button></div>
    <div class="ana-bar-actions">${singleBtn}<button type="button" class="ana-jump" data-ana-jump="1"${agg.matchedCount ? '' : ' disabled'}>在片庫看這 ${agg.matchedCount} 部 →</button></div>
  </div>`;
}
function renderAnaYearChart(agg, f) {
  const years = agg.allYears;
  const yearFilterOn = f.yearMin != null && f.yearMax != null;
  const displayCounts = years.map(y => agg.yearContext[y] || 0);
  const maxC = Math.max(1, ...displayCounts);
  const hint = yearFilterOn && f.yearMin === f.yearMax
    ? `已選 ${f.yearMin} 年：再點另一年可設區間、再點同年取消，或直接拖曳選區間。`
    : '點一年篩選，再點另一年設區間；也可直接在長條上左右拖曳選取年份區間。';
  const badge = `符合 <b>${agg.years.covered}</b> 部${agg.years.missing ? `（缺發售日 ${agg.years.missing}）` : ''}`;
  if (!years.length) {
    return `<section class="ana-card" aria-label="發行年份分佈"><div class="ana-head"><h3>發行年份分佈</h3><span class="ana-count-badge">${badge}</span></div><div class="ana-empty">沒有發售日資料</div></section>`;
  }
  const cols = years.map((y, i) => {
    const c = displayCounts[i];
    const inSel = yearFilterOn && y >= f.yearMin && y <= f.yearMax;
    const dim = yearFilterOn && !inSel;
    const hPct = c > 0 ? Math.max(4, Math.round(100 * c / maxC)) : 0;
    const tip = `${y} 年：${c} 部${agg.years.covered && inSel ? `（佔符合作品 ${anaFormatPct(c, agg.matchedCount)}）` : ''}`;
    const cls = `ana-vcol${c === 0 ? ' zero' : ''}${inSel ? ' on' : ''}${dim ? ' dim' : ''}`;
    const shortY = "'" + String(y).slice(-2);
    return `<button type="button" class="${cls}" data-ana-year="${y}" aria-pressed="${inSel}" aria-label="${esc(y + ' 年：' + c + ' 部')}" title="${esc(tip)}">` +
      `<span class="ana-vtrack"><span class="ana-vval">${c || ''}</span><span class="ana-vfill" style="height:${hPct}%"></span></span>` +
      `<span class="ana-vlab"><span class="ana-year-full">${y}</span><span class="ana-year-short">${shortY}</span></span></button>`;
  }).join('');
  const scrollY = years.length > 18;
  const gridCols = scrollY
    ? `grid-template-columns: repeat(${years.length}, minmax(26px, 1fr)); min-width: ${years.length * 26}px`
    : `grid-template-columns: repeat(${years.length}, minmax(0, 1fr))`;
  return `<section class="ana-card" aria-label="發行年份分佈">
    <div class="ana-head"><h3>發行年份分佈</h3><span class="ana-count-badge">${badge}</span></div>
    <p class="ana-sub">${esc(hint)}</p>
    <div class="${scrollY ? 'ana-scroll-x' : ''}"><div class="ana-vplot">
      <div class="ana-vgrid" aria-hidden="true"><span></span><span></span><span></span></div>
      <div class="ana-vbars ana-year-bars" style="${gridCols}">${cols}</div>
    </div></div>
    <div class="ana-drag-status" aria-live="polite"></div>
  </section>`;
}
function renderAnaAddedChart(agg, f) {
  const mode = f.addedMode === 'day' ? 'day' : 'month';
  const ctxSeries = mode === 'day' ? agg.addedContext.days : agg.addedContext.months;
  const series = ctxSeries.length ? ctxSeries : (mode === 'day' ? agg.added.days : agg.added.months);
  const maxC = Math.max(1, ...series.map(s => s.count));
  const badge = `符合 <b>${agg.added.covered}</b> 部${agg.added.missing ? `（缺入庫日 ${agg.added.missing}）` : ''}`;
  const toggle = `<div class="ana-seg-wrap" role="group" aria-label="入庫時間粒度">` +
    `<button type="button" class="ana-seg${mode === 'month' ? ' on' : ''}" data-ana-added-mode="month" aria-pressed="${mode === 'month'}">按月（${agg.addedContext.months.length}）</button>` +
    `<button type="button" class="ana-seg${mode === 'day' ? ' on' : ''}" data-ana-added-mode="day" aria-pressed="${mode === 'day'}">按日（${agg.addedContext.days.length}）</button></div>`;
  if (!series.length) {
    return `<section class="ana-card" aria-label="入庫時間軸"><div class="ana-head"><h3>入庫時間軸</h3><div class="ana-head-meta">${toggle}<span class="ana-count-badge">${badge}</span></div></div><div class="ana-empty">沒有入庫日期資料</div></section>`;
  }
  const scrollNeeded = series.length > (mode === 'day' ? 12 : 8);
  const colMinW = mode === 'day' ? 28 : 54;
  const cols = series.map(s => {
    const on = !!f.added && (s.key === f.added || (mode === 'day' ? s.key.startsWith(f.added) : f.added.startsWith(s.key)));
    const dim = !!f.added && !on;
    const hPct = Math.max(5, Math.round(100 * s.count / maxC));
    const lab = mode === 'day' ? s.key.slice(5).replace('-', '/') : s.key;
    const tip = `${s.key} 入庫：${s.count} 部（累計 ${s.cum} 部）`;
    return `<button type="button" class="ana-vcol${on ? ' on' : ''}${dim ? ' dim' : ''}" data-ana-added="${esc(s.key)}" aria-pressed="${on}" aria-label="${esc(tip)}" title="${esc(tip)}">` +
      `<span class="ana-vtrack"><span class="ana-vval">${s.count}</span><span class="ana-vfill" style="height:${hPct}%"></span></span>` +
      `<span class="ana-vlab">${esc(lab)}</span></button>`;
  }).join('');
  const barStyle = scrollNeeded
    ? `grid-template-columns: repeat(${series.length}, minmax(${colMinW}px, 1fr)); min-width: ${series.length * colMinW}px`
    : series.length <= 4
      ? `grid-template-columns: repeat(${series.length}, minmax(56px, 96px))`
      : `grid-template-columns: repeat(${series.length}, minmax(0, 1fr))`;
  const sparkSeries = agg.added.days.length >= 2 ? agg.added.days : agg.added.months;
  const avgPerDay = agg.added.days.length ? (agg.added.covered / agg.added.days.length).toFixed(1) : '0';
  const spark = sparkSeries.length >= 2
    ? `<div class="ana-spark-row"><span>${esc(sparkSeries[0].key)} → ${esc(sparkSeries[sparkSeries.length - 1].key)} · 有入庫日共 ${agg.added.days.length} 天（日均 ${avgPerDay} 部）</span>${anaSparklineSvg(sparkSeries)}</div>` : '';
  return `<section class="ana-card" aria-label="入庫時間軸">
    <div class="ana-head"><h3>入庫時間軸</h3><div class="ana-head-meta">${toggle}<span class="ana-count-badge">${badge}</span></div></div>
    <p class="ana-sub">依入庫日期統計；點長條可篩選該${mode === 'day' ? '日' : '月'}入庫作品。</p>
    <div class="${scrollNeeded ? 'ana-scroll-x' : ''}"><div class="ana-vplot">
      <div class="ana-vgrid" aria-hidden="true"><span></span><span></span><span></span></div>
      <div class="ana-vbars${series.length <= 4 ? ' ana-vbars-narrow' : ''}" style="${barStyle}">${cols}</div>
    </div></div>${spark}
  </section>`;
}
function renderAnaRuntimeCard(agg, f) {
  const rt = agg.runtime;
  const maxC = Math.max(1, ...rt.bins.map(b => b.count));
  const badge = `涵蓋 <b>${rt.covered}</b> / ${agg.matchedCount} 部`;
  const sub = rt.covered ? `中位數 ${rt.median} 分 · 平均 ${rt.avg} 分 · 總片長 ${Math.round(rt.totalMins / 60).toLocaleString('en-US')} 小時` : '目前沒有片長資料';
  const rows = rt.covered ? rt.bins.map(b => {
    const on = Array.isArray(f.runtime) && f.runtime[0] === b.min && f.runtime[1] === b.max;
    const pctW = b.count > 0 ? Math.max(2, (100 * b.count / maxC)).toFixed(1) : '0';
    const tip = `${b.label}：${b.count} 部（${anaFormatPct(b.count, rt.covered)}）`;
    return `<button type="button" class="ana-hbar${on ? ' on' : ''}" data-ana-runtime="${esc(b.id)}" aria-pressed="${on}" title="${esc(tip)}"${!on && b.count === 0 ? ' disabled' : ''}>` +
      `<span class="ana-hlab"><span class="ana-hname">${esc(b.label)}</span></span>` +
      `<span class="ana-htrack" aria-hidden="true">${b.count > 0 ? `<span class="ana-hfill" style="width:${pctW}%"></span>` : ''}</span>` +
      `<span class="ana-hnum"><b>${b.count}</b> <small>${anaFormatPct(b.count, rt.covered)}</small></span></button>`;
  }).join('') : '<div class="ana-empty">目前篩選條件下沒有片長資料</div>';
  return `<section class="ana-card" aria-label="片長分佈">
    <div class="ana-head"><h3>片長分佈</h3><span class="ana-count-badge">${badge}</span></div>
    <p class="ana-sub">${esc(sub)}</p>
    <div class="ana-hlist">${rows}</div>
  </section>`;
}
function renderAnaMakerYear(agg, f) {
  const my = agg.makerYear;
  const exp = !!f.expanded.makerYear;
  const limit = exp ? 20 : 10;
  const shown = my.rows.slice(0, limit);
  const years = my.years;
  const badge = `涵蓋 <b>${my.covered}</b> / ${agg.matchedCount} 部`;
  if (!shown.length || !years.length) {
    return `<section class="ana-card" aria-label="片商 × 年份時間軸"><div class="ana-head"><h3>片商 × 年份時間軸</h3><span class="ana-count-badge">${badge}</span></div><div class="ana-empty">目前篩選條件下沒有片商與年份資料</div></section>`;
  }
  let maxCell = 1;
  for (const r of shown) for (const y of years) if ((r.byYear[y] || 0) > maxCell) maxCell = r.byYear[y];
  const level = c => Math.min(5, Math.max(1, Math.ceil(5 * c / maxCell)));
  const headCols = years.map(y => {
    const on = f.yearMin === y && f.yearMax === y;
    return `<th><button type="button" class="ana-hm-yr-btn${on ? ' on' : ''}" data-ana-year="${y}" title="篩選 ${y} 年">${String(y).slice(-2)}</button></th>`;
  }).join('');
  const bodyRows = shown.map(r => {
    const mOn = f.maker === r.name;
    const cells = years.map(y => {
      const c = r.byYear[y] || 0;
      if (!c) return '<td><span class="ana-hm-zero" aria-hidden="true">·</span></td>';
      const cellOn = mOn && f.yearMin === y && f.yearMax === y;
      const single = r.singleCode[y];
      const tip = `${r.name} · ${y} 年：${c} 部${single ? '（' + single + '）' : ''}`;
      return `<td><button type="button" class="ana-hm-cell ana-hm-${level(c)}${cellOn ? ' on' : ''}" data-ana-my-maker="${esc(r.name)}" data-ana-my-year="${y}" aria-pressed="${cellOn}" title="${esc(tip)}">${c}</button></td>`;
    }).join('');
    return `<tr><th class="ana-hm-row"><button type="button" class="ana-hm-head-btn${mOn ? ' on' : ''}" data-ana-maker="${esc(r.name)}" title="篩選片商：${esc(r.name)}（${r.total} 部）">${esc(r.name)}</button></th>${cells}<td class="ana-hm-tot">${r.total}</td></tr>`;
  }).join('');
  const legend = `<span class="ana-legend" aria-hidden="true">少 <span class="ana-swatch ana-hm-1"></span><span class="ana-swatch ana-hm-2"></span><span class="ana-swatch ana-hm-3"></span><span class="ana-swatch ana-hm-4"></span><span class="ana-swatch ana-hm-5"></span> 多</span>`;
  const more = my.rows.length > 10
    ? `<button type="button" class="ana-expand" data-ana-expand="makerYear" aria-expanded="${exp}">${exp ? '收合前 10 家' : `展開前 ${Math.min(20, my.rows.length)} 家`}</button>` : '';
  return `<section class="ana-card" aria-label="片商 × 年份時間軸">
    <div class="ana-head"><h3>片商 × 年份時間軸</h3><div class="ana-head-meta">${legend}<span class="ana-count-badge">${badge}</span></div></div>
    <p class="ana-sub">橫軸為發行年（後兩碼）；點格點可同時篩選片商＋該年，點左側片商或頂部年份則篩選單一維度。</p>
    <div class="ana-matrix-scroll"><table class="ana-matrix"><thead><tr><th class="ana-hm-row">片商</th>${headCols}<th>合計</th></tr></thead><tbody>${bodyRows}</tbody></table></div>${more}
  </section>`;
}
function renderAnaCostars(agg, f) {
  const cs = agg.costars;
  const exp = !!f.expanded.costars;
  const shown = exp ? cs.pairs : cs.pairs.slice(0, ANA_TOP_LIMIT);
  const maxC = cs.pairs.length ? cs.pairs[0].count : 1;
  const badge = `共演 <b>${cs.multiTitles}</b> 部 · ${cs.totalPairs} 組`;
  const rows = shown.length ? shown.map(p => {
    const on = f.actresses.has(p.a) && f.actresses.has(p.b);
    const pctW = Math.max(8, (100 * p.count / maxC)).toFixed(1);
    const label = `${herLabel(p.a)} × ${herLabel(p.b)}`;
    const tip = `${label}：共演 ${p.count} 部（${p.codes.join('、')}）`;
    const codeBtn = p.count === 1
      ? `<button type="button" class="ana-code-pill" data-detail-code="${esc(p.codes[0])}" title="開啟 ${esc(p.codes[0])} 作品詳細">${esc(p.codes[0])}</button>` : '';
    return `<div class="ana-pair-row"><button type="button" class="ana-hbar${on ? ' on' : ''}" data-ana-pair-a="${esc(p.a)}" data-ana-pair-b="${esc(p.b)}" aria-pressed="${on}" title="${esc(tip)}">` +
      `<span class="ana-hlab"><span class="ana-hname" lang="ja">${esc(label)}</span></span>` +
      `<span class="ana-htrack" aria-hidden="true"><span class="ana-hfill" style="width:${pctW}%"></span></span>` +
      `<span class="ana-hnum"><b>${p.count}</b> <small>部</small></span></button>${codeBtn}</div>`;
  }).join('') : '<div class="ana-empty">目前篩選條件下沒有雙人以上共演作品</div>';
  const more = cs.pairs.length > ANA_TOP_LIMIT
    ? `<button type="button" class="ana-expand" data-ana-expand="costars" aria-expanded="${exp}">${exp ? '收合' : `展開全部（${cs.pairs.length}）`}</button>` : '';
  return `<section class="ana-card" aria-label="女優共演組合">
    <div class="ana-head"><h3>女優共演組合</h3><span class="ana-count-badge">${badge}</span></div>
    <p class="ana-sub">片庫中 2–4 位女優同台演出的組合（5 人以上大合集已排除）；點組合可篩選兩人共演作品，單部組合可直接點番號看詳情。</p>
    <div class="ana-hlist">${rows}</div>${more}
  </section>`;
}
function renderAnaSubtitleCard(agg, f) {
  const subs = [
    { key: 'external', label: '外掛中字', color: 'var(--lib-sub-ext)', count: agg.subs.counts.external || 0 },
    { key: 'burned-in', label: '內嵌中字', color: 'var(--lib-sub-burn)', count: agg.subs.counts['burned-in'] || 0 },
    { key: 'none', label: '沒有中字', color: 'var(--lib-sub-none)', count: agg.subs.counts.none || 0 },
  ];
  const total = agg.subs.total;
  const segs = subs.filter(s => s.count > 0).map(s => {
    const pct = total ? (100 * s.count / total) : 0;
    const on = f.sub === s.key, dim = !!f.sub && !on;
    return `<button type="button" class="ana-prop-seg${dim ? ' dim' : ''}" data-ana-sub="${s.key}" style="flex:${s.count} 0 auto;background:${s.color}" aria-pressed="${on}" title="${esc(s.label)}：${s.count} 部（${pct.toFixed(1)}%）" aria-label="${esc(s.label)} ${s.count} 部"></button>`;
  }).join('');
  const pills = subs.map(s => {
    const on = f.sub === s.key;
    return `<button type="button" class="ana-pill${on ? ' on' : ''}" data-ana-sub="${s.key}" aria-pressed="${on}"${!on && s.count === 0 ? ' disabled' : ''}>` +
      `<span class="ana-dot" style="background:${s.color}" aria-hidden="true"></span>` +
      `<span>${esc(s.label)}</span><b>${s.count}</b><small>${anaFormatPct(s.count, total)}</small></button>`;
  }).join('');
  return `<section class="ana-card" aria-label="字幕類型佔比">
    <div class="ana-head"><h3>字幕類型佔比</h3><span class="ana-count-badge">符合 <b>${total}</b> 部</span></div>
    ${total ? `<div class="ana-prop-bar">${segs}</div>` : ''}
    <div class="ana-pills">${pills}</div>
  </section>`;
}
function renderAnaStorageSection(agg, f) {
  const st = agg.storage;
  const maxBtn = st.maxItem
    ? `<span>最大單部：<button type="button" class="ana-code-pill" data-detail-code="${esc(st.maxItem.code)}" title="開啟 ${esc(st.maxItem.code)} 作品詳細">${esc(st.maxItem.code)}</button> <b>${anaFormatExactGB(st.maxItem.gb)}</b></span>` : '';
  const strip = `<div class="ana-store-strip">
    <span>總容量 <b>${anaFormatGB(st.totalGB)}</b>（${anaFormatExactGB(st.totalGB)}）</span>
    <span>已量測 <b>${st.measured}</b> / ${agg.matchedCount} 部${st.unmeasured ? `（${st.unmeasured} 部尚未量測）` : ''}</span>
    ${st.measured ? `<span>單部平均 <b>${st.avgGB.toFixed(1)} GB</b></span>` : ''}
    ${maxBtn}
  </div>`;
  const makerCard = renderAnaRankingCard({
    key: 'storageMaker', title: '各片商容量（GB）', items: st.byMaker, covered: st.measured, total: agg.matchedCount,
    activeCheck: it => f.maker === it.name, dataAttr: 'data-ana-maker', barClass: 'ana-hfill-storage',
    maxOf: it => it.bytes,
    countTitle: it => `${it.name}：${anaFormatExactGB(it.gb)}（${it.count} 部已量測，均 ${it.avgGB.toFixed(1)} GB/部）`,
    valueHtml: it => `<b>${anaFormatGB(it.gb)}</b> <small>${it.count} 部</small>`,
  });
  const actCard = renderAnaRankingCard({
    key: 'storageActress', title: '各女優容量（GB）', items: st.byActress, covered: st.measured, total: agg.matchedCount,
    activeCheck: it => f.actresses.has(it.name), dataAttr: 'data-ana-actress', showFace: true, barClass: 'ana-hfill-storage',
    maxOf: it => it.bytes,
    countTitle: it => `${herLabel(it.name)}：${anaFormatExactGB(it.gb)}（${it.count} 部已量測，均 ${it.avgGB.toFixed(1)} GB/部）`,
    valueHtml: it => `<b>${anaFormatGB(it.gb)}</b> <small>${it.count} 部</small>`,
    subNote: '多人共演作品的檔案容量會分別計入每位演出女優。',
  });
  return `${strip}<div class="ana-grid-2">${makerCard}${actCard}</div>`;
}
function renderAnaWatchSection(agg, f) {
  if (!agg.watch) return '';
  const w = agg.watch;
  const states = [
    { key: 'watched', label: '看過', color: 'var(--ana-watched)', count: w.counts.watched },
    { key: 'partial', label: '看到一半', color: 'var(--ana-partial)', count: w.counts.partial },
    { key: 'unseen', label: '未看', color: 'var(--ana-unseen)', count: w.counts.unseen },
  ];
  const segs = states.filter(s => s.count > 0).map(s => {
    const on = f.watch === s.key, dim = !!f.watch && !on;
    return `<button type="button" class="ana-prop-seg${dim ? ' dim' : ''}" data-ana-watch="${s.key}" style="flex:${s.count} 0 auto;background:${s.color}" aria-pressed="${on}" title="${esc(s.label)}：${s.count} 部（${anaFormatPct(s.count, w.total)}）" aria-label="${esc(s.label)} ${s.count} 部"></button>`;
  }).join('');
  const pills = states.map(s => {
    const on = f.watch === s.key;
    return `<button type="button" class="ana-pill${on ? ' on' : ''}" data-ana-watch="${s.key}" aria-pressed="${on}"${!on && s.count === 0 ? ' disabled' : ''}>` +
      `<span class="ana-dot" style="background:${s.color}" aria-hidden="true"></span>` +
      `<span>${esc(s.label)}</span><b>${s.count}</b><small>${anaFormatPct(s.count, w.total)}</small></button>`;
  }).join('');
  const thinNote = w.tracked === 0
    ? '目前符合範圍內還沒有觀看紀錄（透過瀏覽器播放器觀看後會自動記錄）。'
    : w.tracked < w.total * 0.2
      ? `目前已記錄觀看 ${w.tracked} 部（看過 ${w.counts.watched}、看到一半 ${w.counts.partial}），資料仍在累積中；點下方狀態可交叉篩選。`
      : '點下方觀看狀態可交叉篩選；綠＝看過、黃＝看到一半、灰＝未看。';
  const overallCard = `<section class="ana-card" aria-label="觀看進度總覽">
    <div class="ana-head"><h3>觀看進度總覽</h3><span class="ana-count-badge">符合 <b>${w.total}</b> 部 · 已看 ${anaFormatPct(w.counts.watched, w.total)}</span></div>
    <p class="ana-sub">${esc(thinNote)}</p>
    ${w.total ? `<div class="ana-prop-bar">${segs}</div>` : ''}
    <div class="ana-pills">${pills}</div>
  </section>`;

  const sortMode = f.unwatchedSort === 'rate' ? 'rate' : 'count';
  const sortList = arr => {
    const pool = sortMode === 'rate' && arr.some(x => x.total >= ANA_UNWATCHED_RATE_MIN)
      ? arr.filter(x => x.total >= ANA_UNWATCHED_RATE_MIN)
      : arr;
    return [...pool].sort((a, b) => sortMode === 'rate'
      ? (b.unseenRate - a.unseenRate || b.unseen - a.unseen || b.total - a.total || a.name.localeCompare(b.name, 'ja'))
      : (b.unseen - a.unseen || b.total - a.total || a.name.localeCompare(b.name, 'ja')));
  };
  const uwToggle = `<div class="ana-seg-wrap" role="group" aria-label="待看排序">` +
    `<button type="button" class="ana-seg${sortMode === 'count' ? ' on' : ''}" data-ana-unwatched-sort="count" aria-pressed="${sortMode === 'count'}">按未看部數</button>` +
    `<button type="button" class="ana-seg${sortMode === 'rate' ? ' on' : ''}" data-ana-unwatched-sort="rate" aria-pressed="${sortMode === 'rate'}">按未看率</button></div>`;
  const renderUnwatchedCard = (title, list, isAct) => {
    const sorted = sortList(list).slice(0, ANA_TOP_LIMIT);
    const maxTot = sorted.length ? Math.max(...sorted.map(x => x.total)) : 1;
    const rows = sorted.length ? sorted.map(it => {
      const on = isAct ? f.actresses.has(it.name) : f.tags.has(it.name);
      const disp = isAct ? herLabel(it.name) : it.zh;
      const barPct = Math.max(4, (100 * it.total / maxTot)).toFixed(1);
      const wP = (100 * it.watched / it.total).toFixed(1);
      const pP = (100 * it.partial / it.total).toFixed(1);
      const uP = (100 * it.unseen / it.total).toFixed(1);
      const tip = `${disp}：共 ${it.total} 部（看過 ${it.watched}、看到一半 ${it.partial}、未看 ${it.unseen}，未看率 ${Math.round(it.unseenRate)}%）`;
      const attr = isAct ? `data-ana-actress="${esc(it.name)}"` : `data-ana-tag="${esc(it.name)}"`;
      return `<button type="button" class="ana-hbar${on ? ' on' : ''}" ${attr} aria-pressed="${on}" title="${esc(tip)}">` +
        `<span class="ana-hlab">${isAct ? face(disp, anaActressPhoto(it.name)) : ''}<span class="ana-hname">${esc(disp)}</span></span>` +
        `<span class="ana-htrack" aria-hidden="true"><span class="ana-htrack-stack" style="display:flex;width:${barPct}%;height:100%">` +
        `${it.watched ? `<span class="ana-seg-w" style="width:${wP}%"></span>` : ''}` +
        `${it.partial ? `<span class="ana-seg-p" style="width:${pP}%"></span>` : ''}` +
        `${it.unseen ? `<span class="ana-seg-u" style="width:${uP}%"></span>` : ''}</span></span>` +
        `<span class="ana-hnum">未看 <b>${it.unseen}</b>/${it.total} <small>${Math.round(it.unseenRate)}%</small></span></button>`;
    }).join('') : '<div class="ana-empty">目前篩選條件下沒有資料</div>';
    return `<section class="ana-card" aria-label="${esc(title)}">
      <div class="ana-head"><h3>${esc(title)}</h3><div class="ana-head-meta">${uwToggle}</div></div>
      <p class="ana-sub">${sortMode === 'rate' ? `列出至少 ${ANA_UNWATCHED_RATE_MIN} 部作品中未看比例最高者；` : '依未看部數排序；'}條內顏色為看過／看到一半／未看。</p>
      <div class="ana-hlist">${rows}</div>
    </section>`;
  };

  // Ratings card (strict thin-data guard)
  const r = agg.ratings;
  let ratingCard = '';
  if (!r.sufficient) {
    const starCounts = [5, 4, 3, 2, 1].filter(s => r.dist[s] > 0).map(s => `★${s}：${r.dist[s]} 部`).join(' · ');
    const reason = r.totalRated === 0
      ? '目前符合範圍內還沒有任何評分作品。'
      : r.totalRated < ANA_RATING_MIN_TOTAL
        ? `目前符合範圍內只有 ${r.totalRated} 部有評分（至少需要 ${ANA_RATING_MIN_TOTAL} 部評分、且單一女優／片商／導演滿 ${ANA_RATING_MIN_GROUP} 部評分，才會顯示平均分排行，避免 1–2 部樣本造成誤導）。`
        : `目前共有 ${r.totalRated} 部有評分，但還沒有單一女優、片商或導演累積滿 ${ANA_RATING_MIN_GROUP} 部評分，因此暫不顯示平均分排行。`;
    const ratedPills = r.ratedItems.slice(0, 18).map(it =>
      `<button type="button" class="ana-rated-pill" data-detail-code="${esc(it.code)}" title="${esc(it.title || it.code)}">` +
      `<code>${esc(it.code)}</code><span class="ana-rated-stars" aria-label="${it.rating} 星">${'★'.repeat(it.rating)}</span>` +
      `${it.actresses[0] ? `<span lang="ja">${esc(herLabel(it.actresses[0]))}</span>` : ''}</button>`
    ).join('');
    ratingCard = `<section class="ana-card" aria-label="評分分析">
      <div class="ana-head"><h3>評分分析（女優 / 片商 / 導演）</h3><span class="ana-count-badge">已評分 <b>${r.totalRated}</b> / ${agg.matchedCount} 部</span></div>
      <div class="ana-thin-box">
        <div>${esc(reason)}</div>
        ${starCounts ? `<div>目前評分分佈：<b>${esc(starCounts)}</b></div>` : ''}
        ${ratedPills ? `<div class="ana-rated-list">${ratedPills}</div>` : ''}
      </div>
    </section>`;
  } else {
    const rTabs = [
      ['actress', '女優', r.byActress, 'data-ana-actress', it => f.actresses.has(it.name), true],
      ['maker', '片商', r.byMaker, 'data-ana-maker', it => f.maker === it.name, false],
      ['director', '導演', r.byDirector, 'data-ana-director', it => f.director === it.name, false],
    ];
    let curKey = f.ratingTab;
    const curObj = rTabs.find(x => x[0] === curKey && x[2].length) || rTabs.find(x => x[2].length) || rTabs[0];
    curKey = curObj[0];
    const tabBtns = `<div class="ana-seg-wrap" role="group" aria-label="評分排行維度">` + rTabs.map(([k, lbl, arr]) =>
      `<button type="button" class="ana-seg${curKey === k ? ' on' : ''}" data-ana-rating-tab="${k}" aria-pressed="${curKey === k}"${arr.length ? '' : ' disabled'}>${lbl}（${arr.length}）</button>`
    ).join('') + '</div>';
    const [, , list, attr, activeFn, showFace] = curObj;
    const rows = list.slice(0, ANA_TOP_LIMIT).map(it => {
      const on = activeFn(it);
      const pctW = Math.max(4, (100 * it.avg / 5)).toFixed(1);
      const display = showFace ? herLabel(it.name) : it.name;
      const tip = `${display}：平均 ${it.avg.toFixed(2)} ★（共 ${it.count} 部有評分）`;
      return `<button type="button" class="ana-hbar${on ? ' on' : ''}" ${attr}="${esc(it.name)}" aria-pressed="${on}" title="${esc(tip)}">` +
        `<span class="ana-hlab">${showFace ? face(display, anaActressPhoto(it.name)) : ''}<span class="ana-hname">${esc(display)}</span></span>` +
        `<span class="ana-htrack" aria-hidden="true"><span class="ana-hfill ana-hfill-star" style="width:${pctW}%"></span></span>` +
        `<span class="ana-hnum"><b>${it.avg.toFixed(2)} ★</b> <small>${it.count} 部</small></span></button>`;
    }).join('');
    ratingCard = `<section class="ana-card" aria-label="評分分析">
      <div class="ana-head"><h3>平均評分排行</h3><div class="ana-head-meta">${tabBtns}<span class="ana-count-badge">已評分 <b>${r.totalRated}</b> 部</span></div></div>
      <p class="ana-sub">僅列出至少有 ${ANA_RATING_MIN_GROUP} 部評分的對象（已排除 1–2 部樣本，避免平均分失真）。</p>
      <div class="ana-hlist">${rows}</div>
    </section>`;
  }
  return `<div class="ana-sec-head"><h2>觀看與評分</h2></div>` +
    overallCard +
    `<div class="ana-grid-2">${renderUnwatchedCard('待看排行：熱門女優', w.byActress, true)}${renderUnwatchedCard('待看排行：熱門標籤', w.byTag, false)}</div>` +
    ratingCard;
}
function renderAnalysis() {
  const lib = D.library || [];
  if (!lib.length) {
    return '<div class="empty">片庫還是空的：入庫影片後，這裡會顯示年份、片商、女優、標籤、容量等統計分析。</div>';
  }
  const f = anaState();
  const agg = computeAnalysis(f);
  const filtered = anaHasFilters(f);
  const n = agg.matchedCount;
  const hrs = agg.runtime.totalMins ? Math.round(agg.runtime.totalMins / 60).toLocaleString('en-US') : '0';
  const spanStr = agg.years.span ? (agg.years.span[0] === agg.years.span[1] ? `${agg.years.span[0]}` : `${agg.years.span[0]}–${agg.years.span[1]}`) : '—';
  const kpis = [
    `<div class="ana-kpi"><span class="ana-kpi-label">${filtered ? '符合作品' : '片庫總計'}</span>` +
      `<span class="ana-kpi-val">${n}<small>${filtered ? `/ ${agg.total} 部` : '部'}</small></span>` +
      `<span class="ana-kpi-sub">${agg.actresses.items.length} 位女優 · ${agg.makers.items.length} 家片商</span></div>`,
    `<div class="ana-kpi"><span class="ana-kpi-label">總容量</span>` +
      `<span class="ana-kpi-val">${esc(anaFormatGB(agg.storage.totalGB))}</span>` +
      `<span class="ana-kpi-sub">${agg.storage.measured ? `已量測 ${agg.storage.measured}/${n} 部 · 均 ${agg.storage.avgGB.toFixed(1)} GB` : '尚未量測容量'}</span></div>`,
    `<div class="ana-kpi"><span class="ana-kpi-label">總片長</span>` +
      `<span class="ana-kpi-val">${hrs}<small>小時</small></span>` +
      `<span class="ana-kpi-sub">${agg.runtime.covered ? `中位數 ${agg.runtime.median} 分 · 涵蓋 ${agg.runtime.covered} 部` : '無片長資料'}</span></div>`,
    `<div class="ana-kpi"><span class="ana-kpi-label">發行年份</span>` +
      `<span class="ana-kpi-val">${esc(spanStr)}</span>` +
      `<span class="ana-kpi-sub">${agg.years.peak ? `峰值 ${agg.years.peak.year}（${agg.years.peak.count} 部）` : '無發售日資料'}</span></div>`,
    agg.watch ? `<div class="ana-kpi"><span class="ana-kpi-label">觀看進度</span>` +
      `<span class="ana-kpi-val">${anaFormatPct(agg.watch.counts.watched, n)}<small>已看</small></span>` +
      `<span class="ana-kpi-sub">看過 ${agg.watch.counts.watched} · 半途 ${agg.watch.counts.partial} · 未看 ${agg.watch.counts.unseen}</span></div>` : '',
  ].filter(Boolean).join('');

  const filterBar = renderAnaFilterBar(agg, f);
  const timeSection = `<div class="ana-sec-head"><h2>時間分佈</h2><span>發行年份與入庫節奏</span></div>` +
    `<div class="ana-grid-time">${renderAnaYearChart(agg, f)}${renderAnaAddedChart(agg, f)}</div>`;

  if (n === 0) {
    return `<div class="ana"><div class="ana-kpis">${kpis}</div>${filterBar}${timeSection}<div class="empty">目前篩選條件下沒有符合的片庫作品，請移除部分條件或按「清除全部」。</div></div>`;
  }

  const rankings = `<div class="ana-sec-head"><h2>排行與特徵</h2><span>符合 ${n} 部 · 點任一長條交叉篩選</span></div><div class="ana-grid-2">` +
    renderAnaRankingCard({
      key: 'makers', title: '熱門片商', items: agg.makers.items, covered: agg.makers.covered, total: n,
      activeCheck: it => f.maker === it.name, dataAttr: 'data-ana-maker',
    }) +
    renderAnaRankingCard({
      key: 'actresses', title: '熱門女優', items: agg.actresses.items, covered: agg.actresses.covered, total: n,
      activeCheck: it => f.actresses.has(it.name), dataAttr: 'data-ana-actress', showFace: true,
    }) +
    renderAnaRankingCard({
      key: 'tags', title: '熱門標籤', items: agg.tags.items, covered: agg.tags.covered, total: n,
      activeCheck: it => f.tags.has(it.name), dataAttr: 'data-ana-tag',
      labelOf: it => it.zh, filterInput: true,
      countTitle: it => `${it.zh}${it.zh !== it.name ? '（' + it.name + '）' : ''}：${it.count} 部（佔符合作品 ${anaFormatPct(it.count, n)}）`,
      subNote: '一部作品通常有多個標籤，比例為出現在符合作品中的佔比；可複選 AND 疊加。',
    }) +
    renderAnaRankingCard({
      key: 'directors', title: '熱門導演', items: agg.directors.items, covered: agg.directors.covered, total: n,
      activeCheck: it => f.director === it.name, dataAttr: 'data-ana-director',
    }) +
    renderAnaRankingCard({
      key: 'labels', title: '熱門廠牌', items: agg.labels.items, covered: agg.labels.covered, total: n,
      activeCheck: it => f.label === it.name, dataAttr: 'data-ana-label',
    }) +
    renderAnaRuntimeCard(agg, f) +
    `</div>`;

  const deepSection = `<div class="ana-sec-head"><h2>片商歷程與共演</h2><span>收藏軌跡與雙人以上共演</span></div>` +
    renderAnaMakerYear(agg, f) + renderAnaCostars(agg, f);

  const section = `<div class="ana-sec-head"><h2>字幕與儲存空間</h2><span>片庫檔案與字幕分佈</span></div>` +
    renderAnaSubtitleCard(agg, f) + renderAnaStorageSection(agg, f);

  const watchSection = renderAnaWatchSection(agg, f);
  const bottomJump = filtered
    ? `<div class="ana-bar ana-bar-active"><span class="ana-bar-hint">目前條件符合 <b>${n}</b> / ${agg.total} 部</span><div class="ana-bar-actions"><button type="button" class="ana-jump" data-ana-jump="1">在片庫看這 ${n} 部 →</button></div></div>` : '';

  return `<div class="ana"><div class="ana-kpis">${kpis}</div>${filterBar}${timeSection}${rankings}${deepSection}${section}${watchSection}${bottomJump}</div>`;
}
R.analysis = renderAnalysis;


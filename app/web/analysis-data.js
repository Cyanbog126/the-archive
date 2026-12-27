// <analysis>
const ANA_RT_BINS = [
  { id: '0-89', label: '< 90 分', min: 1, max: 89 },
  { id: '90-119', label: '90–119 分', min: 90, max: 119 },
  { id: '120-149', label: '120–149 分', min: 120, max: 149 },
  { id: '150-179', label: '150–179 分', min: 150, max: 179 },
  { id: '180-209', label: '180–209 分', min: 180, max: 209 },
  { id: '210-239', label: '210–239 分', min: 210, max: 239 },
  { id: '240+', label: '240+ 分', min: 240, max: Infinity },
];
const ANA_RATING_MIN_TOTAL = 15;
const ANA_RATING_MIN_GROUP = 3;
const ANA_UNWATCHED_RATE_MIN = 5;
const ANA_TOP_LIMIT = 12;

function anaState() {
  if (!state.ana) {
    state.ana = {
      yearMin: null, yearMax: null,
      maker: null, label: null, series: null, director: null,
      actresses: new Set(), tags: new Set(),
      runtime: null, added: null, sub: null, watch: null,
      addedMode: 'month', unwatchedSort: 'count', ratingTab: 'actress',
      expanded: Object.create(null), tagFilter: '',
    };
  }
  return state.ana;
}
function anaFormatGB(gb) {
  if (!Number.isFinite(gb) || gb <= 0) return '0 GB';
  if (gb >= 1000) return (gb / 1000).toFixed(2) + ' TB';
  return gb >= 100 ? gb.toFixed(0) + ' GB' : gb.toFixed(1) + ' GB';
}
function anaFormatExactGB(gb) {
  if (!Number.isFinite(gb) || gb <= 0) return '0.0 GB';
  return gb.toFixed(1).replace(/\B(?=(\d{3})+(?!\d))/g, ',') + ' GB';
}
function anaFormatPct(part, whole) {
  if (!whole) return '0%';
  const p = 100 * part / whole;
  return p > 0 && p < 0.1 ? '<0.1%' : p.toFixed(1) + '%';
}
function anaRtLabel(range) {
  if (!Array.isArray(range) || range.length !== 2) return '';
  if (range[1] === Infinity) return `${range[0]}+ 分`;
  if (range[0] <= 1) return `< ${range[1] + 1} 分`;
  return `${range[0]}–${range[1]} 分`;
}
function anaRuntimeBinIdx(mins) {
  if (!mins || mins <= 0) return -1;
  for (let i = 0; i < ANA_RT_BINS.length; i++) {
    if (mins >= ANA_RT_BINS[i].min && mins <= ANA_RT_BINS[i].max) return i;
  }
  return -1;
}

let _anaCache = null;
function anaIndex() {
  const lib = D.library || [];
  const sig = `${lib.length}:${lib[0]?.code || ''}:${lib[lib.length - 1]?.code || ''}`;
  if (_anaCache && _anaCache.sig === sig) return _anaCache;
  const records = [];
  const photoMap = Object.create(null);
  let minY = Infinity, maxY = -Infinity;
  for (const r of lib) {
    // library_meta compilations count like any library file (maker/label/year/runtime/tags), so every
    // 「在片庫看這 N 部」 count matches what 片庫 shows; their casts (20-55 names) stay out of actress/co-star charts.
    const meta = byCode[r.code] ? null : D.library_meta?.[r.code];
    const t = byCode[r.code] || (meta ? { ...meta, actresses: [] } : { code: r.code, title: '', actresses: [], genres: [] });
    const ym = /^(\d{4})/.exec(String(t.release || ''));
    const year = ym ? Number(ym[1]) : 0;
    if (year > 0) {
      if (year < minY) minY = year;
      if (year > maxY) maxY = year;
    }
    const rawDate = String(r.date || '').trim();
    const addedDate = /^\d{4}-\d{2}-\d{2}/.test(rawDate) ? rawDate.slice(0, 10) : '';
    const addedMonth = /^\d{4}-\d{2}/.test(rawDate) ? rawDate.slice(0, 7) : '';
    const maker = typeof t.maker === 'string' ? t.maker.trim() : '';
    const label = typeof t.label === 'string' ? t.label.trim() : '';
    const directors = [...new Set((t.directors || []).map(d => String(d || '').trim()).filter(Boolean))];
    const actresses = [];
    const seenA = new Set();
    for (const a of t.actresses || []) {
      const k = a && typeof a.kanji === 'string' ? herGroup(a).trim() : '';
      if (!k) continue;
      if (a.photo && !photoMap[k]) photoMap[k] = a.photo;
      if (!seenA.has(k)) { seenA.add(k); actresses.push(k); }
    }
    const genres = [...new Set((t.genres || []).filter(g => typeof g === 'string' && g))];
    const runtime = num(t.runtime) > 0 ? Math.round(num(t.runtime)) : 0;
    const rtBin = anaRuntimeBinIdx(runtime);
    const sub = libSubOf(r);
    const bytes = num(r.bytes) > 0 ? num(r.bytes) : 0;
    records.push({
      row: r, code: r.code, t, year, addedDate, addedMonth,
      maker, label, directors, directorSet: new Set(directors),
      actresses, actressSet: seenA, genres, genreSet: new Set(genres),
      runtime, rtBin, sub, bytes,
    });
  }
  const allYears = [];
  if (minY <= maxY) {
    for (let y = minY; y <= maxY; y++) allYears.push(y);
  }
  _anaCache = { sig, records, allYears, photoMap };
  return _anaCache;
}
function anaActressPhoto(name) {
  const idx = anaIndex();
  return idx.photoMap[name] || knownActressPhoto(name) || '';
}
function anaMatchRow(rec, f, opts = {}) {
  if (!opts.ignoreYear && f.yearMin != null && f.yearMax != null) {
    if (!rec.year || rec.year < f.yearMin || rec.year > f.yearMax) return false;
  }
  if (f.maker && rec.maker !== f.maker) return false;
  if (f.label && rec.label !== f.label) return false;
  if (f.series && rec.t.series !== f.series) return false;
  if (f.director && !rec.directorSet.has(f.director)) return false;
  if (f.actresses?.size) {
    for (const a of f.actresses) if (!rec.actressSet.has(a) && !(rec.t.actresses || []).some(b => isHer(b, a))) return false;
  }
  if (f.tags?.size) {
    for (const g of f.tags) if (!rec.genreSet.has(g)) return false;
  }
  if (Array.isArray(f.runtime) && f.runtime.length === 2) {
    if (!rec.runtime || rec.runtime < f.runtime[0] || rec.runtime > f.runtime[1]) return false;
  }
  if (!opts.ignoreAdded && f.added) {
    if (!(rec.addedDate ? rec.addedDate.startsWith(f.added) : rec.addedMonth === f.added)) return false;
  }
  if (f.sub && rec.sub !== f.sub) return false;
  if (f.watch && libWatchOf(WATCH[rec.code]) !== f.watch) return false;
  if (state.q) {
    const t = rec.t;
    if (!matchQ(rec.code, t.title, t.title_zh, t.maker, t.label, t.series, rec.directors.join(' '),
      (t.actresses || []).flatMap(herWords).join(' '), libGenresSearch(t.genres))) {
      return false;
    }
  }
  return true;
}
function anaHasFilters(f = anaState()) {
  return !!(
    (f.yearMin != null && f.yearMax != null) ||
    f.maker || f.label || f.series || f.director ||
    f.actresses?.size || f.tags?.size ||
    f.runtime || f.added || f.sub || f.watch ||
    String(state.q || '').trim()
  );
}
function computeAnalysis(f = anaState()) {
  const idx = anaIndex();
  const matched = [];
  const yearContext = Object.create(null);
  const addedMonthContext = Object.create(null), addedDayContext = Object.create(null);
  const yearFilterOn = f.yearMin != null && f.yearMax != null;
  const addedFilterOn = !!f.added;
  for (const rec of idx.records) {
    const okBase = anaMatchRow(rec, f, { ignoreYear: true, ignoreAdded: true });
    if (!okBase) continue;
    const okYear = !yearFilterOn || (rec.year >= f.yearMin && rec.year <= f.yearMax);
    const okAdded = !addedFilterOn || (rec.addedDate ? rec.addedDate.startsWith(f.added) : rec.addedMonth === f.added);
    if (okAdded && rec.year > 0) yearContext[rec.year] = (yearContext[rec.year] || 0) + 1;
    if (okYear && rec.addedMonth) {
      addedMonthContext[rec.addedMonth] = (addedMonthContext[rec.addedMonth] || 0) + 1;
      if (rec.addedDate) addedDayContext[rec.addedDate] = (addedDayContext[rec.addedDate] || 0) + 1;
    }
    if (okYear && okAdded) matched.push(rec);
  }
  const n = matched.length;
  const yearCounts = Object.create(null);
  let yearCovered = 0, yearMissing = 0, minY = Infinity, maxY = -Infinity;
  const monthCounts = Object.create(null), dayCounts = Object.create(null);
  let addedCovered = 0, addedMissing = 0;
  const makerCounts = Object.create(null), labelCounts = Object.create(null), dirCounts = Object.create(null);
  const actCounts = Object.create(null), tagCounts = Object.create(null);
  let makerCov = 0, labelCov = 0, dirCov = 0, actCov = 0, tagCov = 0;
  const rtBinCounts = ANA_RT_BINS.map(() => 0);
  const rtVals = [];
  let rtSum = 0;
  const makerYearMap = Object.create(null);
  const makerYearSingle = Object.create(null);
  const makerYearYears = new Set();
  let makerYearCov = 0;
  const pairMap = Object.create(null);
  let multiTitles = 0;
  const subCounts = { external: 0, 'burned-in': 0, none: 0 };
  let totalBytes = 0, measured = 0, maxItem = null;
  const gbMaker = Object.create(null), gbMakerCnt = Object.create(null);
  const gbAct = Object.create(null), gbActCnt = Object.create(null);
  const watchCounts = { watched: 0, partial: 0, unseen: 0 };
  const watchByAct = Object.create(null), watchByTag = Object.create(null);
  const ratingDist = { 5: 0, 4: 0, 3: 0, 2: 0, 1: 0 };
  const ratedItems = [];
  const rateAct = Object.create(null), rateMaker = Object.create(null), rateDir = Object.create(null);

  for (const rec of matched) {
    if (rec.year > 0) {
      yearCounts[rec.year] = (yearCounts[rec.year] || 0) + 1;
      yearCovered++;
      if (rec.year < minY) minY = rec.year;
      if (rec.year > maxY) maxY = rec.year;
    } else yearMissing++;

    if (rec.addedMonth) {
      addedCovered++;
      monthCounts[rec.addedMonth] = (monthCounts[rec.addedMonth] || 0) + 1;
      if (rec.addedDate) dayCounts[rec.addedDate] = (dayCounts[rec.addedDate] || 0) + 1;
    } else addedMissing++;

    if (rec.maker) {
      makerCov++;
      makerCounts[rec.maker] = (makerCounts[rec.maker] || 0) + 1;
      if (rec.year > 0) {
        makerYearCov++;
        makerYearYears.add(rec.year);
        const row = makerYearMap[rec.maker] || (makerYearMap[rec.maker] = Object.create(null));
        row[rec.year] = (row[rec.year] || 0) + 1;
        const sc = makerYearSingle[rec.maker] || (makerYearSingle[rec.maker] = Object.create(null));
        sc[rec.year] = row[rec.year] === 1 ? rec.code : '';
      }
    }
    if (rec.label) { labelCov++; labelCounts[rec.label] = (labelCounts[rec.label] || 0) + 1; }
    if (rec.directors.length) {
      dirCov++;
      for (const d of rec.directors) dirCounts[d] = (dirCounts[d] || 0) + 1;
    }
    if (rec.actresses.length) {
      actCov++;
      for (const a of rec.actresses) actCounts[a] = (actCounts[a] || 0) + 1;
      if (rec.actresses.length >= 2) {
        multiTitles++;
        const sortedA = [...rec.actresses].sort((x, y) => (x < y ? -1 : x > y ? 1 : 0));
        for (let i = 0; i < sortedA.length; i++) {
          for (let j = i + 1; j < sortedA.length; j++) {
            const pk = sortedA[i] + '\u0000' + sortedA[j];
            const entry = pairMap[pk] || (pairMap[pk] = { a: sortedA[i], b: sortedA[j], count: 0, codes: [] });
            entry.count++;
            entry.codes.push(rec.code);
          }
        }
      }
    }
    if (rec.genres.length) {
      tagCov++;
      for (const g of rec.genres) tagCounts[g] = (tagCounts[g] || 0) + 1;
    }
    if (rec.runtime > 0) {
      rtVals.push(rec.runtime);
      rtSum += rec.runtime;
      if (rec.rtBin >= 0) rtBinCounts[rec.rtBin]++;
    }
    subCounts[rec.sub] = (subCounts[rec.sub] || 0) + 1;
    if (rec.bytes > 0) {
      measured++;
      totalBytes += rec.bytes;
      if (!maxItem || rec.bytes > maxItem.bytes) maxItem = { code: rec.code, bytes: rec.bytes, gb: rec.bytes / 1e9 };
      if (rec.maker) {
        gbMaker[rec.maker] = (gbMaker[rec.maker] || 0) + rec.bytes;
        gbMakerCnt[rec.maker] = (gbMakerCnt[rec.maker] || 0) + 1;
      }
      for (const a of rec.actresses) {
        gbAct[a] = (gbAct[a] || 0) + rec.bytes;
        gbActCnt[a] = (gbActCnt[a] || 0) + 1;
      }
    }
    const we = WATCH[rec.code];
    const ws = libWatchOf(we);
    watchCounts[ws]++;
    for (const a of rec.actresses) {
      const w = watchByAct[a] || (watchByAct[a] = { name: a, total: 0, watched: 0, partial: 0, unseen: 0 });
      w.total++; w[ws]++;
    }
    for (const g of rec.genres) {
      const w = watchByTag[g] || (watchByTag[g] = { name: g, zh: genreZh(g), total: 0, watched: 0, partial: 0, unseen: 0 });
      w.total++; w[ws]++;
    }
    const rt = Math.min(5, Math.max(0, Math.round(num(we?.rating))));
    if (rt > 0) {
      ratingDist[rt]++;
      ratedItems.push({ code: rec.code, rating: rt, title: rec.t.title_zh || rec.t.title || D.library_meta?.[rec.code]?.title_zh || D.library_meta?.[rec.code]?.title || '', actresses: rec.actresses });
      for (const a of rec.actresses) {
        const r = rateAct[a] || (rateAct[a] = { name: a, sum: 0, count: 0 });
        r.sum += rt; r.count++;
      }
      if (rec.maker) {
        const r = rateMaker[rec.maker] || (rateMaker[rec.maker] = { name: rec.maker, sum: 0, count: 0 });
        r.sum += rt; r.count++;
      }
      for (const d of rec.directors) {
        const r = rateDir[d] || (rateDir[d] = { name: d, sum: 0, count: 0 });
        r.sum += rt; r.count++;
      }
    }
  }

  const sortRanked = (obj, extra) => Object.entries(obj)
    .map(([name, count]) => ({ name, count, share: n ? 100 * count / n : 0, ...(extra ? extra(name) : {}) }))
    .sort((a, b) => b.count - a.count || (a.sortKey || a.name).localeCompare(b.sortKey || b.name, 'ja'));

  let peakYear = null;
  for (const [yStr, c] of Object.entries(yearCounts)) {
    const y = Number(yStr);
    if (!peakYear || c > peakYear.count || (c === peakYear.count && y > peakYear.year)) peakYear = { year: y, count: c };
  }
  const cumSeries = obj => {
    let cum = 0;
    return Object.keys(obj).sort().map(key => { cum += obj[key]; return { key, count: obj[key], cum }; });
  };
  rtVals.sort((a, b) => a - b);
  const rtMedian = rtVals.length
    ? (rtVals.length % 2 ? rtVals[(rtVals.length - 1) >> 1] : Math.round((rtVals[rtVals.length / 2 - 1] + rtVals[rtVals.length / 2]) / 2))
    : 0;
  const makers = sortRanked(makerCounts);
  const actresses = sortRanked(actCounts);
  const tags = Object.entries(tagCounts)
    .map(([name, count]) => ({ name, zh: genreZh(name), count, share: n ? 100 * count / n : 0 }))
    .sort((a, b) => b.count - a.count || a.zh.localeCompare(b.zh, 'zh-Hant') || a.name.localeCompare(b.name));
  const directors = sortRanked(dirCounts);
  const labels = sortRanked(labelCounts);
  const myYears = [...makerYearYears].sort((a, b) => a - b);
  const myRows = makers
    .filter(m => makerYearMap[m.name])
    .map(m => {
      const byYear = makerYearMap[m.name];
      const total = Object.values(byYear).reduce((s, v) => s + v, 0);
      return { name: m.name, total, byYear, singleCode: makerYearSingle[m.name] };
    });
  const pairs = Object.values(pairMap)
    .sort((a, b) => b.count - a.count || (a.a < b.a ? -1 : a.a > b.a ? 1 : a.b < b.b ? -1 : a.b > b.b ? 1 : 0));
  const totalGB = totalBytes / 1e9;
  const gbByMaker = Object.entries(gbMaker)
    .map(([name, bytes]) => ({ name, bytes, gb: bytes / 1e9, count: gbMakerCnt[name], avgGB: bytes / 1e9 / gbMakerCnt[name] }))
    .sort((a, b) => b.bytes - a.bytes || a.name.localeCompare(b.name, 'ja'));
  const gbByActress = Object.entries(gbAct)
    .map(([name, bytes]) => ({ name, bytes, gb: bytes / 1e9, count: gbActCnt[name], avgGB: bytes / 1e9 / gbActCnt[name] }))
    .sort((a, b) => b.bytes - a.bytes || a.name.localeCompare(b.name, 'ja'));

  const finalizeWatch = obj => Object.values(obj).map(w => ({ ...w, unseenRate: w.total ? 100 * w.unseen / w.total : 0 }));
  const finalizeRatings = obj => Object.values(obj)
    .filter(r => r.count >= ANA_RATING_MIN_GROUP)
    .map(r => ({ name: r.name, avg: r.sum / r.count, count: r.count }))
    .sort((a, b) => b.avg - a.avg || b.count - a.count || a.name.localeCompare(b.name, 'ja'));

  const watch = {
    total: n,
    counts: watchCounts,
    tracked: watchCounts.watched + watchCounts.partial,
    byActress: finalizeWatch(watchByAct),
    byTag: finalizeWatch(watchByTag),
  };
  ratedItems.sort((a, b) => b.rating - a.rating || a.code.localeCompare(b.code));
  const rAct = finalizeRatings(rateAct);
  const rMaker = finalizeRatings(rateMaker);
  const rDir = finalizeRatings(rateDir);
  const ratings = {
    totalRated: ratedItems.length,
    dist: ratingDist,
    ratedItems,
    byActress: rAct,
    byMaker: rMaker,
    byDirector: rDir,
    sufficient: ratedItems.length >= ANA_RATING_MIN_TOTAL && (rAct.length > 0 || rMaker.length > 0 || rDir.length > 0),
  };
  return {
    total: idx.records.length,
    matched,
    matchedCount: n,
    allYears: idx.allYears,
    yearContext,
    years: {
      counts: yearCounts, covered: yearCovered, missing: yearMissing,
      span: minY <= maxY ? [minY, maxY] : null, peak: peakYear,
    },
    added: { months: cumSeries(monthCounts), days: cumSeries(dayCounts), covered: addedCovered, missing: addedMissing },
    addedContext: { months: cumSeries(addedMonthContext), days: cumSeries(addedDayContext) },
    makers: { items: makers, covered: makerCov },
    actresses: { items: actresses, covered: actCov },
    tags: { items: tags, covered: tagCov },
    directors: { items: directors, covered: dirCov },
    labels: { items: labels, covered: labelCov },
    runtime: {
      bins: ANA_RT_BINS.map((b, i) => ({ ...b, count: rtBinCounts[i], share: rtVals.length ? 100 * rtBinCounts[i] / rtVals.length : 0 })),
      covered: rtVals.length, missing: n - rtVals.length,
      totalMins: rtSum, avg: rtVals.length ? Math.round(rtSum / rtVals.length) : 0, median: rtMedian,
    },
    makerYear: { rows: myRows, years: myYears, covered: makerYearCov },
    costars: { pairs, multiTitles, totalPairs: pairs.length },
    subs: { counts: subCounts, total: n },
    storage: {
      totalBytes, totalGB, measured, unmeasured: n - measured,
      avgGB: measured ? totalGB / measured : 0, maxItem,
      byMaker: gbByMaker, byActress: gbByActress,
    },
    watch,
    ratings,
  };
}

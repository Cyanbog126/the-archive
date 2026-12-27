// <copies> Several copies of one film side by side: on the page of the title, and all such films under 片庫 → 多個版本. What to keep he decides himself, nothing is deleted here.
const copiesFilms = () => (D.library || []).filter(r => r.copies);
const copiesSpare = r => r.copies.rows.reduce((sum, c, i) => sum + (i === r.copies.on ? 0 : num(c.bytes)), 0);
const copySize = bytes => bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.round(bytes / 1e6)} MB`;
const copyShape = c => {  // 1920 x 804 is 1080p with the black bars cut off, so the longer side says it as well
  const { width: w, height: h } = c, name = [[3800, 2100, '4K'], [1900, 1060, '1080p'], [1260, 700, '720p']].find(([wide, high]) => Math.max(w, h) >= wide || Math.min(w, h) >= high)?.[2];
  return w && h ? name || `${Math.min(w, h)}p` : '';
};
const copyLong = s => s >= 3600 ? `${Math.floor(Math.round(s / 60) / 60)} 小時 ${Math.round(s / 60) % 60} 分` : s >= 60 ? `${Math.round(s / 60)} 分鐘` : s > 0 ? `${Math.round(s)} 秒` : '';
// The best of each column stands out, unless all have the same
function copyBest(rows) {
  const top = (much, near) => { const all = rows.map(much), most = Math.max(...all), wins = all.map(v => v > 0 && v >= near(most)); return i => wins[i] && all.every(v => v > 0) && !wins.every(Boolean); };
  const some = rows.some(c => c.subs === 'none');
  return { shape: top(c => num(c.width) * num(c.height), m => .97 * m), long: top(c => num(c.seconds), m => m - 90), size: top(c => num(c.bytes), m => .9 * m), subs: i => some && rows[i].subs !== 'none' };
}
function copyRowHtml(r, c, i, best) {
  const { on, keep } = r.copies, names = c.files.map(splitPath), folder = names[0][0], kind = fileKind(names[0][1]);
  const more = [c.made === 'LTX' ? 'LTX' : c.made ? '還原過' : c.uncut ? '無碼' : '', c.codec || '', PLAYS.test(names[0][1]) ? '' : `${kind}，瀏覽器播不了`].filter(Boolean).join(' · ');
  const cell = (key, label, text) => `<span class="copy-cell${best[key](i) ? ' copy-best' : ''}" role="cell"><i>${label}</i>${esc(text || '看不出來')}</span>`;
  const id = `data-copy-of="${esc(r.code)}" data-copy="${esc(c.files[0])}"`;
  return `<div class="copy${i === on ? ' copy-on' : ''}" role="row"><b class="copy-no" role="cell">${i + 1}</b>
    <div class="copy-file" role="cell">${names.map(([, name]) => `<span>${esc(name)}</span>`).join('')}<small>${esc(folder)}</small>${more ? `<small>${esc(more)}</small>` : ''}</div>
    ${cell('shape', '畫面', copyShape(c))}${cell('long', '片長', copyLong(num(c.seconds)))}${cell('size', '大小', copySize(num(c.bytes)))}${cell('subs', '中文字幕', { external: '有字幕檔', 'burned-in': '在畫面裡' }[c.subs] || '沒有')}
    <div class="copy-acts" role="cell">${i === on ? '<span class="copy-now">播的是這個</span>' : `<button class="ctl${i === keep ? ' copy-take' : ''}" type="button" ${id} data-copy-act="choose">改播這個</button>`}${SERVER ? '' : `<button class="ctl" type="button" ${id} data-copy-act="open">打開資料夾</button>`}</div></div>`;
}
function copiesHtml(r) {
  const { rows, say } = r.copies, best = copyBest(rows);
  return `<div class="copies" data-copies="${esc(r.code)}"><p class="copies-say">${esc(say)}</p><div role="table" aria-label="${esc(r.code)} 的版本">
    <div class="copy copy-head" role="row">${['', '檔案', '畫面', '片長', '大小', '中文字幕', ''].map(text => `<span role="columnheader">${text}</span>`).join('')}</div>${rows.map((c, i) => copyRowHtml(r, c, i, best)).join('')}</div></div>`;
}
R.copies = () => {
  const films = copiesFilms().filter(r => matchQ(r.code, libTitle(r).title, libTitle(r).title_zh, ...r.copies.rows.flatMap(c => c.files))).sort((a, b) => copiesSpare(b) - copiesSpare(a));
  const spare = films.reduce((sum, r) => sum + copiesSpare(r), 0);
  const film = r => () => { const t = libTitle(r); return `<section><h3><button class="copies-code" type="button" data-detail-code="${esc(r.code)}">${esc(r.code)}</button><span${t.title_zh ? '' : ' lang="ja"'}>${esc(t.title_zh || t.title || '')}</span></h3>${copiesHtml(r)}</section>`; };
  if (!films.length) return `<div class="empty">${state.q ? '沒有符合的影片' : '每部片都只有一個版本'}</div>`;
  return `<div class="settings copies-page"><p class="note">這 ${num(films.length)} 部片都有好幾個版本，沒在播的一共佔 ${copySize(spare)}，佔最多的排前面。<br>進度和評分按番號共用，切換作品請確認播放位置。刪除前請核對內容。不要的，${SERVER ? '用 NAS 的檔案管理' : '按「打開資料夾」'}自己刪，刪完按<button class="ctl link" type="button" data-scan="1">重新掃描</button>。</p>${longList('copies-list', films.map(film))}</div>`;
};
async function chooseCopy(btn) {
  const { copyOf: code, copy } = btn.dataset, inside = btn.closest('#detail-overlay') ? '#detail-overlay ' : '#view ';
  btn.disabled = true;
  cancelPlayPoll();
  const said = await send('/api/copy', { code, copy }), row = (D.library || []).find(r => r.code === code);
  if (!said || !row) { btn.disabled = false; return; }
  if (said.row.same) { sameReload(); return; }
  if (said.version !== ABOUT.version && !jobRuns()) ABOUT.version = said.version;  // this page knows already what is new there
  delete row.parts;
  delete row.missing;
  Object.assign(row, said.row, { seq: row.seq });
  _anaCache = null;  // it has counted the sizes and subtitles
  refreshDetail();
  if (state.tab === 'copies') document.querySelectorAll('#view [data-copies]').forEach(el => { if (el.dataset.copies === code) el.outerHTML = copiesHtml(row); }); else render();
  const left = [...document.querySelectorAll(`${inside}[data-copy-act]`)].filter(b => b.dataset.copyOf === code);
  (left.find(b => b.dataset.copy === copy) || left[0])?.focus({ preventScroll: true });  // the button he pressed is gone
}
function copiesClick(e) {  // -> whether the press was for this
  const btn = e.target.closest?.('[data-copy-act]');
  if (!btn) return false;
  if (btn.dataset.copyAct === 'choose') chooseCopy(btn); else openOnComputer(btn);
  return true;
}
// </copies>
if (PHONE) delete R.copies;

// <rename> 設定 → 改名: the names the files have, beside the names they would get. Nothing is done before he presses, and the last time can be taken back.
let ren = null;             // what the server said last; a row also knows whether it is ticked
const renHand = new Map();  // id -> what he ticked or unticked himself
const renCan = () => (ren?.rows || []).filter(r => !r.why), renSure = () => renCan().filter(r => !r.doubt), renPicked = () => renCan().filter(r => r.pick);
// Where the code stands in a name, however it is written there. It stands out in the list, so that a wrong one is seen at once.
function renFind(name, code) {
  const parts = code.split('-').filter(p => p !== 'PPV').map(p => p.replace(/\W/g, '').replace(/^0+(?=\d)/, ''));
  const look = some => name.match(new RegExp(some.join('[^A-Za-z0-9]*(?:PPV|HD)?[^A-Za-z0-9]*0*'), 'i'));
  const m = look(parts) || (parts.length > 2 ? look(parts.slice(1)) : null);  // 010120-001-CARIB
  return m && [name.slice(0, m.index), m[0], name.slice(m.index + m[0].length)];
}
const renMarked = ([before, code, after]) => `${esc(before)}<b>${esc(code)}</b>${esc(after)}`;
function renOldHtml(folder, name, code) {
  const here = renFind(name, code), above = here ? null : renFind(folder.split(/[\\/]/).slice(-2).join(' / '), code);  // cd1.mp4: the folder says what it is
  return `<span class="ren-old">${here ? renMarked(here) : esc(name)}${above ? `<small>在 ${renMarked(above)}</small>` : ''}</span>`;
}
const renNewHtml = (name, code) => `<span class="ren-new">${name.startsWith(code) ? `<b>${esc(code)}</b><span>${esc(name.slice(code.length))}</span>` : `<span>${esc(name)}</span>`}</span>`;
function renRowHtml(r) {
  const doubt = r.doubt ? `<form class="fill ren-doubt" data-film="${esc(r.code)}" data-name="${esc(r.code)}"><span>${esc(r.doubt)}</span><input name="code" aria-label="番號" value="${esc(r.code)}" autocomplete="off" spellcheck="false"><button class="ctl" type="submit">存</button></form>` : '';
  return `<div class="ren"><label class="ren-film"><input type="checkbox" data-ren-pick="${esc(r.id)}"${r.pick ? ' checked' : ''}>${r.films.map(([folder, old, now]) => renOldHtml(folder, old, r.code) + renNewHtml(now, r.code)).join('')}</label>
    <button class="ctl ren-more" type="button" data-ren-more="${esc(r.id)}" aria-expanded="false">${r.beside.length ? `＋${num(r.beside.length)} 個檔案` : '在哪裡'}</button>${doubt}<div class="ren-beside" hidden></div></div>`;
}
const renBesideHtml = r => `<p>${[...new Set(r.films.map(([folder]) => folder))].map(esc).join('<br>')}</p>${r.beside.map(([old, now]) => `<span>${esc(old)}</span><span>${esc(now)}</span>`).join('')}`;
const renNotHtml = rows => `<ul class="ren-not">${rows.map(({ code, why, films = [] }) => `<li><b>${esc(code)}</b><span>${esc(why)}</span>${films.map(([, old]) => `<small>${esc(old)}</small>`).join('')}</li>`).join('')}</ul>`;
function renSaidHtml() {  // how the last time went, and the way back
  const { last = {}, undo } = ren, { act, films, failed = [], changed } = last;
  const back = !undo ? '' : !undo.whole ? '上次改到一半程式就停了。先按「復原」，再重新改一次。' : act === 'do' && films ? `改好了 ${num(films)} 部。` : `上次改名：${esc(undo.at)}，${num(undo.films)} 部。`;
  return `${job?.error ? `<p class="job-error">${esc(job.error)}</p>` : ''}${act === 'undo' ? `<p>${films ? `${num(films)} 部改回原來的檔名了。` : failed.length ? '沒有改回來。' : '那些檔案已經不在了，沒有要改回來的。'}</p>` : ''}
    ${back ? `<p class="ren-back"><span>${back}</span><button class="ctl" type="button" data-ren-undo="${esc(undo.id)}">復原</button></p>` : ''}
    ${changed ? `<p class="job-error">${num(changed)} 部的檔案剛剛有變動，所以沒有改。看過再按一次。</p>` : ''}
    ${failed.length ? `<details class="fold ren-failed"${failed.length > 5 ? '' : ' open'}><summary>沒改成的 ${num(failed.length)} 部</summary>${renNotHtml(failed)}</details>` : ''}`;
}
function renBarHtml() {
  if (jobRuns()) return jobHtml();
  const n = renPicked().length, sure = renSure().length, left = renCan().length - sure;
  return `<div class="ren-acts"><button class="primary" type="button" data-ren-do="1"${n ? '' : ' disabled'}>${n ? `改名 ${num(n)} 部` : '改名'}</button><button class="ctl" type="button" data-ren-all="1">${n ? '全部不勾' : '全部勾選'}</button>
    ${sure && left ? `<span class="note">番號不確定的 ${num(left)} 部排在最後</span>` : ''}</div><div class="ren-head"><span>現在的檔名</span><span>改成</span></div>`;
}
function renHtml() {
  const can = renCan(), sure = renSure(), left = can.filter(r => r.doubt), not = (ren?.rows || []).filter(r => r.why), runs = jobRuns();
  const rows = sure.map(r => () => renRowHtml(r));
  if (left.length) {
    rows.push(() => `<h3>番號不確定的 ${num(left.length)} 部</h3><p class="note">番號沒錯的話，自己勾起來。認錯了就在旁邊改掉，按「存」。</p>`);
    for (const r of left) rows.push(() => renRowHtml(r));
  }
  // All at once: the find of the browser is how somebody looks whether a certain file is among them
  const list = `${rows.length ? longList('ren-list', rows, rows.length) : ''}
    ${!can.length && ren && !runs ? '<div class="empty">檔名都很整齊，沒有要改的</div>' : ''}`;
  return `<p class="note">把檔名改成番號，字幕、NFO、圖片和預告片會一起改，資料夾的名字不動。按了才會改，改完可以復原。<br>下載軟體、Jellyfin 和 Kodi 認的是舊檔名，還在下載或做種的先別改。</p>
    ${ren ? renSaidHtml() : runs ? '' : '<p class="note">看檔名中…</p>'}${can.length || runs ? `<div class="ren-bar" data-ren-bar>${renBarHtml()}</div>` : ''}${list}
    ${not.length ? `<details class="fold"><summary>不能改的 ${num(not.length)} 部</summary>${renNotHtml(not)}</details>` : ''}`;
}
R.rename = () => { askRen(); return `<div class="settings rename" data-ren>${renHtml()}</div>`; };
function showRen() {
  if (state.tab !== 'rename') return;
  listRest = [];
  fillPart('ren', renHtml());
  keepFree();
  fillLater();
}
async function askRen() {
  try {
    const r = await fetch('/api/rename', { cache: 'no-store' });
    if (!r.ok) return;
    const said = await r.json();
    ren = { ...said, rows: said.rows.map(row => ({ ...row, pick: !row.why && (renHand.get(row.id) ?? !row.doubt) })) };
  } catch (e) { return; }  // the program was closed; the next press says so
  if (ren.busy) askJob();  // it asks here again at the end
  showRen();
}
async function renAct(wish) {
  if (!await send('/api/rename', wish)) { if (wish.act === 'undo') askRen(); return; }  // there may be another one to take back now
  ren = { ...ren, rows: [], last: {}, undo: null };
  jobBegins('rename');
  showRen();
  toListTop();
}
function renPick(rows, on) {
  for (const r of rows) { r.pick = on; renHand.set(r.id, on); }
  fillPart('ren-bar', renBarHtml());
}
function renAll() {
  const on = !renPicked().length, rows = on && renSure().length ? renSure() : renCan(), ids = new Set(rows.map(r => r.id));  // the doubtful ones only when no others are left
  renPick(rows, on);
  document.querySelectorAll('[data-ren-pick]').forEach(box => { if (ids.has(box.dataset.renPick)) box.checked = on; });
  document.querySelector('[data-ren-all]')?.focus({ preventScroll: true });  // the button he pressed was drawn anew
}
function renMore(button) {
  const box = button.closest('.ren').querySelector('.ren-beside');
  if (!box.innerHTML) box.innerHTML = renBesideHtml(ren.rows.find(r => r.id === button.dataset.renMore));
  box.hidden = !box.hidden;
  button.setAttribute('aria-expanded', String(!box.hidden));
}
function renChange(e) {
  const id = e.target.dataset?.renPick;
  if (id) renPick(ren.rows.filter(r => r.id === id), e.target.checked);
  return !!id;
}
// </rename>
if (PHONE) delete R.rename;

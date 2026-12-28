// <settings> 設定 and 未查到: the folders, where the details come from, how far the scan is, and the files somebody has to name.
const ABOUT = D.about || {}, FOLDERS = ABOUT.folders || [], SOURCES = ABOUT.sources || [];
const missingFilms = () => (D.library || []).filter(r => !libTitle(r).found);
const missingCount = () => (D.strays || []).length + missingFilms().length + sameOpen().length;
const joinPath = (folder, name) => folder.replace(/[\\/]$/, '') + (folder.includes('\\') ? '\\' : '/') + name;
const splitPath = path => { const at = Math.max(path.lastIndexOf('\\'), path.lastIndexOf('/')); return [path.slice(0, at), path.slice(at + 1)]; };

// --- 設定 ---
const JOB_SAYS = { scan: '找影片', look: '查資料', build: '做網頁', rename: '改名' }, JOB_ASK_MS = 1000;
let job = null, jobTimer = null, picker = null, asking = false;  // picker: the folder that is open while he looks for one in the page; asking: he does it in the window of Windows
const jobRuns = () => !!JOB_SAYS[job?.state];
function jobHtml() {
  if (jobRuns()) {
    const { state: now, files, done, total } = job, part = total && now !== 'scan' && now !== 'build' ? 100 * done / total : 0;
    const text = `${JOB_SAYS[now]}中…${now === 'scan' ? ` ${num(files)} 個檔案` : total && now !== 'build' ? ` ${num(done)} / ${num(total)} 部` : ''}`;
    return `<p>${text}</p><div class="job-bar${part ? '' : ' job-busy'}"><span style="width:${part}%"></span></div>`;
  }
  if (job?.error) return `<p class="job-error">${esc(job.error)}</p>`;
  if (!FOLDERS.length) return '<p class="note">先選一個資料夾</p>';
  return `<p class="note">${ABOUT.scanned ? `上次掃描 ${esc(ABOUT.scanned)}，找到 ${num(D.stats.films)} 部` : '還沒掃描過'}</p>`;
}
// The weekly file of r18.dev: which one is here, and how far a new one is
let weekly = { state: '', day: ABOUT.weekly || '' };
const weeklyRuns = () => !!weekly.state, needsWeekly = () => !weekly.day && SOURCES.some(s => s.id === 'r18' && s.on);
function weeklyRunHtml() {
  const { state: now, done, total } = weekly, part = total ? 100 * done / total : 0, mb = bytes => num(Math.round(bytes / 1e6));
  const text = { download: `下載中… ${mb(done)} / ${mb(total)} MB`, read: `整理中… ${Math.round(part)}%`, pack: '快好了，再等一下…' }[now] || '問 r18.dev 最新的是哪一份…';
  return `<p>${text}</p><div class="job-bar${part ? '' : ' job-busy'}"><span style="width:${part}%"></span></div>`;
}
function weeklyHtml() {
  const { said, day } = weekly;
  if (weeklyRuns()) return weeklyRunHtml();
  return `<span>${day ? `${PC.trimStart()}裡的是 ${esc(day)} 那份` : '還沒下載'}${said ? `。${esc(said)}` : ''}</span><button class="${day ? 'ctl' : 'primary'}" type="button" data-weekly-get="1">${day ? '看有沒有新的' : '下載（約 270 MB）'}</button>`;
}
// A weekly file that has grown old is only spoken of when a film came after it and was not found: that one may be in a newer file. Nothing is fetched before he presses.
const WEEKLY_OLD_DAYS = 14, WEEKLY_LATER = 'shelf-weekly-later', NOT_IN_WEEKLY = /^(FC2|HEYZO|1PONDO|CARIB|CARIBPR|10MUSUME|PACOPACOMAMA|TOKYO-HOT)-/i;
const daysSince = day => (Date.now() - Date.parse(day)) / 864e5;
const weeklyLacks = () => missingFilms().filter(r => r.date > weekly.day && !NOT_IN_WEEKLY.test(r.code));
const weeklyLater = () => { try { return daysSince(localStorage.getItem(WEEKLY_LATER) || '') < WEEKLY_OLD_DAYS; } catch (e) { return false; } };
let weeklyAsked = false;  // he has pressed 更新: how it goes stands there until the page is loaded again
const weeklyIsOld = () => !PHONE && !!weekly.day && SOURCES.some(s => s.id === 'r18' && s.on) && daysSince(weekly.day) >= WEEKLY_OLD_DAYS && !weeklyLater() && weeklyLacks().length > 0;
function weeklyOldHtml() {
  if (weeklyRuns()) return `<div class="hint-run">${weeklyRunHtml()}</div>`;
  if (weeklyAsked && daysSince(weekly.day) < WEEKLY_OLD_DAYS) return `<p>${jobRuns() ? '更新好了，查資料中…' : '更新好了'}</p>`;
  const [, month, day] = weekly.day.split('-').map(Number);
  return `<p>${weekly.said ? `${esc(weekly.said)}。` : `有 ${num(weeklyLacks().length)} 部新片查不到。${PC.trimStart()}裡的 r18.dev 資料是 ${month}/${day} 的，更新後也許就有了（約 270 MB）。`}</p>
    <div class="hint-acts"><button class="primary" type="button" data-weekly-new="1">更新</button><button class="ctl" type="button" data-weekly-later="1">先不用</button></div>`;
}
function weeklyPutOff() {
  try { localStorage.setItem(WEEKLY_LATER, new Date().toISOString().slice(0, 10)); } catch (e) {}
  document.querySelector('[data-weekly-old]')?.remove();
}
function weeklyHint() {
  if (needsWeekly()) return missingFilms().length || (D.strays || []).length ? '<div class="hint"><p>還沒下載 r18.dev 整包資料。片名、女優、標籤和封面大多要靠它，<code>abc123</code> 這種沒有連字號的檔名也是。</p><button class="primary" type="button" data-go="settings">去下載</button></div>' : '';
  return weeklyIsOld() ? `<div class="hint" data-weekly-old>${weeklyOldHtml()}</div>` : '';
}
const PICKS = { films: '/api/folders', openlist: '/api/openlist/folders' };  // whose folders -> who lists them
function pickerHtml(whose, label) {
  if (picker?.whose !== whose) return whose === 'films' ? askingHtml(label) : `<button class="ctl link" type="button" data-pick="" data-whose="${whose}">${label}</button>`;
  const name = splitPath(picker.at.replace(/[\\/]$/, ''))[1], whole = whose === 'films' && !picker.up;  // a whole disk is seldom what he means
  const rows = picker.folders.map(f => `<button class="pick-row" type="button" data-pick="${esc(f.path)}">${esc(f.name)}</button>`).join('');
  return `<div class="pick"><p class="note">點名字會打開那個資料夾。走到放影片的那一個，再按下面的「選」。</p><form class="pick-path"><input name="path" aria-label="資料夾的路徑" value="${esc(picker.at)}" placeholder="把路徑貼在這裡"><button class="ctl" type="submit">前往</button></form>
    <div class="pick-list">${picker.at ? `<button class="pick-row pick-up" type="button" data-pick="${esc(picker.up)}">↑ 上一層</button>` : ''}${rows || '<p class="note">裡面沒有別的資料夾</p>'}</div>
    <div class="pick-end"><button class="primary" type="button" data-folder-add="${esc(picker.at)}"${picker.at ? '' : ' disabled'}>${!picker.at ? '先點一個資料夾' : whole ? `選整個 ${esc(picker.at)}` : `選「${esc(name)}」`}</button><button class="ctl" type="button" data-pick-close="1">取消</button></div></div>`;
}
const askingHtml = label => asking ? '<p class="note">在跳出來的視窗裡選。沒看到視窗的話，<button class="ctl link" type="button" data-pick="" data-whose="films">在這裡選</button></p>'
  : `<button class="${FOLDERS.length ? 'ctl link' : 'primary'}" type="button" data-folder-ask="1">${label}</button>`;
const setPart = (title, note, body) => `<section><div><h3>${title}</h3><p class="note">${note}</p></div><div>${body}</div></section>`;  // what it is on the left, what to do on the right
const sourceHtml = (s, i) => `<li class="source"><label><input type="checkbox" data-source="${esc(s.id)}"${s.on ? ' checked' : ''}><span><b>${esc(s.name)}</b>${s.online ? '<em>要上網</em>' : ''}<small>${esc(s.about)}</small></span></label>
    <span class="source-order"><button class="ctl" type="button" data-source-up="${esc(s.id)}" aria-label="${esc(s.name)}往前"${i ? '' : ' disabled'}>↑</button><button class="ctl" type="button" data-source-down="${esc(s.id)}" aria-label="${esc(s.name)}往後"${i < SOURCES.length - 1 ? '' : ' disabled'}>↓</button></span>${s.id === 'r18' ? `<div class="source-more" data-weekly>${weeklyHtml()}</div>` : ''}</li>`;
R.settings = () => {
  askPhones(); askMkv();  // the code on it may have run out meanwhile
  askOpenlist();
  const unread = ABOUT.unreadable || [];
  return `<div class="settings set">
  ${setPart('影片資料夾', `掃描只看，不會動到任何檔案。${(D.library || []).length ? '想把檔名改整齊，用上面的「改名」。' : ''}`,
    `<ul class="folders">${FOLDERS.map(f => `<li><span>${esc(f)}</span><button class="ctl" type="button" data-folder-remove="${esc(f)}">移除</button></li>`).join('')}</ul><div data-films-picker>${filmsPicker()}</div>`)}
  ${setPart('掃描', '新增影片以後，按一下就會找到。重開程式也會自己掃。', `<div data-job>${jobHtml()}</div>
    <button class="primary" type="button" data-scan="1"${FOLDERS.length && !jobRuns() ? '' : ' disabled'}>${ABOUT.scanned ? '重新掃描' : '開始掃描'}</button>
    ${lockedHtml()}${unread.length ? `<details class="fold"${SERVER && !D.library.length ? ' open' : ''}><summary>${unread.length} 個地方讀不到</summary>${SERVER ? `<p class="note">${unreadSays()}</p>` : ''}<ul class="folders">${unread.map(p => `<li><span>${esc(p)}</span></li>`).join('')}</ul></details>` : ''}`)}
  ${setPart('資料來源', '片名優先選含日文假名的版本，演員和標籤優先用 r18.dev、Jav321，其他欄位依序取用。載入網路圖片時，圖片網站可能知道你看的是哪一部。勾了「要上網」的，會把番號送到那個網站去查。', `<ol class="sources">${SOURCES.map(sourceHtml).join('')}</ol>`)}
  ${setPart('手機', '掃 QR code 就能在手機上看，不用裝東西。手機上不能改設定。' + `${PC.trimStart()}要開著。`, `<div data-phones>${phonesHtml()}</div><div class="phone-mkv" data-mkv>${mkvHtml()}</div>`)}
  ${setPart('外出模式', '右上角的眼睛：整個網站變成漫畫收藏，再按一次就變回來。', globalThis.outingAuto?.() ?? '')}
  ${setPart('下載', '選用。接上 <a href="https://github.com/OpenListTeam/OpenList" target="_blank" rel="noreferrer">OpenList</a> 後會多一個「丟連結」分頁：貼上磁力連結，用 PikPak、115、迅雷或 qBittorrent 下載。網盤的帳號密碼都留在 OpenList。',
    `<div data-openlist>${openlistHtml()}</div>`)}
  ${SERVER ? setPart('管理密碼', '寫在 Docker 設定檔的 SHELF_PASSWORD。改掉再重新建立專案，所有登入過的瀏覽器都要重新登入，連上的手機不受影響。', '<button class="ctl" type="button" data-logout="1">登出這個瀏覽器</button>') : ''}
  ${setPart('程式更新', SERVER ? '按下才會連到 GitHub，只查 The ArchiVe 的正式版本。' : '按下才會連到 GitHub，只查 The ArchiVe 的正式版本。下載後會核對 SHA-256，舊版和資料都會保留。',
    '<button class="ctl" type="button" data-update="check">檢查更新</button><p class="note" role="status" data-update-note></p>')}
  ${setPart('回報問題', '只複製版本、系統、片數、已開啟的來源和最近一次錯誤類別。貼出前請再看一下內容，截圖也請遮住個人資料。',
    '<button class="ctl" type="button" data-support="1">複製回報資訊</button><pre class="note" data-report hidden></pre>')}
  ${ABOUT.program ? `<p class="note">版本 ${esc(ABOUT.program)}。<button class="ctl link" type="button" data-go="help" data-topic="update">怎麼換新版</button></p>` : ''}
</div>`;
};
const filmsPicker = () => pickerHtml('films', FOLDERS.length ? '加入資料夾' : '選資料夾');
const showPicker = () => { if (!showStart()) fillPart('films-picker', filmsPicker()); fillPart('openlist-picker', openlistPicker()); };
async function openPicker(at, whose = picker?.whose) {
  const said = await send(PICKS[whose], { at });
  if (said) { picker = { ...said, whose }; showPicker(); }
}
async function askFolder() {  // the window everybody knows; the list in the page is there for when it does not come
  if (!['settings', 'start'].includes(state.tab)) openTab('settings');
  if (SERVER) { openPicker('', 'films'); return; }  // there is no window
  if (asking) return;
  asking = true;
  showPicker();
  const { said, error } = await ask('/api/folders/ask', {});
  asking = false;
  if (error) alertBox(error);
  if (said?.path) { picker = null; addFolder(said.path); } else if (said && !said.window && picker?.whose !== 'films') openPicker('', 'films'); else showPicker();
  if (!said?.path) askJob();  // there may be a newer page, see newPage
}
function addFolder(path) {
  document.getElementById('msg').hidden = true;  // what the last choice was told
  if (!FOLDERS.includes(path)) { saveSettings({ folder_add: path }); return; }
  alertBox('這個資料夾已經加過了');
  showPicker();
}
async function pickFolder(path) {
  const { whose } = picker;
  if (whose === 'openlist' && !await openlistAct({ act: 'choose', folder: path })) return;
  picker = null;
  if (whose === 'films') addFolder(path); else showPicker();
}
// One thing at a time, never a list: this page may be older than another one, see _one() in config.py. And one after the other: the page is drawn after the
// last one only, or an answer that comes late would show a box the way it was before he pressed it.
let settingsSaved = Promise.resolve(), settingsAsked = 0;
function saveSettings(change) {
  const n = ++settingsAsked;
  return settingsSaved = settingsSaved.then(async () => {
    const said = await send('/api/settings', change);
    if (said) { FOLDERS.splice(0, FOLDERS.length, ...said.folders); SOURCES.splice(0, SOURCES.length, ...said.sources); }
    if (n !== settingsAsked) return;
    if (said || change.switch) render();  // refused: the box goes back to what holds
    askJob();  // the program looks again by itself
  });
}
// The page he sees is the one of the last scan. When there is a newer one he gets it at his own time, only the first one opens by itself.
function newPage() {
  if (state.tab === 'start') { if (!asking) location.reload(); return; }  // the window for choosing would answer to nobody
  const first = !(D.library || []).length && state.tab !== 'links';  // there he may be in the middle of something
  if (first && job.films) { try { localStorage.setItem('shelf-tab', 'library'); } catch (e) {} state.tab = 'library'; location.reload(); return; }
  if (document.querySelector('.fresh')) return;
  document.body.insertAdjacentHTML('beforeend', '<div class="fresh" role="status"><span>片庫更新好了</span><button class="primary" type="button" data-fresh="1">看新的</button></div>');
}
function jobBegins(what) {  // he has just started it; how far it is comes with the next answer
  job = { ...job, state: what, files: 0, done: 0, total: 0, error: '' };
  askJob();
}
let jobAsks = 0;  // only the answer to the last question counts, and only it asks again
const JOB_BACK_MS = 5000;
async function askJob() {
  clearTimeout(jobTimer);
  const ran = jobRuns(), saves = outingSaves, n = ++jobAsks;
  try {
    const r = await reach('/api/status'), said = r.ok && await r.json();
    if (n !== jobAsks) return;
    if (said) ({ weekly = weekly, ...job } = said);
    setLinksOn(!!job.links); setMkvOn(!!job.mkv);
    hearOuting(job.outing, saves);
  } catch (e) {  // the program was closed, or one answer got lost
    if (n === jobAsks && (jobRuns() || weeklyRuns())) jobTimer = setTimeout(askJob, JOB_BACK_MS);
    return;
  }
  const at = document.querySelector('[data-job]'), scan = document.querySelector('[data-scan]'), file = document.querySelector('[data-weekly]');
  if (at) at.innerHTML = jobHtml();
  showStart();
  if (document.querySelector('[data-weekly-old]')) drawPhones('weekly-old', weeklyOldHtml);
  if (jobRuns()) fillPart('ren-bar', renBarHtml()); else if (ran && state.tab === 'rename') askRen();  // another list now
  if (file) file.innerHTML = weeklyHtml();
  if (scan) scan.disabled = jobRuns() || !FOLDERS.length;
  if (!jobRuns() && sameWaits) sameReload();  // an edit may keep the same visible value
  else if (!jobRuns() && job.version !== ABOUT.version) newPage();
  if (jobRuns() || weeklyRuns()) jobTimer = setTimeout(askJob, JOB_ASK_MS);
}
async function copySupport() {
  const info = await send('/api/support', {}), area = document.querySelector('[data-report]');
  if (!info || !area) return;
  area.hidden = false;
  area.textContent = info.text;
  try {
    await (navigator.clipboard ? navigator.clipboard.writeText(info.text) : copyByHand(info.text));
    alertBox('已複製回報資訊，沒有送出');
  } catch { alertBox('請選取下方資訊，手動複製'); }
}

async function checkProgram(button) {
  const note = document.querySelector('[data-update-note]'), act = button.dataset.update;
  if (!note || button.disabled) return;
  button.disabled = true;
  note.textContent = act === 'check' ? '正在向 GitHub 查詢…' : '正在下載並核對檔案…';
  const { said, error } = await ask('/api/update', { act, version: button.dataset.version || '' });
  button.disabled = false;
  if (!said) {
    button.dataset.update = 'check';
    button.textContent = '檢查更新';
    note.textContent = error || '沒有完成，請稍後再試。';
    return;
  }
  if (said.path) {
    note.textContent = `已核對 SHA-256，檔案在 ${said.path}。關掉黑色視窗，再照「怎麼換新版」操作。`;
    button.textContent = '下載完成';
    button.disabled = true;
  } else if (said.newer && SERVER) {
    note.textContent = `找到 ${said.version}。照下面的「怎麼換新版」在 Docker 更新。`;
  } else if (said.newer) {
    button.dataset.update = 'download';
    button.dataset.version = said.version;
    button.textContent = '下載新版';
    note.textContent = `找到 ${said.version}，下載後請自行解壓縮。`;
  } else note.textContent = '目前沒有更新的正式版。';
}

async function retryTitle(button) {
  button.disabled = true;
  if (await send('/api/retry', { code: button.dataset.retry })) {
    button.textContent = '已要求重試';
    jobBegins('look');
  }
  button.disabled = false;
}

function settingsClick(e) {  // -> whether the press was for this page
  const at = key => e.target.closest(`[data-${key}]`)?.dataset, press = (key, act) => { const d = at(key); if (d) act(d); return !!d; };
  return press('go', d => d.topic ? openHelp(d.topic) : openTab(d.go))
    || press('topic-of', d => helpPress(d.topicOf))
    || press('grow', d => growPress(d.grow))
    || press('pick', d => openPicker(d.pick, d.whose))
    || press('pick-close', () => { picker = null; showPicker(); })
    || press('folder-ask', askFolder)
    || press('folder-add', d => pickFolder(d.folderAdd))
    || press('folder-remove', d => saveSettings({ folder_remove: d.folderRemove }))
    || press('source-up', d => saveSettings({ move: [d.sourceUp, -1] }))
    || press('source-down', d => saveSettings({ move: [d.sourceDown, 1] }))
    || press('update', () => checkProgram(e.target.closest('[data-update]')))
    || press('logout', async () => { if (!await send('/api/logout', {})) return; try { localStorage.removeItem('shelf-key'); } catch {} location.reload(); })
    || press('support', copySupport)
    || press('retry', () => retryTitle(e.target.closest('[data-retry]')))
    || press('scan', async () => { if (await send('/api/scan', {})) askJob(); })
    || press('weekly-get', async () => { if (await send('/api/weekly', {})) askJob(); })
    || press('weekly-new', async () => { weeklyAsked = true; if (await send('/api/weekly', {})) askJob(); })
    || press('weekly-later', weeklyPutOff)
    || press('links-send', sendLinks)
    || press('links-next', () => readLinks(linksDraft))
    || startClick(press)
    || press('ren-do', () => renAct({ act: 'do', ids: renPicked().map(r => r.id) }))
    || press('ren-undo', d => renAct({ act: 'undo', id: d.renUndo }))
    || press('ren-all', renAll)
    || press('ren-more', () => renMore(e.target.closest('[data-ren-more]')))
    || press('openlist-tool', d => openlistAct({ act: 'choose', tool: d.openlistTool }))
    || press('openlist-forget', () => { picker = null; openlistAct({ act: 'forget' }); })
    || press('phone-act', d => phoneAct(d.phoneAct))
    || press('phone-forget', d => phoneAct('forget', d.phoneForget))
    || press('mkv-act', d => mkvAct(d.mkvAct))
    || press('phone-at', d => { phonesAt = d.phoneAt; showPhones(phones); })
    || press('identify', d => nameFile(e.target.closest('.fill'), d.identify))
    || press('skip', d => nameFile(e.target.closest('.fill'), d.skip === 'undo' ? '' : '-'));
}
function settingsChange(e) {
  if (linksChange(e) || renChange(e)) return;
  const id = e.target.dataset?.source;
  if (!id) return;
  saveSettings({ switch: { [id]: e.target.checked } });
}
function settingsSubmit(e) {
  if (e.target.matches('.pick-path')) { e.preventDefault(); openPicker(e.target.path.value.trim()); }
  if (e.target.matches('.openlist')) { e.preventDefault(); openlistAct({ act: 'connect', address: e.target.address.value, key: e.target.key.value }); }
  if (e.target.matches('.fill')) { e.preventDefault(); nameFile(e.target, e.target.code.value.trim()); }
}

// --- 未查到 ---
async function nameFile(form, code) {
  if (!form || (!code && !form.matches('.fill-skipped'))) { alertBox('請選擇或填寫番號，例如 ABC-123'); return; }
  const said = await send('/api/code', { path: form.dataset.path || '', film: form.dataset.film || '', code });
  if (!said) return;
  form.outerHTML = `<p class="fill-done">${esc(form.dataset.name)} → ${said.code === '-' ? '不再列出' : esc(said.code || '重新辨認')}${said.warning ? '。' + esc(said.warning) : ''}</p>`;
  jobBegins('scan');
}
function fillHtml({ path = '', film = '', name, where, size, guess, conflict, reason }) {
  return `<form class="fill" data-path="${esc(path)}" data-film="${esc(film)}" data-name="${esc(name)}"><div class="fill-file"><b>${esc(name)}</b><small>${esc([where, size].filter(Boolean).join(' · '))}</small>
    ${conflict ? `<small>番號不一致，確認前不會列入改名。請選擇要用的番號，或自行填寫。</small>
    <button type="button" class="ctl" data-identify="${esc(guess)}">檔名 ${esc(guess)}</button>
    <button type="button" class="ctl" data-identify="${esc(conflict)}">NFO ${esc(conflict)}</button>` : ''}
    ${reason || ''}</div>
    <input name="code" aria-label="番號" placeholder="番號" value="${esc(conflict ? '' : guess)}" autocomplete="off" spellcheck="false"><button class="ctl" type="submit">存</button><button class="ctl" type="button" data-skip="1" title="不是要放進片庫的檔案">略過</button></form>`;
}
function missingReason(code) {
  const words = { off: '沒勾這個來源', unavailable: '尚未下載整包資料', silent: '網站沒回應或資料不完整', waiting: '這次還沒查', absent: '查不到片名或演員' };
  const reasons = ABOUT.why?.[code] || {};
  const lines = SOURCES.filter(s => reasons[s.id]).map(s => {
    const reason = reasons[s.id];
    const text = s.id === 'r18' && reason === 'absent' ? '整包資料裡沒有這部的片名或演員' : words[reason];
    return `<small>${esc(s.name)} · ${esc(text)}</small>`;
  });
  if (SOURCES.some(s => reasons[s.id] && s.on)) lines.push(`<button type="button" class="ctl" data-retry="${esc(code)}">重試這部</button>`);
  lines.push(editButton(code, '自己填'));
  return lines.join('');
}
R.missing = () => {
  const strays = (D.strays || []).filter(s => matchQ(s.path, s.guess, s.conflict || '')).map(s => {
    const [where, name] = splitPath(s.path);
    return fillHtml({ path: s.path, name, where, size: libSize(s), guess: s.guess, conflict: s.conflict });
  });
  const films = missingFilms().filter(r => matchQ(r.code, r.file)).map(r => fillHtml({ film: r.code, name: r.file, where: r.folder, size: libSize(r), guess: r.code, reason: missingReason(r.code) }));
  const skipped = (ABOUT.skipped || []).map(path => {
    const [where, name] = splitPath(path);
    return `<form class="fill fill-skipped" data-path="${esc(path)}" data-name="${esc(name)}"><div class="fill-file"><b>${esc(name)}</b><small>${esc(where)}</small></div><button class="ctl" type="button" data-skip="undo">復原</button></form>`;
  });
  const same = sameRows();
  const block = (title, note, rows) => rows.length ? `<section><h3>${title}（${rows.length}）</h3><p class="note">${note}</p>${rows.join('')}</section>` : '';
  return `<div class="settings">${weeklyHint()}${block('需要確認番號的檔案', '番號不確定，或檔名和 NFO 寫的不一樣。填好番號按「存」，檔案本身不會改名。', strays)}
    ${block('查不到資料的影片', '番號可能認錯，請對照檔名再修改。重試只查這一部，勾選的網路來源會收到番號。', films)}
    ${block('番號有好幾部片的', '不同的片用了同一個番號，程式分不出你的是哪一部，先用了其中一部。點番號打開，選對的那一部。', same)}
    ${skipped.length ? `<details class="fold"><summary>已略過 ${skipped.length} 個檔案</summary>${skipped.join('')}</details>` : ''}
    ${strays.length + films.length + same.length ? '' : '<div class="empty">每個檔案都查到了</div>'}</div>`;
};
// </settings>
if (PHONE) { delete R.settings; delete R.missing; }

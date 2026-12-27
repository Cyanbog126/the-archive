// <start> 開始用: what somebody has to do before there is anything to see, on one page: his folder, the weekly file of r18.dev, his phone. Beside it films of his own, codes before the
// download and covers after it. It opens by itself until he has come to its end; 說明 opens it again.
const START_KEPT = 'shelf-start', START_LATER = 'shelf-start-later', START_TILES = 9;
let startKept = {};  // on: he is not at its end yet; weekly, net, phone: what he does not want
try { startKept = JSON.parse(localStorage.getItem(START_KEPT) || '{}') || {}; } catch (e) {}
function startKeep(change) {
  startKept = { ...startKept, ...change };
  try { localStorage.setItem(START_KEPT, JSON.stringify(startKept)); } catch (e) {}
}
const startFilms = () => (D.library || []).length, startFound = () => num(D.stats?.found);
function startWanted() {  // asked once, when the page is loaded
  let later = false;
  try { later = !!sessionStorage.getItem(START_LATER); } catch (e) {}  // not before he opens the page anew
  return !PHONE && !later && (startKept.on ?? !FOLDERS.length);
}
const startSites = () => SOURCES.filter(s => s.online), startNet = () => startFilms() > startFound() && !startKept.net && startSites().length && !startSites().some(s => s.on);
const startStates = () => {  // of each step: later, now, done or skipped
  const one = startFilms() ? 'done' : 'now', guesses = (D.strays || []).length;  // abc123: only the weekly file can tell that this is a film
  const two = one === 'now' && !guesses ? 'later' : weeklyRuns() ? 'now' : weekly.day ? 'done' : startKept.weekly ? 'skipped' : 'now';
  const three = one === 'now' || two === 'now' && !weeklyRuns() ? 'later' : phones?.phones.length ? 'done' : startKept.phone ? 'skipped' : 'now';
  return [one, two, three];
};
const startCount = (n, words) => `<p class="start-count"><b>${num(n)}</b>${words}</p>`;

const startAgain = () => '<div class="start-act"><button class="primary" type="button" data-scan="1">重新掃描</button></div>';  // he has put something right, and stays on this page
function startFolder(how) {  // -> [what changes while something runs, the rest]
  const more = FOLDERS.length > 1 ? `，還有 ${FOLDERS.length - 1} 個` : '';
  if (how === 'done') return [startCount(startFilms(), '部影片') + (jobRuns() && job.state === 'scan' ? jobHtml() : ''), `<p class="note">${esc(FOLDERS[0] || '')}${more}</p>${lockedHtml()}${lockedHtml() && !jobRuns() ? startAgain() : ''}${filmsPicker()}`];
  if (!FOLDERS.length) return ['', `<p>選你放影片的地方，裡面的資料夾也會一起找。只看不動，不會改到任何檔案。</p><div class="start-act">${filmsPicker()}</div>`];
  if (jobRuns() || !ABOUT.scanned || job?.version !== ABOUT.version) return [job?.error ? jobHtml() : jobRuns() ? jobHtml() : '<p>找影片中…</p>', `<p class="note">${esc(FOLDERS[0])}${more}</p>`];
  const strays = (D.strays || []).length;
  return [jobHtml(), `<p>${strays ? `有 ${num(strays)} 個檔案需要確認番號。${weekly.day ? '' : '<code>abc123</code> 這種沒有連字號的，做完下一步多半就認得出來。其他的'}在<button class="ctl link" type="button" data-go="missing">未查到</button>可以自己填。` : SERVER && ABOUT.unreadable?.length ? unreadSays() : `這裡沒有找到影片。是不是選錯了資料夾？${SERVER ? emptySays : ''}`}</p>${lockedHtml()}${startAgain()}
    <ul class="folders">${FOLDERS.map(f => `<li><span>${esc(f)}</span><button class="ctl" type="button" data-folder-remove="${esc(f)}">移除</button></li>`).join('')}</ul>${filmsPicker()}`];
}
function startWeekly(how) {
  const { said } = weekly, films = startFilms(), left = films - startFound();
  const get = words => `<button class="${words ? 'ctl link' : 'primary'}" type="button" data-weekly-get="1">${words || '下載'}</button>`;
  if (how === 'later') return ['', ''];
  if (weeklyRuns()) return [weeklyRunHtml(), '<p class="note">不用等，可以先做下一步。</p>'];
  if (how === 'skipped') return ['', `<p class="note">跳過了。沒有封面和片名的片，要靠這份資料。${get('現在下載')}</p>`];
  if (how === 'done') {
    if (jobRuns() || job && job.version !== ABOUT.version) return [jobRuns() ? jobHtml() : '<p>查資料中…</p>', ''];
    if (!films) return ['<p>下載好了</p>', ''];
    const sites = startSites().map(s => `<li class="source"><label><input type="checkbox" data-start-site="${esc(s.id)}"><span><b>${esc(s.name)}</b><small>${esc(s.about)}</small></span></label></li>`).join('');
    const ask = startNet() ? `<div class="start-net"><p><b>剩下的 ${num(left)} 部，要上網查嗎？</b></p><p class="note">勾了才會查。資料不齊的片，番號會送到那個網站，以後新加的片也一樣。</p><ol class="sources">${sites}</ol>
      <div class="start-act"><button class="ctl link" type="button" data-start-look="1">上網查</button><button class="ctl" type="button" data-start-skip="net">不用</button></div></div>`
      : left > 0 ? `<p class="note">還有 ${num(left)} 部沒查到，在「片庫 → 未查到」。</p>` : '';
    return [startCount(startFound(), '部查到了'), ask];
  }
  return ['', `${said ? `<p class="job-error">${esc(said)}</p>` : ''}<p>檔名只看得出番號。片名、女優、標籤和封面，要靠 r18.dev 整理好的資料。下載後在${PC}裡查。顯示網路封面和劇照時，瀏覽器會連到圖片網站，網址可能含作品識別碼。</p>
    ${startFound() ? `<p>有 ${num(startFound())} 部旁邊已經有現成的資料，其他的要靠它。</p>` : ''}<p class="note">約 270 MB，幾分鐘。硬碟要先空出 4 GB，完成後佔 0.7 GB。${ABOUT.data ? `<br>${SERVER ? '會存在 Docker 設定檔指定的 data 資料夾。' : `會存在程式的資料夾裡：${esc(ABOUT.data)}`}` : ''}</p>
    <div class="start-act">${get('')}<button class="ctl" type="button" data-start-skip="weekly">先跳過</button></div><p class="note">跳過的話，旁邊沒有 NFO 的片就只有番號。</p>`];
}
function startPhone(how) {
  if (how === 'later') return ['', '<p class="note">可以跳過</p>'];
  const connect = (words, kind) => `<button class="${kind}" type="button" data-phone-act="connect">${words}</button>`, code = phones?.on && phones.waiting ? phoneCodeHtml(phones) : '', bad = phones?.error ? `<p class="job-error">${esc(phones.error)}</p>` : '';
  const away = '<p class="note">出門也想看的話，<button class="ctl link" type="button" data-go="help" data-topic="away">這裡有教學</button></p>';
  if (how === 'done') return [`${bad}<p>${phones.phones.map(p => esc(p.name)).join('、')} 連上了</p>${code}`, `${connect('再連一支手機', 'ctl link')}${away}`];
  if (how === 'skipped' && !code) return ['', `<p class="note">跳過了。${connect('現在連', 'ctl link')}</p>`];
  return [`${bad}<p>掃 QR code 就能看，不用裝東西。${PC.trimStart()}要開著${code ? '' : '，手機要連同一個 Wi-Fi'}。</p>${code}`,
    `<div class="start-act">${code ? '' : connect('顯示 QR code', 'primary')}${how === 'skipped' ? '' : '<button class="ctl" type="button" data-start-skip="phone">先跳過</button>'}</div>${code ? away : ''}`];
}
const START_STEPS = [['選影片資料夾', startFolder], ['下載片名和封面資料', startWeekly], ['用手機看', startPhone]];
const startReady = ([one, two]) => one === 'done' && ['done', 'skipped'].includes(two) && !jobRuns();
function startLook() {
  const rows = [...(D.library || [])], cover = r => libTitle(r).cover || libTitle(r).thumb, some = rows.some(cover);
  const tile = r => {
    const t = r && libTitle(r), at = r?.code.lastIndexOf('-');
    if (!r) return '<div class="start-tile"><div class="start-none"></div></div>';
    const img = t.cover ? `<img class="pl" src="${esc(t.cover)}" data-fallback="${esc(t.thumb)}" alt="">` : t.thumb ? `<img src="${esc(t.thumb)}" alt="">` : '';
    return `<div class="start-tile"><div class="lib-cover"><div class="lib-ph"><span>${esc(at > 0 ? r.code.slice(0, at) : '')}</span><b>${esc(at > 0 ? r.code.slice(at + 1) : r.code)}</b></div>${img}</div>${some ? `<b>${esc(r.code)}</b><small>${esc(t.title_zh || t.title)}</small>` : ''}</div>`;
  };
  const shown = rows.length ? rows.sort((a, b) => !!cover(b) - !!cover(a)).slice(0, START_TILES) : Array(START_TILES).fill(null);
  return `<p>${!rows.length ? '你的片會出現在這裡' : some ? '你的片庫' : '現在只有番號'}</p><div class="start-tiles">${shown.map(tile).join('')}</div>`;
}
R.start = () => {
  startKeep({ on: true });
  askPhones();
  return `<div class="start"><div class="start-head" data-start-head></div><div class="start-steps">${START_STEPS.map(([title], i) => `<section class="start-step" data-start-step="${i}"><h3>${title}</h3><div></div><div${i ? '' : ' data-films-picker'}></div></section>`).join('')}</div>
    <aside class="start-look">${startLook()}</aside><div class="start-end" data-start-end></div></div>`;
};
function startPut(el, html) { if (el.shown !== html) { el.innerHTML = html; el.shown = html; } }  // only what is new: a press or a tick elsewhere is not disturbed
function showStart() {  // -> whether the page is there
  const steps = document.querySelectorAll('[data-start-step]'), states = startStates(), ready = startReady(states);
  if (!steps.length) return false;
  steps.forEach((el, i) => {
    el.dataset.how = states[i];
    const [, live, rest] = el.children, [now, more] = START_STEPS[i][1](states[i]);
    startPut(live, now);
    startPut(rest, more);
  });
  startPut(document.querySelector('[data-start-head]'), ready ? `<h2>可以用了</h2>${states[2] === 'now' ? '<p>手機可以現在連，也可以以後再說。</p>' : ''}` : '<h2>開始用</h2><p>三步，最後一步可以跳過。</p>');
  startPut(document.querySelector('[data-start-end]'), ready ? '<button class="primary" type="button" data-start-open="end">打開片庫</button><p class="note">檔名想改整齊，在「設定 → 改名」。想貼連結下載，在「設定 → 下載」。</p>'
    : FOLDERS.length ? '<button class="ctl link" type="button" data-start-open="later">先看片庫</button><p class="note">沒做完的，下次打開會接著。之後也能從「設定 → 說明」打開。</p>' : '');
  return true;
}
function startOpen(how) {
  if (how === 'end') startKeep({ on: false }); else try { sessionStorage.setItem(START_LATER, '1'); } catch (e) {}
  openTab('library');
}
function startLookUp() {  // the sites he has ticked are asked from now on
  const ids = [...document.querySelectorAll('[data-start-site]:checked')].map(box => box.dataset.startSite);
  if (!ids.length) { alertBox('先勾一個網站'); return; }
  saveSettings({ sources: SOURCES.map(s => s.id), on: SOURCES.filter(s => s.on || ids.includes(s.id)).map(s => s.id) });
}
function startClick(press) {
  return press('start-skip', async d => {
    if (d.startSkip === 'phone' && phones?.on && !await phoneAct('cancel')) return;
    startKeep({ [d.startSkip]: true });
    showStart();
  })
    || press('start-look', startLookUp)
    || press('start-open', d => startOpen(d.startOpen));
}
if (PHONE) delete R.start;
// </start>

// <links> 丟連結: whatever he pastes -> the links in it -> OpenList, and how far they are. Below: the connection to OpenList in 設定.
const LINKS_ASK_MS = 4000, LINKS_BACK_MS = 15000, LINKS_GAP = 5, LINKS_READ_MS = 300, LINKS_MOST = 200000, LINKS_DRAFT = 'shelf-links-draft', LINKS_ON = 'shelf-links';
const LINKS_SAY = { wait: '等待中', run: '下載中', again: '出錯了，會再試', done: '完成', failed: '失敗', stopped: '取消了' };
const stored = { get: key => { try { return localStorage.getItem(key) || ''; } catch (e) { return ''; } }, set: (key, v) => { try { if (v) localStorage.setItem(key, v); else localStorage.removeItem(key); } catch (e) {} } };
stored.set(LINKS_DRAFT, '');  // remove drafts saved by earlier versions
let linksDraft = '';
const linkRuns = r => ['wait', 'run', 'again'].includes(r.state);
let linksOn = !!stored.get(LINKS_ON), linkRows = [], linkState = null, linksTimer = null, linksTyping = null, linksBusy = false, linksReads = 0, linksUnderWay = new Set(), linksMore = 0, linksQuiet = 0;
const linksLeft = new Set();  // he took the tick away, or it failed: not ticked again when the next ones of a long list come
function setLinksOn(on) {  // the tab is there only for those who have set it up
  if (on === linksOn) return;
  linksOn = on;
  stored.set(LINKS_ON, on ? '1' : '');
  if (state.tab === 'links') render(); else syncNav();
}
const linkPicked = () => linkRows.filter(r => r.pick && !r.ok);
function linkRowHtml(r) {
  const mark = r.ok ? '' : r.have ? '片庫已經有' : r.sent ? `${r.sent} 丟過` : '';
  return `<li><label><input type="checkbox" data-link-pick="${esc(r.key)}"${r.pick ? ' checked' : ''}${r.ok || linksBusy ? ' disabled' : ''}><span><b>${esc(r.code || (r.name ? '認不出番號' : '沒有名字的連結'))}</b>${mark ? `<em>${esc(mark)}</em>` : ''}<small class="link-name">${esc(r.name || r.key)}</small></span></label>${r.doubt && !r.said ? `<span class="note">${esc(r.doubt)}</span>` : ''}${r.said ? `<span class="${r.ok ? 'link-ok' : r.ok === false ? 'job-error' : 'note'}">${esc(r.said)}</span>` : ''}</li>`;
}
function linksFoundHtml() {
  if (!linkRows.length) return linksDraft.trim() ? '<p class="note">裡面沒有找到連結</p>' : '';
  const n = linkPicked().length, left = linkRows.some(r => !r.ok), cut = linksDraft.length > LINKS_MOST;
  return `${linksMore || cut ? `<p class="note">${linksMore ? `一次最多 ${linkRows.length} 條。這些送出後，會接著列出剩下的 ${num(linksMore)} 條。` : ''}${cut ? '貼上的文字太長，後面的沒有讀到，請分幾次貼。' : ''}</p>` : ''}<ul class="link-rows">${linkRows.map(linkRowHtml).join('')}</ul>${left ? `<button class="primary" type="button" data-links-send="1"${n && !linksBusy ? '' : ' disabled'}>${linksBusy ? '送出中…' : n ? `送出 ${n} 條` : '送出'}</button>` : ''}${linksMore && !linksBusy && linkRows.some(r => r.ok) ? '<button class="ctl" type="button" data-links-next="1">列出下一批</button>' : ''}`;
}
function linksStateHtml() {
  const { rows = [], error = '', tool = '', folder = '' } = linkState || {};
  const row = r => {
    const say = r.moves && r.state === 'run' ? '傳到資料夾' : LINKS_SAY[r.state] || r.state, runs = r.state === 'run' && r.part >= 0;
    return `<li><div class="link-task"><span><b>${esc(r.code || '其他')}</b><small class="link-name">${esc(r.name || '')}</small></span><span class="${r.state === 'failed' ? 'job-error' : 'note'}">${say}${runs ? ` ${num(r.part)}%` : ''}</span></div>
      ${runs ? `<div class="job-bar"><span style="width:${num(r.part)}%"></span></div>` : ''}${r.error ? `<p class="note link-name">${esc(r.error)}</p>` : ''}</li>`;
  };
  return `${error ? `<p class="job-error">${esc(error)}</p>` : ''}${tool ? `<p class="note">用 ${esc(tool)} 下載，放到 ${esc(folder)}</p>` : ''}
    ${rows.length ? `<ul class="link-rows">${rows.map(row).join('')}</ul>` : error ? '' : '<p class="note">現在沒有東西在下載</p>'}`;
}
const showLinks = () => fillPart('links-found', linksFoundHtml());
R.links = () => {
  if (!linksOn) return `<div class="empty welcome"><h2>還沒接上 OpenList</h2><p>${PHONE ? `要先在${DESK}的「設定 → 下載」弄好。` : '接上以後，貼磁力連結就能下載到片庫的資料夾。'}</p>${PHONE ? '' : '<button class="primary" type="button" data-go="settings">打開設定</button>'}</div>`;
  askLinks();
  const text = linksDraft;
  if (text.trim() && !linkRows.length && !linksBusy) readLinks(text);
  return `<div class="settings links"><section><h3>貼上連結</h3>
      <textarea data-links-text ${linksBusy ? 'disabled' : ''} rows="5" autocapitalize="off" autocomplete="off" spellcheck="false" aria-label="連結" placeholder="magnet:?xt=urn:btih:…">${esc(text)}</textarea>
      <p class="note">磁力連結、ed2k、40 碼的特徵碼都認得，ed2k 只有 115 和迅雷能下載。同一個資料夾裡有同名的檔案時，OpenList 會直接蓋掉。草稿只保留在這個頁面，清空輸入框或重新整理即可清除。</p>
      <div data-links-found>${linksFoundHtml()}</div></section>
    <section><h3>進度</h3><div data-links-state>${linksStateHtml()}</div></section></div>`;
};
async function readLinks(text) {
  if (text !== linksDraft || linksBusy) return;
  const run = ++linksReads;
  const said = text.trim() ? await send('/api/links/read', { text: text.slice(0, LINKS_MOST) }) : { links: [] };
  if (!said || run !== linksReads || linksBusy || text !== linksDraft) return;  // he typed on meanwhile
  linkRows = said.links.map(r => ({ ...r, pick: !r.have && !r.sent && !r.doubt && !linksLeft.has(r.key) }));
  linksMore = said.more || 0;
  showLinks();
}
function linksInput(e) {
  if (!('linksText' in (e.target.dataset || {}))) return false;
  linksDraft = e.target.value;
  ++linksReads;
  linkRows = [];
  linksLeft.clear();
  showLinks();
  clearTimeout(linksTyping);
  linksTyping = setTimeout(readLinks, LINKS_READ_MS, e.target.value);
  return true;
}
function linksChange(e) {
  const key = e.target.dataset?.linkPick;
  if (!key) return false;
  linkRows = linkRows.map(r => (r.key === key ? { ...r, pick: e.target.checked } : r));
  showLinks();
  return true;
}
async function sendLinks() {  // one after the other, so that each has an answer of its own
  if (linksBusy || !linkPicked().length) return;
  clearTimeout(linksTyping);
  const run = ++linksReads;
  linksBusy = true;
  const input = document.querySelector('[data-links-text]');
  if (input) input.disabled = true;
  const say = (key, change) => { linkRows = linkRows.map(r => (r.key === key ? { ...r, ...change } : r)); showLinks(); };
  for (const { key, link, name, code } of linkPicked()) {
    if (run !== linksReads) break;
    say(key, { said: '送出中…', ok: undefined });
    const { said, error } = await ask('/api/links/send', { link, name, code });
    if (run === linksReads) say(key, said ? { said: said.warning || '送出了', ok: true } : { said: error + '，重送前請先確認進度。', ok: false, pick: false });
  }
  linksBusy = false;
  for (const r of linkRows) if (!r.ok && !r.pick) linksLeft.add(r.key);
  const current = document.querySelector('[data-links-text]');
  if (current) current.disabled = false;
  if (run !== linksReads) {
    clearTimeout(linksTyping);
    readLinks(linksDraft);
  } else if (linksMore && !linkRows.some(r => r.ok === false)) {
    readLinks(linksDraft);  // the next ones of a long list; when one has failed he reads that first and presses a button
  } else if (linkRows.every(r => r.ok) && linksDraft.length <= LINKS_MOST) {
    linksDraft = '';
    const box = document.querySelector('[data-links-text]');
    if (box) box.value = '';
  }
  showLinks();
  askLinks();
}
async function askLinks() {
  clearTimeout(linksTimer);
  try {
    const r = await reach('/api/links');
    if (!r.ok) return;
    linkState = await r.json();
  } catch (e) { return; }  // the program was closed; the next press says so
  setLinksOn(linkState.on);
  const before = linksUnderWay;
  linksUnderWay = new Set(linkState.rows.filter(linkRuns).map(r => r.id));
  if ([...before].some(id => !linksUnderWay.has(id))) askJob();  // something came to its end: the library may be looking through its folders now
  linksQuiet = linksUnderWay.size ? 0 : before.size ? 1 : linksQuiet && linksQuiet + 1;  // between a download and its move there is a gap
  const wait = linksUnderWay.size || linksQuiet && linksQuiet < LINKS_GAP ? LINKS_ASK_MS : linkState.error ? LINKS_BACK_MS : 0;
  if (fillPart('links-state', linksStateHtml()) && wait) linksTimer = setTimeout(askLinks, wait);
}

// --- 設定 → 下載 ---
let openlist = null;
const openlistPicker = () => pickerHtml('openlist', openlist?.folder ? '換一個資料夾' : '選資料夾');
function openlistHtml() {
  if (!openlist) return '<p class="note">讀取中…</p>';
  const { address, connected, tool, folder, tools, error } = openlist;
  if (!connected) return `${error ? `<p class="job-error">${esc(error)}</p>` : ''}<form class="openlist"><label>網址<input name="address" value="${esc(address || (SERVER ? '' : 'http://127.0.0.1:5244'))}"${SERVER ? ' placeholder="http://192.168.1.50:5244"' : ''} autocomplete="off" spellcheck="false"></label>
    <label>令牌<input name="key" type="password" autocomplete="off" placeholder="在 OpenList 的「设置 → 其他」最下面"></label><button class="primary" type="submit">連接</button></form>`;
  const names = [...new Set([...tools, tool].filter(Boolean))];
  return `${error ? `<p class="job-error">${esc(error)}</p>` : ''}<dl class="set-list"><dt>OpenList</dt><dd><span>${esc(address)}</span><button class="ctl" type="button" data-openlist-forget="1">中斷連接</button></dd>
    <dt>用哪個工具</dt><dd class="openlist-tools">${names.map(t => `<button class="chip" type="button" data-openlist-tool="${esc(t)}" aria-pressed="${t === tool}">${esc(t)}</button>`).join('') || (error ? '' : '<span class="job-error">還沒有能用的工具。網盤要先在 OpenList 的「设置 → 其他」選好臨時目錄，才會出現在這裡。</span>')}</dd>
    <dt>放到哪裡</dt><dd>${folder ? `<span>${esc(folder)}</span>` : ''}<div data-openlist-picker>${openlistPicker()}</div><p class="note">建議另外建一個空的資料夾給它放。OpenList 遇到同名的檔案會直接蓋掉。</p></dd></dl>`;
}
function showOpenlist(said) {
  openlist = said;
  fillPart('openlist', openlistHtml());
  setLinksOn(said.ready);
}
async function askOpenlist() {
  try {
    const r = await reach('/api/openlist'), said = r.ok && await r.json();
    if (said && JSON.stringify(said) !== JSON.stringify(openlist)) showOpenlist(said);  // no news: what stands half typed in the form stays
  } catch (e) {}
}
async function openlistAct(wish) {
  const said = await send('/api/openlist', wish);
  if (said) showOpenlist(said);
  return said;
}

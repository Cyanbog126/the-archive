// <phones> 設定 → 手機: the code for one more phone, and the phones that are in.
const PHONES_ASK_MS = 2000;
let phones = null, phonesTimer = null, phonesAt = '';  // phonesAt: the address he picked, when the computer has several
const qrHtml = link => `<svg class="qr" viewBox="-4 -4 ${num(link.size) + 8} ${num(link.size) + 8}" role="img" aria-label="給手機掃的 QR code"><rect x="-4" y="-4" width="100%" height="100%" fill="#fff"/><path d="${esc(link.path)}"/></svg>`;
const phoneQr = (link, number, note) => `<div class="phone-code">${qrHtml(link)}<div><p><b>用手機的相機掃這個</b></p>
    <p class="note">${note}</p><p class="note">10 分鐘內有效，只能給一支手機用。${SERVER ? '' : 'Windows 會問要不要允許 Python，按「允許」，手機才連得進來。'}</p>
    <p class="note">不方便掃的話，在那台裝置打開 <b>http://${esc(link.address)}</b>，輸入 <b>${esc(number.replace(/(...)/, '$1 '))}</b></p></div></div>`;
function phoneCodeHtml({ links, number }) {
  if (!links.length) return '<p class="job-error">找不到手機連得到的位址。</p>' + (SERVER ? '<p class="note">請用 NAS 的 IP 位址打開這一頁，再試一次。</p>' : '<p class="note">這台電腦現在沒有連上 Wi-Fi 或網路線。</p>');
  const near = links.filter(l => !l.away), home = near.length && !SERVER ? near : links;  // on a NAS the first is the one he uses himself just now
  const link = home.find(l => l.address === phonesAt) || home[0], others = home.filter(l => l !== link);
  return phoneQr(link, number, link.away ? '手機的 Tailscale 要開著。' : '手機要連同一個 Wi-Fi。') + `<details class="fold phone-others"><summary>連不上？</summary><p class="note">手機一直轉圈，多半是沒有跟${PC}連同一個 Wi-Fi。人不在家的話，看<button class="ctl link" type="button" data-go="help" data-topic="away">在外面也想看</button>。</p>
    ${others.length ? `<p class="note">確定是同一個，就換一個位址再掃：</p><p>${others.map(l => `<button class="ctl" type="button" data-phone-at="${esc(l.address)}">${esc(l.address)}</button>`).join('')}</p>` : ''}
    <p><button class="ctl link" type="button" data-go="help" data-topic="scan">還是不行</button></p></details>`;
}
function phonesHtml() {
  if (!phones) return '';
  const { on, error, waiting, phones: known } = phones;
  const list = known.length ? `<ul class="folders">${known.map(p => `<li><span>${esc(p.name)}<small>${esc(p.since)} 連上</small></span><button class="ctl" type="button" data-phone-forget="${esc(p.id)}">移除</button></li>`).join('')}</ul>` : '';
  return `${error ? `<p class="job-error">${esc(error)}</p>` : ''}${on && waiting ? phoneCodeHtml(phones) : ''}${list}
    <div class="phone-acts"><button class="${on && waiting ? 'ctl' : 'primary'}" type="button" data-phone-act="connect">${!on ? '連接手機' : waiting ? '換一個 QR code' : '再連一支手機'}</button>
    <button class="ctl link" type="button" data-go="help" data-topic="away">在外面也想看</button>${on ? '<button class="ctl" type="button" data-phone-act="shut">關閉手機連線</button>' : ''}</div>`;
}
function drawPhones(key, html) {  // only when it says something else now: what he has unfolded stays open
  const at = document.querySelector(`[data-${key}]`), now = html();
  if (at && at.shown !== now) { at.innerHTML = now; at.shown = now; }
  return at;
}
function showPhones(said) {  // what the server says now
  const before = phones?.phones || [], came = phones && said.phones.find(p => !before.some(b => b.id === p.id));
  phones = said;
  const at = drawPhones('phones', phonesHtml) || showStart() || showGrow() || drawPhones('away-pc', awayPcHtml) && drawPhones('away-code', awayCodeHtml);
  if (came) alertBox(`${came.name} 連上了`);
  clearTimeout(phonesTimer);
  if (at && (phones.waiting || state.tab === 'help' && helpShown() === 'away' && !phones.away)) phonesTimer = setTimeout(askPhones, PHONES_ASK_MS);  // until a phone has used the code or Tailscale is there, or he looks at another page
}
let phonesTurn = 0;  // an answer from before the last press, or before a later question, is old
async function askPhones() {
  const n = ++phonesTurn;
  try {
    const r = await reach('/api/phones'), said = r.ok && await r.json();
    if (said && n === phonesTurn) showPhones(said);
  } catch (e) {}  // the program was closed; the next press says so
}
async function phoneAct(act, id = '') {
  phonesTurn++;
  const said = await send('/api/phones', { act, id });
  phonesTurn++;
  if (said) showPhones(said); else askPhones();
  return said;
}
// What phones need for MKV: FFmpeg, fetched when he presses (component.py)
let mkv = null, mkvTimer = null;
function mkvHtml() {
  if (!mkv) return '';
  const { here, own, busy, done, total, said } = mkv, mb = bytes => num(Math.round(bytes / 1e6)), part = 100 * done / total;
  if (busy) return `<p>${busy === 'fetch' ? `下載中… ${mb(done)} / ${mb(total)} MB` : '核對好了，正在安裝…'}</p><div class="job-bar${busy === 'fetch' ? '' : ' job-busy'}"><span style="width:${part}%"></span></div>`;
  if (here) return `<span class="note">手機可以播 MKV${own ? '' : `，用的是這台${PC}裝的 FFmpeg`}</span>${own ? '<button class="ctl link" type="button" data-mkv-act="remove">移除播放元件</button>' : ''}`;
  if (!own) return SERVER ? '<span class="note">這台 NAS 的處理器沒有現成的播放元件，手機只能播 MP4</span>' : '<span class="note">想在手機上播 MKV，要先在這台電腦安裝 FFmpeg</span>';
  return `<span class="note">${said ? `<b class="job-error">${esc(said)}</b>。` : ''}手機只能播 MP4。想連 MKV 一起播，要多下載一個免費的程式 FFmpeg，裝好佔約 170 MB</span><button class="ctl link" type="button" data-mkv-act="fetch">下載播放元件（約 ${mb(total)} MB）</button>`;
}
function showMkv(said) {
  mkv = said;
  setMkvOn(mkv.here);
  const at = drawPhones('mkv', mkvHtml);
  clearTimeout(mkvTimer);
  if (at && mkv.busy) mkvTimer = setTimeout(askMkv, 1000);
}
async function askMkv() {
  try {
    const r = await reach('/api/component');
    if (r.ok) showMkv(await r.json());
  } catch (e) {}  // the program was closed; the next press says so
}
async function mkvAct(act) {
  const said = await send('/api/component', { act });
  if (said) showMkv(said);
}

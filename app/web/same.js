// <same> One code, several films: which of them is his. On the page of the title he sees them all and says which one; what nobody could tell stands under 片庫 → 未查到 as well.
const SAME_BY = { user: '你選的', nfo: '和 NFO 說的一樣', length: '和檔案一樣長' };
const sameOpen = () => (D.library || []).filter(r => r.same && !r.same.by);  // the program took the first of them, and it may be the wrong one
let sameWaits = false;  // he has chosen while the program was busy: the new page opens as soon as it is there
function sameLine(r, f, i) {
  const { on, by, seconds } = r.same, now = i === on, fits = seconds > 0 && Math.abs(num(f.runtime) - seconds / 60) <= 3;
  const facts = [esc(f.release), num(f.runtime) ? `<span${fits ? ' class="same-fits"' : ''}>${num(f.runtime)} 分鐘</span>` : '', esc(f.maker)].filter(Boolean).join(' · '), who = f.cast.slice(0, 4).join('、') + (f.cast.length > 4 ? ` 等 ${f.cast.length} 位` : '');
  const press = (label, cls = '') => `<button class="ctl${cls}" type="button" data-same-code="${esc(r.code)}" data-same-number="${esc(f.number)}">${label}</button>`;
  return `<li${now ? ' class="same-on"' : ''}><span class="same-pic" style="${tone(r.code)}">${f.thumb ? `<img loading="lazy" src="${esc(f.thumb)}" alt="">` : ''}</span>
    <div class="same-text"><b lang="ja">${esc(f.title || '（沒有片名）')}</b><small>${facts}</small>${who ? `<small lang="ja">${esc(who)}</small>` : ''}</div>
    <div class="same-act">${!now ? press('改用這部', ' same-take') : `<span class="same-now">${SAME_BY[by] || '現在用的'}</span>${by === 'user' ? '' : press('就是這部')}`}</div></li>`;
}
function sameHtml(r) {
  if (!r?.same) return '';
  const { films, by, seconds } = r.same, title = `有 ${films.length} 部片都叫 ${esc(r.code)}`;
  const list = `<p class="same-say">${by ? '認錯了可以改。' : '程式分不出你的是哪一部，先用了第一部。'}${seconds > 0 ? `你的檔案長 ${Math.round(seconds / 60)} 分鐘。` : ''}</p><ul class="same-list">${films.map((f, i) => sameLine(r, f, i)).join('')}</ul>` +
    (by === 'user' ? `<button class="ctl" type="button" data-same-code="${esc(r.code)}" data-same-number="">讓程式自己認</button>` : '');
  return `<section class="detail-sec same-sec">${by ? `<details class="fold"><summary>${title}</summary>${list}</details>` : `<h3>${title}</h3>${list}`}</section>`;
}
const sameRows = () => sameOpen().filter(r => matchQ(r.code, r.file, ...r.same.films.map(f => f.title))).map(r => `<div class="same-row"><button class="copies-code" type="button" data-detail-code="${esc(r.code)}">${esc(r.code)}</button><div class="fill-file"><b>${esc(r.file)}</b><small lang="ja">${r.same.films.map(f => esc(f.title || '（沒有片名）')).join(' ／ ')}</small></div></div>`);
async function chooseSame(btn) {
  const { sameCode: code, sameNumber: number } = btn.dataset;
  btn.disabled = true;
  cancelPlayPoll();
  const said = await send('/api/film', { code, number });
  if (!said) { btn.disabled = false; return; }
  if (said.busy) { sameWaits = true; btn.textContent = '等掃描好就換'; askJob(); return; }
  sameReload();
}
function sameReload() {  // names, tags and shelves change with it, so the whole page comes anew; the open title and his place stay
  sameWaits = false;
  keepPlace();
  location.reload();
}
function sameClick(e) {  // -> whether the press was for this
  const btn = e.target.closest?.('[data-same-code]');
  if (btn) chooseSame(btn);
  return !!btn;
}
// </same>

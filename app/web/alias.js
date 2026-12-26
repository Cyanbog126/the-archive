// <alias> One woman under several names (app/aliases.py): on her page, on the computer alone. Each press counts at once and can be taken back, so there is nothing to save.
let aliasFound = [];
const aliasPerson = (name, id) => ({ name, ...(typeof id === 'number' ? { id } : {}) });
const aliasTwins = name => D.actresses.filter(a => a.kanji === name);
// Pages go by name, so of two women with one name nobody can say whose page this is: here they can only be joined with each other.
const twinFilms = a => `${a.codes.slice(0, 2).map(esc).join('、')}${a.codes.length > 2 ? ` 等 ${a.codes.length} 部` : ''}`;
const twinsHtml = (shown, twins) => `<details class="fold her-alias" data-alias-of="${esc(shown)}"><summary>${twins.length} 位同名</summary>
    <p class="her-note">資料裡有 ${twins.length} 位都叫「${esc(shown)}」，這一頁把她們的片放在一起。其實是同一個人，就在這裡合併。要跟別的名字合併，請打開那個名字的頁面，再從清單選她。</p>
    <ul class="alias-list">${twins.map((a, i) => `<li><span>${twinFilms(a)}</span>${i ? `<button class="ctl" type="button" data-alias-act="twin" data-alias-at="${i}">和第一位是同一人</button>` : ''}</li>`).join('')}</ul></details>`;
function aliasHtml(name, a) {
  if (PHONE || isOuting()) return '';
  const also = a?.also || [], shown = a?.kanji || name, twins = aliasTwins(shown);
  if (twins.length > 1) return twinsHtml(shown, twins);
  const rows = also.map((b, i) => `<li><span lang="ja">${esc(b.now || b.name)}</span><button class="ctl" type="button" data-alias-act="lead" data-alias-at="${i}">改用這個名字</button><button class="ctl" type="button" data-alias-act="part" data-alias-at="${i}">分開</button></li>`).join('');
  return `<details class="fold her-alias" data-alias-of="${esc(shown)}"><summary>${also.length ? '修改別名' : '合併別名'}</summary>
    <p class="her-note">同一個人被寫成兩個名字時，可以合併成一位。合併後都顯示「${esc(shown)}」，用哪個名字都搜尋得到。只改這裡的顯示，影片和 NFO 不會動，隨時可以分開。</p>
    ${rows ? `<ul class="alias-list">${rows}</ul>` : ''}
    <div class="edit-field"><label for="alias-name">她的另一個名字</label><input id="alias-name" type="text" maxlength="100" autocomplete="off" placeholder="搜尋片庫裡的女優，或輸入名字"></div><div class="edit-options" data-alias-options="1"></div></details>`;
}
const aliasOf = box => herPerson(box.dataset.aliasOf) || { kanji: box.dataset.aliasOf };
function aliasSuggest(box) {
  const a = aliasOf(box), text = box.querySelector('input').value.trim();
  aliasFound = editMatches(text, [{ id: a.id, name: a.kanji }]).filter(b => b !== a);
  box.querySelector('[data-alias-options]').innerHTML = editOptions(text, aliasFound);
}
async function aliasSend(box, act, other) {
  const a = aliasOf(box);
  if (sameWaits) { alertBox('等掃描結束再修改'); return; }
  cancelPlayPoll();
  box.inert = true;
  const said = await send('/api/alias', { act, who: aliasPerson(a.kanji, a.id), other });
  box.inert = false;
  if (!said) return;
  if (said.busy) { sameWaits = true; alertBox('已儲存，等掃描結束就會更新'); askJob(); } else sameReload();
}
document.addEventListener('click', e => {
  const btn = e.target.closest?.('.her-alias button'), box = btn?.closest('.her-alias');
  if (!box) return;
  const { aliasAct: act, aliasAt: at, pick } = btn.dataset;
  if (act === 'twin') { const b = aliasTwins(box.dataset.aliasOf)[at]; aliasSend(box, 'join', aliasPerson(b.kanji, b.id)); return; }
  if (act) { const b = aliasOf(box).also[at]; aliasSend(box, act, aliasPerson(b.name, b.id)); return; }
  const b = aliasFound[pick];
  aliasSend(box, 'join', b ? aliasPerson(b.kanji, b.id) : { name: box.querySelector('input').value.trim() });
});
document.addEventListener('input', whenTyped(e => { const box = e.target.closest?.('.her-alias'); if (box) aliasSuggest(box); }));
document.addEventListener('compositionend', e => { const box = e.target.closest?.('.her-alias'); if (box) aliasSuggest(box); });
window.addEventListener('keydown', e => {  // before the page below, which listens to the arrows and Escape
  const box = e.target.id === 'alias-name' && e.target.closest('.her-alias');
  if (!box || e.key === 'Tab') return;
  const composing = e.isComposing || e.keyCode === 229;
  if (e.key === 'Escape' && !e.target.value && !composing) return;
  e.stopPropagation();
  if (composing) return;
  if (e.key === 'Escape') { e.target.value = ''; aliasSuggest(box); }
  if (e.key === 'Enter' || e.key === 'ArrowDown') { e.preventDefault(); box.querySelector('[data-pick]')?.focus(); }  // never joins somebody by a slip of the finger
}, true);
// </alias>

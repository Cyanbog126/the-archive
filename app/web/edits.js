// The computer asks for the originals only when the editor opens. The draft never goes into history or the page data.
let editor = null;
const editButton = (code, label = '修改資料') => PHONE || isOuting() ? '' :
  `<button class="ctl" type="button" data-edit-film="${esc(code)}">${label}</button>`;
const editLabels = { title: '片名', cast: '女優', release: '發售日' };
const editText = value => Array.isArray(value) ? value.map(a => a.name).join('、') : value;
const samePerson = (a, b) => a.id && b.id ? a.id === b.id : nkey(a.name) === nkey(b.name);
const herNumber = a => typeof a.id === 'number' ? a.id : 0;  // a name without one has an id of the page's own, which is not saved
const inCast = (a, cast) => [{ id: a.id, name: a.kanji }, ...(a.also || []).map(b => ({ id: b.number || b.id, name: b.now || b.name }))].some(p => cast.some(b => samePerson(b, p)));
const wholeName = (a, text) => herNames(a).some(n => nkey(n) === nkey(text));
function editMatches(text, cast) {  // whole names first
  if (!text.trim()) return [];
  const found = D.actresses.filter(a => libFilterMatch(herWords(a).map(stripLatinDiacritics).join('|'), text) && !inCast(a, cast));
  return [...found.filter(a => wholeName(a, text)), ...found.filter(a => !wholeName(a, text))].slice(0, 8);
}
// The whole name typed and Enter: the one actress of the library with that name is meant. 新增 always makes a new one.
function editExact(text, cast) {
  const same = D.actresses.filter(a => wholeName(a, text) && !inCast(a, cast));
  return same.length === 1 ? same[0] : undefined;
}
function editOptions(text, found) {
  const rows = found.map((a, i) => `<button type="button" data-pick="${i}">${face(a.kanji, a.photo)}<span>${esc(herLabel(herRef(a)))}
    <small>${esc([a.kana, a.romaji].filter(Boolean).join(' · '))}</small></span><small>${a.codes.length} 部</small></button>`);
  if (text) rows.push(`<button type="button" data-pick="new">新增「${esc(text)}」</button>`);
  return rows.join('');
}
function editForm(code, info) {
  const field = (key, html) => {
    const label = editLabels[key], original = editText(info.source[key]) || '沒有資料';
    return `<div class="edit-field"><div class="edit-label"><label for="edit-${key}">${label}</label>
      <span data-mark="${key}" hidden>手動修改 <button class="ctl" type="button" data-restore="${key}" aria-label="${label}恢復原本的">恢復原本的</button></span></div>
      ${html}<details data-source-of="${key}" hidden><summary>查看來源資料</summary>${esc(original)}</details></div>`;
  };
  return `<form autocomplete="off" novalidate><h2 id="edit-heading">修改資料 <small>${esc(code)}</small></h2>
    ${field('title', '<input id="edit-title" type="text" maxlength="500" autofocus placeholder="留空就會恢復原本的片名">')}
    ${field('cast', '<div class="edit-chips"></div><input id="edit-cast" type="text" maxlength="100" placeholder="搜尋女優，或輸入名字按 Enter 新增"><div class="edit-options"></div>')}
    ${field('release', '<input id="edit-release" type="date" max="9999-12-31">')}
    <div class="edit-foot"><div role="alert"></div>
      <div data-actions><button class="ctl" type="button" data-cancel>取消</button><button class="primary" type="submit">儲存</button></div>
      <div data-check hidden>還沒儲存，要放棄修改嗎？<button class="ctl" type="button" data-discard>放棄修改</button><button class="primary" type="button" data-stay>繼續修改</button></div>
    </div></form>`;
}
// Missing means untouched. Null means follow the source again, even if the two values happen to be equal.
function editChange(info, changes, key, value) {
  const initial = info.current[key];
  if (key === 'title') value = value?.trim() || null;
  if (key === 'release' && !value && value !== null && initial && !/^\d{4}-\d\d-\d\d$/.test(initial)) value = initial;  // a year alone: the box cannot show it, so an empty one says nothing
  const same = key === 'cast' && value ? value.length === initial.length && value.every((a, i) => herNumber(a) === herNumber(initial[i]) && samePerson(a, initial[i])) : value === initial;
  if (value === null ? !info.edited.includes(key) : same) delete changes[key];
  else changes[key] = value;
}
function showEditor(code, info, trigger) {
  const box = document.createElement('dialog'), changes = {};
  box.className = 'film-editor';
  box.setAttribute('aria-labelledby', 'edit-heading');
  box.innerHTML = editForm(code, info);
  const find = s => box.querySelector(s), form = find('form'), names = find('#edit-cast'), error = find('[role="alert"]');
  const title = find('#edit-title'), date = find('#edit-release'), actions = find('[data-actions]'), check = find('[data-check]');
  let cast = info.current.cast.slice(), found = [], saving = false, closing = false, saved = null;
  title.value = info.current.title;
  date.value = info.current.release;
  function mark(key) {
    const on = key in changes ? changes[key] !== null : info.edited.includes(key);
    find(`[data-mark="${key}"]`).hidden = find(`[data-source-of="${key}"]`).hidden = !on;
  }
  function change(key, value) {
    editChange(info, changes, key, value);
    mark(key);
    error.textContent = '';
    confirmExit(false);
  }
  function suggest() {
    const text = names.value.trim();
    found = editMatches(text, cast);
    find('.edit-options').innerHTML = editOptions(text, found);
  }
  function chips() {
    find('.edit-chips').innerHTML = cast.map((a, i) =>
      `<button type="button" data-drop="${i}" aria-label="移除${esc(a.name)}">${esc(a.name)} <b>×</b></button>`).join('');
  }
  function add(a) {
    const person = a ? { name: a.kanji, id: a.id } : { name: names.value.trim() };
    if (!person.name) return;
    if (!(a ? inCast(a, cast) : cast.some(b => samePerson(person, b)))) cast.push(person);
    names.value = '';
    change('cast', cast);
    chips(); suggest(); names.focus();
  }
  function restore(key) {
    const value = info.source[key];
    if (key === 'cast') { cast = value.slice(); names.value = ''; chips(); suggest(); }
    else find('#edit-' + key).value = value;
    change(key, null);
    find('#edit-' + key).focus();
  }
  function confirmExit(on) {
    actions.hidden = on;
    check.hidden = !on;
    if (on) find('[data-stay]').focus();
  }
  const dirty = () => Object.keys(changes).length || names.value.trim() || date.validity.badInput;
  function finish() {
    editor = null;
    box.close(); box.remove(); syncBodyScroll();
    if (!saved) { trigger?.focus(); return; }
    if (detailState.code !== code) openDetail(code);
    if (saved.busy) { sameWaits = true; alertBox('已儲存，等掃描結束就會更新'); askJob(); }
    else sameReload();
  }
  function leave(discard = false) {
    if (saving || closing) return;
    if (!discard && dirty()) { confirmExit(true); return; }
    closing = true;
    if (history.state?.overlay === 'edit') history.back();
    else finish();
  }
  function back() {
    overlayDepth = Math.max(0, overlayDepth - 1);
    if (!closing && (saving || dirty())) {
      pushOverlayState({ overlay: 'edit' });
      if (!saving) confirmExit(true);
      return true;
    }
    finish();
    return !!saved;
  }
  async function save(e) {
    e.preventDefault();
    if (saving || closing) return;
    if (!date.validity.valid) { error.textContent = '請填完整的發售日，或把日期清空。'; date.focus(); return; }
    if (names.value.trim()) { error.textContent = '請先選一位女優、按 Enter 新增，或清空搜尋欄。'; names.focus(); return; }
    if (!dirty()) { leave(); return; }
    saving = true;
    form.inert = true;
    error.textContent = '儲存中…';
    const { said, error: problem } = await ask('/api/edit', { code, number: info.number, changes });
    form.inert = saving = false;
    if (!said) { error.textContent = problem || '沒有儲存，請再試一次'; find('[type="submit"]').focus(); return; }
    saved = said;
    leave(true);
  }
  box.addEventListener('cancel', e => { e.preventDefault(); leave(); });
  box.addEventListener('keydown', e => {
    e.stopPropagation();  // the film underneath also listens to Escape and the arrows
    if (e.isComposing || e.keyCode === 229) { if (e.key === 'Escape') e.preventDefault(); return; }  // it ends the composing, not the editing
    if (e.key === 'Enter' && e.target === names) { e.preventDefault(); add(editExact(names.value, cast)); }
    if (e.key === 'ArrowDown' && e.target === names) { e.preventDefault(); find('[data-pick]')?.focus(); }
    if (e.key === 'Escape') { e.preventDefault(); leave(); }
  });
  box.addEventListener('click', e => {
    if (e.target === box) { leave(); return; }
    const btn = e.target.closest('button');
    if (!btn) return;
    const d = btn.dataset;
    if ('drop' in d) { cast.splice(Number(d.drop), 1); change('cast', cast); chips(); suggest(); names.focus(); }
    if ('pick' in d) add(found[d.pick]);
    if ('restore' in d) restore(d.restore);
    if ('cancel' in d) leave();
    if ('discard' in d) leave(true);
    if ('stay' in d) { confirmExit(false); title.focus(); }
  });
  title.addEventListener('input', () => change('title', title.value));
  date.addEventListener('input', () => change('release', date.value));
  names.addEventListener('input', whenTyped(() => { confirmExit(false); suggest(); }));
  names.addEventListener('compositionend', () => { confirmExit(false); suggest(); });
  form.addEventListener('submit', save);
  chips();
  Object.keys(editLabels).forEach(mark);
  editor = { box, back };
  keepPlace();
  pushOverlayState({ overlay: 'edit' });
  document.body.append(box);
  box.showModal();
  syncBodyScroll();
}
// Another tab can switch modes while the draft is open. Keep it off the page until the owner returns.
function pauseEditor() {
  if (!editor?.box.open) return;
  editor.box.close(); editor.box.remove(); syncBodyScroll();
  if (history.state?.overlay === 'edit') unwindOverlayHistory(1);
}
function resumeEditor() {
  if (!PHONE && detailState.open && !detailHost.querySelector(`${OPEN_SHEET} [data-edit-film]`)) refreshDetail();
  if (!editor || editor.box.open) return;
  keepPlace();
  pushOverlayState({ overlay: 'edit' });
  document.body.append(editor.box);
  editor.box.showModal(); syncBodyScroll();
}
document.addEventListener('click', async e => {
  const btn = e.target.closest?.('[data-edit-film]');
  if (!btn || editor || PHONE || isOuting()) return;
  if (sameWaits) { alertBox('等掃描結束再修改'); return; }
  const code = btn.dataset.editFilm;
  cancelPlayPoll();
  btn.disabled = true;
  const info = await send('/api/edit', { code });
  btn.disabled = false;
  if (info && btn.isConnected && !btn.closest('[aria-hidden="true"]') && !editor && !isOuting()) showEditor(code, info, btn);
});

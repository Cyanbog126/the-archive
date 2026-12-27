const R = {};  // page -> the function that draws it
// 隨機: a fixed random order per list until the button is pressed again (typing in search keeps the order)
const shuffles = {};
const shuffleRank = (scope, id) => { const m = shuffles[scope] || (shuffles[scope] = new Map());
  if (!m.has(id)) m.set(id, Math.random()); return m.get(id); };

const byCount = (a, b) => b.codes.length - a.codes.length || a.kanji.localeCompare(b.kanji, 'ja');
const addedOf = Object.fromEntries((D.library || []).map(r => [r.code, String(r.date || '')]));
const latestOf = a => a.codes.reduce((day, code) => (addedOf[code] > day ? addedOf[code] : day), '');
const SORTS = {
  codes: ['作品數', byCount],
  recent: ['最近入庫', (a, b) => latestOf(b).localeCompare(latestOf(a)) || byCount(a, b)],
  name: ['名字', (a, b) => (a.kana || a.kanji).localeCompare(b.kana || b.kanji, 'ja')],
};
state.sort = 'codes';
state.ptag = null;
// Her card opens her page wherever it is pressed, except while a word on it is being marked
function opensHer(e, card) {
  const pressed = e.target.closest('button, a'), marked = globalThis.getSelection?.();
  return pressed ? !!pressed.dataset.her : !(marked && !marked.isCollapsed && card.contains(marked.anchorNode));
}
function actressCard(a) {
  return `<div class="card person" data-name="${esc(herRef(a))}">
      <button type="button" class="person-face" data-her="${esc(herRef(a))}" tabindex="-1" aria-hidden="true">${face(a.kanji, a.photo)}</button>
      <div>
        <div class="name"><button type="button" class="person-name" data-her="${esc(herRef(a))}">${esc(herLabel(herRef(a)))}</button></div>
        <div class="kana one-line reading">${esc([a.kana, a.romaji].filter(Boolean).join(' · '))}</div>
        <div>${(a.person_tags || []).map(g => `<span class="tag tag-trait">${esc(g)}</span>`).join('')}</div>
        <div class="kana">${a.codes.length} 部</div>
      </div>
    </div>`;
}
R.actresses = () => {
  const words = a => [...herWords(a), a.codes.join(' '), (a.person_tags || []).flatMap(t => [t, ...(PTAG_JA[t] || []).flatMap(ja => [ja, ...genreAliases(ja)])]).join(' | ')];
  const list = [...D.actresses].sort(SORTS[state.sort][1]).filter(a => (!state.ptag || (a.person_tags || []).includes(state.ptag)) && matchQ(...words(a)));
  const tagCount = {};
  D.actresses.forEach(a => (a.person_tags || []).forEach(t => { tagCount[t] = (tagCount[t] || 0) + 1; }));
  const choice = (attr, on, label, count) => `<button class="chip" type="button" ${attr} aria-pressed="${on}">${esc(label)}${count === undefined ? '' : ` <i>${num(count)}</i>`}</button>`;
  const traits = Object.entries(tagCount).sort((x, y) => y[1] - x[1]).map(([t, n]) => choice(`data-ptag="${esc(t)}"`, state.ptag === t, t, n)).join('');
  return pageTools(
    menu('ptag', '特徵', state.ptag || '全部', choice('data-ptag=""', !state.ptag, '全部') + traits, !!state.ptag),
    menu('sort', '排序', SORTS[state.sort][0], Object.entries(SORTS).map(([k, [label]]) => choice(`data-sort="${k}"`, state.sort === k, label)).join('')),
    about('<p>片庫裡所有女優。5 人以上共演或 8 小時以上的合集不算在任何人底下。</p><p>特徵只取跟人有關的分類（身材、外型），而且要在片庫裡她的作品占 4 成以上才算。</p>' +
      (PHONE ? `<p>眼睛是外出模式：整個網站變成漫畫收藏，再按一次變回來。</p>${globalThis.outingAuto?.() ?? ''}` : ''))) +  // the computer has it in 設定
    (list.length ? longList('cards', list.map(a => () => actressCard(a))) : `<div class="empty">${D.actresses.length ? '沒有符合的女優' : '還沒有女優資料'}</div>`);
};

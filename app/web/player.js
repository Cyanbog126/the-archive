// 播放器: the picture first. player.css puts what stands around it under the picture (upright), on the black edge
// beside it (on its side) or in one line above it (laptop); on these two, what he needs rarely is in a panel over the picture.
const PLAYER_SPEEDS = ['0.75', '1', '1.25', '1.5', '2'];
let playerSpeed = '1';
try { const stored = localStorage.getItem('shelf-player-speed'); if (PLAYER_SPEEDS.includes(stored)) playerSpeed = stored; } catch (e) {}
const PLAYER_TRACKS = [['zh', 'zh-Hant', '中文', 'subs'], ['ja', 'ja', '日文', 'jasubs']], PLAYER_NO_SUB = ['off', '', '關閉'];

const playerTitle = (code, t) => `<div class="player-title"><b>${esc(code)}</b><span${t.title_zh ? '' : ' lang="ja"'}>${esc(t.title_zh || t.title || '')}</span></div>`;  // 外出模式 leaves the code
const playerOption = (value, text) => `<option value="${esc(value)}">${esc(text)}</option>`;
// What is chosen, in words; the choice of the system lies over them, unseen
const playerPick = (key, label, options = '') => `<label class="player-pick player-pick-${key}"><span>${label}</span><b data-player-now="${key}"></b>` +
  `<select class="player-action" data-player-${key} aria-label="${label}">${options}</select></label>`;
function playerHtml(code, t, media, row = {}) {
  const parts = media.length > 1 ? playerPick('part', '影片分段', media.map((_, i) => playerOption(i + 1, `第 ${row.parts?.[i] || i + 1} 段`)).join('')) : '';
  return `${playerTitle(code, row.missing ? { title_zh: missingParts(row) + '，請核對分段' } : t)}
    <button class="player-close" type="button" aria-label="關閉播放">✕</button>
    <div class="player-picture"><video controls playsinline preload="metadata"></video>
      <div class="player-note">${playerResumeHtml()}<div class="player-next" hidden><span role="status"></span><button class="player-action" type="button" data-player-next>現在播</button><button class="player-action" type="button" data-player-stay>取消</button></div><p class="player-loading" role="status" hidden></p></div></div>
    <div class="player-bar">${parts}${playerPick('sub', '字幕')}${playerPick('speed', '速度', PLAYER_SPEEDS.map(s => playerOption(s, `${s}×`)).join(''))}
      <button class="player-action player-toggle" type="button" aria-expanded="false" aria-controls="player-more">更多</button></div>
    <section class="player-more" id="player-more" aria-label="評分和標記">${playerWatchHtml()}</section>`;
}
function showPlayerPick(box, key, value, text) {
  box.querySelector(`[data-player-${key}]`).value = value;
  box.querySelector(`[data-player-now="${key}"]`).textContent = text;
}
function showPlayerMore(box, open) {
  box.classList.toggle('player-open', open);
  box.querySelector('.player-toggle').setAttribute('aria-expanded', String(open));
}
function closePlayerMore() {  // false when there was nothing to close: upright it is no panel, and its button is not on the page
  const box = document.querySelector('.player'), toggle = box?.querySelector('.player-toggle');
  if (toggle?.getAttribute?.('aria-expanded') !== 'true' || !toggle.getClientRects().length) return false;
  showPlayerMore(box, false);
  toggle.focus();
  return true;
}

// --- one title: p = { box, v, code, media: one entry for each part, part: from 1, sub: what he chose } ---
const playerSub = ({ media, part, sub }) => sub === 'off' || media[part - 1][sub] ? sub : media[part - 1].zh ? 'zh' : 'off';
function showPlayerSub({ box, v }) {  // what is on, also when he chose it in the menu of the video itself
  const on = Array.from(v.textTracks).find(t => t.mode === 'showing')?.language;
  const [key, , label] = PLAYER_TRACKS.find(([, lang]) => lang === on) || PLAYER_NO_SUB;
  showPlayerPick(box, 'sub', key, label);
}
function applyPlayerSub(p) {
  const lang = PLAYER_TRACKS.find(([k]) => k === playerSub(p))?.[1];
  for (const track of Array.from(p.v.textTracks)) track.mode = track.language === lang ? 'showing' : 'disabled';
  showPlayerSub(p);
}
function applyPlayerSpeed({ box, v }) {
  v.defaultPlaybackRate = v.playbackRate = Number(playerSpeed);
  showPlayerPick(box, 'speed', playerSpeed, `${playerSpeed}×`);
}
function loadPlayerPart(p, opening = false) {
  const { box, v, media, part } = p, many = media.length > 1, path = `${encodeURIComponent(p.code)}/${part}`;
  playerSource?.abort();
  playerSource = new AbortController();
  const { signal } = playerSource, tracks = PLAYER_TRACKS.filter(([k]) => media[part - 1][k]);
  const file = media[part - 1], status = box.querySelector('.player-loading');
  const label = `第 ${p.parts?.[part - 1] || part} 段`;
  if (many) showPlayerPick(box, 'part', String(part), label);
  if (file.error) {
    v.dataset.unavailable = '1';
    v.pause(); v.removeAttribute('src'); v.replaceChildren(); v.load();
    box.querySelector('.player-pick-sub').hidden = true;
    status.textContent = `${label}：${file.error}`; status.hidden = false;
    return;
  }
  delete v.dataset.unavailable;
  status.hidden = true;
  delete v.dataset.blocked;
  box.querySelector('.player-pick-sub').hidden = !tracks.length;
  box.querySelector('[data-player-sub]').innerHTML = [...tracks, PLAYER_NO_SUB].map(([k, , label]) => playerOption(k, label)).join('');
  v.innerHTML = tracks.map(([k, lang, label, folder]) =>
    `<track kind="subtitles" srclang="${esc(lang)}" label="${esc(label)}" src="/${esc(folder)}/${esc(path)}.vtt"${k === playerSub(p) ? ' default' : ''}>`).join('');
  const start = opening && file.stream && resumeAt(p.code, part, media.length, file.seconds);
  v.src = file.stream ? `/stream/${path}/${p.viewer}/list.m3u8${start ? '?start=' + start : ''}` : `/video/${path}.mp4`;
  v.load();
  const hideLoading = watchPlayerLoading(v, status, signal);
  applyPlayerSpeed(p); applyPlayerSub(p);
  v.play().catch(err => {
    if (signal.aborted || err?.name === 'AbortError') return;
    hideLoading();
    v.dataset.blocked = '1';  // the native controls still start it
  });
}
function switchPlayerPart(p, n) {
  if (!Number.isInteger(n) || n < 1 || n > p.media.length || n === p.part) return false;
  watchPlayer?.saveProgress(); watchPlayer?.resetPart();
  p.part = n;
  loadPlayerPart(p);
  return true;
}
// At the end of a part: the next one starts by itself unless he does something first; then the line stays, for him to press
const PLAYER_NEXT_S = 5;
function offerNextPart(p) {
  const { box, v, part, media } = p, next = part + 1;
  if (next > media.length || !playerSource) return;
  const line = box.querySelector('.player-next'), text = line.querySelector('span'), stay = line.querySelector('[data-player-stay]');
  const name = `第 ${p.parts?.[next - 1] || next} 段`, over = new AbortController(), { signal } = over;
  let left = PLAYER_NEXT_S, timer = null;
  const wait = () => { clearInterval(timer); timer = null; stay.hidden = true; text.textContent = `接下來是${name}`; };
  const end = () => { clearInterval(timer); over.abort(); line.hidden = true; };
  playerSource.signal.addEventListener('abort', end, { signal });  // another part, or closed
  for (const type of ['play', 'seeking']) v.addEventListener(type, end, { signal });
  for (const type of ['pointerdown', 'keydown']) box.addEventListener(type, () => { if (timer != null) wait(); }, { signal, capture: true });
  line.querySelector('[data-player-next]').addEventListener('click', () => switchPlayerPart(p, next), { signal });
  stay.addEventListener('click', wait, { signal });
  stay.hidden = false; line.hidden = false;
  const say = () => { text.textContent = `${left} 秒後播${name}`; };
  timer = setInterval(() => { if (--left > 0) say(); else switchPlayerPart(p, next); }, 1000);
  say();
  if (!box.querySelector('.player-issue').hidden) wait();  // he is writing a note about this part
}
function listenToPlayer(p) {
  const { box, v } = p, chosen = (key, act) => { const el = box.querySelector(`[data-player-${key}]`); el.addEventListener('change', () => act(el.value)); };
  box.querySelector('.player-close').addEventListener('click', () => closePlayer());
  const more = box.querySelector('.player-toggle');
  more.addEventListener('click', () => showPlayerMore(box, more.getAttribute('aria-expanded') !== 'true'));
  if (p.media.length > 1) chosen('part', n => switchPlayerPart(p, Number(n)));
  chosen('sub', key => { p.sub = key; applyPlayerSub(p); });
  chosen('speed', speed => {
    if (PLAYER_SPEEDS.includes(speed)) playerSpeed = speed;
    applyPlayerSpeed(p);
    try { localStorage.setItem('shelf-player-speed', playerSpeed); } catch (e) {}
  });
  v.addEventListener('ratechange', () => showPlayerPick(box, 'speed', String(v.playbackRate), `${v.playbackRate}×`));  // also when he chose it in the menu of the video itself, which has others too
  v.addEventListener('play', () => { delete v.dataset.blocked; });
  v.addEventListener('error', () => alertBox('播不了：檔案可能搬走了、不完整，或是瀏覽器不支援它的格式。' + (SERVER ? '可以換一個瀏覽器試試' : PHONE ? '可以到電腦上用別的播放器打開' : '可以打開資料夾，改用電腦上的播放器')));
  v.addEventListener('loadedmetadata', () => {
    applyPlayerSpeed(p); applyPlayerSub(p);
    if (v.videoWidth > 0 && v.videoHeight > 0) box.style.setProperty('--shape', `${v.videoWidth} / ${v.videoHeight}`);
  });
}
// Whoever drags the bar of the browser itself, or presses one of its buttons, leaves the keyboard there, and it tells the page of no key any more:
// Chrome and Edge then jump by a hundredth of the film, or do nothing at all. So once the mouse has done something, the picture gets the keyboard back
// (main.js: PLAYER_KEYS). Its menu does nothing before a choice and stays open. Whoever got there with Tab stays where he is.
function keepPlayerKeys(box, v) {
  let mouse = false;
  const back = () => { if (mouse && document.activeElement === v) { v.blur(); v.focus({ preventScroll: true }); } };
  box.addEventListener('pointermove', e => { mouse = e.pointerType === 'mouse'; }, true);
  box.addEventListener('keydown', e => { if (e.key === 'Tab') mouse = false; }, true);
  box.addEventListener('fullscreenchange', back);
  for (const did of ['play', 'pause', 'seeked', 'volumechange', 'ratechange']) v.addEventListener(did, back);
}
function openPlayer(code, media) {
  if (document.querySelector('.player')) closePlayer({ popHistory: false });  // the next one takes over its entry
  else { keepPlace(); const { place, ...under } = history.state || {}; pushOverlayState({ ...under, player: true }); }  // the button 返回 of a phone closes the film, not the site
  const r = (D.library || []).find(x => x.code === code) || { code };
  const box = document.createElement('div');
  box.className = 'player'; box.dataset.code = code; box.tabIndex = -1;
  box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', code + ' 播放');
  box.innerHTML = playerHtml(code, libTitle(r), media, r);
  const v = box.querySelector('video'), part = partToPlay(code, media.length);
  const p = { box, v, code, media, parts: r.parts, part, sub: 'zh', viewer: Math.floor(Math.random() * 2 ** 32).toString(16).padStart(8, '0') };
  listenToPlayer(p);
  keepPlayerKeys(box, v);
  watchPlayer = setupPlayerWatch(box, v, code, () => p.part, media.length, n => switchPlayerPart(p, n));
  v.addEventListener('ended', () => offerNextPart(p));
  document.body.append(box); document.body.style.overflow = 'hidden';
  box.focus();  // not ✕: space would close it again
  loadPlayerPart(p, true);
  v.textTracks.addEventListener('change', () => showPlayerSub(p));
}
function closePlayer({ popHistory = true } = {}) {
  const box = document.querySelector('.player'); if (!box) return;
  playerSource?.abort(); playerSource = null;
  const v = box.querySelector('video');
  watchPlayer?.saveProgress(); watchPlayer?.dispose(); watchPlayer = null;
  v.pause(); v.removeAttribute('src'); v.replaceChildren(); v.load();  // stops the stream, so the computer may sleep
  box.remove();
  syncBodyScroll();
  // the keyboard goes on at the button he pressed: on the page of the title, which comes last, or on the card
  const buttons = [...document.querySelectorAll('[data-play-lib]')].filter(b => b.dataset.playLib === box.dataset?.code && b.getClientRects().length);
  buttons.at(-1)?.focus({ preventScroll: true });
  if (popHistory && history.state?.player) unwindOverlayHistory(1);
  loadWatch();
}

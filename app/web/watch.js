let WATCH = Object.create(null), watchLoading = null, watchPending = Promise.resolve(), watchPlayer = null;
const watchNews = new Set();  // titles whose record has changed since they were drawn
const watchChanged = (a, b) => [...new Set([...Object.keys(a), ...Object.keys(b)])].filter(code => JSON.stringify(a[code]) !== JSON.stringify(b[code]));
// Without news nothing is drawn again: he comes back to the page as he left it
function showWatchNews() {
  if (!watchNews.size) return;
  const codes = new Set(watchNews);
  watchNews.clear();
  if (detailShows(codes)) refreshDetail();
  if (state.tab === 'analysis') render();
  else if (state.tab === 'library') libShowSeen(codes);
}
// Every save waits for the one before it, and ▶ for all of them: a request that never gets its answer (another network, a page
// that Safari kept aside) must not hold them up for ever
const WATCH_LIMIT_MS = 15000;
async function askWatch(options) {  // -> [response, what is in it or null]
  const stop = new AbortController(), limit = setTimeout(() => stop.abort(), WATCH_LIMIT_MS);
  try {
    const r = await fetch('/api/watch', { ...options, signal: stop.signal });
    return [r, await r.json().catch(() => null)];
  } finally { clearTimeout(limit); }
}
function loadWatch() {
  const pending = watchPending;
  const read = pending.then(async () => {
    const [r, data] = await askWatch({ cache: 'no-store' });
    if (!r.ok) return;
    if (!data || typeof data !== 'object' || Array.isArray(data)) return;
    if (watchLoading !== read || watchPending !== pending) return;  // a newer refresh or local write wins
    watchChanged(WATCH, data).forEach(code => watchNews.add(code));
    WATCH = data;
    watchPlayer?.show();
    if (!playPoll) showWatchNews();  // else the button he has just pressed would lose its text; the news waits
  }).catch(() => {});
  watchLoading = read;
  return read;
}
// What the server has of a title now. What he has pressed on its page since then stays in sight until its own answer comes (detail.js)
const detailWatchPending = Object.create(null);  // `code:action` -> { seq, value, saved: what the server has, for when none of his presses arrives }
function keepWatch(code, entry) {
  WATCH[code] = entry; watchNews.add(code);
  for (const what of ['rating', 'watched']) {
    const wait = detailWatchPending[`${code}:${what}`];
    if (wait) { wait.saved = entry[what]; WATCH[code] = { ...WATCH[code], [what]: wait.value }; }
  }
}
function saveWatch(code, action, fields) {
  // Keep pause, close and manual toggles in the same order the player sent them.
  watchPending = watchPending.then(async () => {
    const [r, j] = await askWatch({ method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json', 'X-Shelf': '1' },
      body: JSON.stringify({ code, action, ...fields }) });
    if (r.ok && j?.ok) { keepWatch(code, j.entry); return j; }
    return { ...(j && typeof j === 'object' ? j : {}), ok: false };
  }).catch(() => null);
  return watchPending;
}
function watchTime(t) {
  const s = Math.floor(t);
  return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
}
const watchStars = [1, 2, 3, 4, 5];
// On the picture for ten seconds, instead of a line that pushes it down
const playerResumeHtml = () => '<div class="player-resume" hidden><span></span><button class="player-action" type="button" data-player-restart>從頭</button></div>';
function playerWatchHtml() {
  const star = n => `<button class="player-action player-star" type="button" data-player-rating="${esc(n)}" aria-label="${esc(n)} 星" aria-pressed="false">☆</button>`;
  return `<div class="player-rate"><div class="player-stars" role="group" aria-label="評分">${watchStars.map(star).join('')}</div>
      <button class="player-action" type="button" data-player-watched aria-pressed="false">標為看過</button></div>
    <div class="player-keep" role="group" aria-label="記下現在的時間"><span>記下 <time data-player-at>00:00</time></span>
      <button class="player-action" type="button" data-player-highlight disabled>精華</button>
      <button class="player-action" type="button" data-player-issue disabled>有問題</button></div>
    <form class="player-issue" hidden><input aria-label="問題備註" placeholder="哪裡有問題（選填）" maxlength="100">
      <button class="player-action" type="submit">儲存</button><button class="player-action" type="button" data-player-cancel>取消</button></form>
    <div class="player-marks" role="region" aria-label="時間標記" hidden></div>
    <p class="player-watch-status" role="status"></p>`;
}
function playerMarksHtml(marks, parts) {
  return [...marks].sort((a, b) => (a.part || 1) - (b.part || 1) || a.t - b.t).map(m => `<div class="player-mark">
    <button class="player-action player-mark-time" type="button" data-player-time="${esc(m.t)}" data-mark-part="${esc(m.part || '')}"${!parts || m.part > parts ? ' disabled' : ''}>${m.part ? `第 ${esc(m.part)} 段 · ` : parts > 1 ? '段別未記錄 · ' : ''}${esc(watchTime(m.t))}</button>
    <span class="player-mark-note">${esc(m.kind === 'issue' ? '有問題' : '精華')}${m.note ? ' · ' + esc(m.note) : ''}</span>
    <button class="player-action" type="button" data-player-unmark="${esc(m.id)}" aria-label="移除 ${esc(watchTime(m.t))} 的標記">✕</button></div>`).join('');
}
// The part ▶ begins with: where he was, behind a part he saw to its end the next one, and after the whole film the first
const PART_OVER_S = 5;
function partToPlay(code, parts) {
  const { part, pos = 0, dur = 0 } = WATCH[code] || {};
  if (!Number.isInteger(part) || part < 1 || part > parts) return 1;
  if (part === parts) return dur > 0 && pos >= Math.max(dur - 60, dur * .9) ? 1 : part;
  return dur > PART_OVER_S && pos >= dur - PART_OVER_S ? part + 1 : part;
}
function resumeAt(code, current, parts, seconds) {
  const { pos, dur, part = 1 } = WATCH[code] || {};
  // The legacy URL used the largest file, which may have been a later part.
  if (current !== part || (parts > 1 && !(Math.abs(dur - seconds) < 1))) return 0;
  const end = part < parts ? dur - PART_OVER_S : parts > 1 ? Math.max(dur - 60, dur * .9) : dur - 60;
  return Number.isFinite(pos) && pos >= 30 && pos < end && pos < seconds ? pos : 0;
}
function setupPlayerWatch(box, v, code, partNumber, parts, switchPart) {
  const multipart = parts > 1;
  const resume = box.querySelector('.player-resume'), form = box.querySelector('.player-issue'), input = form.querySelector('input');
  const list = box.querySelector('.player-marks'), watched = box.querySelector('[data-player-watched]'), stars = box.querySelectorAll('[data-player-rating]');
  const highlight = box.querySelector('[data-player-highlight]'), issue = box.querySelector('[data-player-issue]');
  const status = box.querySelector('.player-watch-status'), at = box.querySelector('[data-player-at]');
  let resumeTimer, progressTimer, issueAt, pendingSeek, lastProgress, busy = false, renderedMarks;
  const timeReady = () => !v.dataset.unavailable && v.readyState >= 1 && Number.isFinite(v.currentTime) && v.currentTime >= 0 && v.currentTime <= 86400;
  const hideResume = () => { clearTimeout(resumeTimer); resume.hidden = true; };
  const showAt = () => {  // the moment that would be kept; while he writes, the one he means
    const text = watchTime(issueAt ?? (timeReady() ? v.currentTime : 0));
    if (at.textContent !== text) at.textContent = text;
  };
  const endIssue = () => { form.hidden = true; issueAt = null; showAt(); };
  const hideIssue = () => { endIssue(); issue.focus(); };
  const showWatched = () => {
    const on = WATCH[code]?.watched;
    watched.textContent = on ? '✓ 看過' : '標為看過';
    watched.title = on ? '標為未看' : '標為看過';
    watched.setAttribute('aria-pressed', String(!!on));
  };
  const show = () => {
    showWatched();
    const { rating = 0, marks = [] } = WATCH[code] || {};
    stars.forEach((b, i) => {
      const n = i + 1, filled = n <= rating;
      b.textContent = filled ? '★' : '☆'; b.classList.toggle('player-star-on', filled);
      b.setAttribute('aria-pressed', String(n === rating));
    });
    const html = playerMarksHtml(marks, parts);
    if (html !== renderedMarks) { list.innerHTML = renderedMarks = html; list.hidden = !html; }
  };
  const send = async (action, fields) => {
    if (busy) return;
    busy = true;
    status.textContent = '';
    const j = await saveWatch(code, action, fields);
    busy = false;
    if (j?.ok) show();
    else status.textContent = j?.error === 'too many marks' ? '這部片的標記已滿 200 筆' : '這次沒存成功，請再試一次';
  };
  const saveProgress = () => {
    const pos = v.currentTime, dur = v.duration;
    if (!parts || !timeReady() || pos < 5 || !Number.isFinite(dur) || dur < 0 || dur > 86400) return;
    const sample = `${partNumber()}/${pos}/${dur}`;
    if (sample === lastProgress) return;  // pause, ended and close can report the same position
    lastProgress = sample;
    saveWatch(code, multipart ? 'part-progress' : 'progress', multipart ? { pos, dur, part: partNumber(), parts } : { pos, dur, parts: 1 }).then(j => {
      if (j?.ok) showWatched();
      else if (lastProgress === sample) lastProgress = null;
    });
  };
  const loaded = () => {
    if (!parts) {
      status.textContent = '讀不到影片分段，這次播放無法儲存進度或時間標記';
      alertBox(status.textContent);  // the panel with that line may be closed
      return;
    }
    highlight.disabled = issue.disabled = false;
    if (pendingSeek != null) {
      v.currentTime = Math.min(pendingSeek, v.duration);
      pendingSeek = null;
      return;
    }
    const part = partNumber(), pos = resumeAt(code, part, parts, v.duration);
    if (pos) {
      const { dur } = WATCH[code];
      v.currentTime = pos;
      if (v.duration === dur) lastProgress = `${part}/${pos}/${dur}`;  // the restored position was already saved
      resume.querySelector('span').textContent = `從 ${watchTime(pos)} 接著播`;
      resume.hidden = false;
      resumeTimer = setTimeout(hideResume, 10000);
    }
  };
  box.addEventListener('click', e => {
    const b = e.target.closest('.player-action'); if (!b) return;
    const d = b.dataset;
    if ('playerRestart' in d || 'playerTime' in d) {
      const target = Number(d.markPart || partNumber());
      const time = Number(d.playerTime ?? 0);
      if (target !== partNumber()) {
        if (switchPart(target)) pendingSeek = time;
      } else if (v.readyState >= 1) { v.currentTime = Math.min(time, v.duration); hideResume(); }
    } else if ('playerRating' in d) {
      const n = Number(d.playerRating); send('rating', { value: WATCH[code]?.rating === n ? 0 : n });
    } else if ('playerWatched' in d && !busy) {
      const value = !WATCH[code]?.watched;
      saveProgress();  // commit this position before explicitly overriding auto-watched
      send('watched', { value });
    } else if ('playerHighlight' in d && timeReady()) send(multipart ? 'part-mark' : 'mark', { t: issueAt ?? v.currentTime, kind: 'highlight', ...(multipart ? {part: partNumber()} : {}) });
    else if ('playerIssue' in d && timeReady()) { issueAt = v.currentTime; showAt(); input.value = ''; form.hidden = false; input.focus(); }
    else if ('playerCancel' in d) hideIssue();
    else if ('playerUnmark' in d) send('unmark', { id: d.playerUnmark });
  });
  form.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    e.stopPropagation();
    if (!e.isComposing) { e.preventDefault(); hideIssue(); }
  });
  form.addEventListener('submit', e => {
    e.preventDefault(); if (busy) return;
    send(multipart ? 'part-mark' : 'mark', { t: issueAt, kind: 'issue', note: input.value, ...(multipart ? {part: partNumber()} : {}) }); hideIssue();
  });
  v.addEventListener('loadedmetadata', loaded);
  for (const type of ['loadedmetadata', 'timeupdate']) v.addEventListener(type, showAt);
  const stopTimer = () => { clearInterval(progressTimer); progressTimer = null; };
  const startTimer = () => { if (parts && progressTimer == null) progressTimer = setInterval(saveProgress, 15000); };
  const stopAndSave = () => { stopTimer(); saveProgress(); };
  v.addEventListener('playing', startTimer);
  v.addEventListener('pause', stopAndSave);
  v.addEventListener('ended', stopAndSave);
  show();
  return { show, saveProgress, resetPart() {
    pendingSeek = null; lastProgress = null; stopTimer(); hideResume(); endIssue(); highlight.disabled = issue.disabled = true;
  }, dispose() {
    stopTimer(); hideResume();
    v.removeEventListener('playing', startTimer); v.removeEventListener('loadedmetadata', loaded); v.removeEventListener('loadedmetadata', showAt); v.removeEventListener('timeupdate', showAt);
    v.removeEventListener('pause', stopAndSave); v.removeEventListener('ended', stopAndSave);
  } };
}

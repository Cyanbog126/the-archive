// The groups of the shelf and of the list at the side: one per actress, FC2 and compilations as groups of their own, titles nobody is named for last.
const LIB_FC2 = '#fc2', LIB_COMP = '#comp', LIB_NONE = '#none';  // no valid names of actresses
function libGroups(code) {
  if (isFc2(code)) return [LIB_FC2];
  if (D.library_meta?.[code]) return [LIB_COMP];
  const names = (byCode[code]?.actresses || []).map(herGroup).filter(Boolean);
  return names.length ? names : [LIB_NONE];
}
// A browser plays MP4. Anything else opens in the player installed on the computer
const PLAYS = /\.(mp4|m4v)$/i;
// An MKV on a phone: the computer sends it in pieces when it has FFmpeg (stream.py)
const STREAMS = /\.mkv$/i, MKV_ON = 'shelf-mkv';
let mkvOn = false;
try { mkvOn = !!localStorage.getItem(MKV_ON); } catch (e) {}
function setMkvOn(on) {
  if (on === mkvOn) return;
  mkvOn = on;
  try { if (on) localStorage.setItem(MKV_ON, '1'); else localStorage.removeItem(MKV_ON); } catch (e) {}
  if ((PHONE || HLS) && (D.library || []).some(r => STREAMS.test(r.file))) { render(window.scrollY); if (detailState.open) refreshDetail(); }  // other buttons
}
const HLS = SERVER && !!document.createElement('video').canPlayType?.('application/vnd.apple.mpegurl');  // not every browser of a computer takes a film in pieces
const fileKind = name => String(name || '').split('.').pop().toUpperCase();
function playButton(r, cls) {
  if (PLAYS.test(r.file) || (PHONE || HLS) && mkvOn && STREAMS.test(r.file)) return `<button class="${cls}" type="button" data-play-lib="${esc(r.code)}" title="在瀏覽器播放">▶︎ 播放</button>`;
  const kind = fileKind(r.file);
  return PHONE || SERVER ? `<span class="note">${esc(kind)}，${PHONE ? '手機' : '瀏覽器'}播不了</span>` : `<button class="${cls}" type="button" data-open-lib="${esc(r.code)}" data-open-file="1" title="瀏覽器播不了 ${esc(kind)}，改用電腦上的播放器打開">▶︎ 用播放器開</button>`;
}
const folderButton = (r, cls) => PHONE || SERVER ? '' : `<button class="${cls}" type="button" data-open-lib="${esc(r.code)}" title="${esc(r.folder)}">打開資料夾</button>`;
const OPEN_AGAIN_MS = 3000;
async function openOnComputer(btn) {
  btn.disabled = true;
  await send('/api/open', { code: btn.dataset.openLib || btn.dataset.copyOf, file: !!btn.dataset.openFile, copy: btn.dataset.copy || '' });
  setTimeout(() => { btn.disabled = false; }, OPEN_AGAIN_MS);
}
const PLAY_SLOW_MS = 4000;
let playPoll = null;  // the film he waits for
function cancelPlayPoll() {
  if (!playPoll) return;
  const p = playPoll; playPoll = null;
  p.abort.abort();
  p.giveBack();  // now: the next one reads what stands on the buttons
}
async function playLibrary(btn) {
  cancelPlayPoll();
  const code = btn.dataset.playLib, used = new Map();  // its buttons -> what stood on them
  const say = text => {  // the page may have been drawn again meanwhile, with a new button for the same title
    for (const b of new Set([btn, ...document.querySelectorAll(`[data-play-lib="${code}"]`)])) {
      if (!used.has(b)) used.set(b, disguise.said(b));
      b.textContent = text; b.disabled = true;
    }
  };
  const poll = playPoll = { abort: new AbortController(), tab: state.tab, giveBack: () => { for (const [b, label] of used) { b.textContent = label; b.disabled = false; } used.clear(); } };
  say('準備播放…');
  const slow = setTimeout(() => { if (playPoll === poll) say('等硬碟醒來…'); }, PLAY_SLOW_MS);
  const ready = await send('/api/play', { code }, { signal: poll.abort.signal });
  clearTimeout(slow);
  if (playPoll !== poll) return;
  if (ready) await watchLoading;  // the first or a later refresh may still be reading the resume point
  if (playPoll !== poll) return;
  playPoll = null;
  poll.giveBack();
  if (ready) openPlayer(code, ready.parts);
  showWatchNews();  // what came in meanwhile
}
let playerSource = null;
function watchPlayerLoading(v, status, signal) {
  let hasPlayed = false, timer;
  const hide = () => { clearTimeout(timer); status.hidden = true; };
  const show = () => {
    if (!status.hidden || v.dataset.blocked || v.error) return;
    status.textContent = '載入中…'; status.hidden = false;
    timer = setTimeout(() => { status.textContent = '載入中…（硬碟可能剛醒，最多要等幾十秒）'; }, 5000);
  };
  const showIfStarved = () => {
    // A stalled download can still play from buffered frames (HAVE_FUTURE_DATA = 3). An ended video only waits for
    // its pause event: a stall reported after 'ended' must not bring the note back.
    if (!v.paused && !v.ended && v.readyState < 3) show();
  };
  v.addEventListener('waiting', showIfStarved, { signal });
  v.addEventListener('stalled', showIfStarved, { signal });
  v.addEventListener('playing', () => { hasPlayed = true; hide(); }, { signal });
  v.addEventListener('canplay', () => { if (hasPlayed) hide(); }, { signal });
  v.addEventListener('timeupdate', () => { if (!v.paused && v.readyState >= 3) hide(); }, { signal });
  v.addEventListener('pause', () => { if (v.paused) hide(); }, { signal });
  v.addEventListener('play', () => { if (!hasPlayed) show(); }, { signal });
  v.addEventListener('error', hide, { signal });
  v.addEventListener('ended', hide, { signal });  // the end of the video, even if its pause event comes late
  signal.addEventListener('abort', hide, { once: true });
  show();
  return hide;
}

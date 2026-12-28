/* 外出模式. While it is on, disguise.js puts the words and pictures of a comic collection over the
   page and outing.css hides the rest, so the page never goes blank. Only a video has to stay a picture while he watches it: when he
   leaves (the window loses focus, the tab is hidden, the page goes away) it stops, and a block covers it until he clicks it. The
   click that brings the window to the front does not count: Chrome on the Mac hands that click to the page.
   Apart from the main script, so an error there cannot pin the block. */
(() => {
  const KEY = 'shelf-outing', AUTO = 'shelf-outing-auto', REFOCUS_MS = 600, root = document.documentElement;
  let focusAt = -Infinity, downUnfocused = false, gone = false, closing = false, stopped = [];  // stopped: what goes on after the click
  const isOn = () => root.classList.contains('outing'), isCovered = () => root.classList.contains('covered');
  const kept = key => { try { return localStorage.getItem(key) === '1'; } catch (e) { return false; } };
  const keep = (key, on) => { try { if (on) localStorage.setItem(key, '1'); else localStorage.removeItem(key); } catch (e) {} };
  let auto = kept(AUTO);  // also here: a browser that keeps nothing for this page still has to switch
  const stop = m => {
    if (!m.paused) stopped.push(m);
    m.pause();
    try { if (m.webkitDisplayingFullscreen) m.webkitExitFullscreen(); } catch (e) {}  // iPhone fullscreen player
    try { if (m.webkitPresentationMode === 'picture-in-picture') m.webkitSetPresentationMode('inline'); } catch (e) {}
  };
  const cover = () => {
    const media = [...document.querySelectorAll('video, audio')];
    if (!isOn() || isCovered() || !media.length) return;
    root.classList.add('covered');
    document.activeElement?.blur?.();
    media.forEach(stop);
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => {});
  };
  const uncover = goOn => {
    root.classList.remove('covered');
    if (goOn) stopped.forEach(m => m.play()?.catch?.(() => {}));
    stopped = [];
  };
  // Seen is not in use: a window can come into view (another desktop space), and a right click reaches one that stays behind another
  // app. Phones have no windows.
  const windows = () => matchMedia('(hover: hover)').matches;
  const inUse = () => !document.hidden && (document.hasFocus() || !windows());
  // Whoever chose 離開時自動切換 finds the comics each time the page was out of use, until the button is pressed. Loading the page again is not leaving it:
  // the browser says pagehide first, and then that the page is hidden.
  const leave = () => {
    gone = true;
    if (auto && !isOn() && !closing && (document.hidden || windows())) { keep(KEY, true); apply(true, true); }
    cover();
  };
  const back = () => { if (inUse()) gone = false; };
  const showButton = () => {
    const b = document.getElementById('outing-btn');
    if (!b) return;
    b.textContent = '外出';  // for screen readers; the button shows an icon only
    b.setAttribute('aria-pressed', String(isOn()));
  };
  const apply = (on, byItself = false) => {
    if (on) window.pauseEditor?.();
    root.classList.toggle('outing', on);  // first: the page that is drawn now knows of it
    if (on) window.leaveHiddenPage?.(byItself);  // nav.js
    if (on) disguise.on(); else { disguise.off(); uncover(false); window.resumeEditor?.(); window.returnToPage?.(); window.spineNext?.(); }
    if (gone) cover();
    showButton();
  };
  if (kept(KEY)) { root.classList.add('outing'); disguise.on(); }
  window.addEventListener('blur', leave);
  window.addEventListener('pagehide', () => { closing = true; leave(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) leave(); else back(); });
  window.addEventListener('focus', () => { focusAt = performance.now(); gone = false; });
  window.addEventListener('pointerdown', () => { downUnfocused = !document.hasFocus(); back(); }, true);
  window.addEventListener('click', e => {
    if (isCovered()) {
      e.preventDefault(); e.stopImmediatePropagation();
      if (!downUnfocused && performance.now() - focusAt >= REFOCUS_MS) uncover(true);
      downUnfocused = false;
      return;
    }
    if (isOn() && e.target.closest?.('a[target="_blank"]')) { e.preventDefault(); return; }  // the keyboard still gets to a link
    if (!e.target.closest?.('#outing-btn')) return;
    const on = !isOn();
    keep(KEY, on);
    apply(on);
  }, true);
  window.addEventListener('keydown', e => {
    if (!isCovered()) return;
    if (e.key === 'Escape') { uncover(false); e.uncovered = true; return; }  // the page closes the player with the same key, whatever panel is open
    e.stopImmediatePropagation();
    // no key may act behind the block: Tab moved the focus there, typing filled the search box.
    // Browser shortcuts and F-keys still work.
    if (e.metaKey || e.ctrlKey || e.altKey || /^F\d{1,2}$/.test(e.key)) return;
    e.preventDefault();
    if (!e.repeat && (e.key === 'Enter' || e.key === ' ')) uncover(true);
  }, true);
  window.addEventListener('popstate', () => { if (isCovered()) uncover(false); });  // 返回 closes the player in the same moment (overlays.js)
  window.addEventListener('storage', e => {  // another tab; one that nobody looks at stays a comic collection when he turns it off there
    if (e.key === KEY) { const on = e.newValue === '1' || (auto && !inUse()); if (on !== isOn()) apply(on, on); }
    if (e.key === AUTO) showAuto(e.newValue === '1');
  });
  // Chosen at the computer and kept there for every device (nav.js). Here is only the copy for the moment the page is left.
  const showAuto = on => { auto = on; document.querySelectorAll('[data-outing-auto]').forEach(box => { box.checked = on; }); };
  window.keepOutingAuto = on => { keep(AUTO, on); showAuto(on); };
  document.addEventListener('change', e => { if (e.target.closest?.('[data-outing-auto]')) { window.keepOutingAuto(e.target.checked); window.saveOutingAuto?.(e.target.checked); } });
  window.outingAuto = () => `<label class="outing-auto"><input type="checkbox" data-outing-auto${auto ? ' checked' : ''}><span><b>離開時自動切換</b><small>切到別的分頁、視窗或程式，馬上變成漫畫。回來按眼睛才會變回來，再離開又會變。手機也會跟著。</small></span></label>`;
  window.addEventListener('pageshow', e => {  // back from the back-forward cache, which gets no storage events
    closing = false;
    back();
    if (!e.persisted) return;
    try { showAuto(localStorage.getItem(AUTO) === '1'); } catch (err) {}  // chosen in another tab meanwhile
    apply(kept(KEY));
  });
  // A video that opens or starts after he left (a slow disk; media keys) is covered at once. Safari may refuse to play it,
  // but would still show its first picture.
  for (const type of ['loadedmetadata', 'play']) window.addEventListener(type, e => { if (gone) cover(); if (isCovered()) stop(e.target); }, true);
  document.addEventListener('DOMContentLoaded', showButton);
})();

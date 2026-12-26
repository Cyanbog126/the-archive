/* 外出模式. While it is on, disguise.js puts the words and pictures of a comic collection over the
   page and outing.css hides the rest, so the page never goes blank. Only a video has to stay a picture while he watches it: when he
   leaves (the window loses focus, the tab is hidden, the page goes away) it stops, and a block covers it until he clicks it. The
   click that brings the window to the front does not count: Chrome on the Mac hands that click to the page.
   Apart from the main script, so an error there cannot pin the block. */
(() => {
  const KEY = 'shelf-outing', REFOCUS_MS = 600, root = document.documentElement;
  let focusAt = -Infinity, downUnfocused = false, gone = false, stopped = [];  // stopped: what goes on after the click
  const isOn = () => root.classList.contains('outing'), isCovered = () => root.classList.contains('covered');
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
  const inUse = () => !document.hidden && (document.hasFocus() || !matchMedia('(hover: hover)').matches);
  const leave = () => { gone = true; cover(); }, back = () => { if (inUse()) gone = false; };
  const showButton = () => {
    const b = document.getElementById('outing-btn');
    if (!b) return;
    b.textContent = '外出';  // for screen readers; the button shows an icon only
    b.setAttribute('aria-pressed', String(isOn()));
  };
  const apply = on => {
    if (on) window.pauseEditor?.();
    if (on) window.leaveHiddenPage?.();  // nav.js
    root.classList.toggle('outing', on);
    if (on) disguise.on(); else { disguise.off(); uncover(false); window.resumeEditor?.(); }
    if (gone) cover();
    showButton();
  };
  try { if (localStorage.getItem(KEY) === '1') { root.classList.add('outing'); disguise.on(); } } catch (e) {}
  window.addEventListener('blur', leave);
  window.addEventListener('pagehide', leave);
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
    try { if (on) localStorage.setItem(KEY, '1'); else localStorage.removeItem(KEY); } catch (err) {}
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
  window.addEventListener('storage', e => { if (e.key === KEY) apply(e.newValue === '1'); });  // another tab
  window.addEventListener('pageshow', e => {  // back from the back-forward cache, which gets no storage events
    back();
    if (e.persisted) try { apply(localStorage.getItem(KEY) === '1'); } catch (err) {}
  });
  // A video that opens or starts after he left (a slow disk; media keys) is covered at once. Safari may refuse to play it,
  // but would still show its first picture.
  for (const type of ['loadedmetadata', 'play']) window.addEventListener(type, e => { if (gone) cover(); if (isCovered()) stop(e.target); }, true);
  document.addEventListener('DOMContentLoaded', showButton);
})();

/* 外出模式, what stands on the page: it reads like a collection of comics and
   looks like one. It goes over the finished page and whatever is written into it later, before the browser paints, so a new page needs nothing
   of its own. The page itself keeps the real codes and names in its data attributes, so every button still does what it says.
   world.js knows what stands for whom, comic.js draws it, outing.css hides the rest. What it does not know it never lets through. */
const disguise = (() => {
  // Words of the site itself, the longest first wherever two fit
  const WORDS = {
    修改資料: '修改資料', 自己填: '自己填', 手動修改: '手動修改',
    女優: '角色', 演員: '角色', 番號: '編號', FANZA: '出版社', JavDB: '資料庫', 'r18.dev': '資料庫', FC2賣家: '自費作者', 'FC2 賣家': '自費作者', 賣家: '作者', FC2: '獨立刊物', '非 FC2': '一般刊物',
    片庫: '書櫃', 熱門片商: '熱門出版社', 片商: '出版社', 廠牌: '書系', 系列: '叢書', 導演: '作者', 標籤: '題材', 類型: '題材', 特徵: '能力', 發售日: '出版日', 發售: '出版', 發行: '出版', 總片長: '總閱讀時間', 片長: '閱讀時間', 影片: '漫畫', 片名: '書名', 熱門片: '熱門作品',
    '▶︎ 播放': '翻開', 播放: '閱讀', 看過: '讀過', 已看: '已讀', 未看: '未讀', 看到一半: '讀到一半', 觀看: '閱讀', 待看: '待讀', 想看: '想讀', 字幕: '版本', 外掛中字: '中文版', 內嵌中字: '中英對照', 外掛: '中文版', 內嵌: '中英對照', 沒有中字: '原文版', 無中字: '原文版', 中字: '中文',
    合集: '合訂本', 共演: '聯手', 同台演出: '同場登場', 出道作: '登場作', 新作: '新刊', 她的書架: '角色書架', 只看她: '只看這個角色', 她們: '他們', 她: '這個角色',
    單部: '單本', 短片: '短篇', 這部: '這本', 上一部: '上一本', 下一部: '下一本', 一部: '一本', 每部: '每本', 部作品: '本作品', 部數: '本數', 部有: '本有', 部評分: '本評分', 部樣本: '本樣本', 部尚未: '本尚未', 個檔案: '個版本', 檔案容量: '容量', 檔案與字幕: '版本',
    '準備播放…': '載入中…', '等硬碟醒來…': '載入中…', '載入中…（硬碟可能剛醒，最多要等幾十秒）': '載入中…', 不能播放: '打不開', 沒辦法播放: '打不開', 種子: '清單', 入庫: '上架', 未查到: '待補資料',
  };
  const MARKS = { FC2: '獨', 合集: '合' };  // in the small circles at the side
  // Where only a title or a headline stands: whatever it says, an invented one takes its place
  const TITLES = '.lib-title, .spine-title, .peek-text span, .detail-title, .detail-title-ja, .detail-sim-title, .her-title, .player-title span', NAME = '.brand, title', SHELF = '我的書櫃';
  const EMPTY = '.face, .lib-ph, .detail-sim-ph, .detail-cover-ph, .reading, .detail-act-sub';  // initials and codes behind a picture, other names
  const ATTRIBUTES = ['title', 'placeholder', 'aria-label'], SILENT = /^(SCRIPT|STYLE|TEXTAREA)$/, LATIN = /[A-Za-z0-9]/, KANA = /[ぁ-ゖァ-ヺ]/, EDGE = /[\s：:、·・｜|「」『』（）()，。,.＋+×✕✓#／/→]/;
  const CODE = /(?:\d{3})?[A-Z][A-Z0-9]{1,9}(?:-PPV)?-\d{2,8}(?!\d)/y, SIZE = /(\d[\d,]*(?:\.\d+)?) ?(TB|GB)(?![A-Za-z])/y;
  const TAGS = '.chip, .tag, .lib-tag-row span, .lib-tag, .lib-tag-ja, .lib-tag-tool > span, .ana-hname, .grow > div:not(.num)';  // where a number may be a tag
  let known = null, whole = null, numbers = null, memo = new Map();  // known: first character -> [[as it is written, what stands there instead, only as a word of its own], …], the longest first
  function index() {
    const { said, people, words: apart, numbers: tags } = world.pairs(), own = Object.entries(WORDS);
    numbers = tags;
    whole = new Map([...apart, ...people, ...said, ...own]);
    known = new Map();
    const all = [...said, ...people, ...[...apart].map(([from, now]) => [from, now, true])].map(([from, now, only]) => [from, now, only || [...from].length < 2]);  // one character is found in many words
    for (const entry of [...own, ...all].sort((a, b) => b[0].length - a[0].length)) { const c = entry[0][0]; if (!known.has(c)) known.set(c, []); known.get(c).push(entry); }
    memo = new Map();
  }
  // Rio is not in TRIO, Riot or RIO-123
  const inWord = (text, at) => LATIN.test(text[at] || '') && LATIN.test(text[at - 1] || '');
  const goesOn = (text, end) => LATIN.test(text[end - 1]) && /^-?[A-Za-z0-9]/.test(text.slice(end, end + 2));
  const alone = (text, at, end) => (!at || EDGE.test(text[at - 1])) && (end >= text.length || EDGE.test(text[end]));
  const smaller = (n, unit) => { const gb = Number(n.replace(/,/g, '')) * (unit === 'TB' ? 100 : .1); return gb && gb < 1 ? `${Math.round(gb * 1000)} MB` : `${Math.round(gb * 10) / 10} GB`; };  // a comic takes less room than a film
  function shaped(text, at) {  // a code that came later, a size, a count
    if (inWord(text, at)) return null;
    CODE.lastIndex = SIZE.lastIndex = at;
    const code = CODE.exec(text), size = !code && SIZE.exec(text);
    if (code) return [code[0], world.issue(code[0]).said];
    if (size) return [size[0], smaller(size[1], size[2])];
    if (text[at] === '部' && !/[分門隊長落]/.test(text[at + 1] || '') && (!at || /[\d\s＋+]/.test(text[at - 1]))) return ['部', '本'];
    return null;
  }
  function words(text) {
    if (!known) index();
    const bare = text.trim();
    if (!bare) return text;
    if (whole.has(bare)) return text.replace(bare, () => whole.get(bare));
    if (memo.has(text)) return memo.get(text);
    let out = '', at = 0;
    while (at < text.length) {
      const hit = known.get(text[at])?.find(([from, , apart]) => text.startsWith(from, at) && !inWord(text, at) && !goesOn(text, at + from.length) && (!apart || alone(text, at, at + from.length))) || shaped(text, at) || [text[at], text[at]];
      out += hit[1];
      at += hit[0].length;
    }
    out = out.replace(/(獨立刊物|資料庫|出版社) (?=[㐀-鿿])/g, '$1').replace(/([㐀-鿿]) (?=獨立刊物|資料庫|出版社)/g, '$1');  // the space that stood beside Latin letters
    if (KANA.test(out)) out = [...bare].length > 10 ? world.story(bare) : world.word(bare);  // Japanese that nothing above knew
    memo.set(text, out);
    return out;
  }
  // If anything here fails, nothing real may stay: a line instead of the words, a plain colour (outing.css) instead of the picture
  let told = false;
  const safely = (make, instead) => { try { return make(); } catch (e) { if (!told) { told = true; console.error(e); } return instead; } };
  function numbered(text) {  // 69, or 標籤：69 ✕
    const [, before, tag, after] = text.trim().match(/^(標籤：)?([\d０-９]+)( ✕)?$/) || [];
    return numbers.has(tag) ? words(before || '') + numbers.get(tag) + (after || '') : null;
  }
  const title = text => { if (!known) index(); return world.titleOf(text.trim()); };

  // --- the page ---
  let on = false;
  const was = new WeakMap();  // node -> { text | title | placeholder: [what it said, what it says now] }
  const keep = (node, key, said, now) => was.set(node, { ...was.get(node), [key]: [said, now] });
  const dressed = (node, key, text) => was.get(node)?.[key]?.[1] === text;  // reported twice: what stands there now must not be read again
  // A detail fetched later or a filter restored from history may no longer be in the library.
  function seriesText(el, text) {
    if (el?.matches('[data-detail-facet="series"], .detail-series')) return world.story(text);
    if (el?.matches('[data-lib-facet-remove="series"], [data-ana-rm="series"]')) return '叢書：' + world.story(text.replace(/^系列：| ✕$/g, '')) + ' ✕';
    return '';
  }
  function dressText(node) {
    const el = node.parentElement, said = node.data;
    if (!said.trim() || SILENT.test(node.parentNode?.nodeName) || dressed(node, 'text', said)) return;
    const book = el?.closest('.spine');
    const now = safely(() => book ? world.issue(about(book))[el.classList.contains('spine-code') ? 'no' : 'zh'].toString() : el?.closest(NAME) ? SHELF : el?.closest(EMPTY) ? '' : el?.closest(TITLES) ? title(said) : (el?.classList.contains('lib-mark') && MARKS[said.trim()]) || (known && el?.matches(TAGS) && numbered(said)) || seriesText(el, said) || words(said), '—');
    if (now === said) return;
    keep(node, 'text', said, now);
    node.data = now;
  }
  function dressAttributes(el) {
    for (const key of ATTRIBUTES) {
      const said = el.getAttribute(key);
      if (said === null || dressed(el, key, said)) continue;
      const now = key === 'title' ? null : safely(() => words(key === 'aria-label' ? said : said.split('（')[0]), '');  // tooltips repeat titles and makers, and explain the site
      if (now === said) continue;
      keep(el, key, said, now);
      if (now === null) el.removeAttribute(key); else el.setAttribute(key, now);
    }
  }
  // Every box of a picture says whose it is: tone() in core.js
  const PICTURES = '[style*="--of"]', books = new WeakMap();  // a spine -> [its series, which book of the set]
  const about = el => decodeURIComponent(el.style.getPropertyValue('--of').trim().replace(/^"|"$/g, ''));
  function book(el, series) {  // counted from the left; a set goes on over the years on the page of one hero
    const lastOf = box => box?.classList.contains('spine') ? box : [...(box?.querySelectorAll('.spine') || [])].at(-1);
    const [set, n] = books.get(lastOf(el.previousElementSibling) || lastOf(el.closest('.her-year')?.previousElementSibling)) || [], at = set === series ? n + 1 : 0;
    books.set(el, [series, at]);
    return at;
  }
  function letter(el, key) {  // number and name on a spine
    const it = world.issue(key), { art, side, fill } = comic.spine(it, book(el, it.en));
    for (const [name, value] of [['--art', art], ['--side', side], ['--fill', fill]]) el.style.setProperty(name, value);
  }
  function picture(el, key) {
    const is = name => el.classList.contains(name);
    if (is('face')) return comic.face(world.hero(key), key);
    const it = world.issue(key);
    return is('detail-cover-btn') || is('detail-cover-ph') ? comic.jacket(it) : comic.cover(it);
  }
  function paint(el) {
    if (el.classList.contains('spine')) { safely(() => letter(el, about(el))); return; }
    const art = safely(() => picture(el, about(el)), '');
    if (art) el.style.setProperty('--art', art);
  }
  // In a long list only what is near the screen is painted: the lettering of every cover is a small picture of its own, and 800 of them are heavy on the phone
  const NEAR = '150% 0px', LISTED = '.lib-cover';
  const near = typeof IntersectionObserver === 'function' ? new IntersectionObserver(seen => {
    for (const { target, isIntersecting } of seen) if (!on || !isIntersecting) target.style.removeProperty('--art'); else paint(target);
  }, { rootMargin: NEAR }) : null;
  const paintSoon = el => { if (near && el.matches(LISTED)) near.observe(el); else paint(el); };
  function paintPeek(el) {  // the card beside a spine is one box that is filled again and again
    const art = el.dataset.code && safely(() => comic.cover(world.issue(el.dataset.code)), '');
    if (art) el.style.setProperty('--art', art);
  }
  function eachText(root, f) {
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) f(walk.currentNode);
  }
  function dress(root) {
    if (root.nodeType === 3) { dressText(root); return; }
    if (root.nodeType !== 1 || SILENT.test(root.nodeName)) return;
    eachText(root, dressText);
    [root, ...root.querySelectorAll('[title], [placeholder], [aria-label]')].forEach(dressAttributes);
    if (root.matches(PICTURES)) paintSoon(root);
    root.querySelectorAll(PICTURES).forEach(paintSoon);
    root.querySelectorAll('.spine-peek').forEach(paintPeek);
  }
  function undress(root) {
    eachText(root, node => { const text = was.get(node)?.text; if (text && node.data === text[1]) node.data = text[0]; was.delete(node); });
    for (const el of [root, ...root.querySelectorAll('*')]) {
      if (el.style?.getPropertyValue('--art')) for (const name of ['--art', '--side', '--fill']) el.style.removeProperty(name);
      const before = was.get(el);
      if (!before) continue;
      for (const key of ATTRIBUTES) if (before[key] && el.getAttribute(key) === before[key][1]) el.setAttribute(key, before[key][0]);
      was.delete(el);
    }
  }
  const watcher = typeof MutationObserver === 'function' ? new MutationObserver(records => {
    for (const r of records) {
      if (r.type === 'childList') { r.addedNodes.forEach(dress); if (r.target.classList?.contains('spine-peek')) paintPeek(r.target); }
      else if (r.type === 'characterData') dressText(r.target);
      else dressAttributes(r.target);
    }
    watcher.takeRecords();  // its own changes
  }) : null;
  return {
    words,
    said: el => { let text = ''; eachText(el, node => { text += was.get(node)?.text?.[0] ?? node.data; }); return text; },  // what stood there: a button that is given back its words
    learn(D) { world.learn(D); known = null; },  // core.js, as soon as the data is read and before anything is drawn
    on() {
      if (on || !watcher) return;
      on = true;
      dress(document.documentElement);
      watcher.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES });
    },
    off() {
      if (!on) return;
      on = false;
      watcher.disconnect();
      near?.disconnect();
      undress(document.documentElement);
    },
  };
})();

// <grow> 設定 → 擴充: what goes well with the library, drawn as a tree, and how to join it on. The program does none of it by itself.
// Lit is only what the program can see: a phone, an address of Tailscale, OpenList. It never says that somebody has Jasna.
// Prices, needs and names of other programs: read at their own pages on 2026-12-26. docs/subtitles.md has the numbers of 翻得更準.
const site = (url, words) => `<a href="${url}" target="_blank" rel="noreferrer">${words}</a>`;
const GROW_ICONS = {
  phone: 'M8 3h8a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM11 18h2', away: 'M3 11l9-7 9 7M6 9.5V20h5M15 14.5a4 4 0 0 1 6 0M16.8 17a1.8 1.8 0 0 1 2.4 0M18 20v.01',
  subs: 'M3 5h18v14H3zM6.5 15.5h6M15 15.5h2.5M6.5 12h3M12 12h5.5', hear: 'M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4', mine: 'M4 5h9M4 9h6M4 13h4M12 20l1-4 6.5-6.5a1.8 1.8 0 0 1 2.6 2.6L15.6 18.6z',
  seed: 'M12 3v11M7.5 9.5L12 14l4.5-4.5M4 15v5h16v-5', cloud: 'M7 18a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 9a4.5 4.5 0 0 1 .5 9M12 11v9M9 17l3 3 3-3', auto: 'M20 12a8 8 0 1 1-2.5-5.8M20 3v4h-4M12 8v4.5l3 1.5',
  mosaic: 'M4 4h5v5H4zM9 9h5v5H9zM4 14h5v5H4zM16 5c2.2 0 4 2 4 4.5S18.5 14 18.5 14M14 19c3 0 5-1 6-2.5', ltx: 'M12 3l2.2 6.3L20.5 12l-6.3 2.2L12 20.5l-2.2-6.3L3.5 12l6.3-2.7z',
};
const DOCS = 'https://github.com/Cyanbog126/the-archive/blob/main/';
const GROW = [  // a row for every branch. how: on (in use), ref (how the author does it), nothing (can be added)
  [
    { id: 'phone', name: '手機看', who: () => phones?.phones.length ? `已連上 ${phones.phones.length} 支` : '內建', how: () => phones?.phones.length ? 'on' : '', kind: '內建', gain: '在手機上瀏覽、播放、評分，跟電腦是同一份紀錄。',
      needs: [['費用', '免費'], ['需要', `同一個 Wi-Fi，${PC.trimStart()}要開著`]], steps: () => [`到${goTo('settings', '設定')}的「手機」叫出 QR code。`, '用手機的相機掃。'], back: '不用做別的，連上就好。' },
    { id: 'away', name: '出門也能看', who: 'Tailscale', how: () => phones?.away ? 'on' : '', kind: '另外裝', gain: '不在家也能用手機看家裡的片。',
      needs: [['費用', '個人使用免費'], ['需要', SERVER ? 'NAS 和手機都裝' : '電腦和手機都裝，電腦要醒著']], steps: () => [`照${goTo('help', '在外面也想看', 'away')}的三步做。`], back: '用新的網址打開，以後在家、在外面都是同一個。' },
  ], [
    { id: 'subs', name: '顯示字幕', who: '內建', how: () => 'on', kind: '內建', gain: '影片旁邊有字幕檔，播放時就會出現。',
      needs: [['費用', '免費'], ['檔案', 'srt、ass、ssa、vtt']], steps: () => ['把字幕放在影片旁邊，檔名一樣，例如 <code>ABC-123.mp4</code> 和 <code>ABC-123.srt</code>。'], back: '按「重新掃描」就會讀到。' },
    { id: 'hear', name: '自己做字幕', who: 'WhisperJAV', kind: '另外裝', gain: '沒有字幕的片，把日文聽寫成字幕，再翻成中文。',
      needs: [['費用', '程式免費，線上翻譯看各家'], ['需要', '有 NVIDIA 顯示卡會快很多']], steps: () => [`裝 ${site('https://github.com/meizhong986/WhisperJAV', 'WhisperJAV')}，有 Windows 安裝檔。`, '在它的視窗裡選影片，聽寫加翻譯。'], back: '把做好的字幕放在影片旁邊，再按「重新掃描」。' },
    { id: 'mine', name: '翻得更準', who: '我自己的做法', how: () => 'ref', kind: '參考', gain: '聽寫兩次互相對照，刪掉電腦亂編的台詞，翻完再逐句檢查。',
      needs: [['費用', '四部片約 0.03 美元'], ['需要', 'NVIDIA 顯示卡、DeepSeek 金鑰'], ['時間', 'RTX 4070 Ti 一部 13–27 分鐘']], steps: () => ['這是我自己組的，沒有做成能直接裝的程式。', SERVER ? `每一步的設定和踩過的坑，寫在${site(DOCS + 'docs/subtitles.md', '這份說明')}。` : '每一步的設定和踩過的坑，寫在程式資料夾的 <code>docs\\subtitles.md</code>，用記事本就能看。'], back: '最後也是一個字幕檔，放在影片旁邊。' },
  ], [
    { id: 'seed', name: SERVER ? '下載種子' : '種子載到電腦', who: 'qBittorrent', kind: '另外裝', gain: '手上只有種子或磁力連結時，先把片載下來。已經有習慣的下載軟體，用原本的就好。',
      needs: [['費用', '免費'], ['限制', '太舊、沒人做種的會載不動']], steps: () => [`裝 ${site('https://www.qbittorrent.org/download', 'qBittorrent')}。`, '下載位置設成片庫的影片資料夾。'], back: '載完再按「重新掃描」。' },
    { id: 'cloud', name: '用網盤載', who: 'OpenList', how: () => linksOn ? 'on' : '', kind: '另外裝', gain: '多一個「丟連結」分頁，手機上也能貼連結，由網盤去下載。',
      needs: [['費用', 'OpenList 免費，網盤看各家'], ['需要', 'PikPak、115 或迅雷的帳號']], steps: () => [`裝 ${site('https://github.com/OpenListTeam/OpenList', 'OpenList')}，在裡面登入網盤。詳細的步驟在 ${SERVER ? site(DOCS + 'README.md', 'README') : '<code>README.md</code>'} 的「丟連結」。`, `到${goTo('settings', '設定')}的「下載」貼上網址和令牌。`], back: '下載完會自己出現在片庫。' },
    { id: 'auto', name: '全部自動', who: '我自己的做法', how: () => 'ref', kind: '參考', gain: '網盤一有新片，就自己下載、改名、做字幕。',
      needs: [['需要', '一台一直開著的小電腦，我用樹莓派']], steps: () => ['小電腦定時看網盤有沒有新片。', '有就叫醒桌機，下載、改名、做字幕。', '這些要自己寫程式接起來。'], back: '最後都是把檔案放進影片資料夾。' },
  ], [
    { id: 'mosaic', name: '還原馬賽克', who: 'Jasna', kind: '另外裝', gain: '讓顯示卡把馬賽克的地方補回來。補出來的是電腦推測的，不是原本的畫面。',
      needs: [['費用', '基本的模型免費'], ['需要', 'NVIDIA GTX 16、RTX 20 系列或更新'], ['時間', '第一次要先準備 15–60 分鐘']], steps: () => [`從 ${site('https://github.com/Kruk2/jasna', 'Jasna 的網頁')}下載，解壓縮到 <code>C:\\Jasna</code> 這種沒有中文的路徑。`, '加入影片，選 BasicVSR++，按 ▶。'],
      back: '成品在原片旁邊，檔名多了 <code>_restored</code>。重新掃描後，它是同一部片的另一個版本，可以選要播哪個。' },
    { id: 'ltx', name: '細節更多', who: 'Jasna LTX', kind: '要付費', gain: '同一個程式的另一個模型，細節比較多，也慢很多。',
      needs: [['費用', '贊助作者才能用'], ['需要', '6 GB 以上顯示記憶體、16 GB 記憶體'], ['時間', '我的一部 4K 片用 RTX 4070 Ti 要 5 小時']], steps: () => ['先用它的試跑模式，看自己的顯示卡要多久，這不用錢。', '覺得可以，再照它網頁上寫的管道贊助，拿授權碼。'], back: '跟「還原馬賽克」一樣。' },
  ],
];
const growWho = one => typeof one.who === 'function' ? one.who() : one.who, growHow = one => one.how?.() || '';
let growAt = 'phone';  // the one that is told about
function growLeaf() {
  const one = GROW.flat().find(o => o.id === growAt);
  return `<h3>${one.name}</h3><p class="note">${growWho(one) === one.kind ? one.kind : `${growWho(one)} · ${one.kind}`}</p><p>${one.gain}</p><dl>${one.needs.map(([what, text]) => `<dt>${what}</dt><dd>${text}</dd>`).join('')}</dl>
    <h4>怎麼做</h4><ol>${one.steps().map(s => `<li>${s}</li>`).join('')}</ol><h4>怎麼接回片庫</h4><p>${one.back}</p>`;
}
const GROW_SPINES = [[78, 9, 'var(--bar)'], [92, 12, 'var(--ink)'], [70, 8, 'var(--ana-storage)'], [86, 11, 'var(--ana-star)'], [74, 8, 'var(--muted)'], [90, 10, 'var(--ana-watched)']];
R.grow = () => {
  askPhones();
  const stem = (GROW.length - 1) / 2;  // the trunk stands in the middle of the branches
  const nodes = GROW.map((row, r) => row.map((one, c) => `<button class="grow-node" type="button" data-grow="${one.id}" data-how="${growHow(one)}" aria-pressed="${one.id === growAt}"${c ? '' : ` data-first="${r < stem ? 'down' : 'up'}"`} style="--r:${r + 1};--c:${c + 1}${c ? '' : `;--far:${Math.abs(stem - r)}`}">
      <span class="grow-tile"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${GROW_ICONS[one.id]}"/></svg></span><span class="grow-name"><b>${one.name}</b><small>${growWho(one)}</small></span></button>`).join('')).join('');
  return `<div class="grow"><div class="grow-head"><h2>片庫這樣就能用了</h2><p>下面都是選用的，想到再來就好。點一格看怎麼做。</p>
      <p>老實說，訂閱一個 AI agent（像 Claude Code、Codex），把這頁的內容貼給它，會比自己瞎折騰快很多。密碼和令牌不要貼。</p></div>
    <div><div class="grow-tree"><div class="grow-stem"></div><div class="grow-trunk"><div class="grow-shelf" aria-hidden="true">${GROW_SPINES.map(([high, wide, colour]) => `<i style="width:${wide}px;height:${high}%;background:${colour}"></i>`).join('')}</div><b>片庫</b><small>裝好就有</small></div>${nodes}</div>
      <div class="grow-key"><span data-how="on">已經在用</span><span>可以加的</span><span data-how="ref">我自己的做法，給你參考</span></div></div>
    <aside class="grow-leaf" aria-live="polite">${growLeaf()}</aside></div>`;
};
function showGrow() {  // -> whether the page is there. Only what is lit changes
  const nodes = [...document.querySelectorAll('[data-grow]')];
  for (const node of nodes) {
    const one = GROW.flat().find(o => o.id === node.dataset.grow);
    node.dataset.how = growHow(one);
    node.setAttribute('aria-pressed', String(one.id === growAt));
    node.querySelector('small').textContent = growWho(one);
  }
  return nodes.length > 0;
}
function growPress(id) {
  growAt = id;
  showGrow();
  const leaf = document.querySelector('.grow-leaf');
  leaf.innerHTML = growLeaf();
  if (leaf.getBoundingClientRect().top > lowerEdge() - 120) leaf.scrollIntoView({ block: 'nearest', behavior: lessMotion() ? 'auto' : 'smooth' });  // narrow: it stands below the tree
}
if (PHONE) delete R.grow;
// </grow>

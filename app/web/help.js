// <help> 設定 → 說明: what may go wrong and what to do then, one line each until he opens it.
// Only what the program really does stands here; whoever changes that changes the words too.
const HELP_WIDE = typeof matchMedia === 'function' ? matchMedia('(min-width: 981px)') : { matches: true, addEventListener() {} };  // as in settings.css: there one answer always stands beside the questions
let helpAt = '';                                            // the question that is open
const goTo = (page, words, topic = '') => `<button class="ctl link" type="button" data-go="${page}"${topic ? ` data-topic="${topic}"` : ''}>${words}</button>`;

// How to reach this computer from anywhere, through Tailscale
const awayPcHtml = () => !phones ? '' : phones.away ? '<p class="note">偵測到可能的 Tailscale 位址。請打開 Tailscale，核對登入狀態和這台電腦的 IP，確認相符後再掃碼。</p>'
  : '<p><a class="primary" href="https://tailscale.com/download" target="_blank" rel="noreferrer">下載 Tailscale</a></p><p class="note">裝好並登入後，請核對顯示的 IP。</p>';
function awayCodeHtml() {
  if (!phones) return '';
  if (!phones.away) return '<p class="note">做完第 1 步，這裡就能顯示 QR code。</p>';
  const link = phones.waiting && phones.links.find(l => l.away);
  return (phones.error ? `<p class="job-error">${esc(phones.error)}</p>` : '') + (link ? phoneQr(link, phones.number, '請先核對這個位址與電腦 Tailscale 顯示的 IP 一致，再掃碼。')
    : `<p><button class="primary" type="button" data-phone-act="connect">${phones.phones.length ? '再連一支手機' : '顯示 QR code'}</button></p>`);
}
const awayHtml = () => `<p>在家裡，手機跟這台電腦連同一個 Wi-Fi 就能看。出門以後要靠 <b>Tailscale</b>：它讓手機透過私人網路連回電腦。請先確認兩台裝置都已登入且可互通。</p>
  <ol class="steps">
    <li><h4>這台電腦裝 Tailscale</h4><p>安裝後點螢幕右下角的 Tailscale 圖示，登入。用 Google、Apple 或 Microsoft 帳號都可以。</p><div data-away-pc>${awayPcHtml()}</div></li>
    <li><h4>手機也裝，登入<em>同一個帳號</em></h4><p>到 App Store 或 Play 商店找 Tailscale。打開後，手機會問能不能加入 VPN 設定，選允許，再把 Tailscale 打開。</p></li>
    <li><h4>用手機掃 QR code</h4><p>在家掃過的手機也要再掃一次。以後在家、在外面都用這個網址就好，手機的 Tailscale 要開著。</p><div data-away-code>${awayCodeHtml()}</div></li>
  </ol>
  <p><b>連不上的話</b></p><ul>
    <li>電腦要醒著，這個程式也要開著。出門前到 Windows「設定 → 系統 → 電源」，把睡眠改成「永不」。</li>
    <li>打開手機的 Tailscale，看開關是不是開著、看不看得到這台電腦。看不到時，請先確認兩邊的帳號和連線。</li>
    <li>用了好幾個月突然連不上：Tailscale 預設每 180 天要重新登入。在電腦和手機上各打開一次，要你登入就登入。</li></ul>
  <p class="note">不要改用分享器的「連接埠轉送」，那樣整個網際網路都碰得到這台電腦，而且連線沒有加密。</p>`;

// The same for a NAS
const NAS_AWAY = () => `<p>在家裡，手機連家裡的 Wi-Fi 就能看。出門以後要靠 <b>Tailscale</b>，它讓手機透過私人網路連回 NAS。</p>
  <ol class="steps">
    <li><h4>NAS 裝 Tailscale，登入</h4><p>群暉和威聯通的套件中心都找得到。</p></li>
    <li><h4>手機也裝，登入<em>同一個帳號</em></h4><p>到 App Store 或 Play 商店找 Tailscale，打開後允許加入 VPN 設定。</p></li>
    <li><h4>用 Tailscale 的位址打開這一頁，再掃 QR code</h4><p>在也裝了 Tailscale 的電腦上，把網址列的 IP 換成 NAS 在 Tailscale 裡的位址（100 開頭），登入後到${goTo('settings', '設定')}按「再連一支手機」。QR code 會用你正在用的位址。</p></li>
  </ol><p class="note">不要改用分享器的「連接埠轉送」，那樣整個網際網路都碰得到這台 NAS，而且連線沒有加密。</p>`;
const NAS_HELP = {
  away: ['在外面也想看', NAS_AWAY],
  scan: ['掃了 QR code，打不開', () => '<ul><li><b>手機要跟 NAS 連同一個網路</b>，不能是行動網路，也不能是給客人用的訪客網路。</li><li>NAS 有開防火牆的話，要放行 8770 和 8771。</li><li>Docker 設定檔裡的 <code>network_mode: host</code> 不要拿掉。</li></ul>'],
  later: ['本來可以，後來打不開', () => `<ul><li>NAS 和這個程式都要開著。</li><li>NAS 的 IP 位址可能換了，回${goTo('settings', '設定')}再掃一次。在分享器裡幫 NAS 固定 IP，就不會再換。</li></ul>`],
  play: ['按了播放，沒有畫面，或寫「播不了」', () => '<ul><li>檔案可能沒下載完，或是搬走了。</li><li>有些影片用的是比較新的格式（H.265），瀏覽器不一定能播，可以換手機或別的瀏覽器試試。</li></ul>'],
  kind: ['沒有「播放」，只寫「瀏覽器播不了」', () => `<p>瀏覽器只播 <b>MP4</b>（<code>.mp4</code>、<code>.m4v</code>）。MKV 要先在${goTo('settings', '設定')}→「手機」下載播放元件，而且瀏覽器要支援。AVI、WMV 這些播不了。</p>`],
  copies: ['同一部片有好幾個檔案', () => `<p>${copiesFilms().length ? goTo('copies', '多個版本') : '「片庫 → 多個版本」'}會把它們排在一起。按「改播這個」就換成播那一個。程式不會刪檔案，不要的請用 NAS 的檔案管理刪，刪完重新掃描。</p>`],
  'long-path': null, blue: null,
  shut: ['網頁打不開', () => '<ul><li>到 NAS 的 Docker 頁面，看這個程式是不是在執行。停了的話，打開它的紀錄，最後一行會寫原因。TrueNAS 的紀錄在 Apps → 點這個程式 → Workloads 最後一個圖示，再按 Connect。</li><li>要用 NAS 的 IP 位址打開，像 <code>http://192.168.1.50:8770</code>，不能用名稱。</li></ul>'],
  nopass: ['忘記管理密碼', () => '<p>看 Docker 設定檔（compose.yaml）裡的 <code>SHELF_PASSWORD</code>。想換就改掉它，再重新建立這個專案，只按重新啟動不會生效。威聯通是在應用程式裡按「編輯」旁邊的箭頭 → 重新建立。TrueNAS 是到 Apps 裡點這個程式，按 Edit，改完按 Save。</p>'],
  safe2: ['改名時說不能寫入', () => '<p>影片資料夾預設是唯讀的。要用改名，把 Docker 設定檔裡影片那一行最後的 <code>:ro</code> 拿掉，再重新建立這個專案，只按重新啟動不會生效。威聯通是在應用程式裡按「編輯」旁邊的箭頭 → 重新建立。TrueNAS 是到 Apps 裡點這個程式，按 Edit，改完按 Save。</p><p><code>user</code> 填的帳號也要能修改那些檔案。</p>'],
  update: ['換新版', () => `<p>在 NAS 的 Docker 頁面，停止這個專案，重新下載映像檔，再重新建立。會用指令的話，在設定檔的資料夾執行 <code>docker compose pull</code> 和 <code>docker compose up -d</code>。威聯通是先到「映像檔」按取出，再到應用程式重新建立。TrueNAS 是到 Apps 裡點這個程式，按 ⋮ → Update。</p><p>設定、評分、看到哪裡都在 <code>data</code> 資料夾，不會不見。${ABOUT.program ? `現在這個是 ${esc(ABOUT.program)}。` : ''}</p>`],
  move: ['備份、換機器、解除安裝', () => '<p>設定、評分、看到哪裡，全部在 Docker 設定檔指定的 <code>data</code> 資料夾裡，備份它就好。不想用了，刪掉這個程式和那個資料夾，影片不會受影響。</p><p><code>data</code> 裡有 OpenList 的令牌，沒有加密，不要傳給別人。</p>'],
};
const HELP = [
  ['手機', [
    ['away', '在外面也想看', awayHtml],
    ['scan', '掃了 QR code，打不開', () => `<ul><li><b>手機一直轉圈，多半是沒有跟電腦連同一個 Wi-Fi。</b>不能是行動網路，也不能是給客人用的訪客網路。家裡有兩台分享器的話，要連電腦用的那一台。</li>
      <li>確定是同一個 Wi-Fi，就按 QR code 下面的「連不上？」。裡面有別的位址的話，換一個再掃。</li>
      <li>Windows 問要不要允許 Python 時，要按「允許」。如果按了「取消」：打開「Windows 安全性 → 防火牆與網路保護 → 允許應用程式通過防火牆」，按「變更設定」，找到這個程式的 Python，只勾「私人」，不要勾「公用」。不確定是哪一個就先不要改。</li></ul>`],
    ['later', '本來可以，後來打不開', () => `<ul><li>電腦要醒著，這個程式也要開著。</li><li>電腦在 Wi-Fi 裡的位址有時候會換，回${goTo('settings', '設定')}再掃一次就好。</li></ul>`],
    ['again', '手機又要我輸入數字', () => `<p>手機是靠瀏覽器記得的。換了瀏覽器、用無痕視窗、清過瀏覽紀錄，都要重連一次：在${goTo('settings', '設定')}按「再連一支手機」，掃新的 QR code，或輸入新的 6 位數字。</p>`],
    ['unsafe', '手機的網址列寫「不安全」', () => '<p>這是因為連線沒有加密。請只用信任的家用 Wi-Fi 或已確認的 Tailscale 連線。不要在咖啡店這種公共 Wi-Fi 直接連。</p>'],
  ]],
  ['播放', [
    ['play', '按了播放，沒有畫面，或寫「播不了」', () => '<ul><li>檔案可能沒下載完，或是搬走了。</li><li>有些 MP4 用的是比較新的格式（H.265），瀏覽器不一定能播。按「打開資料夾」，用電腦上的播放器開。</li></ul>'],
    ['parts', '為什麼會少一段？', () => '<p>例如只有 CD1 和 CD3，播放器會保留原來的編號。先確認 CD2 在同一個資料夾、檔名一致，再重新掃描。整部和 CD1 放在一起時會分成兩個版本。只有數字的分段，如果每個檔案都接近已知的整部片長，也會分開列。</p>'],
    ['kind', '沒有「播放」，只有「用播放器開」', () => '<p>電腦的瀏覽器只播 <b>MP4</b>（<code>.mp4</code>、<code>.m4v</code>），其他格式會叫出電腦自己的播放器。</p>'],
    ['mkv', '手機寫「MKV，手機播不了」', () => `<ul><li>在${SERVER ? '' : '電腦的'}${goTo('settings', '設定')}→「手機」按「下載播放元件」，裝好後手機重新整理，就會出現「播放」。</li>
      <li>播放時由${PC}邊播邊換成手機看得懂的格式，畫質不變，影片檔不會改，也不會多存一份。</li><li>畫面要是 H.264 或 H.265。MKV 裡面包的字幕不會顯示，要另外放成檔案；有好幾條聲音時播第一條。</li>
      <li>AVI、WMV 這些手機還是播不了。</li></ul>`],
    ['start', '沒有從上次的地方接著播', () => '<p>看超過 30 秒，而且離片尾還有 1 分鐘以上，才會接著播。分成好幾段的片，播完一段後，五秒沒有操作就會自己播下一段。不想接著看就按「取消」。</p>'],
    ['subs', '沒有字幕', () => `<p>字幕要跟影片放在同一個資料夾，檔名開頭也要一樣，像 <code>ABC-123.mp4</code> 配 <code>ABC-123.srt</code>。<code>.srt</code>、<code>.ass</code>、<code>.vtt</code> 都可以。放好後到${goTo('settings', '設定')}按「重新掃描」。</p>
      <p>這個程式不會自己做字幕。想做的話，看${goTo('grow', '擴充')}的「自己做字幕」。</p>`],
  ]],
  ['片庫', [
    ['new', '新的片沒有出現', () => `<ul><li>到${goTo('settings', '設定')}按「重新掃描」，或重開程式。</li><li>檔名看不出番號的，在${goTo('missing', '未查到')}。填上番號就會出現，檔案不會改名。</li><li>小於 20 MB 的檔案不算影片。看不出番號、又小於 100 MB 的，也不會列出來。</li></ul>`],
    ['bare', '沒有封面、片名或女優', () => `<ul><li>先到${goTo('settings', '設定')}下載 r18.dev 的整包資料，大多要靠它。</li><li>剛出的新片，要等新的一份：每週二出，在${goTo('settings', '設定')}按「看有沒有新的」。</li><li>素人片、FC2 和剛出的新片，在「資料來源」多勾幾個來源。</li><li>封面大多是從網路上抓來顯示的，要連著網路才看得到。</li></ul>`],
    ['alias', '同一位女優變成兩個人，怎麼合併？', () => `<p>在${DESK}關掉外出模式，打開她的頁面按「合併別名」，選另一位，或輸入名字按「新增」。合併後片子會放在一起，用哪個名字都搜尋得到。</p><p>想換顯示的名字，按「改用這個名字」。合併錯了按「分開」就會恢復成兩位。</p>`],
    ['edit', '片名、女優或發售日有錯，怎麼改？', () => `<p>在${DESK}關掉外出模式，打開影片按「修改資料」。查不到的片也能在「未查到」按「自己填」。女優可以從清單選，或輸入名字按 Enter 新增。按 × 移除，改好按「儲存」。</p><p>女優和發售日可以清空。片名留白，或在欄位旁按「恢復原本的」，儲存後就會用來源最新的資料。修改只存在 data 裡，不會寫進 NFO。</p>`],
    ['copies', '同一部片有好幾個檔案', () => `<p>${copiesFilms().length ? goTo('copies', '多個版本') : '「片庫 → 多個版本」'}會把它們排在一起，比畫面、片長、大小和字幕，可先試播再核對內容。按「改播這個」就換成播那一個。</p><p>程式不會刪檔案。不要的，按「打開資料夾」自己刪，刪完重新掃描。</p>`],
    ['long-path', 'Windows 的資料夾太深或檔名太長', () => '<p>Windows 的影片路徑超過 260 個字元時，可選上一層資料夾讓片庫往下掃描，不必修改系統設定。檔案總管和外部播放器可能仍打不開，支援的影片可直接在片庫裡播放。</p>'],
    ['series', '找同系列的影片', () => '<p>打開作品詳情，同系列有兩部以上時，按系列名稱就能篩選。片庫和分析頁也能直接搜尋系列名稱。查不到系列時，作品詳情會省略這一欄。</p>'],
    ['wrong', '番號認錯了', () => `<p>檔名和 NFO 番號不同時，這個檔案會先留在「未查到」，確認前不會改名。按檔名或 NFO 旁的番號選擇，或自己填好按「存」。如果只是網站沒回應，可以按「重試這部」。其他查不到資料的片，在${goTo('missing', '未查到')}改成對的番號。檔名太亂的話，也可以用${goTo('rename', '改名')}整理。</p>`],
    ['same', '番號對，資料卻是另一部片', () => `<p>有些番號不只一部片用過。打開那部片，「有 2 部片都叫…」會列出全部，按「改用這部」就換過去，以後掃描也會記得。</p><p>NFO 或片長看得出來的，程式會自己認。分不出來的列在${goTo('missing', '未查到')}。</p>`],
  ]],
  ['改名和下載', [
    ['safe', '改名會不會弄壞檔案', () => '<p>只會改檔名，不搬、不刪，也不會蓋掉別的檔案。改錯了按「復原」，最近 20 次都記得。改名後影片換成別的檔案，那一部就不會動。</p><p>還在下載或做種的先別改，下載軟體會找不到檔案。Jellyfin、Kodi 會把改過名的當成新檔案。</p>'],
    ['tool', '接上 OpenList，但找不到下載工具', () => '<p>到 OpenList 的「设置 → 其他」，幫要用的網盤選一個「临时目录」，再回來重新連接。</p>'],
    ['lost', '丟了連結，後來沒下文', () => '<p>下載完之前不要關掉 OpenList。若中途關閉，請先確認工作狀態，避免重送。</p>'],
  ]],
  ['程式', [
    ['first', '再看一次第一次使用的步驟', () => `<p>選資料夾、下載資料、連手機，都在${goTo('start', '開始用')}那一頁。選過的資料夾和下載過的資料都還在，不用重來。</p>`],
    ['shut', '網頁打不開', () => '<p>黑色視窗要開著，網頁才能用。關掉了就再點兩下 <code>start.bat</code>。</p>'],
    ['blue', '點 start.bat，Windows 跳出警告', () => `<p>這個程式沒有買簽章，Windows 才會這樣問。確定檔案是從你信任的人或網頁拿到的，再照下面按。不知道哪裡來的，就不要開。</p>
      <ul><li>白色小視窗<b>「無法確認發行者」</b>：把「開啟這個檔案前一定要先詢問」取消勾選，再按「執行」。以後就不會再問。</li><li>藍色畫面<b>「Windows 已保護您的電腦」</b>：按「其他資訊」，再按「仍要執行」。</li></ul><p>如果解壓縮後仍提示檔案遭封鎖，先確認 zip 來自正式發布頁、核對 SHA-256。確認可信後，在原本的 zip 上按右鍵，選「內容」→「一般」。有「解除封鎖」才勾選，按「套用」，再解壓縮到新的空資料夾。若防毒軟體偵測到威脅，請停止操作，保留警告訊息，別關閉防護。</p>`],
    ['update', '換新版', () => `<p>在電腦的「設定」按「檢查更新」，有新版再按「下載新版」。程式會核對 GitHub 上的 SHA-256。核對失敗就留在舊版。</p><ol><li>記下下載位置，關掉黑色視窗。</li><li>把新的 zip 解壓縮到另一個資料夾，不要蓋掉舊的。</li><li>把舊的 <code>the-archive</code> 裡的 <code>data</code> 整個複製到新的 <code>the-archive</code> 裡。設定、評分、看到哪裡都在裡面。</li><li>打開新的 <code>start.bat</code>。如果打不開，關掉新版，回舊資料夾開原來的 start.bat。兩邊的進度不會同步。</li></ol><p>${ABOUT.program ? `現在這個是 ${esc(ABOUT.program)}。` : ''}版本寫在「設定」最下面。</p>`],
    ['move', '備份、換電腦、解除安裝', () => '<p>設定、評分、看到哪裡，全部在程式資料夾的 <code>data</code> 裡，換電腦請保留它，OpenList 可能需要重新連接。不想用了，把整個資料夾刪掉，影片不會受影響。</p><p><code>data</code> 裡有 OpenList 的令牌，不要傳給別人。另請在電腦和手機清除片庫網址的網站資料。</p>'],
  ]],
];
if (SERVER) for (const part of HELP) {
  if (part[0] === '改名和下載') part[1].splice(1, 0, ['safe2', '', '']);
  if (part[0] === '程式') part[1].splice(2, 0, ['nopass', '', '']);
  part[1] = part[1].filter(([id]) => NAS_HELP[id] !== null).map(row => NAS_HELP[row[0]] ? [row[0], ...NAS_HELP[row[0]]] : row);
}
const helpShown = () => helpAt || (HELP_WIDE.matches ? HELP[0][1][0][0] : '');
R.help = () => {
  askPhones();
  const now = helpShown(), rows = HELP.reduce((sum, [, topics]) => sum + 1 + topics.length, 0);
  return `<div class="settings help" style="grid-template-rows: repeat(${rows}, auto) 1fr">${HELP.map(([title, topics]) => `<h3>${title}</h3>${topics.map(([id, name, html]) =>
    `<button class="help-q" type="button" data-topic-of="${id}" aria-expanded="${id === now}" aria-controls="help-${id}">${name}</button><div class="help-text" id="help-${id}"${id === now ? '' : ' hidden'}><h2>${name}</h2>${html()}</div>`).join('')}`).join('')}</div>`;
};
function showHelp(id) {
  helpAt = id;
  const now = helpShown();
  document.querySelectorAll('[data-topic-of]').forEach(q => {
    q.setAttribute('aria-expanded', String(q.dataset.topicOf === now));
    q.nextElementSibling.hidden = q.dataset.topicOf !== now;
  });
  if (now === 'away') askPhones();
}
function helpInSight(always) {  // the beginning of the answer; narrow: its question
  const at = now => document.querySelector(HELP_WIDE.matches ? `#help-${now}` : `[data-topic-of="${now}"]`), el = at(helpShown());
  if (!el) return;
  const top = el.getBoundingClientRect().top - pinnedEdge() - 12;
  if (always || top < 0) window.scrollTo(0, HELP_WIDE.matches ? 0 : top + window.scrollY);
}
function helpPress(id) {
  showHelp(!HELP_WIDE.matches && helpAt === id ? '' : id);
  if (!HELP_WIDE.matches) helpInSight(false);
}
function openHelp(topic) {
  helpAt = topic;
  openTab('help');
  helpInSight(true);
}
HELP_WIDE.addEventListener('change', () => { if (state.tab === 'help') showHelp(helpAt); });
if (PHONE) delete R.help;
// </help>

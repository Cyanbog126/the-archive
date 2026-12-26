/* 外出模式, what stands there instead: the library becomes a shelf of comics.
   One woman is one hero with a series of her own, one title an issue of it, counted in the order of release; titles, tags, makers and
   directors get invented ones. Nothing is drawn from her name or the code, and nothing here is asked from anywhere. comic.js draws it. */
const world = (() => {
  // id = its pictures in app/comic/ | name | series | how many pictures. The first ones go to the women he has most of.
  const HEROES = `moon-postman|月球郵差|Moon Postman|4; cog-knight|齒輪騎士|Cog Knight|4; foxfire|狐火|Foxfire|4; inspector-owl|梟探長|Inspector Owl|4; brass-diver|銅盔潛將|Brass Diver|4;
sheriff-cactus|仙人掌警長|Sheriff Cactus|4; galaxy-chef|銀河主廚|Galaxy Chef|4; dino-pilot|恐龍機師|Dino Pilot|4; glacier-samurai|冰川武士|Glacier Samurai|4; channel-zero|零頻道|Channel Zero|4;
star-conductor|星際車掌|Star Conductor|4; red-kestrel|紅隼|Red Kestrel|4; neon-rider|霓虹騎手|Neon Rider|4; captain-goldfish|金魚艦長|Captain Goldfish|4; cone-crusader|交通錐俠|Cone Crusader|4;
doctor-raven|渡鴉醫師|Doctor Raven|4; lion-dancer|醒獅俠|Lion Dancer|4; panda-blade|貓熊劍客|Panda Blade|4; mushroom-mage|蘑菇巫師|Mushroom Mage|4; admiral-shark|鯊魚上將|Admiral Shark|4;
origami|摺紙客|Origami|4; mister-umbrella|雨傘先生|Mister Umbrella|4; beetle-shogun|甲蟲將軍|Beetle Shogun|4; magma-foreman|熔岩工頭|Magma Foreman|4; colonel-teapot|茶壺上校|Colonel Teapot|1;
pumpkin-baron|南瓜男爵|Pumpkin Baron|1; straw-rider|稻草騎士|Straw Rider|1; clockface|鐘面人|Clockface|1; yeti-guide|雪怪嚮導|Yeti Guide|1; agent-emperor|企鵝特務|Agent Emperor|1;
rhino-smith|犀牛鐵匠|Rhino Smith|1; frog-sailor|青蛙水手|Frog Sailor|1; stonewing|石翼|Stonewing|1; crystal-hermit|水晶隱士|Crystal Hermit|1; marionette|木偶衛兵|Marionette|1;
dune-walker|沙丘行者|Dune Walker|1; captain-hive|蜂巢隊長|Captain Hive|1; mantis-fist|螳螂拳師|Mantis Fist|1; snail-express|蝸牛快遞|Snail Express|1; armadillo-guard|犰狳保鑣|Armadillo Guard|1;
boiler-mech|鍋爐機甲|Boiler Mech|1; robot-butler|機器管家|Robot Butler|1; lucky-mech|招財機甲|Lucky Mech|1; spin-cycle|洗衣俠|Spin Cycle|1; fire-marshal|烈焰隊長|Fire Marshal|1;
doctor-fern|蕨類博士|Doctor Fern|1; cloud-shepherd|雲海牧者|Cloud Shepherd|1; the-lighthouse|燈塔人|The Lighthouse|1; checkmate|棋王|Checkmate|1; ace-magician|黑桃魔術師|Ace Magician|1;
ringmaster-bear|白熊團長|Ringmaster Bear|1; thunder-drummer|雷鼓手|Thunder Drummer|1; astrolabe|星盤術士|Astrolabe|1; comet-glider|彗星滑翔者|Comet Glider|1; star-wrangler|星空牛仔|Star Wrangler|1;
meteor-fist|隕石拳|Meteor Fist|1; coral-knight|珊瑚騎士|Coral Knight|1; turtle-sage|玄龜賢者|Turtle Sage|1; deep-lantern|深海燈籠|Deep Lantern|1; professor-ink|墨汁教授|Professor Ink|1`
    .split(/;\s*/).map(row => row.split('|')).map(([id, zh, en, n]) => ({ id, zh, en, pictures: Number(n) }));
  // the same heroes again, for whoever comes after the first sixty: 少年狐火, with a series of its own (Foxfire v2)
  const AGAIN = '少年 夜行 鋼鐵 幽靈 黃金 流浪 傳奇 北極 沙漠 迷你 巨大 影子 鏡中 代班 退休 隱形 閃電 週末 未來 紙箱 發條 新任 遠房 最後的'.split(' ');
  // titles without a woman of their own
  const MIXED = `strange-theater|驚奇劇場|Strange Theater; weekend-tales|週末怪談|Weekend Tales; star-shorts|星際短篇|Star Shorts; night-express|深夜特快|Night Express; future-daily|未來日報|Future Daily;
odd-storage|奇想倉庫|Odd Storage; sea-breeze|海風選集|Sea Breeze; tin-roof|鐵皮屋|Tin Roof; lab-zero|零號實驗室|Lab Zero; paper-moon|紙月亮|Paper Moon`
    .split(/;\s*/).map(row => row.split('|')).map(([id, zh, en]) => ({ id, zh, en, mixed: true }));
  const SMALL = { id: 'small-press', zh: '獨立刊物', en: 'Small Press', mixed: true }, GIANT = { id: 'giant-annual', zh: '巨型年刊', en: 'Giant Annual', mixed: true };

  const list = text => text.trim().split(/\s+/);
  const PLACES = list(`冥王星 海底車站 第十三月台 高空倉庫 最後一間書店 倒走鐘樓 冰封港口 午夜遊樂園 沙漠中央 地底圖書館 鏡子背面 無人電台 北極郵局 紙板王國 消失運河 火山口 廢棄太空站 濃霧大橋 第九行星 玻璃森林 屋頂花園 舊貨市場
    蒸汽工廠 月球背面 停電城市 夜間博物館 颱風眼 彗星尾巴 深海郵輪 隔壁宇宙 無名小島 失物招領處 雪國終點站 巨人廚房 空中碼頭 黑森林 迷宮大樓 星期八 時間隧道 夢境海關 機器人醫院 恐龍公園 漂浮市集 古井底下 燈塔頂端 沉船船艙 極光山谷 零重力餐廳 蘑菇村 雲上小學`);
  const THINGS = list(`最後一封信 第七把鑰匙 發條心臟 失竊月亮 半張藏寶圖 倒數計時 沉默鬧鐘 第二個太陽 空白日記 紅色氣球 千年電池 無聲警報 第二十五小時 迷路彗星 生鏽王冠 備用鑰匙 隱形房客 巨大腳印 神祕包裹 黑色雨傘 遺失行李 祕密菜單 最長一夜 冬眠引擎
    說謊羅盤 逃跑雕像 第三扇門 午夜訪客 空椅子 反方向列車 唱歌石頭 透明鯨魚 一千盞燈 最後守衛 假日班次 無名英雄 紙飛機戰爭 雙面間諜 冷凍記憶 偷天計畫 暴風前夕 生日蛋糕 停戰協議 幽靈樂團 機械花園 沉睡巨人 最高機密 遺忘協定 備份人生 黃金齒輪`);
  const VILLAINS = list(`磁鐵男爵 霧霾博士 章魚議會 倒數先生 鐵面裁縫 黴菌女王 無聲樂團 齒輪教團 橡皮大王 沙塵伯爵 冷凍主廚 紙牌將軍 黑洞推銷員 鏡子雙胞胎 下水道之王 烏鴉銀行 靜電教授 巨石幫 墨水怪 深淵房東 蠟像館長 鐵鏽軍團 催眠鐘 影子市長`);
  const DEEDS = list('來襲 歸來 的陷阱 的最後計畫 大反攻 的生日派對 搬家記 的復仇 放暑假 再度出擊 的真面目 的第一堂課 登陸 的報價單 迷路了 的退休金');
  const ACTS = list('偷走 藏起 寄出 叫醒 弄丟 買下 關掉 畫出 拆掉 吃掉 借走 搬走'), LOOT = list('星期三 整座月亮 市長的帽子 北極星 末班車 城裡的聲音 所有的門 冬天 那條河 電影的結局 重力 彩虹 第一名 全世界的鑰匙 早餐 時鐘 我的影子 第八號行星 昨天 地平線');
  const WHEN = list('午夜十二點 星期二早晨 第一場雪 停電之夜 退潮以後 最後一班電車 日蝕那天 跨年前夕 颱風登陸前 滿月時分 打烊之後 第一百零一天 十三號月台 下雨的星期天 警報響起前 夏天結束時');
  const EVENTS = list(`機器人罷工 雕像醒來 天空裂開 鐘樓消失 恐龍過馬路 街燈開始說話 海水倒流 全城變成黑白 沒有人記得他 地圖改了方向 影子先走一步 火車開進雲裡 隕石敲門 博物館開始呼吸 所有電話同時響起 河流改道 玩具站成一排 城堡搬了家 宇宙按下暫停 巨人打了噴嚏
    電梯往下不停 稻草人出門 月亮靠得太近 冰山唱起歌 時鐘倒著走 紙船抵達火星 一封信自己打開 英雄忘了密碼`);
  const IFS = list('重力放假一天 月亮是空心的 影子先走 城市會游泳 明天不來 海倒過來 鑰匙都一樣 時間欠費 英雄睡過頭 反派說對了 星星會過期 地心有人住 雲可以打包 機器人會做夢 恐龍還在上班 宇宙只有一層樓');
  const PARTS = ['（上）', '（下）', '：前傳', '：完結篇', '・續'];

  const TROPES = list(`太空冒險 時光旅行 平行宇宙 起源故事 雙重身分 祕密基地 城市守護者 機器人 偵探推理 外星訪客 蒸氣龐克 海底世界 古文明 恐龍 巨大機甲 忍者 武俠 怪盜 間諜 幽靈船 海盜 西部 公路旅行 馬戲團 魔術 鍊金術 飛龍 巨人 精靈 妖怪 民間傳說 神話 都市傳說 校園社團 圖書館 博物館 鐵道 飛行船 潛水艇 賽車
    機械改造 人工智慧 複製人 變身 隱形 讀心術 瞬間移動 超級速度 飛行 操控天氣 操控火焰 操控冰雪 控風 重力 聲波 夜視 橡皮身體 巨大化 縮小術 分身 不死之身 預知未來 動物夥伴 機器狗 貓咪 鳥類 昆蟲 植物 深海生物 菌菇 末日 廢土 洪水 冰河期 火山 颱風 沙漠 極地 叢林 孤島 山難 洞穴 地心 月球 火星 土星環 黑洞 彗星 太空站 殖民星球
    星際戰爭 銀河議會 反派聯盟 英雄小隊 師徒 雙胞胎 兄弟 老搭檔 宿敵 背叛 和解 救援 逃脫 潛入 尋寶 解謎 密室 審判 比武大會 料理對決 棋局 競速 登山 潛水 考古 發明 實驗失控 瘋狂科學家 天才少年 退休英雄 新手英雄 代班英雄 冒牌英雄 平凡上班族 郵差 廚師 消防員 警長 車掌 燈塔 鐘錶 玩具 紙藝 木偶 面具 披風 盾牌 長劍 弓箭 鐵鎚 雨傘
    放大鏡 懷錶 地圖 鑰匙 信件 日記 水晶 寶石 王冠 卷軸 藥水 符咒 溫室 機票 車票 黑白線稿 全彩 精裝 復刻版 初版 限量封面 雙封面 作者簽名 外傳 前傳 番外篇 短篇集 完結篇 連載中 跨界合作 紀念號 年度特刊 聖誕特刊 夏日特刊 創刊號 得獎作品 改編動畫 四格 無字漫畫 水彩 剪影 網點 復古畫風 冷笑話 黑色幽默 溫馨 催淚 燒腦 慢節奏 熱血 懸疑
    友情 成長 勇氣 犧牲 環保 和平 正義 自由 失憶 倒敘 第一人稱 群像劇 獨角戲 書信體 夢境 童話改編 歷史改編 運動 音樂 舞蹈 戲劇 攝影 園藝 釣魚 露營 咖啡館 麵包店 夜市 廟會 車站 港口 機場 工廠 礦坑 農場 牧場 醫院 法庭 郵局 銀行 飯店 遊樂園 動物園 植物園 天文台 氣象站 廣播電台 報社 出版社故事 古董店 書店 修車廠 直升機 熱氣球 雲霄飛車 滑板 腳踏車 機車 貨車 計程車 火箭 衛星 望遠鏡`);
  const POWERS = list('會飛 會隱形 力大無窮 會變身 讀心術 瞬間移動 機械身軀 水中呼吸 操控火焰 操控冰雪 超級速度 夜視 橡皮身體 不死之身 控風 會分身 操控天氣 預知未來 聲波 縮小術');
  const HOUSE = list('晨星 北斗 藍鯨 齒輪 紅磚 白塔 銀河 遠洋 松林 雷鳥 方舟 梟 燈塔 火箭 青銅 琥珀 月台 沙漏 羅盤 極光 銅鑼 橡實 海狸 風箏'), KIND = list('漫畫 出版 書房 工房 文庫 製作 圖文 書系 叢書 選集 特刊 畫室 印刷所 週報');
  const MOOD = list('失眠 迷路 午睡 慢半拍 半熟 左撇子 會飛的 倒立 多話 沉默 過期 熱騰騰 第三號 隔壁 退休 無聊 圓滾滾 太空 手工 打瞌睡 路過的 穿拖鞋的'), SELF = list('鯨魚 橘子 郵差 齒輪 企鵝 鉛筆 水母 書蟲 貓頭鷹 茶壺 河馬 工程師 墨水 稻草人 海獺 飯糰 刺蝟 天文台 羊駝 蘿蔔');

  const hash = text => { let h = 2166136261; for (const c of String(text)) { h ^= c.codePointAt(0); h = Math.imul(h, 16777619); } h ^= h >>> 15; h = Math.imul(h, 2246822507); h ^= h >>> 13; h = Math.imul(h, 3266489909); return (h ^ h >>> 16) >>> 0; };
  const pick = (from, h) => from[h % from.length];
  function story(about) {  // always the same one for the same title
    const h = hash(`story ${about}`), a = hash(`a${h}`), b = hash(`b${h}`), end = b % 11 === 0 ? pick(PARTS, a) : '';
    const kind = h % 100, said = kind < 58 ? `${pick(PLACES, a)}的${pick(THINGS, b)}` : kind < 76 ? `${pick(WHEN, a)}，${pick(EVENTS, b)}` : kind < 88 ? pick(VILLAINS, a) + pick(DEEDS, b)
      : kind < 98 ? `誰${pick(ACTS, a)}了${pick(LOOT, b)}？` : `如果${pick(IFS, a)}`;
    return said.endsWith('？') ? said : said + end;
  }
  function blurb({ code, cast }) {  // the back of a jacket
    const h = hash(`blurb ${code}`), a = hash(`c${h}`), b = hash(`d${h}`), who = cast[0]?.name || '主角', foe = pick(VILLAINS, b);
    return [
      pick([`${who}收到一封沒有署名的信，地址寫著「${pick(PLACES, a)}」。`, `${pick(WHEN, a)}，${who}的信箱裡多了一張單程車票。`, `${pick(PLACES, a)}傳來求救訊號，${who}只好把午餐放下。`, `沒有人相信${who}看見了${pick(THINGS, a)}。`], h),
      pick([`想在天亮以前回來，得先說服${foe}讓路。`, `這一次，${foe}居然先道歉了。`, `線索只有一個：${pick(THINGS, b)}。`, `問題是，${foe}也收到了一樣的東西。`], h >>> 3),
      pick(['本期加贈書籤一張。', '下期待續！', '附讀者來信特輯。', '含未公開草稿四頁。'], h >>> 6),
    ];
  }

  // --- who and what is in his data ---
  const many = v => Array.isArray(v) ? v : [], who = v => many(v).map(a => typeof a === 'string' ? a : a?.kanji || a?.name).filter(Boolean).map(String);
  const key = name => String(name ?? '').toLowerCase().replace(/[ ・·　]/g, '');
  const spellings = name => [name, ...String(name ?? '').split(/[（）()、]/)].map(s => String(s ?? '').trim()).filter(Boolean);
  const castIn = D => [...many(D.actresses), ...[...many(D.titles), ...Object.values(D.library_meta || {}), ...many(D.away)].flatMap(t => many(t.actresses))].filter(a => a?.kanji);
  const namesIn = D => [...who(D.actresses), ...many(D.titles).flatMap(t => who(t.actresses)), ...Object.values(D.library_meta || {}).flatMap(t => who(t.actresses)), ...many(D.away).flatMap(t => who(t.actresses))];
  function filmsIn(D) {  // code -> { cast, date, giant, maker }
    const films = new Map(), add = (code, cast, t = {}) => {
      if (!code) return;
      const had = films.get(code) || { cast: [], date: '', giant: false, maker: '' };
      films.set(code, { cast: had.cast.length ? had.cast : cast, date: had.date || String(t.release || t.date || ''), giant: had.giant || !!t.compilation || cast.length >= 5, maker: had.maker || t.maker || '' });
    };
    for (const t of many(D.titles)) add(t.code, who(t.actresses), t);
    for (const [code, t] of Object.entries(D.library_meta || {})) add(code, who(t.actresses), t);
    for (const r of many(D.library)) add(r.code, []);
    for (const t of many(D.away)) if (!films.has(t.code)) { add(t.code, who(t.actresses), t); films.get(t.code).away = true; }
    return films;
  }
  const recordsIn = D => [...many(D.titles), ...Object.entries(D.library_meta || {}).map(([code, t]) => ({ code, ...t }))];
  const often = values => { const n = new Map(); for (const v of values) if (v) n.set(v, (n.get(v) || 0) + 1); return [...n].sort(([a, x], [b, y]) => y - x || a.localeCompare(b)).map(([v]) => v); };
  // the most used first. What came later, out of the list of what he has not (her.js), stands behind it: nothing in the library gets another name for that
  const ranked = ({ own, away }, of, between = []) => [...new Set([...often(own.flatMap(of)), ...between, ...often(away.flatMap(of))])];
  let known = null, source = null;
  function learnt() {
    if (known) return known;
    const D = source || {}, owner = new Map(), films = filmsIn(D), cast = castIn(D);
    const claim = (name, whose) => { for (const s of spellings(name)) if (!owner.has(key(s))) owner.set(key(s), whose); };
    const ownerOf = name => spellings(name).map(s => owner.get(key(s))).find(Boolean);
    for (const a of many(D.actresses)) claim(a.kanji, a.kanji);  // a listed name wins
    for (const a of cast) for (const b of many(a.also)) for (const n of [b.name, b.now]) if (n) claim(n, ownerOf(a.kanji) || a.kanji);  // the names that are one woman
    const names = namesIn(D);
    for (const n of names) claim(n, ownerOf(n) || n);
    for (const a of many(D.actresses)) for (const other of [a, ...many(a.also)].flatMap(b => [b.romaji, b.kana])) if (other) claim(other, a.kanji);
    const have = {}, count = (codes, much) => { for (const code of codes) for (const n of new Set(many(films.get(code)?.cast).map(ownerOf))) have[n] = (have[n] || 0) + much; };
    count(many(D.library).map(r => r.code), 10000); count([...films.keys()].filter(code => !films.get(code).away), 1);
    const people = [...new Set(owner.values())], place = new Map(people.map((n, i) => [n, i]));
    people.sort((x, y) => (have[y] || 0) - (have[x] || 0) || place.get(x) - place.get(y));
    const heroes = new Map(people.map((n, i) => {
      const base = HEROES[i % HEROES.length], round = Math.floor(i / HEROES.length);
      return [n, { ...base, name: (round ? AGAIN[(round - 1) % AGAIN.length] : '') + base.zh, series: base.en + (round ? ` v${round + 1}` : ''), round }];
    }));
    const parts = { own: recordsIn(D), away: many(D.away) }, records = [...parts.own, ...parts.away], houses = new Map(ranked(parts, t => [t.maker, t.maker, t.label]).map((h, i) => [h, HOUSE[i % HOUSE.length] + KIND[(Math.floor(i / HOUSE.length) + i) % KIND.length]]));
    known = { D, films, ownerOf, heroes, names, cast, records, parts, houses, numbers: null };
    return known;
  }
  const NOBODY = { id: 'mister-umbrella', zh: '蒙面客', en: 'Stranger', name: '蒙面客', series: 'Stranger', pictures: 4, round: 0 };
  const hero = name => { const { ownerOf, heroes } = learnt(); return heroes.get(ownerOf(name)) || NOBODY; };
  const mixed = code => /^FC2/i.test(code) ? SMALL : pick(MIXED, hash(String(code).split('-')[0]));
  function seriesOf(code) {
    const film = learnt().films.get(code), cast = many(film?.cast).map(hero);
    const own = film?.giant ? GIANT : cast[0] ? { ...cast[0], zh: cast[0].name, en: cast[0].series } : mixed(code);
    return { ...own, cast: film?.giant ? cast.slice(0, 3) : cast };
  }
  function numbers() {
    const k = learnt();
    if (k.numbers) return k.numbers;
    const sets = new Map();
    for (const [code, film] of k.films) { const { en } = seriesOf(code); if (!sets.has(en)) sets.set(en, []); sets.get(en).push([film.date || '0', code, film.away ? 1 : 0]); }
    k.numbers = new Map();
    for (const own of sets.values()) own.sort(([d, c, x], [e, f, y]) => x - y || d.localeCompare(e) || c.localeCompare(f)).forEach(([, code], i) => k.numbers.set(code, i + 1));
    return k.numbers;
  }
  const numberOf = code => numbers().get(code) || 200 + hash(code) % 700;  // a code that came later, from the server
  function issue(code) {
    const { films, houses } = learnt(), film = films.get(code), own = seriesOf(code), no = numberOf(code);
    return { ...own, code, no, said: `${own.en} #${no}`, story: story(code), date: film?.date || '', house: houses.get(film?.maker) || pick(HOUSE, hash(own.en)) + '漫畫' };
  }

  // --- what is written on the page -> what stands there instead ---
  function pairs() {
    const { D, films, names, cast, records: titles, parts, houses } = learnt(), said = new Map(), put = (from, to) => { if (from && !said.has(from)) said.set(from, to); };
    for (const code of films.keys()) put(code, issue(code).said);
    for (const t of titles) if (t.code) for (const text of [t.title_zh, t.title]) put(text, story(t.code));
    const people = new Map(), name = (n, now) => { for (const s of spellings(n)) if (/\p{L}/u.test(s) && !people.has(s)) people.set(s, now); };
    for (const n of names) name(n, hero(n).name);
    for (const a of cast) for (const b of many(a.also)) for (const n of [b.name, b.now]) if (n) name(n, hero(a.kanji).name);
    for (const a of many(D.actresses)) for (const other of [a, ...many(a.also)].flatMap(b => [b.romaji, b.kana])) if (other) name(other, hero(a.kanji).name);
    const words = new Map(), numbers = new Map();  // a tag that is a number (69) would be found in every count
    const word = (from, to) => { const into = /^[\d０-９]*$/.test(from || '') ? numbers : words; if (from && !into.has(from)) into.set(from, to); };
    ranked(parts, t => many(t.genres), Object.keys(D.genre_zh || {})).forEach((g, i) => { const now = TROPES[i] || TROPES[i % TROPES.length] + '・貳'; word(g, now); word(D.genre_zh?.[g], now); });
    often(titles.flatMap(t => many(t.own_tags))).forEach(g => word(g, pick(TROPES, hash(g))));
    Object.entries(D.person_tag_labels || {}).flatMap(([ja, zh]) => [zh, ja]).forEach(t => word(t, POWERS[[...new Set(Object.values(D.person_tag_labels))].indexOf(D.person_tag_labels[t] || t) % POWERS.length]));
    for (const a of many(D.actresses)) for (const t of many(a.person_tags)) word(t, pick(POWERS, hash(t)));
    houses.forEach((now, h) => word(h, now));
    ranked(parts, t => many(t.directors)).forEach((d, i) => word(d, MOOD[i % MOOD.length] + SELF[(Math.floor(i / MOOD.length) + i * 7) % SELF.length]));
    return { said, people, words, numbers };  // said: a title or a code; people: also inside other text; words: only as a word of its own; numbers: only as a tag
  }
  const learn = D => { source = D; known = null; };
  let byTitle = null, byTitleOf = null;
  function titleOf(text) {  // the invented title of whichever title says so; one that nobody knows gets its own
    const k = learnt();
    if (byTitleOf !== k) { byTitleOf = k; byTitle = new Map(k.records.flatMap(t => [[t.title, t.code], [t.title_zh, t.code]]).filter(([said, code]) => said && code).map(([said, code]) => [String(said).trim(), code]).reverse()); }
    return story(byTitle.get(text) || text);
  }
  const isCode = text => learnt().films.has(text) || /^(?:\d{3})?[A-Za-z][A-Za-z0-9]{0,9}(?:-PPV)?-\d{2,8}$/.test(text);
  return { learn, hero, issue, story, titleOf, blurb, word: text => pick(TROPES, hash(text)), pairs, isCode, hash, HEROES };
})();

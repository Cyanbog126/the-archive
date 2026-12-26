/* 外出模式, the pictures: a comic for every title. The figures, mastheads and backgrounds are files in app/comic/;
   lettering and frames are drawn here. Every picture is a pile of CSS backgrounds on the box that already stands there, so nothing is added to the page,
   and where a file is missing the colours under it still show. comic-art.js has the shapes of the files. */
const comic = (() => {
  const INK = '#17151f', PAPER = '#fff6e0', W = 379, H = 538, SPREAD = 800, FRONT = 421;  // a front cover; the whole jacket, and where its front begins
  const FAT = "'Futura-CondensedExtraBold','AvenirNextCondensed-Heavy','Impact',sans-serif", HAN = "'PingFangTC-Semibold','PingFang TC','Microsoft JhengHei',sans-serif";
  const MONTHS = 'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split(' '), GROUND = ['#f0b83f', '#79c1d6', '#ea8469', '#9cc989', '#b39be2', '#f2a45c', '#d8d0ba', '#6d90cf', '#e58aa8', '#57b3a0'];
  const { hash } = world, esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const n1 = v => Math.round(v * 10) / 10, wide = text => [...text].reduce((n, c) => n + (c.codePointAt(0) < 256 ? .55 : 1), 0);
  const file = name => `url(/comic/${name}.webp)`;
  const svg = (w, h, body) => `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">${body}</svg>`)}")`;
  // an image at x, y in a box: CSS counts the place of a background in shares of the room that is left
  const share = (from, size, box) => Math.abs(box - size) < .01 ? 0 : from / (box - size) * 100;
  const layer = (image, x, y, w, h, bw = W, bh = H) => `${image} ${n1(share(x, w, bw) * 10) / 10}% ${n1(share(y, h, bh) * 10) / 10}% / ${n1(w / bw * 100)}% ${n1(h / bh * 100)}% no-repeat`;

  // --- who stands in front of what ---
  const poseOf = (hero, no) => hero.pictures > 1 ? 1 + (no + Math.floor(no / hero.pictures) + hero.round) % hero.pictures : 1;
  const shapeOf = (hero, pose) => COMIC_ART.figures[hero.id]?.[pose - 1] || [300, 420, .5, .15, .3];
  const sceneOf = it => 1 + (hash(it.en) % COMIC_ART.scenes + it.no * 7) % COMIC_ART.scenes;  // issues that stand side by side never share one
  const castOf = it => it.cast.length ? it.cast : [0, 1].slice(0, 1 + hash(it.code) % 2).map(i => { const h = world.HEROES[hash(`${it.code} ${i}`) % world.HEROES.length]; return { ...h, round: 0 }; });
  function figure(hero, no, box, x0, bw) {  // box: how much room, and where its feet are
    const pose = poseOf(hero, no), [w, h] = shapeOf(hero, pose), k = Math.min(box.w / w, box.h / h), low = Math.max(0, box.h - h * k) * .45;
    return layer(file(`${hero.id}-${pose}`), x0 + box.x - w * k / 2, box.y - h * k - low, w * k, h * k, bw);
  }
  function drawn(it, x0 = 0, bw = W) {  // figures, masthead and background of a front cover that begins at x0
    const [first, second, third] = castOf(it), h = hash(it.code), side = h & 1 ? 1 : -1, [tw, th] = COMIC_ART.titles[it.id] || [420, 200], k = Math.min(286 / tw, 168 / th);
    const people = second ? [figure(first, it.no, { x: 190 + side * 62, y: 548, w: 300, h: 352 }, x0, bw), figure(second, it.no + 1, { x: 190 - side * 88, y: 500, w: 230, h: 290 }, x0, bw), third && figure(third, it.no + 2, { x: 200, y: 420, w: 190, h: 220 }, x0, bw)]
      : [figure(first, it.no, { x: 190 + side * (h >>> 3) % 14, y: 548, w: 352, h: 372 + (h >>> 5) % 28 }, x0, bw)];
    return [...people.filter(Boolean), layer(file(`title-${it.id}`), x0 + 80 + (286 - tw * k) / 2, 30 + (168 - th * k) / 2, tw * k, th * k, bw), layer(file(`scene-${sceneOf(it)}`), x0, H - W / .664, W, W / .664, bw)];
  }

  // --- lettering ---
  const text = (x, y, size, said, more = '', font = HAN) => `<text x="${x}" y="${y}" font-family="${font}" font-weight="600" font-size="${size}" ${more}>${esc(said)}</text>`;
  const mid = 'text-anchor="middle"', outlined = w => `stroke="${INK}" stroke-width="${w}" stroke-linejoin="round" paint-order="stroke"`;
  const burst = (x, y, r, n = 13) => `<path d="M${Array.from({ length: n * 2 }, (_, i) => { const a = Math.PI * i / n - Math.PI / 2, q = i % 2 ? r * .8 : r; return `${n1(x + q * Math.cos(a))} ${n1(y + q * Math.sin(a))}`; }).join('L')}Z" fill="#ffd23f" stroke="${INK}" stroke-width="4" stroke-linejoin="round"/>`;
  const month = date => /^\d{4}-\d\d/.test(date) ? [MONTHS[Number(date.slice(5, 7)) - 1] || '', date.slice(0, 4)] : ['', ''];
  const BANDS = [['#ffd23f', INK], [PAPER, INK], ['#d8303f', '#fff'], [INK, '#ffd23f']];
  function lines(said) {  // one line, or two that part at the comma
    if (wide(said) <= 11.5) return [said];
    const cut = said.indexOf('，') + 1 || Math.ceil([...said].length / 2);
    return [said.slice(0, cut), said.slice(cut)];
  }
  function front(it) {
    const h = hash(it.code), said = lines(it.story), size = Math.min(said.length > 1 ? 29 : 34, 346 / Math.max(...said.map(wide))), tall = said.length > 1 ? 80 : 56, [band, ink] = BANDS[(h >>> 7) % BANDS.length], [m, y] = month(it.date);
    const call = it.no === 1 ? '創刊號' : it.cast.length > 1 ? '聯手出擊' : it.no % 25 === 0 ? '紀念號' : '';
    return `<path d="M0 0H379V25H0Z" fill="${INK}"/>${text(12, 18, 14.5, it.house, 'fill="#fff" letter-spacing="2"')}${text(367, 18.5, 14.5, `${y ? `${y} · ` : ''}NT$${45 + h % 5 * 10}`, 'fill="#fff" text-anchor="end" letter-spacing="1"', FAT)}`
      + `<path d="M12 36H72V124H12Z" fill="${PAPER}" stroke="${INK}" stroke-width="4"/><path d="M12 36H72V56H12Z" fill="${COMIC_ART.titles[it.id]?.[3] || '#d8303f'}" stroke="${INK}" stroke-width="4"/>${text(42, 52, 14, 'No.', `${mid} fill="#fff"`, FAT)}`
      + `${text(42, 95, it.no > 99 ? 30 : 40, it.no, `${mid} fill="${INK}"`, FAT)}${text(42, 117, 15, m, `${mid} fill="${INK}" letter-spacing="1"`, FAT)}`
      + (call ? `<g transform="translate(${h & 1 ? 58 : 322} 236) rotate(${h & 1 ? -10 : 10})">${burst(0, 0, 50)}${text(0, call.length > 3 ? -3 : 7, call.length > 3 ? 22 : 25, call.length > 3 ? call.slice(0, 2) : call, `${mid} fill="${INK}"`)}${call.length > 3 ? text(0, 22, 22, call.slice(2), `${mid} fill="${INK}"`) : ''}</g>` : '')
      + `<path d="M-4 ${H - tall}L383 ${H - tall - 8}V542H-4Z" fill="${band}" stroke="${INK}" stroke-width="4"/>${said.map((s, i) => text(190, H - tall + (said.length > 1 ? 31 + i * 35 : 38), n1(size), s, `${mid} fill="${ink}"`)).join('')}`;
  }
  const inks = it => { const [, , fill = '#ffd23f', side = '#1f5fc4'] = COMIC_ART.titles[it.id] || []; return [side, fill]; };
  function back(it) {  // the left part of a jacket: what the story is about
    const rows = world.blurb(it).flatMap(s => { const out = []; let row = ''; for (const c of s) { if (wide(row) >= 14.5 && !'，。？！…」、'.includes(c)) { out.push(row); row = ''; } row += c; } return [...out, row]; });
    const tall = 74 + rows.length * 29, bars = Array.from({ length: 26 }, (_, i) => `<path d="M${262 + i * 3.1} 470h${1 + (hash(it.code) >>> i) % 2}v40h-1.6Z" fill="${INK}"/>`).join('');
    return `<path d="M26 40H353V${40 + tall}H26Z" fill="${PAPER}" stroke="${INK}" stroke-width="4"/>${text(44, 78, 25, it.zh, `fill="#d8303f"`)}${rows.map((s, i) => text(44, 112 + i * 29, 20, s, `fill="${INK}"`)).join('')}`
      + `<path d="M252 462H353V528H252Z" fill="#fff" stroke="${INK}" stroke-width="3"/>${bars}${text(302, 523, 11, `NT$${45 + hash(it.code) % 5 * 10}`, `${mid} fill="${INK}"`, FAT)}`;
  }
  function strip(it) {  // the back of a jacket, 41 wide: number, name, house
    const [ground, fill] = inks(it), name = [...it.zh].slice(0, 8), step = Math.min(33, 215 / name.length), end = 74 + name.length * step + 12;
    return `<path d="M0 0H42V${H}H0Z" fill="${ground}"/><path d="M0 0H42V52H0Z" fill="${PAPER}"/><path d="M0 50H42V56H0Z" fill="${INK}"/>${text(21, 35, it.no > 99 ? 20 : 26, it.no, `${mid} fill="${INK}"`, FAT)}`
      + name.map((c, i) => text(21, n1(70 + (i + .82) * step), n1(Math.min(29, step * .92)), c, `${mid} fill="${fill}" ${outlined(4)}`)).join('') + `<path d="M0 ${n1(end)}H42V${n1(end + 6)}H0Z" fill="${INK}"/><path d="M.7 0V538M41.3 0V538" stroke="${INK}" stroke-opacity=".55" stroke-width="1.4"/>${text(21, 520, 15, it.house.slice(0, 2), `${mid} fill="${fill}" ${outlined(3)}`)}`;
  }

  // --- the four kinds of pictures ---
  const under = it => inks(it)[0];
  const cover = it => `${[layer(svg(W, H, front(it)), 0, 0, W, H), ...drawn(it)].join(', ')}, ${under(it)}`;
  const jacket = it => `${[layer(svg(SPREAD, H, `${back(it)}<g transform="translate(379 0)">${strip(it)}</g><svg x="${FRONT}" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${front(it)}</svg>`), 0, 0, SPREAD, H, SPREAD),
    ...drawn(it, FRONT, SPREAD), layer(file(`scene-${1 + (sceneOf(it) + 11) % COMIC_ART.scenes}`), 0, 0, W, H, SPREAD)].join(', ')}, ${under(it)}`;
  const PANO = 12;  // so many books side by side make one picture
  function spine(it, i) {  // i: which book of its set this is, counted from the left. Number and name are the text that stands there (outing.css), in the colours of the masthead
    const n = i % PANO, hero = castOf(it)[0], [w, h] = shapeOf(hero, 1), k = Math.min(290 / h, 300 / w), [side, fill] = inks(it);
    return { side, fill, art: `${layer(file(`${hero.id}-1`), 20 - n * 41, H - 8 - h * k, w * k, h * k, 41)}, ${layer(file(`scene-${1 + hash(it.en) % COMIC_ART.scenes}`), -n * 41, H - 41 * PANO / .664, 41 * PANO, 41 * PANO / .664, 41)}, ${side}` };
  }
  const posed = (hero, about) => hero.pictures > 1 ? 1 + (hero.round ? hero.round + hash(about) % 3 : 1) % hero.pictures : 1;
  function face(hero, about) {  // the head only, on one colour
    const pose = posed(hero, about), [w, h, cx, cy, s] = shapeOf(hero, pose), tall = 100 / s, broad = tall * w / h;
    return `${layer(file(`${hero.id}-${pose}`), 50 - cx * broad, 50 - cy * tall, broad, tall, 100, 100)}, ${GROUND[hash(hero.name) % GROUND.length]}`;
  }
  return { cover, jacket, spine, face };
})();

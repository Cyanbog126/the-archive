/* Just enough of a page for the tests of 外出模式 in node: HTML in, elements with the parts that disguise.js asks for, HTML out. Stands before
   disguise.js, which looks for an observer when it is read. TestPage.show(root) makes a tree the page, TestPage.tell(records) is the browser reporting. */
const TestPage = (() => {
  const VOID = new Set(['IMG', 'INPUT', 'BR', 'HR', 'LINK', 'META', 'WBR']), ENTITY = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'", nbsp: '\u00a0' };
  const plain = s => s.replace(/&(amp|lt|gt|quot|#39|nbsp);/g, (_, k) => ENTITY[k]), esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const outside = (text, stop) => {  // cuts at a mark that stands outside brackets
    const parts = ['']; let deep = 0;
    for (const c of text) { if (/[([]/.test(c)) deep++; if (/[)\]]/.test(c)) deep--; if (!deep && stop.test(c)) parts.push(''); else parts[parts.length - 1] += c; }
    return parts.map(p => p.trim()).filter(Boolean);
  };
  const PIECE = /:(is|not)\(((?:[^()]|\([^()]*\))*)\)|\[([\w-]+)(?:(\*?=)"([^"]*)")?\]|\.([\w-]+)|([\w*]+)/g;
  const fits = (el, compound) => [...compound.matchAll(PIECE)].every(([, group, inner, name, how, want, cls, tag]) => {
    if (group) return outside(inner, /,/).some(s => matches(el, s)) === (group === 'is');
    if (name) { const have = el.getAttribute(name); return have !== null && (!how || (how === '=' ? have === want : have.includes(want))); }
    return cls ? el.classList.contains(cls) : tag === '*' || el.nodeName === tag.toUpperCase();
  });
  function matches(el, selector) {
    const steps = outside(selector.replace(/\s*>\s*/g, ' >'), /\s/), up = (node, i) => {
      if (!node || node.nodeType !== 1 || !fits(node, steps[i].replace(/^>/, ''))) return false;
      if (!i) return true;
      if (steps[i][0] === '>') return up(node.parentNode, i - 1);
      for (let n = node.parentNode; n; n = n.parentNode) if (up(n, i - 1)) return true;
      return false;
    };
    return up(el, steps.length - 1);
  }
  const all = node => [node, ...(node.children || []).flatMap(all)];
  class Text {
    constructor(data) { this.nodeType = 3; this.nodeName = '#text'; this.data = data; this.parentNode = null; }
    get parentElement() { return this.parentNode; }
  }
  class Element {
    constructor(name, attrs = {}) { this.nodeType = 1; this.nodeName = name.toUpperCase(); this.attrs = { ...attrs }; this.children = []; this.parentNode = null; }
    get parentElement() { return this.parentNode; }
    get previousElementSibling() { const own = this.parentNode.children.filter(n => n.nodeType === 1); return own[own.indexOf(this) - 1] || null; }
    get classList() { return { contains: c => (this.attrs.class || '').split(/\s+/).includes(c) }; }
    get dataset() { return Object.fromEntries(Object.entries(this.attrs).filter(([k]) => k.startsWith('data-')).map(([k, v]) => [k.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase()), v])); }
    get style() {
      const read = () => new Map((this.attrs.style || '').split(';').filter(s => s.includes(':')).map(s => [s.slice(0, s.indexOf(':')).trim(), s.slice(s.indexOf(':') + 1).trim()]));
      const write = m => { this.attrs.style = [...m].map(([k, v]) => `${k}:${v}`).join(';'); };
      return { getPropertyValue: k => read().get(k) || '', setProperty: (k, v) => write(read().set(k, v)), removeProperty: k => { const m = read(); m.delete(k); write(m); } };
    }
    getAttribute(k) { return Object.hasOwn(this.attrs, k) ? this.attrs[k] : null; }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    removeAttribute(k) { delete this.attrs[k]; }
    append(...nodes) { for (const n of nodes) { n.parentNode = this; this.children.push(n); } return this; }
    matches(list) { return outside(list, /,/).some(s => matches(this, s)); }
    closest(list) { for (let n = this; n; n = n.parentNode) if (n.matches(list)) return n; return null; }
    querySelectorAll(list) { return all(this).filter(n => n !== this && n.nodeType === 1 && n.matches(list)); }
  }
  const TOKEN = /<!--[\s\S]*?-->|<(\/?)([a-zA-Z][\w-]*)((?:\s+[^\s=>/]+(?:="[^"]*")?)*)\s*\/?>|([^<]+)/g;
  function parse(html) {
    const root = new Element('html'); let at = root;
    for (const [, closes, name, attrs, text] of html.matchAll(TOKEN)) {
      if (text !== undefined) at.append(new Text(plain(text)));
      else if (closes) { let n = at; while (n !== root && n.nodeName !== name.toUpperCase()) n = n.parentNode; at = n.parentNode || root; }
      else if (name) {
        const el = new Element(name, Object.fromEntries([...attrs.matchAll(/([^\s=>/]+)(?:="([^"]*)")?/g)].map(([, k, v]) => [k, plain(v || '')])));
        at.append(el);
        if (!VOID.has(el.nodeName)) at = el;
      }
    }
    return root;
  }
  // attributes in order of their names: one that was taken away and put back stands last
  const html = node => node.nodeType === 3 ? esc(node.data) : `<${node.nodeName.toLowerCase()}${Object.entries(node.attrs).sort().map(([k, v]) => ` ${k}="${esc(v)}"`).join('')}>${VOID.has(node.nodeName) ? '' : `${node.children.map(html).join('')}</${node.nodeName.toLowerCase()}>`}`;
  const page = { observers: [], dropped: 0, watching: false };
  globalThis.NodeFilter = { SHOW_TEXT: 4 };
  globalThis.MutationObserver = class {
    constructor(f) { page.observers.push(f); }
    observe() { page.watching = true; }
    disconnect() { page.watching = false; }
    takeRecords() { page.dropped++; return []; }
  };
  const walker = root => { const texts = all(root).filter(n => n.nodeType === 3); let i = -1; return { nextNode: () => ++i < texts.length, get currentNode() { return texts[i]; } }; };
  return {
    parse, html, page, Text, Element,
    show(root) { globalThis.document ??= {}; const doc = typeof document === 'object' ? document : globalThis.document; doc.documentElement = root; doc.createTreeWalker = walker; return root; },
    tell(...records) { page.observers.forEach(f => f(records)); },
    find: (root, list) => root.querySelectorAll(list)[0],
  };
})();

/* Enough of a browser for the scripts of the page to start in node. BROWSER.outing(true) is what isOuting() asks for. */
const BROWSER = (() => {
  const box = () => ({ hidden: true, innerHTML: '', textContent: '', value: '', dataset: {}, style: { setProperty() {} }, offsetHeight: 0, addEventListener() {}, setAttribute() {}, removeAttribute() {}, focus() {},
    insertAdjacentHTML() {}, append() {}, remove() {}, querySelector: () => null, querySelectorAll: () => [], classList: { add() {}, remove() {}, toggle() {}, contains: () => false } });
  const els = {}, classes = new Set(), root = Object.assign(box(), { classList: { contains: c => classes.has(c) } }), store = {};
  return {
    outing(on) { if (on) classes.add('outing'); else classes.delete('outing'); },
    start(data, kept = {}, state = null) {
      Object.assign(store, kept);
      const set = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
      set('localStorage', { getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } });
      set('history', { state, pushState() {}, replaceState(s) { this.state = s; }, go() {}, back() {} });
      set('location', { protocol: 'http:', hostname: '127.0.0.1', reload() {}, replace(to) { this.gone = to; } });
      set('window', { addEventListener() {}, scrollTo() {}, scrollY: 0, innerWidth: 1440, innerHeight: 900 });
      set('ResizeObserver', class { observe() {} });
      set('getComputedStyle', () => ({ position: 'static' }));
      set('fetch', () => new Promise(() => {}));
      set('document', { documentElement: root, body: box(), visibilityState: 'visible', addEventListener() {}, querySelector: s => (s === 'header' || s === 'nav' || s.startsWith('nav ') ? box() : null), querySelectorAll: () => [],
        getElementById: id => (id === 'data' ? { textContent: JSON.stringify(data) } : els[id] ??= box()), createElement: box });
    },
  };
})();

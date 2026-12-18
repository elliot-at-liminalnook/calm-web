// Calm Web content script. Runs at document_start in every frame.
// Finds text blocks as they are added to the page, makes them unreadable until
// the background worker returns a verdict, then shows or collapses each one.
(() => {
  'use strict';
  if (globalThis.__calmWeb) return;
  globalThis.__calmWeb = true;

  const ATTR = 'data-calm';
  const LABEL = 'data-calm-label';
  const MIN_CHARS = 20;      // shorter text is left alone (labels, counters)
  const MIN_WORDS = 3;
  const MAX_CHARS = 1500;    // per block sent to the API
  const GROUP_MAX = 3000;    // sibling paragraphs up to this much text are judged as one unit
  const CHUNK = 100;         // blocks per request (4 questions each)
  const MAX_BLOCKS = 4000;   // per page, then stop classifying
  const IMG_MIN = 120;       // smaller images (icons, avatars) are left alone
  const IMG_CHUNK = 8;       // images per request
  const FLUSH_MS = 80;
  const FLUSH_MAX_MS = 250;

  const DEFAULTS = {
    enabled: true,
    filterMode: 'block',     // 'block': hide what matches; 'allow': show only what clears the bar
    allowThreshold: 0.7,
    hideNegative: true,
    negThreshold: 0.5,
    hideLowSubstance: true,
    subThreshold: 0.3,
    hideConspiracy: true,
    conThreshold: 0.5,
    hideImages: true,
    hideLoaded: true,
    customRules: [],
    ruleThreshold: 0.3,
    mode: 'placeholder',     // or 'remove'
    failOpen: false,
    pausedSites: ['mail.google.com', 'docs.google.com', 'accounts.google.com', 'calendar.google.com'],
  };

  const INLINE = new Set(['A', 'ABBR', 'B', 'BDI', 'BDO', 'BR', 'CITE', 'CODE', 'DATA', 'DEL', 'DFN', 'EM', 'FONT', 'I',
    'IMG', 'INS', 'KBD', 'MARK', 'Q', 'S', 'SAMP', 'SMALL', 'SPAN', 'STRONG', 'SUB', 'SUP', 'TIME', 'U', 'VAR', 'WBR']);
  const SKIP = 'script,style,noscript,template,svg,math,canvas,textarea,input,select,option,button,pre,nav,footer,' +
    'head,title,[contenteditable=""],[contenteditable="true"],[role="navigation"],[role="button"],[role="menu"],' +
    '[role="menubar"],[role="tablist"],[role="toolbar"],[role="banner"],[role="contentinfo"],[role="textbox"],' +
    '[aria-hidden="true"],label,[role="radio"],[role="checkbox"],[role="option"],[role="listbox"],[role="radiogroup"]';

  let settings = { ...DEFAULTS };
  const allowMode = () => settings.filterMode === 'allow';
  let active = true;
  let classified = 0;
  const info = new WeakMap();   // element -> { hash, revealed }
  const verdicts = new Map();   // hash -> [neg, sub, ui, con] | { error }
  const waiting = new Map();    // hash -> Set<element>
  const dirty = new Set();
  const imgQueue = [];
  let imgTimer = 0;
  let timer = 0;
  let firstDirtyAt = 0;
  let statsTimer = 0;

  // ---- block discovery ----------------------------------------------------

  function blockOfElement(el) {
    // An inline element placed into a slot (a post title, say) is laid out on its own: treat it as a block.
    while (el && INLINE.has(el.tagName) && !el.hasAttribute('slot')) el = el.parentElement;
    if (!el || el === document.body || el === document.documentElement) return null;
    if (el.closest(SKIP)) return null;
    return el;
  }

  // Text that belongs to the block itself: its text nodes and inline children,
  // not the text of nested blocks (those are judged separately).
  function ownText(el) {
    let out = '';
    for (const n of el.childNodes) {
      if (n.nodeType === 3) out += n.nodeValue;
      else if (n.nodeType === 1 && INLINE.has(n.tagName) && !n.hasAttribute('slot')) out += n.textContent;
      else out += ' ';
    }
    return out.replace(/\s+/g, ' ').trim();
  }

  // A comment is usually a run of sibling <p> elements. Judging each paragraph alone lets a
  // rant through piece by piece, so short runs are judged, hidden and revealed together.
  // Long runs (articles) are still judged paragraph by paragraph.
  function groupOf(el) {
    const parent = el.parentElement;
    if (el.tagName !== 'P' || !parent) return null;
    const members = [];
    for (const c of parent.children) if (c.tagName === 'P' && !c.closest(SKIP)) members.push(c);
    if (members.length < 2) return null;
    const text = members.map(ownText).filter(Boolean).join('\n');
    // Allow-list mode judges a long run by its opening, as one unit: a high bar applied to every
    // paragraph would leave a good article full of holes.
    return text.length <= GROUP_MAX || allowMode() ? { members, text } : null;
  }

  // Post titles are judged even when short ("Me when I lie"): they decide the whole post.
  const TITLE = 'h1,h2,h3,[slot="title"]';
  const tooShort = (el, text) => {
    // With an allow list, short remarks ("lol") have to earn their place too.
    if (allowMode() && (el.tagName === 'P' || (el.matches(TITLE) && postOf(el)))) return text.length < 2;
    const title = el.matches(TITLE) && postOf(el);
    return text.length < (title ? 6 : MIN_CHARS) || text.split(' ').length < (title ? 2 : MIN_WORDS);
  };

  function touch(el) {
    if (!el || dirty.has(el)) return;
    dirty.add(el);
    // Unreadable straight away, before the next paint. Short blocks are spared the flicker.
    const st = info.get(el);
    if (!(st && st.revealed) && el.getAttribute(ATTR) !== 'pending' && (el.textContent.length >= MIN_CHARS || !tooShort(el, el.textContent.trim()))) {
      el.setAttribute(ATTR, 'pending');
    }
    if (!firstDirtyAt) firstDirtyAt = performance.now();
    clearTimeout(timer);
    const wait = Math.max(0, Math.min(FLUSH_MS, FLUSH_MAX_MS - (performance.now() - firstDirtyAt)));
    timer = setTimeout(flush, wait);
  }

  function considerText(node) {
    if (node.nodeValue && /\S/.test(node.nodeValue)) touch(blockOfElement(node.parentElement));
  }

  function scan(node) {
    if (node.nodeType === 3) return considerText(node);
    if (node.nodeType !== 1) return;
    if (node.tagName === 'IMG') return touchImg(node, false);
    for (const img of node.getElementsByTagName('img')) touchImg(img, false);
    if (node.matches(SKIP)) return;
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    for (let t = walker.nextNode(); t; t = walker.nextNode()) considerText(t);
  }

  const observer = new MutationObserver((mutations) => {
    for (const m of mutations) {
      if (m.type === 'characterData') {
        considerText(m.target);
      } else if (m.type === 'attributes') {
        if (m.target.tagName === 'IMG') touchImg(m.target, true);
      } else {
        for (const n of m.addedNodes) scan(n);
        // Text removed or replaced inside a block we already judged.
        if (m.removedNodes.length && m.target.nodeType === 1) {
          const b = blockOfElement(m.target);
          if (b && info.has(b)) touch(b);
        }
      }
    }
  });

  // ---- images -------------------------------------------------------------
  // An image is invisible from the moment it is inserted (or its source changes) until it
  // has loaded and been judged. Small images are released as soon as their size is known.

  function touchImg(img, sourceChanged) {
    if (!active || !settings.hideImages) return;
    const state = img.getAttribute(ATTR);
    if (!sourceChanged && state && state !== 'pending') return;
    show(img, 'pending');
    if (img.complete) judgeImg(img);
  }

  function judgeImg(img) {
    if (!active || !settings.hideImages) return;
    const url = img.currentSrc || img.src || '';
    const r = img.getBoundingClientRect();
    const small = img.naturalWidth < IMG_MIN || img.naturalHeight < IMG_MIN ||
      (r.width > 0 && r.width < 100) || (r.height > 0 && r.height < 100);
    if (small || !/^https?:/.test(url) || /\.svg([?#]|$)/i.test(url)) {
      info.delete(img);
      return show(img, 'skip');
    }
    const h = (allowMode() ? 'ai' : 'i') + hash(url);
    const prev = info.get(img);
    info.set(img, { hash: h, img: true, revealed: !!prev && prev.revealed && prev.hash === h });
    if (!verdicts.has(h)) {
      if (!waiting.has(h)) {
        waiting.set(h, new Set());
        imgQueue.push({ h, url });
        clearTimeout(imgTimer);
        imgTimer = setTimeout(flushImgs, 120);
      }
      waiting.get(h).add(img);
    }
    apply(img);
  }

  function flushImgs() {
    while (imgQueue.length) send(imgQueue.splice(0, IMG_CHUNK), 'classify-images');
  }

  document.addEventListener('load', (e) => { if (e.target instanceof HTMLImageElement) judgeImg(e.target); }, true);
  document.addEventListener('error', (e) => {
    if (e.target instanceof HTMLImageElement && e.target.hasAttribute(ATTR)) { info.delete(e.target); show(e.target, 'skip'); }
  }, true);

  // ---- verdicts -----------------------------------------------------------

  function hash(str) { // cyrb53
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (let i = 0; i < str.length; i++) {
      const c = str.charCodeAt(i);
      h1 = Math.imul(h1 ^ c, 2654435761);
      h2 = Math.imul(h2 ^ c, 1597334677);
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
  }

  const BELOW_BAR = 'Hidden · not insightful enough';

  // Returns the stub label if the block should be hidden, otherwise null.
  function decide(v, isImg) {
    if (isImg && !settings.hideImages) return null;
    if (v.error) return settings.failOpen ? null : `Not checked (${v.error})`;
    const [neg, sub, ui, con = 0, loaded = 0, ...custom] = v;
    const wanted = allowMode() ? custom.pop() ?? 0 : 1;
    const top = Math.max(0, ...custom); // name the strongest matching rule on the stub
    // Bylines and other interface text need a clear match, or weak scores would strip the page's furniture.
    // The allow bar already removes borderline text, so there too a rule must be a clear match to overrule it.
    const hit = top >= (ui >= 0.5 || allowMode() ? Math.max(0.5, settings.ruleThreshold) : settings.ruleThreshold) ? custom.indexOf(top) : -1;
    const ruleName = hit >= 0 && (settings.customRules[hit] || 'custom rule').split(/[:.]/)[0].slice(0, 40);
    if (isImg) {
      if (neg >= settings.negThreshold) return `Hidden image · disturbing ${Math.round(neg * 100)}%`;
      if (ruleName) return `Hidden image · ${ruleName}`;
      const clears = Math.max(wanted, sub) >= settings.allowThreshold; // a chart informs without being "insightful" as such
      if (ui < 0.5 && sub < settings.subThreshold && !(allowMode() && clears)) return 'Hidden image · not informative';
      if (allowMode() && ui < 0.5 && !clears) return BELOW_BAR;
      return null;
    }
    if (settings.hideNegative && neg >= settings.negThreshold) return `Hidden · negative tone ${Math.round(neg * 100)}%`;
    if (settings.hideConspiracy && con >= settings.conThreshold) return `Hidden · conspiracy ${Math.round(con * 100)}%`;
    if (settings.hideLoaded && loaded >= 0.5) return 'Hidden · loaded question';
    if (ruleName) return `Hidden · ${ruleName}`;
    if (allowMode()) return ui >= 0.5 || wanted >= settings.allowThreshold ? null : BELOW_BAR;
    if (settings.hideLowSubstance && ui < 0.5 && sub < settings.subThreshold) return 'Hidden · low substance';
    return null;
  }

  // When a post's title is hidden, the rest of that post (media, body) goes with it, leaving
  // only the title's stub. A post is the nearest <article>, role=article or <something-post>.
  function postOf(el) {
    if (!el.matches('h1,h2,h3,[slot="title"]')) return null;
    for (let p = el.parentElement, i = 0; p && p !== document.body && i < 8; p = p.parentElement, i++) {
      if (p.tagName === 'ARTICLE' || p.tagName.endsWith('-POST') || p.getAttribute('role') === 'article') {
        return p.querySelector('h1,h2,h3,[slot="title"]') === el ? p : null;
      }
    }
    return null;
  }

  // ---- allow-list mode: judge posts and articles whole ----------------------
  // A title is judged together with the text of its post, and the post's verdict then covers
  // its subheadings, lists, captions and pictures, unless one of them trips a hide rule itself.

  const isPost = (p) => p.tagName === 'ARTICLE' || p.tagName.endsWith('-POST') || p.tagName.endsWith('-COMMENT') || p.getAttribute('role') === 'article';

  function postText(title) {
    const post = postOf(title);
    let text = ownText(title);
    for (const p of post ? post.querySelectorAll('p') : []) {
      if (text.length >= GROUP_MAX) break;
      let home = p.parentElement; // leave out comments nested inside the article
      while (home && !isPost(home)) home = home.parentElement;
      if (home === post && !p.closest(SKIP)) text += '\n' + ownText(p);
    }
    return text.slice(0, GROUP_MAX);
  }

  const passes = (el) => {
    const st = info.get(el);
    const v = st && verdicts.get(st.hash);
    return !!v && !v.error && v[v.length - 1] >= settings.allowThreshold && !decide(v, st.img);
  };

  function coveredByContext(el) {
    let near = el.tagName !== 'P'; // paragraphs answer for themselves, or for their post's title
    for (let p = el.parentElement, i = 0; p && p !== document.documentElement; p = p.parentElement, i++) {
      // Only the closest paragraphs can vouch for something, so a good article never covers the comments under it.
      const run = near && i < 3 ? [...p.children].filter((c) => c.tagName === 'P' && c !== el && !c.contains(el)) : [];
      if (run.length) {
        near = false;
        if (run.some(passes)) return true;
      }
      if (isPost(p)) {
        const title = p.querySelector(TITLE);
        return !!title && title !== el && passes(title);
      }
    }
    return false;
  }

  // A title or a run of paragraphs has just been judged: update what depends on it.
  function applyDependents(el) {
    const st = info.get(el);
    if (!allowMode() || !st || !(st.title || el.tagName === 'P')) return;
    const scope = st.title ? postOf(el) : el.parentElement;
    for (const d of scope ? scope.querySelectorAll(`[${ATTR}]`) : []) if (d !== el) apply(d);
  }

  function syncPost(el, hidden) {
    if (!hidden && !el.hasAttribute('data-calm-title')) return;
    const post = postOf(el);
    if (!post) return;
    if (hidden) { el.setAttribute('data-calm-title', ''); post.setAttribute('data-calm-post', 'hidden'); }
    else { el.removeAttribute('data-calm-title'); post.removeAttribute('data-calm-post'); }
  }

  function show(el, state) {
    if (state === 'ok' || state === 'revealed' || state === 'skip') syncPost(el, false);
    if (el.getAttribute(ATTR) !== state) el.setAttribute(ATTR, state);
    if (state !== 'hidden') el.removeAttribute(LABEL);
  }

  function apply(el) {
    const st = info.get(el);
    if (!st) return;
    if (st.revealed) return show(el, 'revealed');
    const v = verdicts.get(st.hash);
    if (!v) return show(el, 'pending');
    let label = decide(v, st.img);
    if (label === BELOW_BAR && coveredByContext(el)) label = null;
    if (!label) return show(el, 'ok');
    if (st.rest) return show(el, 'hidden-more'); // later paragraphs of a hidden comment: no stub of their own
    if (!st.img && el.getAttribute(ATTR) !== 'hidden') {
      const cs = getComputedStyle(el);
      el.style.setProperty('--calm-fs', cs.fontSize);
      el.style.setProperty('--calm-lh', cs.lineHeight);
    }
    el.setAttribute(LABEL, `${label} · click to show`);
    show(el, 'hidden');
    if (!st.img) syncPost(el, true);
  }

  function flush() {
    timer = 0;
    firstDirtyAt = 0;
    if (!active) return dirty.clear();
    if (allowMode()) { // new text in a post changes what its title is judged on
      for (const el of [...dirty]) {
        let p = el.parentElement;
        while (p && !isPost(p)) p = p.parentElement;
        const title = el.tagName === 'P' && p && p.querySelector(TITLE);
        if (title && postOf(title) === p && !title.closest(SKIP)) dirty.add(title);
      }
    }
    const items = [];
    const done = new Set();
    const settled = [];
    for (const el of dirty) {
      if (!el.isConnected || done.has(el)) continue;
      const group = groupOf(el);
      const members = group ? group.members : [el];
      const title = allowMode() && el.matches(TITLE) && !!postOf(el);
      const text = title ? postText(el) : group ? group.text : ownText(el);
      for (const m of members) done.add(m);
      if (tooShort(el, text) || classified >= MAX_BLOCKS) {
        for (const m of members) { info.delete(m); show(m, 'skip'); }
        continue;
      }
      const h = (allowMode() ? 'a' : '') + hash(text);
      members.forEach((m, i) => {
        const prev = info.get(m);
        info.set(m, { hash: h, title, rest: i > 0, group: group ? el.parentElement : null, revealed: !!prev && prev.revealed && prev.hash === h });
      });
      if (!verdicts.has(h)) {
        if (!waiting.has(h)) {
          waiting.set(h, new Set());
          items.push({ h, text: text.slice(0, group || title ? GROUP_MAX : MAX_CHARS) });
          classified++;
        }
        for (const m of members) waiting.get(h).add(m);
      }
      members.forEach(apply);
      settled.push(members[0]);
    }
    for (const el of settled) if (verdicts.has(info.get(el)?.hash)) applyDependents(el);
    dirty.clear();
    for (let i = 0; i < items.length; i += CHUNK) send(items.slice(i, i + CHUNK));
    reportStats();
  }

  async function send(items, type = 'classify') {
    let resp;
    try {
      resp = await chrome.runtime.sendMessage({ type, items, allowMode: allowMode() });
    } catch {
      resp = null; // the extension was reloaded or removed under this page
    }
    // No key, or the extension was reloaded under us: stand down rather than blank the page.
    if (!resp) return deactivate('Calm Web was updated or restarted, so this page is no longer filtered. Click to reload it.', true);
    if (resp.fatal) return deactivate('Calm Web has no API key, so nothing is filtered. Add one from its toolbar button.');
    const judged = [];
    for (const { h } of items) {
      verdicts.set(h, resp.results?.[h] ?? { error: resp.error || 'no result' });
      for (const el of waiting.get(h) || []) if (el.isConnected) { apply(el); judged.push(el); }
      waiting.delete(h);
    }
    judged.forEach(applyDependents);
    reportStats();
  }

  // In a tab left open across an extension reload, sendMessage throws at once instead of
  // rejecting, so both need catching. Only the badge count is lost.
  function sendStats(hidden) {
    try { chrome.runtime.sendMessage({ type: 'stats', hidden }).catch(() => {}); } catch {}
  }

  function reportStats() {
    clearTimeout(statsTimer);
    statsTimer = setTimeout(() => {
      sendStats(document.querySelectorAll(`[${ATTR}="hidden"]`).length);
    }, 300);
  }

  // ---- lifecycle ----------------------------------------------------------

  // A pause applies to the site in the address bar, so embedded frames from other hosts
  // (course players, comment widgets) follow the page they sit in.
  function pageHosts() {
    const hosts = [location.hostname];
    const ancestors = location.ancestorOrigins;
    if (ancestors && ancestors.length) {
      try { hosts.push(new URL(ancestors[ancestors.length - 1]).hostname); } catch {}
    }
    return hosts.filter(Boolean);
  }

  function isPaused() {
    if (!settings.enabled) return true;
    return pageHosts().some((host) => settings.pausedSites.some((s) => host === s || host.endsWith('.' + s)));
  }

  function syncRoot() {
    const root = document.documentElement;
    if (!root) return;
    root.setAttribute('data-calm-mode', settings.mode);
    root.toggleAttribute('data-calm-on', active);
  }

  // Filtering never stops silently: if this page can no longer be checked, say so.
  function notify(text, reloadOnClick) {
    if (window !== window.top || document.getElementById('calm-web-notice') || !document.body) return;
    const n = document.createElement('div');
    n.id = 'calm-web-notice';
    n.textContent = text;
    n.style.cssText = 'all:initial;position:fixed;z-index:2147483647;right:16px;bottom:16px;max-width:320px;padding:10px 14px;' +
      'background:#22272b;color:#fff;font:13px/1.4 system-ui,sans-serif;border-radius:8px;box-shadow:0 4px 16px rgba(0,0,0,.3);cursor:pointer';
    n.addEventListener('click', () => (reloadOnClick ? location.reload() : n.remove()));
    document.body.appendChild(n);
  }

  function activate() {
    active = true;
    syncRoot();
    observer.observe(document, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['src', 'srcset'] });
    if (document.documentElement) scan(document.documentElement);
  }

  function deactivate(notice, reloadOnClick) {
    active = false;
    syncRoot();
    if (notice) notify(notice, reloadOnClick);
    observer.disconnect();
    dirty.clear();
    waiting.clear();
    imgQueue.length = 0;
    for (const el of document.querySelectorAll(`[${ATTR}]`)) {
      el.removeAttribute(ATTR);
      el.removeAttribute(LABEL);
    }
    for (const el of document.querySelectorAll('[data-calm-post]')) el.removeAttribute('data-calm-post');
    for (const el of document.querySelectorAll('[data-calm-title]')) el.removeAttribute('data-calm-title');
    sendStats(0);
  }

  function onSettings(next) {
    const before = settings.filterMode;
    settings = { ...DEFAULTS, ...next };
    // The two modes judge different units of text, so switching starts the page over.
    if (active && settings.filterMode !== before) { deactivate(); if (!isPaused()) activate(); return; }
    syncRoot();
    const shouldRun = !isPaused();
    if (shouldRun && !active) return activate();
    if (!shouldRun && active) return deactivate();
    if (active) {
      for (const el of document.querySelectorAll(`[${ATTR}]`)) apply(el);
      reportStats();
    }
  }

  // Click a stub to reveal that block (and only that block).
  document.addEventListener('click', (e) => {
    const el = e.target;
    if (!(el instanceof Element) || el.getAttribute(ATTR) !== 'hidden') return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const st = info.get(el);
    const all = st && st.group ? [...st.group.children].filter((m) => info.get(m)?.hash === st.hash) : [el];
    for (const m of all) {
      const ms = info.get(m);
      if (ms) ms.revealed = true;
      show(m, 'revealed');
    }
    reportStats();
  }, true);

  // ---- page report (popup button) -------------------------------------------
  // A plain-text summary of what this script did on the page, for debugging misses:
  // every judged block with its scores, readable text it never looked at, and
  // shadow roots (which it does not look inside).
  function pageReport() {
    const clip = (t, n = 90) => t.replace(/\s+/g, ' ').trim().slice(0, n);
    const counts = {};
    const lines = [];
    for (const el of document.querySelectorAll(`[${ATTR}]`)) {
      const state = el.getAttribute(ATTR);
      counts[state] = (counts[state] || 0) + 1;
      if (state === 'skip' || state === 'hidden-more' || lines.length >= 150) continue;
      const v = verdicts.get(info.get(el)?.hash);
      const scores = Array.isArray(v) ? v.map((x) => x.toFixed(2)).join(' ') : v ? `error: ${v.error}` : 'no verdict';
      lines.push(`${state.padEnd(8)} ${scores.padEnd(20)} <${el.tagName.toLowerCase()}> ${el.tagName === 'IMG' ? clip(el.currentSrc || el.src || '') : clip(ownText(el))}`);
    }
    const unseen = [];
    const walker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
    for (let t = walker.nextNode(); t && unseen.length < 40; t = walker.nextNode()) {
      const text = clip(t.nodeValue);
      const parent = t.parentElement;
      if (text.length < 40 || !parent || parent.closest(`[${ATTR}]`)) continue;
      if (parent.closest('script,style,noscript,template')) continue;
      const skippedBy = parent.closest(SKIP);
      unseen.push(`<${parent.tagName.toLowerCase()}>${skippedBy ? ` (inside skipped <${skippedBy.tagName.toLowerCase()}>)` : ''} ${text}`);
    }
    const shadow = {};
    const visit = (root) => {
      for (const el of root.querySelectorAll('*')) {
        const sr = el.shadowRoot || (chrome.dom?.openOrClosedShadowRoot ? chrome.dom.openOrClosedShadowRoot(el) : null);
        if (!sr) continue;
        const tag = el.tagName.toLowerCase();
        let own = '';
        const w = document.createTreeWalker(sr, NodeFilter.SHOW_TEXT);
        for (let t = w.nextNode(); t; t = w.nextNode()) if (!t.parentElement?.closest('style,script')) own += t.nodeValue + ' ';
        own = own.replace(/\s+/g, ' ').trim();
        const rec = (shadow[tag] ??= { n: 0, chars: 0, imgs: 0, sample: '' });
        rec.n++; rec.chars += own.length; rec.imgs += sr.querySelectorAll('img').length;
        if (own.length > rec.sample.length) rec.sample = own.slice(0, 90);
        visit(sr);
      }
    };
    visit(document);
    const shadowLines = Object.entries(shadow).filter(([, r]) => r.chars >= 20 || r.imgs).sort((a, b) => b[1].chars - a[1].chars).slice(0, 25)
      .map(([tag, r]) => `<${tag}> x${r.n}, ${r.imgs} images and ${r.chars} chars of text inside shadow DOM, e.g. "${r.sample}"`);
    return [
      `Calm Web report · ${location.hostname}${location.pathname} · v${chrome.runtime.getManifest().version}`,
      `active: ${active} · states: ${JSON.stringify(counts)} · blocks sent this page: ${classified}`,
      `mode: ${settings.filterMode} (bar ${settings.allowThreshold}) · settings: neg>=${settings.negThreshold} con>=${settings.conThreshold} sub<${settings.subThreshold} mode=${settings.mode}`,
      '', 'JUDGED BLOCKS AND IMAGES  (state, scores: neg sub ui con loaded custom... [insight, in allow-list mode], element, text or image URL)', ...lines,
      '', 'READABLE TEXT NEVER JUDGED', ...(unseen.length ? unseen : ['(none)']),
      '', 'TEXT AND IMAGES INSIDE SHADOW DOM (not inspected by the extension)', ...(shadowLines.length ? shadowLines : ['(none)']),
    ].join('\n');
  }
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg.type === 'report' && window === window.top) sendResponse({ report: pageReport() });
  });

  activate(); // on by default so nothing is readable while settings load
  chrome.storage.local.get('settings').then(({ settings: s }) => onSettings(s));
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === 'local' && changes.settings) onSettings(changes.settings.newValue);
  });
  new MutationObserver((_, o) => {
    if (document.documentElement) { syncRoot(); o.disconnect(); }
  }).observe(document, { childList: true });
})();

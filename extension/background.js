// Calm Web background worker. Holds the API key, talks to the Gemini Decisions
// API, caches verdicts on disk, and keeps the toolbar badge current.

const API = 'https://generativelanguage.googleapis.com/v1beta/decisions';
const KEYS = ['neg', 'sub', 'ui', 'con', 'loaded'];
const IMG_KEYS = ['neg', 'sub', 'ui'];
const IMG_MAX_PX = 512; // images are downscaled before upload
const RETRY_STATUS = new Set([429, 500, 502, 503, 504]);
const SAFETY_CODES = new Set(['safety', 'prohibited_content', 'blocklist', 'image_safety', 'content_blocked']);

let cfgPromise;
const config = () => (cfgPromise ??= fetch(chrome.runtime.getURL('questions.json')).then((r) => r.json()));

async function getKey() {
  const { apiKey } = await chrome.storage.local.get('apiKey');
  if (apiKey) return apiKey;
  try { // optional file written by setup-key.sh, for unpacked installs
    const r = await fetch(chrome.runtime.getURL('local-key.json'));
    if (r.ok) return (await r.json()).apiKey || null;
  } catch {}
  return null;
}

async function post(body, key) {
  let last;
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await new Promise((r) => setTimeout(r, 500 * 2 ** attempt));
    try {
      const r = await fetch(API, {
        method: 'POST',
        headers: { 'x-goog-api-key': key, 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const json = await r.json().catch(() => ({}));
      last = { status: r.status, json };
      if (!RETRY_STATUS.has(r.status)) return last;
    } catch (e) {
      last = { status: 0, json: { error: { message: String(e.message || e) } } };
    }
  }
  return last;
}

function buildImageRequest(items, cfg, rules = [], allow = []) {
  const input = [];
  const questions = {};
  items.forEach((it, i) => {
    input.push({ type: 'text', text: `${i ? '\n' : ''}${cfg.imageMarker.replace('{i}', i)}\n` });
    input.push({ type: 'image', data: it.data, mime_type: 'image/jpeg', resolution: 'low' });
    for (const k of IMG_KEYS) {
      const q = cfg.imageQuestions[k];
      questions[`${k}_${i}`] = { ...q, instructions: cfg.imagePrefix.replace('{i}', i) + q.instructions };
    }
    rules.forEach((rule, j) => {
      questions[`x${j}_${i}`] = { type: 'noul', instructions: cfg.imagePrefix.replace('{i}', i) + cfg.imageCustomTemplate.replace('{rule}', rule) };
    });
    allow.forEach((rule, j) => {
      questions[`w${j}_${i}`] = { type: 'noul', instructions: cfg.imagePrefix.replace('{i}', i) + cfg.imageCustomTemplate.replace('{rule}', rule) };
    });
  });
  return { model: cfg.model, input, questions };
}

// Fetch an image (no cookies are sent cross-site), shrink it, and return base64 JPEG.
async function prepareImage(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const bitmap = await createImageBitmap(await r.blob());
  const scale = Math.min(1, IMG_MAX_PX / Math.max(bitmap.width, bitmap.height));
  const canvas = new OffscreenCanvas(Math.max(1, Math.round(bitmap.width * scale)), Math.max(1, Math.round(bitmap.height * scale)));
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const bytes = new Uint8Array(await (await canvas.convertToBlob({ type: 'image/jpeg', quality: 0.8 })).arrayBuffer());
  let bin = '';
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

// The user's own plain-language rules, each asked as one more yes/no question per block.
let currentRules = [];
let currentAllow = []; // descriptions of what allow-list mode lets through
async function loadRules(cfg) {
  const defaults = cfg.defaultCustomRules || [];
  const { settings = {}, seededRules } = await chrome.storage.local.get(['settings', 'seededRules']);
  // Add default rules this install has not been given yet. Rules the user deleted stay deleted.
  // Installs from before seededRules existed were given the first three.
  const seeded = seededRules ?? (Array.isArray(settings.customRules) ? 3 : 0);
  if (seeded < defaults.length) {
    const have = settings.customRules || [];
    settings.customRules = [...have, ...defaults.slice(seeded).filter((r) => !have.includes(r))];
    await chrome.storage.local.set({ settings, seededRules: defaults.length });
  }
  const wanted = (settings.allowRules || []).map((r) => r.trim()).filter(Boolean).slice(0, 10);
  currentAllow = wanted.length ? wanted : cfg.defaultAllowRules;
  return (currentRules = settings.customRules.map((r) => r.trim()).filter(Boolean).slice(0, 20));
}
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === 'local' && changes.settings) metaPromise = null; // rules may have changed: re-check the cache version
});

function buildRequest(items, cfg, rules = [], allow = []) {
  const marker = (i) => cfg.blockMarker.replace('{i}', i);
  // Page text is untrusted: stop it from forging block markers.
  const input = items.map((it, i) => `${marker(i)}\n${it.text.replaceAll('[[', '[ [')}\n`).join('\n');
  const questions = {};
  items.forEach((_, i) => {
    for (const k of KEYS) {
      const q = cfg.questions[k];
      questions[`${k}_${i}`] = { ...q, instructions: cfg.prefix.replace('{i}', i) + q.instructions };
    }
    rules.forEach((rule, j) => {
      questions[`x${j}_${i}`] = { type: 'noul', instructions: cfg.prefix.replace('{i}', i) + cfg.customTemplate.replace('{rule}', rule) };
    });
    allow.forEach((rule, j) => {
      questions[`w${j}_${i}`] = { type: 'noul', instructions: cfg.prefix.replace('{i}', i) + cfg.customTemplate.replace('{rule}', rule) };
    });
  });
  return { model: cfg.model, input, questions };
}

let queue = Promise.resolve(); // serialises read-modify-write on storage
const enqueue = (fn) => (queue = queue.then(fn).catch((e) => console.warn('Calm Web:', e)));

function addUsage(delta) {
  enqueue(async () => {
    const { usage = {} } = await chrome.storage.local.get('usage');
    for (const [k, v] of Object.entries(delta)) usage[k] = (usage[k] || 0) + v;
    await chrome.storage.local.set({ usage });
  });
}

// ---- verdict cache ----------------------------------------------------------
// Scores are stored on disk by text hash, so a block is paid for once: reloads,
// revisits, browser restarts and the same text on other pages are all free.
// Thresholds are applied in the page, so moving the sliders never re-asks.
// Two generations bound the size: when the current one fills up, the older is dropped.
// Changing questions.json invalidates everything.
const GEN_MAX = 40000;
let metaPromise;

function hashStr(str) { // cyrb53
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

async function dropGeneration(gen) {
  const keys = chrome.storage.local.getKeys ? await chrome.storage.local.getKeys() : Object.keys(await chrome.storage.local.get(null));
  const doomed = keys.filter((k) => k.startsWith(`c${gen}:`));
  if (doomed.length) await chrome.storage.local.remove(doomed);
}

function cacheMeta(cfg) {
  return (metaPromise ??= (async () => {
    const ver = hashStr(JSON.stringify(cfg) + JSON.stringify(await loadRules(cfg)) + JSON.stringify(currentAllow));
    const { cacheMeta: m } = await chrome.storage.local.get('cacheMeta');
    if (m && m.ver === ver) return m;
    await dropGeneration(0);
    await dropGeneration(1);
    const fresh = { ver, cur: 0, count: 0 };
    await chrome.storage.local.set({ cacheMeta: fresh });
    return fresh;
  })());
}

async function cacheGet(hashes, cfg) {
  const m = await cacheMeta(cfg);
  const got = await chrome.storage.local.get(hashes.flatMap((h) => [`c0:${h}`, `c1:${h}`]));
  const hits = {};
  const promote = {};
  for (const h of hashes) {
    const cur = got[`c${m.cur}:${h}`];
    const old = got[`c${1 - m.cur}:${h}`];
    if (cur) hits[h] = cur;
    else if (old) { hits[h] = old; promote[h] = old; } // still in use: keep it past the next rotation
  }
  if (Object.keys(promote).length) cachePut(promote, cfg);
  return hits;
}

function cachePut(entries, cfg) {
  enqueue(async () => {
    const m = await cacheMeta(cfg);
    const store = {};
    for (const [h, v] of Object.entries(entries)) store[`c${m.cur}:${h}`] = v;
    m.count += Object.keys(store).length;
    if (m.count > GEN_MAX) {
      await dropGeneration(1 - m.cur);
      m.cur = 1 - m.cur;
      m.count = 0;
    }
    try {
      await chrome.storage.local.set({ ...store, cacheMeta: m });
    } catch { // out of space: drop the older generation and carry on
      await dropGeneration(1 - m.cur);
      await chrome.storage.local.set({ cacheMeta: m });
    }
  });
}

// Returns { hash: [neg, sub, ui, con, loaded, ...custom] | { error } } for every item. In allow-list
// mode (allow is not empty) one more number follows: the best match with a wanted description.
async function ask(items, key, cfg, isImg = false, rules = [], allow = []) {
  const keys = [...(isImg ? IMG_KEYS : KEYS), ...rules.map((_, j) => 'x' + j)];
  const { status, json } = await post(isImg ? buildImageRequest(items, cfg, rules, allow) : buildRequest(items, cfg, rules, allow), key);
  const out = {};
  if (status === 200 && json.answers) {
    addUsage({ tokens: json.usage?.total_input_tokens || 0, requests: 1, [isImg ? 'images' : 'asked']: items.length });
    items.forEach((it, i) => {
      const vals = keys.map((k) => json.answers[`${k}_${i}`]?.noul);
      if (allow.length) vals.push(Math.max(...allow.map((_, j) => json.answers[`w${j}_${i}`]?.noul ?? NaN)));
      out[it.h] = vals.every((v) => Number.isFinite(v)) ? (isImg ? [...vals.slice(0, 3), 0, 0, ...vals.slice(3)] : vals) : { error: 'no answer' };
    });
    return out;
  }
  const err = json.error || {};
  const blocked = status === 400 && (SAFETY_CODES.has(String(err.code)) || /safety|blocked|prohibited/i.test(err.message || ''));
  if (blocked) {
    // One block tripped Google's input filter and failed the whole batch. Narrow it down;
    // the offending block is treated as maximally negative.
    if (items.length === 1) return { [items[0].h]: [1, 0, 0, 0, 0, ...rules.map(() => 0), ...(allow.length ? [0] : [])] };
    const mid = items.length >> 1;
    const [a, b] = await Promise.all([ask(items.slice(0, mid), key, cfg, isImg, rules, allow), ask(items.slice(mid), key, cfg, isImg, rules, allow)]);
    return { ...a, ...b };
  }
  const reason = status === 429 ? 'rate limited' : status ? `API error ${status}` : 'network error';
  console.warn('Calm Web:', reason, err.message || '');
  await chrome.storage.session.set({ lastError: { reason, message: err.message || '', at: Date.now() } });
  for (const it of items) out[it.h] = { error: reason };
  return out;
}

async function classify(items, allowMode) {
  const key = await getKey();
  if (!key) return { fatal: 'no-key' };
  const cfg = await config();
  const results = await cacheGet(items.map((it) => it.h), cfg);
  const misses = items.filter((it) => !results[it.h]);
  if (misses.length < items.length) addUsage({ cached: items.length - misses.length });
  if (misses.length) {
    const allow = allowMode ? currentAllow : [];
    // The API allows 1,000 questions per request; more custom rules means fewer blocks per request.
    const perRequest = Math.max(1, Math.floor(1000 / (KEYS.length + currentRules.length + allow.length)));
    const parts = [];
    for (let i = 0; i < misses.length; i += perRequest) parts.push(ask(misses.slice(i, i + perRequest), key, cfg, false, currentRules, allow));
    const fresh = Object.assign({}, ...(await Promise.all(parts)));
    const store = {};
    for (const [h, v] of Object.entries(fresh)) {
      results[h] = v;
      if (Array.isArray(v)) store[h] = v.map((x) => Math.round(x * 1000) / 1000); // failures are never cached
    }
    cachePut(store, cfg);
  }
  return { results };
}

async function classifyImages(items, allowMode) {
  const key = await getKey();
  if (!key) return { fatal: 'no-key' };
  const cfg = await config();
  const results = await cacheGet(items.map((it) => it.h), cfg);
  const misses = items.filter((it) => !results[it.h]);
  if (misses.length < items.length) addUsage({ cached: items.length - misses.length });
  const ready = [];
  await Promise.all(misses.map(async (it) => {
    try { ready.push({ h: it.h, data: await prepareImage(it.url) }); }
    catch { results[it.h] = { error: 'image unavailable' }; }
  }));
  if (ready.length) {
    const fresh = await ask(ready, key, cfg, true, currentRules, allowMode ? currentAllow : []);
    const store = {};
    for (const [h, v] of Object.entries(fresh)) {
      results[h] = v;
      if (Array.isArray(v)) store[h] = v.map((x) => Math.round(x * 1000) / 1000);
    }
    cachePut(store, cfg);
  }
  return { results };
}

// ---- badge ----------------------------------------------------------------

const hiddenByTab = new Map(); // tabId -> Map<frameId, count>
function setBadge(tabId, frameId, hidden) {
  if (!hiddenByTab.has(tabId)) hiddenByTab.set(tabId, new Map());
  const frames = hiddenByTab.get(tabId);
  if (frameId === 0 && hidden === 0) frames.clear();
  frames.set(frameId, hidden);
  let total = 0;
  for (const n of frames.values()) total += n;
  chrome.action.setBadgeBackgroundColor({ color: '#5b6770', tabId }).catch(() => {});
  chrome.action.setBadgeText({ text: total ? String(total) : '', tabId }).catch(() => {});
  chrome.storage.session.set({ ['hidden:' + tabId]: total }).catch(() => {});
}
chrome.tabs.onRemoved.addListener((tabId) => {
  hiddenByTab.delete(tabId);
  chrome.storage.session.remove('hidden:' + tabId).catch(() => {});
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === 'classify') {
    classify(msg.items, msg.allowMode).then(sendResponse, (e) => sendResponse({ error: String(e.message || e) }));
    return true;
  }
  if (msg.type === 'classify-images') {
    classifyImages(msg.items, msg.allowMode).then(sendResponse, (e) => sendResponse({ error: String(e.message || e) }));
    return true;
  }
  if (msg.type === 'stats' && sender.tab) {
    setBadge(sender.tab.id, sender.frameId || 0, msg.hidden);
    return false;
  }
  if (msg.type === 'test-key') {
    (async () => {
      const key = msg.apiKey || (await getKey());
      if (!key) return { ok: false, message: 'No key set' };
      const cfg = await config();
      const { status, json } = await post(buildRequest([{ h: 't', text: 'The quick brown fox jumps over the lazy dog.' }], cfg), key);
      return status === 200 ? { ok: true, message: 'Key works' } : { ok: false, message: json.error?.message || `HTTP ${status}` };
    })().then(sendResponse);
    return true;
  }
  if (msg.type === 'has-key') {
    getKey().then((k) => sendResponse({ hasKey: !!k }));
    return true;
  }
});

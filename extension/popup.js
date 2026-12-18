const DEFAULTS = {
  enabled: true,
  filterMode: 'block',
  allowThreshold: 0.7,
  hideNegative: true,
  negThreshold: 0.5,
  hideLowSubstance: true,
  subThreshold: 0.3,
  hideConspiracy: true,
  conThreshold: 0.5,
  hideImages: true,
  hideLoaded: true,
  ruleThreshold: 0.3,
  mode: 'placeholder',
  failOpen: false,
  pausedSites: ['mail.google.com', 'docs.google.com', 'accounts.google.com', 'calendar.google.com'],
};
const $ = (id) => document.getElementById(id);
const PRICE_PER_M = 0.10; // USD per 1M input tokens, paid tier

let settings;
let host = '';
let tabId;

let defaultAllow = [];
const save = () => chrome.storage.local.set({ settings });
const pausedEntry = () => settings.pausedSites.find((s) => host === s || host.endsWith('.' + s));

function render() {
  for (const id of ['enabled', 'hideNegative', 'hideConspiracy', 'hideLowSubstance', 'hideImages', 'hideLoaded', 'failOpen']) $(id).checked = settings[id];
  $('negThreshold').value = settings.negThreshold;
  $('subThreshold').value = settings.subThreshold;
  $('ruleThreshold').value = settings.ruleThreshold;
  $('ruleOut').textContent = Math.round(settings.ruleThreshold * 100) + '%';
  $('conThreshold').value = settings.conThreshold;
  $('conOut').textContent = Math.round(settings.conThreshold * 100) + '%';
  $('negOut').textContent = Math.round(settings.negThreshold * 100) + '%';
  $('subOut').textContent = Math.round(settings.subThreshold * 100) + '%';
  $('mode').value = settings.mode;
  const allow = settings.filterMode === 'allow';
  $('filterMode').value = settings.filterMode;
  $('allowBox').hidden = !allow;
  $('substanceBox').hidden = allow; // the bar replaces the low-substance check
  $('allowThreshold').value = settings.allowThreshold;
  $('allowOut').textContent = Math.round(settings.allowThreshold * 100) + '%';
  if (document.activeElement !== $('allowRules')) $('allowRules').value = (settings.allowRules?.length ? settings.allowRules : defaultAllow).join('\n');
  if (document.activeElement !== $('customRules')) $('customRules').value = (settings.customRules || []).join('\n');
  $('paused').checked = !!pausedEntry();
  $('paused').disabled = !host;
  $('host').textContent = host || 'this site';
}

async function renderStatus() {
  const s = await chrome.storage.session.get(['hidden:' + tabId, 'lastError']);
  const { hasKey } = await chrome.runtime.sendMessage({ type: 'has-key' });
  const hidden = s['hidden:' + tabId] || 0;
  let text;
  if (!hasKey) text = 'Add a Gemini API key below to start.';
  else if (!settings.enabled) text = 'Off everywhere.';
  else if (pausedEntry()) text = 'Paused on this site.';
  else text = `${hidden} ${hidden === 1 ? 'block' : 'blocks'} hidden on this page.`;
  if (hasKey && s.lastError && Date.now() - s.lastError.at < 60000) text += ` Last request failed: ${s.lastError.reason}.`;
  $('status').textContent = text;
  if (hasKey && !$('keymsg').textContent) $('keymsg').textContent = 'A key is set.';
  const { usage } = await chrome.storage.local.get('usage');
  if (usage) {
    const n = (x) => (x || 0).toLocaleString();
    $('usage').textContent = `${n(usage.asked)} blocks and ${n(usage.images)} images checked in ${n(usage.requests)} requests ` +
      `(${n(usage.tokens)} tokens, about $${((usage.tokens || 0) / 1e6 * PRICE_PER_M).toFixed(2)} at paid-tier rates). ` +
      `${n(usage.cached)} answered from cache for free.`;
  }
}

async function init() {
  const stored = await chrome.storage.local.get('settings');
  settings = { ...DEFAULTS, ...stored.settings };
  const cfg = await (await fetch(chrome.runtime.getURL('questions.json'))).json();
  defaultAllow = cfg.defaultAllowRules;
  if (!Array.isArray(settings.customRules)) settings.customRules = cfg.defaultCustomRules || [];
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  tabId = tab?.id;
  try { host = /^https?:/.test(tab?.url || '') ? new URL(tab.url).hostname : ''; } catch {}
  render();
  renderStatus();

  for (const id of ['enabled', 'hideNegative', 'hideConspiracy', 'hideLowSubstance', 'hideImages', 'hideLoaded', 'failOpen']) {
    $(id).addEventListener('change', (e) => { settings[id] = e.target.checked; save(); render(); renderStatus(); });
  }
  for (const id of ['negThreshold', 'conThreshold', 'subThreshold', 'ruleThreshold', 'allowThreshold']) {
    $(id).addEventListener('input', (e) => { settings[id] = Number(e.target.value); save(); render(); });
  }
  $('customRules').addEventListener('change', (e) => {
    settings.customRules = e.target.value.split('\n').map((r) => r.trim()).filter(Boolean).slice(0, 20);
    save();
    $('rulesmsg').textContent = 'Saved. Reload pages to apply; text is re-checked once under the new rules.';
  });
  $('filterMode').addEventListener('change', (e) => { settings.filterMode = e.target.value; save(); render(); });
  $('allowRules').addEventListener('change', (e) => {
    settings.allowRules = e.target.value.split('\n').map((r) => r.trim()).filter(Boolean).slice(0, 10); // empty: back to the default
    save();
    $('allowmsg').textContent = 'Saved. Reload pages to apply; text is re-checked once under the new list.';
  });
  $('mode').addEventListener('change', (e) => { settings.mode = e.target.value; save(); });
  $('paused').addEventListener('change', (e) => {
    const entry = pausedEntry();
    settings.pausedSites = settings.pausedSites.filter((s) => s !== entry);
    if (e.target.checked) settings.pausedSites.push(host);
    save(); render(); renderStatus();
  });
  $('saveKey').addEventListener('click', async () => {
    const apiKey = $('apiKey').value.trim();
    if (!apiKey) return;
    $('keymsg').textContent = 'Testing…';
    const r = await chrome.runtime.sendMessage({ type: 'test-key', apiKey });
    if (r.ok) {
      await chrome.storage.local.set({ apiKey });
      $('apiKey').value = '';
      $('keymsg').textContent = 'Key saved and working. Reload open pages to apply.';
    } else {
      $('keymsg').textContent = `Not saved: ${r.message}`;
    }
    renderStatus();
  });
  $('report').addEventListener('click', async () => {
    try {
      const r = await chrome.tabs.sendMessage(tabId, { type: 'report' }, { frameId: 0 });
      await navigator.clipboard.writeText(r.report);
      $('reportmsg').textContent = `Copied (${r.report.split('\n').length} lines).`;
    } catch {
      $('reportmsg').textContent = 'Nothing to report: Calm Web is not running on this page. Try reloading it.';
    }
  });
  chrome.storage.session.onChanged.addListener(renderStatus);
}
init();

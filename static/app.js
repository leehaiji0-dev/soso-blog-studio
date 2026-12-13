'use strict';

/* =========================================================== 공통 도우미 */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const state = {
  config: null,
  models: [],
  source: null,
  summary: null,
  result: null,
  resultModel: '',
  resultPostId: null,
  materialPostId: null,
  photos: [],
  posts: [],
  sources: [],
  examples: [],
  styleGuide: {},
  exampleCounts: { total: 0, active: 0, by_source: {} },
  editingExampleId: null,
  toneMode: 'write',
  exPhotos: [],
  kw: null,
  cardPreset: 'cream',
  cardFont: 'system',
  // v4.7.1: 카드 상단 문구를 직접 고쳤는지. false 면 디자인을 바꿀 때 그 디자인의 기본 문구를 따라간다.
  cardTopTouched: false,
  cardImage: { title: '', lines: [] },
  cardQuote: '',
  genStatus: '',
  libFilter: 'all',
  blog: { posts: [], fetched_at: '', blog_id: 'leehaiji0' },
  images: { plan: [], items: [], usedGemini: false },
};

const DRAFT_KEY = 'soso-studio-draft-v2';
const CARD_TITLE_MAX = 80;
const CARD_BODY_MAX = 140;

let toastTimer = null;
function toast(message, kind = '') {
  const el = $('#toast');
  if (!el) return;
  el.textContent = message;
  el.className = 'toast show' + (kind === 'warn' ? ' warn' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = 'toast'; }, kind === 'warn' ? 4200 : 2400);
}

let busyCount = 0;
function busy(on, text) {
  busyCount = Math.max(0, busyCount + (on ? 1 : -1));
  const el = $('#busy');
  if (busyCount > 0) {
    $('#busyText').textContent = text || '잠시만 기다려 주세요';
    el.classList.remove('hidden');
  } else {
    el.classList.add('hidden');
  }
}

async function api(path, options = {}) {
  const init = { method: options.method || 'GET', headers: {} };
  if (options.body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(options.body);
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch (err) {
    throw new Error('로컬 서버에 연결하지 못했어요. 실행 창이 켜져 있는지 확인해 주세요.');
  }
  let data = null;
  try { data = await response.json(); } catch (err) { /* 아래에서 처리 */ }
  if (!data || data.ok !== true) {
    const error = new Error((data && data.error) || '요청을 처리하지 못했어요. (' + response.status + ')');
    error.code = data && data.code;
    error.status = response.status;
    throw error;
  }
  return data;
}

async function copyText(text, label) {
  if (!text) { toast('복사할 내용이 없어요.', 'warn'); return; }
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      throw new Error('fallback');
    }
  } catch (err) {
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.top = '-1000px';
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    area.remove();
    if (!ok) { toast('복사하지 못했어요. 본문을 직접 선택해 주세요.', 'warn'); return; }
  }
  toast((label || '내용') + ' 복사했어요.');
}

function el(tag, opts = {}, children = []) {
  const node = document.createElement(tag);
  if (opts.className) node.className = opts.className;
  if (opts.text !== undefined) node.textContent = opts.text;
  if (opts.html !== undefined) node.innerHTML = opts.html;
  if (opts.attrs) {
    Object.entries(opts.attrs).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== '') node.setAttribute(key, value);
    });
  }
  if (opts.on) {
    Object.entries(opts.on).forEach(([event, handler]) => node.addEventListener(event, handler));
  }
  [].concat(children).forEach((child) => { if (child) node.appendChild(child); });
  return node;
}

function shortDate(value) {
  if (!value) return '';
  const match = String(value).match(/(\d{4})-?(\d{2})-?(\d{2})T?(\d{2})?:?(\d{2})?/);
  if (!match) return String(value).slice(0, 16);
  const [, , mm, dd, hh, mi] = match;
  return `${Number(mm)}.${dd}` + (hh ? ` ${hh}:${mi || '00'}` : '');
}

function stripGuides(text) {
  return (text || '')
    .split('\n')
    .filter((line) => !/^\s*\[사진\s*(?:자리\s*\d*|\d+)\s*:/.test(line))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

function selectedType() {
  const checked = $('input[name="postType"]:checked');
  return checked ? checked.value : 'review';
}

/* =========================================================== 빠른 이동 */
const SECTION_IDS = ['sec-material', 'sec-write', 'sec-card', 'sec-analysis'];

function goTo(id, focusSelector) {
  const target = document.getElementById(id);
  if (target && document.body.classList.contains('kw-open')) {
    switchView('studio', { keepScroll: true });
  }
  if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
  setActiveJump(id);
  if (focusSelector) {
    setTimeout(() => {
      const field = $(focusSelector);
      if (field) field.focus({ preventScroll: true });
    }, 380);
  }
}

/* =========================================================== 화면 탭 (스튜디오 · 키워드 분석) */
function currentView() {
  return document.body.classList.contains('kw-open') ? 'keyword' : 'studio';
}

function switchView(name, options = {}) {
  const keyword = name === 'keyword';
  document.body.classList.toggle('kw-open', keyword);
  $('#studioView').classList.toggle('hidden', keyword);
  $('#kwView').classList.toggle('hidden', !keyword);
  $$('#viewTabs .tab').forEach((tab) => {
    const on = (tab.dataset.view === 'keyword') === keyword;
    tab.classList.toggle('active', on);
    tab.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  if (!options.keepScroll) window.scrollTo({ top: 0, behavior: 'auto' });
  if (keyword) {
    setTimeout(() => { const field = $('#kwInput'); if (field) field.focus({ preventScroll: true }); }, 80);
  }
}

$$('#viewTabs .tab').forEach((tab) => {
  tab.addEventListener('click', () => switchView(tab.dataset.view));
});
if ($('#btnKwBack')) $('#btnKwBack').addEventListener('click', () => switchView('studio'));
if ($('#btnOpenKeyword')) {
  $('#btnOpenKeyword').addEventListener('click', () => {
    const quick = $('#kwQuickInput').value.trim();
    switchView('keyword');
    if (quick) {
      $('#kwInput').value = quick;
      setTimeout(analyzeKeywords, 120);
    }
  });
}
if ($('#kwQuickInput')) {
  $('#kwQuickInput').addEventListener('keydown', (ev) => {
    if (ev.key !== 'Enter') return;
    ev.preventDefault();
    $('#btnOpenKeyword').click();
  });
}

function setActiveJump(id) {
  $$('#jumpNav a').forEach((link) => link.classList.toggle('active', link.dataset.jump === id));
}

function setupJumpSpy() {
  $$('#jumpNav a').forEach((link) => {
    link.addEventListener('click', () => setActiveJump(link.dataset.jump));
  });
  if (!('IntersectionObserver' in window)) return;
  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) setActiveJump(entry.target.id);
    });
  }, { rootMargin: '-42% 0px -52% 0px', threshold: 0 });
  SECTION_IDS.forEach((id) => {
    const node = document.getElementById(id);
    if (node) observer.observe(node);
  });
}

/* =========================================================== 설정 */
function fillSettings() {
  const cfg = state.config || {};
  const models = state.models || [];
  if (models.length) {
    $('#setModel').innerHTML = '';
    models.forEach((model) => {
      $('#setModel').appendChild(el('option', { text: model.label, attrs: { value: model.id } }));
    });
  }
  if (cfg.model && modelOptionExists(cfg.model)) $('#setModel').value = cfg.model;
  if (!$('#setModel').value && $('#setModel').options.length) {
    $('#setModel').selectedIndex = 0;
  }

  $('#setGeminiKey').value = '';
  $('#setGeminiKey').placeholder = cfg.has_gemini_api_key ? '저장됨 (' + cfg.gemini_api_key_masked + ') · 바꿀 때만 입력' : 'AIza... 로 시작하는 키';
  $('#setPubdataKey').value = '';
  $('#setPubdataKey').placeholder = cfg.has_pubdata_key ? '저장됨 · 바꿀 때만 입력' : '서비스키 (인코딩 키도 괜찮아요)';
  $('#setNaverId').value = '';
  $('#setNaverId').placeholder = cfg.has_naver_client_id
    ? '저장됨 (' + cfg.naver_client_id_masked + ') · 바꿀 때만 입력'
    : 'Client ID (예전 개발자센터 키도 여기에)';
  $('#setNaverSecret').value = '';
  $('#setNaverSecret').placeholder = cfg.has_naver_client_secret ? '저장됨 · 바꿀 때만 입력' : 'Client Secret';
  const keyType = $('#setNaverKeyType');
  if (keyType) {
    keyType.value = cfg.naver_key_type || 'auto';
    if (!keyType.value) keyType.value = 'auto';
  }
  $('#setAdKey').value = '';
  $('#setAdKey').placeholder = cfg.has_naver_ad_api_key ? '저장됨 · 바꿀 때만 입력' : 'API 키';
  $('#setAdSecret').value = '';
  $('#setAdSecret').placeholder = cfg.has_naver_ad_secret ? '저장됨 · 바꿀 때만 입력' : '비밀키';
  $('#setAdCustomer').value = '';
  $('#setAdCustomer').placeholder = cfg.has_naver_ad_customer_id
    ? '저장됨 (' + cfg.naver_ad_customer_id_masked + ')' : '고객 ID (예: 1234567)';
  $('#setBlogId').value = cfg.blog_id || 'leehaiji0';

  const pexels = $('#setPexelsKey');
  if (pexels) {
    pexels.value = '';
    pexels.placeholder = cfg.has_pexels_api_key
      ? '저장됨 (' + cfg.pexels_api_key_masked + ') · 바꿀 때만 입력' : 'Pexels API 키';
  }
  const pixabay = $('#setPixabayKey');
  if (pixabay) {
    pixabay.value = '';
    pixabay.placeholder = cfg.has_pixabay_api_key
      ? '저장됨 (' + cfg.pixabay_api_key_masked + ') · 바꿀 때만 입력' : 'Pixabay API 키';
  }
  if ($('#pexelsState')) {
    $('#pexelsState').textContent = cfg.has_pexels_api_key ? '키 저장됨' : '키 없음 (커먼즈만 써도 돼요)';
  }
  if ($('#pixabayState')) {
    $('#pixabayState').textContent = cfg.has_pixabay_api_key ? '키 저장됨' : '키 없음 (커먼즈만 써도 돼요)';
  }

  $('#geminiState').textContent = cfg.has_gemini_api_key ? '키 저장됨 · ' + cfg.gemini_api_key_masked : '키 없음';
  $('#pubdataState2').textContent = cfg.has_pubdata_key ? '키 저장됨' : '키 없음 (RSS 수집은 가능)';
  $('#naverState').textContent = cfg.has_naver_client_id && cfg.has_naver_client_secret
    ? '키 저장됨 · ' + naverKeyTypeLabel(cfg.naver_key_type) : '키 없음';
  $('#adState').textContent = cfg.has_naver_ad_api_key && cfg.has_naver_ad_secret && cfg.has_naver_ad_customer_id
    ? '키 저장됨' : '키 없음';
  $('#blogState').textContent = '블로그 아이디: ' + (cfg.blog_id || 'leehaiji0');
}

function updateApiPill() {
  const cfg = state.config || {};
  const pill = $('#apiPill');
  if (cfg.has_gemini_api_key) {
    pill.textContent = cfg.model || '제미나이 연결됨';
    pill.className = 'pill on';
    pill.title = '제미나이 API 키가 설정되어 있어요.';
  } else {
    pill.textContent = '키 미설정';
    pill.className = 'pill off';
    pill.title = '설정에서 제미나이 API 키를 넣어 주세요.';
  }
  const pub = $('#pubdataState');
  if (pub) {
    pub.textContent = cfg.has_pubdata_key ? '공공데이터 키 있음' : '공공데이터 키 없음';
    pub.className = 'pill ' + (cfg.has_pubdata_key ? 'on' : 'off');
  }
  const blogRss = $('#blogRss');
  if (blogRss) blogRss.textContent = 'https://rss.blog.naver.com/' + (cfg.blog_id || 'leehaiji0') + '.xml';

  const imgPill = $('#imgSourceState');
  if (imgPill) {
    const extra = [];
    if (cfg.has_pexels_api_key) extra.push('펙셀스');
    if (cfg.has_pixabay_api_key) extra.push('픽사베이');
    imgPill.textContent = ['위키미디어 커먼즈'].concat(extra).join(' · ');
    imgPill.className = 'pill ' + (extra.length ? 'on' : 'off');
    imgPill.title = extra.length
      ? '커먼즈와 함께 감성 사진도 골라 와요.'
      : 'API 키 없이도 위키미디어 커먼즈에서 바로 찾아요.';
  }
}

async function loadConfig() {
  try {
    const data = await api('/api/config');
    state.config = data.config;
    state.models = data.models || [];
    fillSettings();
    updateApiPill();
    renderPosts(data.stats);
  } catch (err) {
    toast(err.message, 'warn');
  }
}

function openSettings() {
  fillSettings();
  $('#settingsModal').hidden = false;
  $('#settingsMsg').textContent = '';
}

$('#btnSettings').addEventListener('click', openSettings);
$('#apiPill').addEventListener('click', openSettings);

$$('[data-close="settings"]').forEach((node) => node.addEventListener('click', () => {
  $('#settingsModal').hidden = true;
}));

$$('[data-toggle]').forEach((btn) => btn.addEventListener('click', () => {
  const input = $('#' + btn.dataset.toggle);
  const show = input.type === 'password';
  input.type = show ? 'text' : 'password';
  btn.textContent = show ? '숨기기' : '보기';
}));

function naverKeyTypeLabel(value) {
  if (value === 'hub') return 'NAVER API HUB';
  if (value === 'legacy') return '구 개발자센터';
  return '자동';
}

/* =========================================================== 모델 목록 */
function modelOptionExists(id) {
  const select = $('#setModel');
  if (!select) return false;
  return Array.from(select.options).some((option) => option.value === id);
}

function setModelValue(id, label) {
  const select = $('#setModel');
  if (!select || !id) return false;
  if (!modelOptionExists(id)) {
    select.appendChild(el('option', {
      text: label || (id + ' (이 키로 쓸 수 있는 모델)'),
      attrs: { value: id },
    }));
  }
  select.value = id;
  return select.value === id;
}

function modelLabel(id) {
  const found = (state.models || []).find((model) => model.id === id);
  return found ? found.label : id;
}

function settingsPatch() {
  const patch = {};
  const map = {
    setGeminiKey: 'gemini_api_key',
    setPubdataKey: 'pubdata_key',
    setNaverId: 'naver_client_id',
    setNaverSecret: 'naver_client_secret',
    setAdKey: 'naver_ad_api_key',
    setAdSecret: 'naver_ad_secret',
    setAdCustomer: 'naver_ad_customer_id',
    setPexelsKey: 'pexels_api_key',
    setPixabayKey: 'pixabay_api_key',
  };
  Object.entries(map).forEach(([id, key]) => {
    const value = $('#' + id).value.trim();
    if (value) patch[key] = value;
  });
  const keyType = $('#setNaverKeyType');
  const savedKeyType = (state.config && state.config.naver_key_type) || 'auto';
  if (keyType && keyType.value && keyType.value !== savedKeyType) patch.naver_key_type = keyType.value;
  const model = $('#setModel').value;
  if (model) patch.model = model;
  const blogId = $('#setBlogId').value.trim();
  if (blogId) patch.blog_id = blogId;
  return patch;
}

$('#btnSaveSettings').addEventListener('click', async () => {
  const patch = settingsPatch();
  if (!Object.keys(patch).length) { toast('바꾼 내용이 없어요.'); return; }
  busy(true, '저장하는 중이에요');
  try {
    const data = await api('/api/config', { method: 'POST', body: patch });
    state.config = data.config;
    fillSettings();
    updateApiPill();
    $('#settingsMsg').textContent = '저장했어요.';
    toast('설정을 저장했어요.');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

$$('[data-test]').forEach((btn) => btn.addEventListener('click', async () => {
  const service = btn.dataset.test;
  const patch = settingsPatch();
  const body = { service };
  if (service === 'gemini') {
    if (patch.gemini_api_key) body.gemini_api_key = patch.gemini_api_key;
    if (patch.model) body.model = patch.model;
  } else if (service === 'pubdata' && patch.pubdata_key) {
    body.pubdata_key = patch.pubdata_key;
  } else if (service === 'naver') {
    if (patch.naver_client_id) body.naver_client_id = patch.naver_client_id;
    if (patch.naver_client_secret) body.naver_client_secret = patch.naver_client_secret;
    if (patch.naver_key_type) body.naver_key_type = patch.naver_key_type;
  } else if (service === 'naver_ad') {
    if (patch.naver_ad_api_key) body.naver_ad_api_key = patch.naver_ad_api_key;
    if (patch.naver_ad_secret) body.naver_ad_secret = patch.naver_ad_secret;
    if (patch.naver_ad_customer_id) body.naver_ad_customer_id = patch.naver_ad_customer_id;
  } else if (service === 'blog') {
    if (patch.blog_id) body.blog_id = patch.blog_id;
  } else if (service === 'pexels' && patch.pexels_api_key) {
    body.pexels_api_key = patch.pexels_api_key;
  } else if (service === 'pixabay' && patch.pixabay_api_key) {
    body.pixabay_api_key = patch.pixabay_api_key;
  }
  busy(true, '연결을 확인하는 중이에요');
  try {
    const data = await api('/api/config/test', { method: 'POST', body });
    toast(data.message || '연결됐어요.');
    const spans = { gemini: '#geminiState', pubdata: '#pubdataState2', naver: '#naverState',
      naver_ad: '#adState', blog: '#blogState', pexels: '#pexelsState', pixabay: '#pixabayState' };
    const span = $(spans[service]);
    if (span) span.textContent = data.message || '연결됐어요.';
    if (service === 'gemini') adjustGeminiModel(data.detail || {}, data.message || '');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
}));

function adjustGeminiModel(detail, message) {
  const recommended = detail.recommended || '';
  const available = detail.available !== false;
  const catalog = detail.catalog || [];
  const hint = $('#modelHint');
  if (hint) {
    if (catalog.length) {
      hint.textContent = '이 키로 쓸 수 있는 모델: ' + catalog.map((model) => model.id).join(', ');
    } else if (message) {
      hint.textContent = message;
    }
  }
  const current = $('#setModel') ? $('#setModel').value : '';
  if (recommended && (!available || !current)) {
    if (setModelValue(recommended, modelLabel(recommended) + ' (추천)')) {
      const note = "'" + recommended + "' 모델로 맞춰 두었어요. [저장]을 누르면 적용돼요.";
      $('#settingsMsg').textContent = note;
      toast(note);
    }
  }
}

/* =========================================================== 1. 글감 */
function renderSourceChips(source) {
  const box = $('#sourceChips');
  box.innerHTML = '';
  (source.prices || []).forEach((price) => box.appendChild(el('span', { className: 'chip price', text: price })));
  (source.specs || []).slice(0, 5).forEach((spec) => {
    box.appendChild(el('span', { className: 'chip', text: spec.length > 46 ? spec.slice(0, 46) + '…' : spec }));
  });
  if (source.images) box.appendChild(el('span', { className: 'chip', text: '사진 ' + source.images + '장' }));
}

function applySource(source) {
  state.source = source;
  state.summary = null;
  state.materialPostId = null;
  const box = $('#sourceBox');
  box.classList.remove('hidden');
  $('#sourceTitle').textContent = source.title || '(제목 없음)';
  const link = $('#sourceLink');
  const href = source.final_url || source.url || '';
  if (href) {
    link.href = href;
    link.textContent = href;
    link.style.display = '';
  } else {
    link.removeAttribute('href');
    link.textContent = '';
    link.style.display = 'none';
  }
  $('#sourceDesc').textContent = source.description || '';
  renderSourceChips(source);
  $('#sourceText').value = source.text || '';
  $('#sourceMode').textContent = source.mode === 'name' ? '이름만 담음'
    : (source.mode === 'gemini' ? '제미나이 조사' : (source.mode === 'naver' ? '네이버 단서' : ''));
  $('#sourceMode').classList.toggle('hidden', !source.mode);
  $('#summaryBox').classList.add('hidden');
  $('#summaryBox').innerHTML = '';
  updateSourceCount();
  saveDraftLocal();
}

function updateSourceCount() {
  const count = $('#sourceText').value.length;
  $('#sourceCount').textContent = count.toLocaleString('ko-KR') + '자';
}
$('#sourceText').addEventListener('input', () => { updateSourceCount(); saveDraftLocal(); });

$('#btnSourceClear').addEventListener('click', () => {
  state.source = null;
  state.summary = null;
  $('#sourceBox').classList.add('hidden');
  $('#sourceText').value = '';
  $('#urlInput').value = '';
  saveDraftLocal();
});

async function doCollect() {
  const value = $('#urlInput').value.trim();
  if (!value) { toast('상품명이나 주제 이름, 링크를 넣어 주세요.', 'warn'); return; }
  const isLink = /^https?:\/\//i.test(value);
  busy(true, isLink ? '페이지를 가져오는 중이에요' : '이름으로 글감을 찾는 중이에요. 20초쯤 걸려요');
  try {
    const data = isLink
      ? await api('/api/scrape', { method: 'POST', body: { url: value } })
      : await api('/api/topic-search', { method: 'POST', body: { name: value } });
    applySource(data.source);
    if (data.message) {
      toast(data.message, data.mode === 'name' ? 'warn' : '');
    } else if (data.source.warning) {
      toast(data.source.warning, 'warn');
    } else {
      toast(isLink ? '글감을 가져왔어요.' : '이름으로 글감을 만들었어요.');
    }
    if (!isLink) {
      setTimeout(() => goTo('sec-write', '#memoInput'), 200);
    }
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
}

$('#btnScrape').addEventListener('click', doCollect);
$('#urlInput').addEventListener('keydown', (ev) => { if (ev.key === 'Enter') doCollect(); });

$('#btnUsePaste').addEventListener('click', () => {
  const text = $('#pasteInput').value.trim();
  if (text.length < 10) { toast('붙여넣은 내용이 너무 짧아요.', 'warn'); return; }
  const firstLine = text.split('\n').map((s) => s.trim()).filter(Boolean)[0] || '';
  applySource({
    title: firstLine.slice(0, 90),
    description: '',
    text,
    prices: [],
    specs: [],
    url: '',
    final_url: '',
  });
  toast('붙여넣은 내용을 글감으로 담았어요.');
});

$('#btnSummarize').addEventListener('click', async () => {
  const text = $('#sourceText').value.trim();
  if (text.length < 20) { toast('요약할 본문이 너무 짧아요.', 'warn'); return; }
  busy(true, '제미나이가 1차 요약을 쓰고 있어요');
  try {
    const data = await api('/api/summarize', {
      method: 'POST',
      body: {
        text,
        title: $('#sourceTitle').textContent,
        url: (state.source && (state.source.final_url || state.source.url)) || '',
      },
    });
    state.summary = data.summary;
    renderSummary(data.summary);
    toast('1차 요약을 만들었어요.');
    saveDraftLocal();
  } catch (err) {
    if (err.code === 'no_key') openSettings();
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

function renderSummary(summary) {
  const box = $('#summaryBox');
  box.innerHTML = '';
  box.classList.remove('hidden');
  if (summary.one_line) box.appendChild(el('p', { text: summary.one_line }));
  const groups = [
    ['핵심', summary.key_points],
    ['스펙', summary.specs],
    ['가성비 포인트', summary.value_points],
    ['주의', summary.cautions],
  ];
  groups.forEach(([label, items]) => {
    if (!items || !items.length) return;
    box.appendChild(el('h5', { text: label }));
    const ul = el('ul');
    items.forEach((item) => ul.appendChild(el('li', { text: item })));
    box.appendChild(ul);
  });
}

$('#btnSaveMaterial').addEventListener('click', async () => {
  const text = $('#sourceText').value.trim();
  if (!text && !state.source) { toast('저장할 글감이 없어요.', 'warn'); return; }
  busy(true, '글감을 저장하는 중이에요');
  try {
    const source = state.source || {};
    const data = await api('/api/posts', {
      method: 'POST',
      body: {
        kind: '글감',
        id: state.materialPostId || undefined,
        title: $('#sourceTitle').textContent || '',
        type: selectedType(),
        memo: $('#memoInput').value,
        source: {
          url: source.final_url || source.url || '',
          title: $('#sourceTitle').textContent || '',
          description: $('#sourceDesc').textContent || '',
          text,
          prices: source.prices || [],
          specs: source.specs || [],
        },
        summary: state.summary || {},
        options: { factline: $('#optFact').checked, chem_view: $('#optChem').checked },
      },
    });
    if (data.post && data.post.id) state.materialPostId = data.post.id;
    await loadPosts();
    toast('보관함에 글감을 저장했어요.');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

/* =========================================================== 2. 의견·사진 */
const MAX_PHOTOS = 10;
const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif'];
const PHOTO_MAX_SIDE = 1280;
const PHOTO_TARGET_CHARS = 900000;
const PHOTO_MAX_FILE_BYTES = 25 * 1024 * 1024;

function photoId() {
  return 'ph' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
}

function shrinkPhoto(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('파일을 읽지 못했어요.'));
    reader.onload = () => {
      const image = new Image();
      image.onerror = () => reject(new Error('사진을 열지 못했어요.'));
      image.onload = () => {
        const scale = Math.min(1, PHOTO_MAX_SIDE / Math.max(image.width, image.height));
        const width = Math.max(1, Math.round(image.width * scale));
        const height = Math.max(1, Math.round(image.height * scale));
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, width, height);
        ctx.drawImage(image, 0, 0, width, height);
        let quality = 0.82;
        let dataUrl = canvas.toDataURL('image/jpeg', quality);
        while (dataUrl.length > PHOTO_TARGET_CHARS && quality > 0.44) {
          quality -= 0.12;
          dataUrl = canvas.toDataURL('image/jpeg', quality);
        }
        resolve({
          id: photoId(),
          name: file.name || '사진',
          mime: 'image/jpeg',
          dataUrl,
          caption: '',
          width,
          height,
          bytes: Math.round(((dataUrl.split(',')[1] || '').length * 3) / 4),
        });
      };
      image.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

async function addPhotos(files) {
  const list = Array.from(files || []);
  if (!list.length) return;
  const room = MAX_PHOTOS - state.photos.length;
  if (room <= 0) { toast('사진은 최대 10장까지 올릴 수 있어요.', 'warn'); return; }
  busy(true, '사진을 줄이는 중이에요');
  const added = [];
  let skipped = 0;
  try {
    for (const file of list) {
      if (added.length >= room) { skipped += 1; continue; }
      if (!PHOTO_TYPES.includes((file.type || '').toLowerCase())) { skipped += 1; continue; }
      if (file.size > PHOTO_MAX_FILE_BYTES) { skipped += 1; continue; }
      try {
        added.push(await shrinkPhoto(file));
      } catch (err) {
        skipped += 1;
      }
    }
  } finally {
    busy(false);
  }
  if (added.length) {
    state.photos = state.photos.concat(added);
    renderPhotos();
  }
  if (skipped) {
    toast(skipped + '장은 올리지 못했어요. PNG·JPG·WEBP 파일로 최대 10장까지 돼요.', 'warn');
  } else if (added.length) {
    toast('사진 ' + added.length + '장을 올렸어요.');
  }
}

function renderPhotos() {
  const list = $('#photoList');
  if (!list) return;
  list.innerHTML = '';
  state.photos.forEach((photo, index) => {
    const caption = el('input', {
      className: 'photo-caption',
      attrs: {
        type: 'text',
        placeholder: '한 줄 설명 (선택) 예) 욕실 선반에 올려둔 모습',
        value: photo.caption || '',
        'aria-label': '사진 ' + (index + 1) + ' 설명',
      },
      on: { input: (ev) => { photo.caption = ev.target.value.slice(0, 120); } },
    });
    list.appendChild(el('div', { className: 'photo-item' }, [
      el('div', { className: 'photo-thumb' }, [
        el('img', { attrs: { src: photo.dataUrl, alt: '사진 ' + (index + 1) } }),
        el('span', { className: 'photo-num', text: String(index + 1) }),
      ]),
      caption,
      el('button', {
        className: 'btn tiny ghost danger photo-del',
        text: '삭제',
        attrs: { title: '이 사진 빼기' },
        on: { click: () => removePhoto(index) },
      }),
    ]));
  });
  const count = $('#photoCount');
  if (count) {
    count.textContent = state.photos.length + '장';
    count.className = 'pill ' + (state.photos.length ? 'on' : 'off');
  }
  updateGenerateStatus();
}

function removePhoto(index) {
  if (index < 0 || index >= state.photos.length) return;
  state.photos.splice(index, 1);
  renderPhotos();
  toast('사진을 뺐어요.');
}

function photoPayloads() {
  return state.photos.map((photo) => ({
    mime_type: photo.mime || 'image/jpeg',
    data: (photo.dataUrl.split(',')[1] || ''),
    caption: photo.caption || '',
  }));
}

if ($('#photoDrop')) {
  $('#photoDrop').addEventListener('click', () => $('#photoInput').click());
  $('#photoDrop').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault();
      $('#photoInput').click();
    }
  });
  $('#photoInput').addEventListener('change', (ev) => {
    addPhotos(ev.target.files);
    ev.target.value = '';
  });
  ['dragenter', 'dragover'].forEach((name) => {
    $('#photoDrop').addEventListener(name, (ev) => {
      ev.preventDefault();
      $('#photoDrop').classList.add('drag');
    });
  });
  ['dragleave', 'dragend'].forEach((name) => {
    $('#photoDrop').addEventListener(name, () => $('#photoDrop').classList.remove('drag'));
  });
  $('#photoDrop').addEventListener('drop', (ev) => {
    ev.preventDefault();
    $('#photoDrop').classList.remove('drag');
    if (ev.dataTransfer && ev.dataTransfer.files) addPhotos(ev.dataTransfer.files);
  });
}

$$('#typeGrid input').forEach((input) => input.addEventListener('change', saveDraftLocal));
$('#memoInput').addEventListener('input', saveDraftLocal);
if ($('#lengthSelect')) $('#lengthSelect').addEventListener('change', saveDraftLocal);
$('#keywordInput').addEventListener('input', () => { saveDraftLocal(); updateGenerateStatus(); });
$('#optFact').addEventListener('change', saveDraftLocal);
$('#optChem').addEventListener('change', saveDraftLocal);

function updateGenerateStatus() {
  const hasMaterial = $('#sourceText').value.trim().length > 20 || !!state.source;
  const hasMemo = $('#memoInput').value.trim().length > 3;
  const hasKeyword = $('#keywordInput').value.trim().length > 1;
  const hasPhotos = state.photos.length > 0;
  const status = $('#genStatus');
  if (!status) return;
  // 원고를 만든 뒤에는 글자수 요약을 그대로 보여 준다. (예시 글 저장 등에 덮이지 않게)
  if (state.genStatus) {
    status.textContent = state.genStatus;
    return;
  }
  if (!state.config || !state.config.has_gemini_api_key) {
    status.textContent = '설정에서 제미나이 API 키를 먼저 넣어 주세요.';
  } else if (hasPhotos && !hasMaterial && !hasMemo) {
    status.textContent = '사진 ' + state.photos.length + '장이 준비됐어요. 사진만으로도 원고를 써요.';
  } else if (hasMaterial || hasMemo) {
    const tone = state.exampleCounts.active
      ? ' · 내 말투 예시 ' + state.exampleCounts.active + '편 반영' : '';
    status.textContent = (hasPhotos
      ? '사진 ' + state.photos.length + '장과 글감이 준비됐어요.'
      : '글감과 메모가 준비됐어요.') + tone + ' 원고 쓰기를 눌러 주세요.';
  } else if (hasKeyword) {
    status.textContent = '검색어만으로도 쓸 수 있어요. 메모를 더하면 훨씬 좋아져요.';
  } else {
    status.textContent = '글감이나 메모를 넣고 눌러 주세요.';
  }
}

/* =========================================================== 3. 원고 */
$('#btnGenerate').addEventListener('click', doGenerate);

async function doGenerate() {
  const memo = $('#memoInput').value.trim();
  const material = $('#sourceText').value.trim();
  const hasPhotos = state.photos.length > 0;
  if (!memo && !material && !$('#keywordInput').value.trim() && !hasPhotos) {
    toast('글감이나 메모, 사진 중 하나는 넣어 주세요.', 'warn');
    return;
  }
  const button = $('#btnGenerate');
  button.disabled = true;
  busy(true, hasPhotos ? '사진을 읽고 원고를 쓰고 있어요. 30초쯤 걸려요' : '원고를 쓰고 있어요. 20초쯤 걸려요');
  state.genStatus = '';
  $('#genStatus').textContent = hasPhotos ? '제미나이가 사진을 읽으며 원고를 쓰는 중이에요...'
    : '제미나이가 원고를 쓰는 중이에요...';
  try {
    const data = await api('/api/generate', {
      method: 'POST',
      body: {
        type: selectedType(),
        memo,
        material,
        keyword: $('#keywordInput').value.trim(),
        title_hint: $('#titleHintInput').value.trim()
          || (state.source ? ($('#sourceTitle').textContent || '') : ''),
        summary: state.summary || {},
        length: ($('#lengthSelect') && $('#lengthSelect').value) || 'rich',
        options: { factline: $('#optFact').checked, chem_view: $('#optChem').checked },
        images: photoPayloads(),
      },
    });
    state.result = data.result;
    state.resultModel = data.model || '';
    state.resultPostId = null;
    renderResult(data.result);
    fillCardFromResult(data.result);
    const photoNote = data.meta && data.meta.photos ? ' · 사진 ' + data.meta.photos + '장 반영' : '';
    const toneNote = data.meta && data.meta.style_examples
      ? ' · 내 말투 예시 ' + data.meta.style_examples + '편 반영' : '';
    const lengthNote = data.meta && data.meta.target ? ' · 목표 ' + data.meta.target : '';
    state.genStatus = data.meta && data.meta.chars
      ? '원고 ' + data.meta.chars.toLocaleString('ko-KR') + '자' + lengthNote + ' · '
        + (data.model || '') + photoNote + toneNote
      : '원고를 만들었어요.';
    $('#genStatus').textContent = state.genStatus;
    if (data.meta && data.meta.short) {
      toast('목표 분량보다 짧게 나왔어요. 본문을 조금 더 채우거나 [원고 쓰기]를 한 번 더 눌러 주세요.', 'warn');
    } else if (data.meta && data.meta.extended) {
      toast('원고가 짧아 같은 말투로 한 번 더 채웠어요. 본문을 확인해 주세요.');
    }
    if (data.meta && data.meta.photos_skipped) {
      toast('사진 ' + data.meta.photos_skipped + '장은 형식이 맞지 않아 빼고 썼어요.', 'warn');
    } else if (data.meta && data.meta.requested_model && data.model &&
               data.meta.requested_model !== data.model) {
      toast("'" + data.meta.requested_model + "' 모델을 쓸 수 없어 '" + data.model +
        "'로 썼어요. 설정에서 모델을 바꿔 두면 다음부터 빨라져요.", 'warn');
    } else {
      toast('원고를 만들었어요. 본문은 칸에서 바로 고칠 수 있어요.');
    }
    saveDraftLocal();
    setTimeout(() => suggestImages({ auto: true }), 500);
    setTimeout(() => fillCardFromDraft({ quiet: true }), 900);
    setTimeout(() => $('#resultBox').scrollIntoView({ behavior: 'smooth', block: 'start' }), 120);
  } catch (err) {
    $('#genStatus').textContent = err.message;
    if (err.code === 'no_key') openSettings();
    toast(err.message, 'warn');
  } finally {
    button.disabled = false;
    busy(false);
  }
}

function renderResult(result) {
  const box = $('#resultBox');
  box.classList.remove('hidden');

  const titleList = $('#titleList');
  titleList.innerHTML = '';
  (result.titles || []).forEach((title, index) => {
    const li = el('li', { on: { click: () => copyText(title, '제목을') } }, [
      el('span', { className: 'num', text: String(index + 1) }),
      el('span', { className: 'txt', text: title }),
      el('span', { className: 'copy', text: '복사' }),
    ]);
    titleList.appendChild(li);
  });

  const bodyField = $('#bodyText');
  bodyField.value = result.body || '';
  updateBodyCount();

  const factList = $('#factList');
  factList.innerHTML = '';
  (result.factcheck || []).forEach((item) => factList.appendChild(el('li', { text: item })));
  if (!(result.factcheck || []).length) factList.appendChild(el('li', { text: '확인할 항목이 없어요.' }));

  const tagList = $('#tagList');
  tagList.innerHTML = '';
  (result.tags || []).forEach((tag) => {
    tagList.appendChild(el('span', { className: 'chip tag', text: tag, on: { click: () => copyText(tag, '태그를') } }));
  });
  if (!(result.tags || []).length) tagList.appendChild(el('span', { className: 'muted small', text: '태그가 없어요.' }));

  const linkList = $('#linkList');
  linkList.innerHTML = '';
  (result.internal_links || []).forEach((item) => {
    const text = item.title + '\n' + item.link;
    const li = el('li', {}, [
      el('div', { className: 'txt' }, [
        el('b', { text: item.title || '내 글' }),
        el('span', { text: item.link + (item.where ? ' · ' + item.where : '') }),
      ]),
      el('button', {
        className: 'btn tiny ghost',
        text: '복사',
        on: { click: () => copyText(text, '제목과 링크를') },
      }),
    ]);
    linkList.appendChild(li);
  });
  $('#linksBlock').classList.toggle('hidden', !(result.internal_links || []).length);

  // v4.7.0: 태그 밑 [카드 이미지용] — 카드 제목(제품 이름)과 본문 2~3줄
  const cardImage = result.card_image || {};
  const imageTitle = String(result.card_title || cardImage.title || '').trim();
  let imageLines = Array.isArray(cardImage.lines) ? cardImage.lines.filter(Boolean) : [];
  if (!imageLines.length && result.card_body) {
    imageLines = String(result.card_body).split('\n').map((line) => line.trim()).filter(Boolean);
  }
  state.cardImage = { title: imageTitle, lines: imageLines };
  const imageBlock = $('#cardImageBlock');
  const imageTitleNode = $('#cardImageTitle');
  if (imageTitleNode) imageTitleNode.textContent = imageTitle || '-';
  const imageBodyNode = $('#cardImageBody');
  if (imageBodyNode) {
    imageBodyNode.innerHTML = '';
    imageLines.forEach((line) => imageBodyNode.appendChild(el('span', { text: line })));
    if (!imageLines.length) {
      imageBodyNode.appendChild(el('span', { className: 'muted small', text: '카드 본문을 못 받았어요. [원고 읽고 다시 채우기]로 채울 수 있어요.' }));
    }
  }
  if (imageBlock) imageBlock.classList.toggle('hidden', !(imageTitle || imageLines.length));

  renderCardTitleOptions(result.titles || []);
}

function updateBodyCount() {
  const value = $('#bodyText').value || '';
  $('#bodyCount').textContent = value.length.toLocaleString('ko-KR') + '자';
}

$('#bodyText').addEventListener('input', () => {
  updateBodyCount();
  if (state.result) state.result.body = $('#bodyText').value;
  if (state.genStatus) {
    state.genStatus = '본문 ' + ($('#bodyText').value || '').length.toLocaleString('ko-KR')
      + '자 · 직접 고친 원고';
    $('#genStatus').textContent = state.genStatus;
  }
});

$('#btnCopyBody').addEventListener('click', () => {
  if (!state.result) return;
  copyText($('#bodyText').value || '', '본문을');
});

$('#btnCopyBodyClean').addEventListener('click', () => {
  if (!state.result) return;
  copyText(stripGuides($('#bodyText').value || ''), '본문을');
});

$('#btnCopyTags').addEventListener('click', () => {
  if (!state.result) return;
  copyText((state.result.tags || []).join(' '), '태그를');
});

// v4.7.0: [카드 이미지용] 복사·카드에 넣기
function applyCardImage() {
  const image = state.cardImage || {};
  if (image.title) $('#cardTitle').value = String(image.title).slice(0, CARD_TITLE_MAX);
  if ((image.lines || []).length) {
    $('#cardBody').value = image.lines.join(' ').slice(0, CARD_BODY_MAX);
  }
  drawCard();
  drawFactCard();
  saveDraftLocal();
}

$('#btnCopyCardImage').addEventListener('click', () => {
  const image = state.cardImage || {};
  if (!image.title && !(image.lines || []).length) {
    toast('카드 이미지용 글이 아직 없어요.', 'warn');
    return;
  }
  const parts = ['[카드 이미지용]', '카드 제목: ' + (image.title || '')];
  (image.lines || []).forEach((line, index) => parts.push('카드 본문 ' + (index + 1) + ': ' + line));
  copyText(parts.join('\n'), '카드 이미지용 글을');
});

$('#btnCardImageToCard').addEventListener('click', () => {
  applyCardImage();
  toast('카드 제목과 본문에 넣었어요.');
});

$('#btnCardImageToFact').addEventListener('click', async () => {
  applyCardImage();
  const block = $('#factCardBlock');
  if (block && block.scrollIntoView) block.scrollIntoView({ behavior: 'smooth', block: 'start' });
  await fillFactFromDraft();
});

$('#btnCopyAll').addEventListener('click', () => {
  if (!state.result) return;
  const result = state.result;
  const parts = [];
  parts.push('[추천 제목]');
  (result.titles || []).forEach((title, index) => parts.push((index + 1) + '. ' + title));
  parts.push('', '[본문]', $('#bodyText').value || '');
  if ((result.factcheck || []).length) {
    parts.push('', '[팩트 체크]');
    (result.factcheck || []).forEach((item) => parts.push('- ' + item));
  }
  if ((result.tags || []).length) parts.push('', '[태그]', (result.tags || []).join(' '));
  const image = state.cardImage || {};
  if (image.title || (image.lines || []).length) {
    parts.push('', '[카드 이미지용]');
    if (image.title) parts.push('카드 제목: ' + image.title);
    (image.lines || []).forEach((line, index) => parts.push('카드 본문 ' + (index + 1) + ': ' + line));
  }
  copyText(parts.join('\n'), '전체를');
});

$('#btnSaveDraft').addEventListener('click', async () => {
  if (!state.result) return;
  const source = state.source || {};
  busy(true, '보관함에 저장하는 중이에요');
  try {
    const data = await api('/api/posts', {
      method: 'POST',
      body: {
        kind: '원고',
        id: state.resultPostId || undefined,
        title: (state.result.titles || [])[0] || $('#sourceTitle').textContent || '',
        titles: state.result.titles || [],
        body: $('#bodyText').value || '',
        factcheck: state.result.factcheck || [],
        tags: state.result.tags || [],
        card_title: (state.cardImage && state.cardImage.title) || '',
        card_body: ((state.cardImage && state.cardImage.lines) || []).join('\n'),
        memo: $('#memoInput').value,
        type: selectedType(),
        options: { factline: $('#optFact').checked, chem_view: $('#optChem').checked },
        model: state.resultModel,
        source: {
          url: source.final_url || source.url || '',
          title: $('#sourceTitle').textContent || '',
          description: $('#sourceDesc').textContent || '',
          text: $('#sourceText').value,
          prices: source.prices || [],
          specs: source.specs || [],
        },
        summary: state.summary || {},
      },
    });
    if (data.post && data.post.id) state.resultPostId = data.post.id;
    await loadPosts();
    toast('보관함에 저장했어요.');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

/* =========================================================== 내 말투 학습함 */
function applyExamples(data) {
  state.examples = data.examples || [];
  state.styleGuide = data.style_guide || {};
  state.exampleCounts = data.counts || { total: state.examples.length, active: 0 };
  renderExamples();
  renderStyleGuide();
  updateGenerateStatus();
}

async function loadExamples() {
  try {
    const data = await api('/api/examples');
    applyExamples(data);
  } catch (err) {
    toast(err.message, 'warn');
  }
}

function renderExamples() {
  const list = $('#exampleList');
  const counts = state.exampleCounts || { total: 0, active: 0 };
  const pill = $('#toneCount');
  pill.textContent = '학습된 예시 글 ' + counts.active + '편';
  pill.className = 'pill ' + (counts.active ? 'on' : 'off');
  pill.title = counts.total > counts.active
    ? '전체 ' + counts.total + '편 중 켜 둔 ' + counts.active + '편을 원고에 반영해요.'
    : '켜 둔 예시 글을 원고에 반영해요.';
  const guideButton = $('#btnStyleGuide');
  if (guideButton) {
    guideButton.textContent = state.styleGuide && state.styleGuide.text ? '말투 특징 다시 정리' : '말투 특징 요약 만들기';
    guideButton.disabled = counts.active === 0;
    guideButton.title = counts.active === 0 ? '먼저 예시 글을 넣고 켜 주세요.' : '';
  }

  if (!list) return;
  list.innerHTML = '';
  if (!state.examples.length) {
    list.appendChild(el('p', { className: 'empty', text: '아직 예시 글이 없어요. 아래 세 가지 방법 중 하나면 충분해요.' }));
    return;
  }
  state.examples.forEach((example) => {
    const activeInput = el('input', {
      attrs: { type: 'checkbox', 'aria-label': (example.title || '예시 글') + ' 원고에 반영' },
      on: {
        change: (ev) => toggleExample(example.id, ev.target.checked),
      },
    });
    if (example.active) activeInput.checked = true;
    const source = example.source || 'write';
    const sourceLabel = source === 'link' ? '링크 글'
      : source === 'photo' ? '사진 ' + (example.photo_count || 1) + '장' : '직접 쓴 글';
    const srcRow = el('div', { className: 'ex-src' }, [
      el('span', { className: 'badge-src ' + source, text: sourceLabel }),
    ]);
    if (source === 'link' && example.source_url) {
      let host = example.source_url;
      try { host = new URL(example.source_url).hostname.replace(/^www\./, ''); } catch (err) { /* 그대로 */ }
      srcRow.appendChild(el('a', {
        attrs: { href: example.source_url, target: '_blank', rel: 'noreferrer', title: example.source_url },
        text: host,
      }));
    }
    const children = [
      el('div', { className: 'ex-top' }, [
        el('label', { className: 'switch', attrs: { title: '원고에 반영하기' } }, [
          activeInput,
          el('span', { className: 'track' }),
        ]),
        el('b', { className: 'ex-title', text: example.title || '(제목 없음)' }),
      ]),
      srcRow,
    ];
    if (example.layout) {
      children.push(el('div', { className: 'ex-layout', text: example.layout }));
    }
    children.push(el('div', { className: 'ex-meta', text: (example.chars || 0).toLocaleString('ko-KR') + '자 · '
      + shortDate(example.updated_at || example.created_at) + ' · ' + (example.active ? '반영 중' : '잠시 뺌') }));
    children.push(el('div', { className: 'ex-actions' }, [
      el('button', {
        className: 'btn tiny ghost',
        text: '수정',
        on: { click: () => editExample(example) },
      }),
      el('button', {
        className: 'btn tiny ghost danger',
        text: '삭제',
        on: { click: () => deleteExample(example) },
      }),
    ]));
    list.appendChild(el('div', { className: 'example-item' + (example.active ? '' : ' paused') }, children));
  });
}

function renderStyleGuide() {
  const box = $('#styleGuideBox');
  const guide = (state.styleGuide && state.styleGuide.guide) || {};
  const text = (state.styleGuide && state.styleGuide.text) || '';
  const clearBtn = $('#btnStyleGuideClear');
  const stateText = $('#styleGuideState');
  if (!text) {
    box.classList.add('hidden');
    box.innerHTML = '';
    clearBtn.classList.add('hidden');
    stateText.textContent = state.exampleCounts.active
      ? '예시 글 ' + state.exampleCounts.active + '편을 읽고 말투 특징을 한 번에 정리해 둘 수 있어요.'
      : '예시 글을 넣으면 말투 특징을 한 번에 정리해 둘 수 있어요.';
    return;
  }
  box.classList.remove('hidden');
  box.innerHTML = '';
  box.appendChild(el('div', { className: 'g-line', text: guide.one_line || text.split('\n')[0] }));
  const groups = [['말투 특징', guide.traits], ['문장·문단 습관', guide.sentence_rules],
    ['도입 방식', guide.opening], ['구성·사진 배치', guide.structure],
    ['마무리 방식', guide.closing], ['쓰지 않는 표현', guide.avoid]];
  groups.forEach(([label, items]) => {
    if (!items || !items.length) return;
    box.appendChild(el('div', { className: 'small muted', text: label }));
    const ul = el('ul');
    items.forEach((item) => ul.appendChild(el('li', { text: item })));
    box.appendChild(ul);
  });
  box.appendChild(el('div', {
    className: 'g-meta',
    text: '예시 ' + (state.styleGuide.count || state.exampleCounts.active) + '편에서 정리 · '
      + shortDate(state.styleGuide.updated_at) + (state.styleGuide.model ? ' · ' + state.styleGuide.model : ''),
  }));
  clearBtn.classList.remove('hidden');
  stateText.textContent = '이 요약은 원고를 쓸 때 예시 글과 함께 들어가요.';
}

function setToneMode(mode) {
  if (!['write', 'link', 'photo'].includes(mode)) mode = 'write';
  state.toneMode = mode;
  $$('#toneModes .tone-mode').forEach((btn) => {
    const on = btn.dataset.toneMode === mode;
    btn.classList.toggle('active', on);
    btn.setAttribute('aria-selected', on ? 'true' : 'false');
  });
  $$('.tone-panel').forEach((panel) => {
    panel.classList.toggle('hidden', panel.dataset.tonePanel !== mode);
  });
}

$$('#toneModes .tone-mode').forEach((btn) => {
  btn.addEventListener('click', () => setToneMode(btn.dataset.toneMode));
});

/* ------------------------------------------------ 링크로 학습 */
async function loadExampleFromLink() {
  const url = $('#exLinkUrl').value.trim();
  if (!/^https?:\/\//i.test(url)) {
    toast('주소는 http:// 또는 https:// 로 시작해야 해요.', 'warn');
    $('#exLinkUrl').focus();
    return;
  }
  const button = $('#btnExLink');
  button.disabled = true;
  busy(true, '링크 글을 읽는 중이에요');
  $('#exLinkStatus').textContent = '글과 사진 구성을 불러오는 중이에요...';
  $('#exLinkResult').classList.add('hidden');
  try {
    const data = await api('/api/examples/link', { method: 'POST', body: { url } });
    applyExamples(data);
    $('#exLinkStatus').textContent = data.message || '링크 글을 학습함에 넣었어요.';
    $('#exLinkUrl').value = '';
    renderLinkResult(data.article, data.example);
    toast(data.message || '링크 글을 학습함에 넣었어요.');
  } catch (err) {
    $('#exLinkStatus').textContent = err.message;
    toast(err.message, 'warn');
  } finally {
    button.disabled = false;
    busy(false);
  }
}

function renderLinkResult(article, example) {
  const box = $('#exLinkResult');
  if (!box) return;
  box.innerHTML = '';
  if (!article) { box.classList.add('hidden'); return; }
  box.classList.remove('hidden');
  box.appendChild(el('b', { text: article.title || '(제목 없음)' }));
  const meta = [
    article.chars.toLocaleString('ko-KR') + '자',
    '문단 ' + article.paragraphs + '개',
    article.image_count ? '사진 ' + article.image_count + '장' : '사진 없음',
  ].join(' · ');
  box.appendChild(el('span', { className: 'tr-meta', text: meta }));
  if (article.layout) box.appendChild(el('span', { className: 'tr-meta', text: article.layout }));
  if (article.warning) box.appendChild(el('span', { className: 'tr-meta', text: article.warning }));
  if (article.preview) {
    box.appendChild(el('span', { className: 'tr-meta', text: article.preview.slice(0, 160) + (article.preview.length > 160 ? '...' : '') }));
  }
  box.appendChild(el('a', {
    attrs: { href: article.url, target: '_blank', rel: 'noreferrer' },
    text: article.url,
  }));
  if (example) {
    box.appendChild(el('div', { className: 'row end' }, [
      el('button', {
        className: 'btn tiny ghost',
        text: '제목·본문 고치기',
        on: { click: () => { editExample(example); setToneMode('write'); } },
      }),
    ]));
  }
}

$('#btnExLink').addEventListener('click', loadExampleFromLink);
$('#exLinkUrl').addEventListener('keydown', (ev) => {
  if (ev.key === 'Enter') { ev.preventDefault(); loadExampleFromLink(); }
});

/* ------------------------------------------------ 사진으로 학습 */
const EX_PHOTO_MAX = 5;
const EX_PHOTO_MAX_SIDE = 1600;
const EX_PHOTO_MAX_BYTES = 25 * 1024 * 1024;

function shrinkLearnPhoto(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('파일을 읽지 못했어요.'));
    reader.onload = () => {
      const image = new Image();
      image.onerror = () => reject(new Error('사진을 열지 못했어요.'));
      image.onload = () => {
        const scale = Math.min(1, EX_PHOTO_MAX_SIDE / Math.max(image.width, image.height));
        const width = Math.max(1, Math.round(image.width * scale));
        const height = Math.max(1, Math.round(image.height * scale));
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, width, height);
        ctx.drawImage(image, 0, 0, width, height);
        let quality = 0.9;
        let dataUrl = canvas.toDataURL('image/jpeg', quality);
        while (dataUrl.length > 1_400_000 && quality > 0.5) {
          quality -= 0.1;
          dataUrl = canvas.toDataURL('image/jpeg', quality);
        }
        resolve({ id: photoId(), name: file.name || '사진', mime: 'image/jpeg', dataUrl, width, height });
      };
      image.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

async function addLearnPhotos(files) {
  const list = Array.from(files || []);
  if (!list.length) return;
  const room = EX_PHOTO_MAX - state.exPhotos.length;
  if (room <= 0) { toast('학습 사진은 한 번에 5장까지 올릴 수 있어요.', 'warn'); return; }
  busy(true, '사진을 줄이는 중이에요');
  const added = [];
  let skipped = 0;
  try {
    for (const file of list) {
      if (added.length >= room) { skipped += 1; continue; }
      if (!PHOTO_TYPES.includes((file.type || '').toLowerCase())) { skipped += 1; continue; }
      if (file.size > EX_PHOTO_MAX_BYTES) { skipped += 1; continue; }
      try {
        added.push(await shrinkLearnPhoto(file));
      } catch (err) {
        skipped += 1;
      }
    }
  } finally {
    busy(false);
  }
  if (added.length) {
    state.exPhotos = state.exPhotos.concat(added);
    renderLearnPhotos();
  }
  if (skipped) {
    toast(skipped + '장은 올리지 못했어요. PNG·JPG·WEBP 파일로 최대 5장까지 돼요.', 'warn');
  } else if (added.length) {
    toast('사진 ' + added.length + '장을 올렸어요. [사진 읽어서 학습 추가]를 누르세요.');
  }
}

function renderLearnPhotos() {
  const list = $('#exPhotoList');
  if (!list) return;
  list.innerHTML = '';
  state.exPhotos.forEach((photo, index) => {
    list.appendChild(el('div', { className: 'photo-item' }, [
      el('div', { className: 'photo-thumb' }, [
        el('img', { attrs: { src: photo.dataUrl, alt: '학습 사진 ' + (index + 1) } }),
        el('span', { className: 'photo-num', text: String(index + 1) }),
      ]),
      el('button', {
        className: 'btn tiny ghost danger photo-del',
        text: '빼기',
        attrs: { title: '이 사진 빼기' },
        on: { click: () => { state.exPhotos.splice(index, 1); renderLearnPhotos(); } },
      }),
    ]));
  });
  const button = $('#btnExPhotoLearn');
  if (button) button.disabled = state.exPhotos.length === 0;
  const status = $('#exPhotoStatus');
  if (status) {
    status.textContent = state.exPhotos.length
      ? '사진 ' + state.exPhotos.length + '장을 읽어 예시 글로 정리할 준비가 됐어요.'
      : '사진을 올리면 [사진 읽어서 학습 추가]를 누를 수 있어요.';
  }
}

async function learnFromPhotos() {
  if (!state.exPhotos.length) { toast('먼저 사진을 올려 주세요.', 'warn'); return; }
  const button = $('#btnExPhotoLearn');
  button.disabled = true;
  busy(true, '사진 속 글을 읽는 중이에요');
  $('#exPhotoStatus').textContent = '제미나이가 사진 속 글과 말투를 읽는 중이에요...';
  try {
    const data = await api('/api/examples/photo', {
      method: 'POST',
      body: {
        images: state.exPhotos.map((photo) => ({
          mime_type: photo.mime || 'image/jpeg',
          data: (photo.dataUrl.split(',')[1] || ''),
          caption: '',
        })),
      },
    });
    applyExamples(data);
    state.exPhotos = [];
    renderLearnPhotos();
    $('#exPhotoStatus').textContent = data.message || '사진을 읽어 예시 글로 정리했어요.';
    toast(data.message || '사진을 읽어 예시 글로 정리했어요.');
  } catch (err) {
    $('#exPhotoStatus').textContent = err.message;
    if (err.code === 'no_key') openSettings();
    toast(err.message, 'warn');
    renderLearnPhotos();
  } finally {
    button.disabled = state.exPhotos.length === 0;
    busy(false);
  }
}

if ($('#exPhotoDrop')) {
  $('#exPhotoDrop').addEventListener('click', () => $('#exPhotoInput').click());
  $('#exPhotoDrop').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault();
      $('#exPhotoInput').click();
    }
  });
  $('#exPhotoInput').addEventListener('change', (ev) => {
    addLearnPhotos(ev.target.files);
    ev.target.value = '';
  });
  ['dragenter', 'dragover'].forEach((name) => {
    $('#exPhotoDrop').addEventListener(name, (ev) => {
      ev.preventDefault();
      $('#exPhotoDrop').classList.add('drag');
    });
  });
  ['dragleave', 'dragend'].forEach((name) => {
    $('#exPhotoDrop').addEventListener(name, () => $('#exPhotoDrop').classList.remove('drag'));
  });
  $('#exPhotoDrop').addEventListener('drop', (ev) => {
    ev.preventDefault();
    $('#exPhotoDrop').classList.remove('drag');
    if (ev.dataTransfer && ev.dataTransfer.files) addLearnPhotos(ev.dataTransfer.files);
  });
}
$('#btnExPhotoLearn').addEventListener('click', learnFromPhotos);

function resetExampleForm() {
  state.editingExampleId = null;
  $('#exTitle').value = '';
  $('#exBody').value = '';
  $('#exCount').textContent = '0자';
  $('#btnExSave').textContent = '예시 글 저장';
  $('#btnExCancel').classList.add('hidden');
  setToneMode('write');
}

function editExample(example) {
  state.editingExampleId = example.id;
  $('#exTitle').value = example.title || '';
  $('#exBody').value = example.body || '';
  $('#exCount').textContent = ($('#exBody').value.length).toLocaleString('ko-KR') + '자';
  $('#btnExSave').textContent = '예시 글 수정 저장';
  $('#btnExCancel').classList.remove('hidden');
  setToneMode('write');
  $('#toneCard').scrollIntoView({ behavior: 'smooth', block: 'center' });
  setTimeout(() => $('#exTitle').focus({ preventScroll: true }), 320);
}

async function saveExampleFromForm() {
  const title = $('#exTitle').value.trim();
  const body = $('#exBody').value.trim();
  if (body.length < 20) { toast('예시 글 본문을 20자 이상 넣어 주세요.', 'warn'); $('#exBody').focus(); return; }
  const payload = { title, body };
  if (state.editingExampleId) payload.id = state.editingExampleId;
  busy(true, '예시 글을 저장하는 중이에요');
  try {
    const data = await api('/api/examples', { method: 'POST', body: payload });
    applyExamples(data);
    resetExampleForm();
    toast(data.message || '예시 글을 저장했어요.');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
}

async function toggleExample(id, active) {
  try {
    const data = await api('/api/examples/active', { method: 'POST', body: { id, active } });
    applyExamples(data);
    toast(data.message || '반영 상태를 바꿨어요.');
  } catch (err) {
    toast(err.message, 'warn');
    renderExamples();
  }
}

async function deleteExample(example) {
  if (!window.confirm('이 예시 글을 지울까요?\n\n' + (example.title || ''))) return;
  busy(true, '예시 글을 지우는 중이에요');
  try {
    await api('/api/examples/' + example.id, { method: 'DELETE' });
    if (state.editingExampleId === example.id) resetExampleForm();
    await loadExamples();
    toast('예시 글을 지웠어요.');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
}

$('#btnExSave').addEventListener('click', saveExampleFromForm);
$('#btnExCancel').addEventListener('click', () => { resetExampleForm(); toast('고치던 내용을 접었어요.'); });
$('#exBody').addEventListener('input', () => {
  $('#exCount').textContent = ($('#exBody').value.length).toLocaleString('ko-KR') + '자';
});

$('#btnStyleGuide').addEventListener('click', async () => {
  if (!state.exampleCounts.active) { toast('먼저 예시 글을 1편 이상 넣고 켜 주세요.', 'warn'); return; }
  busy(true, '예시 글을 읽고 내 말투 특징을 정리하는 중이에요');
  $('#styleGuideState').textContent = '제미나이가 예시 글을 읽는 중이에요...';
  try {
    const data = await api('/api/examples/style-guide', { method: 'POST', body: {} });
    applyExamples(data);
    toast(data.message || '말투 특징을 정리했어요.');
  } catch (err) {
    if (err.code === 'no_key') openSettings();
    $('#styleGuideState').textContent = err.message;
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

$('#btnStyleGuideClear').addEventListener('click', async () => {
  if (!window.confirm('말투 특징 요약을 지울까요? 예시 글은 그대로 남아요.')) return;
  try {
    const data = await api('/api/examples/style-guide', { method: 'DELETE' });
    applyExamples(data);
    toast(data.message || '요약을 지웠어요.');
  } catch (err) {
    toast(err.message, 'warn');
  }
});

$('#btnSaveExample').addEventListener('click', async () => {
  if (!state.result) { toast('먼저 원고를 만들어 주세요.', 'warn'); return; }
  const body = ($('#bodyText').value || '').trim();
  if (body.length < 20) { toast('본문이 너무 짧아 예시 글로 저장할 수 없어요.', 'warn'); return; }
  const title = (state.result.titles || [])[0] || $('#sourceTitle').textContent || '';
  busy(true, '이 원고를 예시 글로 저장하는 중이에요');
  try {
    const data = await api('/api/examples', { method: 'POST', body: { title, body } });
    applyExamples(data);
    toast('이 원고를 내 말투 학습함에 저장했어요. 다음 원고부터 반영해요.');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

/* =========================================================== 4. 카드 이미지 */
const CARD_SIZE = 800;
const CARD_SCALE = 2;
const CARD_FONT_BASE = '"Malgun Gothic", "맑은 고딕", "Apple SD Gothic Neo", "Pretendard", "Noto Sans KR", "Noto Sans CJK KR", sans-serif';
const CARD_SERIF_BASE = '"Nanum Myeongjo", "Batang", "바탕", "Georgia", "Noto Serif KR", "Noto Serif CJK KR", serif';
let CARD_FONT = CARD_FONT_BASE;
let CARD_SERIF = CARD_SERIF_BASE;

// v4.7.0: 카드 글자체. fonts/ 폴더에 함께 넣은 무료 한글 글꼴(SIL OFL)을 불러 쓴다.
//   (화면 static/fonts.css · 서버 modules/cardmaker.py CARD_FONTS 와 같은 id)
const CARD_FONTS = {
  system: { label: '기본 글꼴', use: '윈도우 고딕', family: '' },
  gothic: { label: '나눔고딕', use: '깔끔한 고딕', family: 'Nanum Gothic' },
  myeongjo: { label: '나눔명조', use: '감성 명조', family: 'Nanum Myeongjo' },
  gowun: { label: '고운바탕', use: '부드러운 바탕', family: 'Gowun Batang' },
  jua: { label: '주아체', use: '동글동글', family: 'Jua' },
  pen: { label: '나눔손글씨', use: '손글씨', family: 'Nanum Pen Script' },
};
const CARD_FONT_ORDER = ['system', 'gothic', 'myeongjo', 'gowun', 'jua', 'pen'];

function fontStacks(fontId) {
  const spec = CARD_FONTS[fontId] || CARD_FONTS.system;
  if (!spec.family) return { sans: CARD_FONT_BASE, serif: CARD_SERIF_BASE };
  const quoted = '"' + spec.family + '"';
  return {
    sans: quoted + ', ' + CARD_FONT_BASE,
    serif: quoted + ', ' + CARD_SERIF_BASE,
  };
}

function applyFontStacks(fontId) {
  const stacks = fontStacks(fontId);
  CARD_FONT = stacks.sans;
  CARD_SERIF = stacks.serif;
}

// 손글씨체는 작은 글자가 잘 안 보여서 작은 글자만 조금 키운다.
function smallTextScale() {
  return state.cardFont === 'pen' ? 1.18 : 1;
}

function fontReady(fontId) {
  const spec = CARD_FONTS[fontId] || {};
  if (!spec.family || !document.fonts || !document.fonts.load) return Promise.resolve();
  const specs = ['400', '700'].map((weight) => weight + ' 40px "' + spec.family + '"');
  return Promise.all(specs.map((spec2) => document.fonts.load(spec2).catch(() => null)))
    .catch(() => null);
}

function setCardFont(fontId, options) {
  const id = CARD_FONTS[fontId] ? fontId : 'system';
  state.cardFont = id;
  applyFontStacks(id);
  $$('#fontRow .font-choice').forEach((node) => {
    const on = node.dataset.font === id;
    node.classList.toggle('active', on);
    node.setAttribute('aria-checked', on ? 'true' : 'false');
  });
  drawCard();
  drawFactCard();
  // 글꼴 파일은 처음 고를 때 불러온다. 다 불러오면 다시 그려 글자가 바뀐 모습으로 보여 준다.
  fontReady(id).then(() => { drawCard(); drawFactCard(); });
  if (!(options && options.quiet)) saveDraftLocal();
}
// v4.5.1: 카드 제목에서 걷어 낼 군더더기 (낱말 단위)
const CARD_NOISE_WORDS = new Set(['후기', '솔직', '솔직후기', '리뷰', '사용기', '사용후기', '실사용후기',
  '써본후기', '내돈내산', '체험단', '추천', '비교', '순위', '총정리', '정리', '장단점', '구매',
  '최저가', '특가', '할인', '세일', '무료배송']);
const CARD_UNIT_RE = /^\d+(?:\.\d+)?(?:개월|주일|주|일|시간|차|번|회|매|개|ml|mL|g|kg|L)$/;

const CARD_PRESETS = {
  cream: { bg: 'linear', bgTop: '#fdf7ec', bgBottom: '#f2e0c6', ink: '#3b322b', sub: '#6b5847',
    accent: '#b8624a', line: '#e6d3bd', soft: '#fffaf3',
    layout: 'center', frame: 'double', decor: 'circles', label: '소소한 일상과 리뷰',
    titleSize: 52, weight: '700', font: 'sans' },
  editorial: { bg: 'solid', bgTop: '#fbfaf6', bgBottom: '#f3f1ec', ink: '#1c1b19', sub: '#5a564f',
    accent: '#1c1b19', line: '#d8d3c9', soft: '#ffffff',
    layout: 'left', frame: 'none', decor: 'rule', label: '에디토리얼',
    titleSize: 58, weight: '800', font: 'serif', topLine: '#1c1b19' },
  charcoal: { bg: 'linear', bgTop: '#26282c', bgBottom: '#101113', ink: '#f7f3ea', sub: '#c7c0b2',
    accent: '#c9a227', line: '#3a3d42', soft: '#2c2f34',
    layout: 'center', frame: 'thin', decor: 'corner', label: '소소한 일상과 리뷰',
    titleSize: 50, weight: '600', font: 'sans' },
  sage: { bg: 'linear', bgTop: '#f8faf3', bgBottom: '#dde8d5', ink: '#2e392a', sub: '#5a6651',
    accent: '#7a8f68', line: '#cbd8bf', soft: '#ffffff',
    layout: 'left', frame: 'none', decor: 'leaf', label: '오늘의 기록',
    titleSize: 52, weight: '700', font: 'sans' },
  rose: { bg: 'linear', bgTop: '#fff7f5', bgBottom: '#f7ddd6', ink: '#4a2c2a', sub: '#7d5a55',
    accent: '#c9705f', line: '#efd0c8', soft: '#fffdfc',
    layout: 'center', frame: 'round', decor: 'dots', label: '뷰티 리뷰',
    titleSize: 52, weight: '700', font: 'sans', badge: true },
  sky: { bg: 'solid', bgTop: '#f8fbff', bgBottom: '#e9f2fa', ink: '#22374c', sub: '#4e6981',
    accent: '#4f86b8', line: '#d3e5f4', soft: '#ffffff',
    layout: 'left', frame: 'none', decor: 'band', label: '생활 정보',
    titleSize: 52, weight: '700', font: 'sans', band: true },
  sand: { bg: 'linear', bgTop: '#f7ebda', bgBottom: '#e4c8a5', ink: '#3a2d21', sub: '#6d5540',
    accent: '#8f5b3f', line: '#d6bb99', soft: '#fbf2e6',
    layout: 'center', frame: 'frame', decor: 'corner', label: '소소한 일상과 리뷰',
    titleSize: 50, weight: '700', font: 'sans' },
  /* ---- v4.6.0: 레이아웃 자체가 다른 디자인 7가지 ---- */
  polaroid: { style: 'polaroid', bg: 'linear', bgTop: '#efe7db', bgBottom: '#d8c9b5',
    ink: '#4a3829', sub: '#6f5a46', accent: '#c07a5e', line: '#dccbb6', soft: '#fffdf8',
    name: '폴라로이드', label: '소소의 기록', topText: 'POLAROID · 2026', titleSize: 54, weight: '700', font: 'serif' },
  magazine: { style: 'magazine', bg: 'solid', bgTop: '#f6f2ea', bgBottom: '#efe8dc',
    ink: '#191619', sub: '#55525b', accent: '#cf3f2f', line: '#141316', soft: '#faf8f3',
    name: '매거진', label: 'DECEMBER STORY', titleSize: 76, weight: '800', font: 'serif' },
  grid: { style: 'grid', bg: 'solid', bgTop: '#fbfbf6', bgBottom: '#f4f5ee',
    ink: '#2b3a3f', sub: '#5a6b70', accent: '#3f6f7a', line: '#cfdedd', soft: '#fffdf2',
    name: '모눈 노트', label: '체크 노트', titleSize: 50, weight: '700', font: 'sans' },
  terracotta: { style: 'terracotta', bg: 'solid', bgTop: '#f8efe2', bgBottom: '#f2e3d1',
    ink: '#fdf3e7', sub: '#f6e3cf', accent: '#b06a44', line: '#e3c9ae', soft: '#fdf7ee',
    name: '테라코타', label: '살림의 기록', titleSize: 50, weight: '700', font: 'serif' },
  lavender: { style: 'lavender', bg: 'linear', bgTop: '#fdfbff', bgBottom: '#e5daf5',
    ink: '#3d3055', sub: '#6a5b85', accent: '#8c73c4', line: '#d9cdec', soft: '#ffffff',
    name: '라벤더', label: '소프트 무드', titleSize: 50, weight: '700', font: 'sans' },
  olive: { style: 'olive', bg: 'solid', bgTop: '#f5f1e4', bgBottom: '#eee9d8',
    ink: '#333a26', sub: '#5c6349', accent: '#6b7a4a', line: '#cfcaae', soft: '#faf8ee',
    name: '올리브', label: '오늘의 장보기', titleSize: 50, weight: '700', font: 'serif' },
  midnight: { style: 'midnight', bg: 'linear', bgTop: '#17223b', bgBottom: '#0a1020',
    ink: '#eef2f8', sub: '#a9b6cb', accent: '#c9d6e6', line: '#33415a', soft: '#1d2a44',
    name: '미드나잇', label: 'TECH NOTE', titleSize: 48, weight: '700', font: 'sans' },
};
const CARD_PRESET_ORDER = ['cream', 'editorial', 'charcoal', 'sage', 'rose', 'sky', 'sand',
  'polaroid', 'magazine', 'grid', 'terracotta', 'lavender', 'olive', 'midnight'];
// 화면에 보여 줄 디자인 이름 (라벨은 프리셋마다 다른 소개말이라 따로 둔다)
const CARD_PRESET_NAMES = {
  cream: '크림 노트', editorial: '에디토리얼', charcoal: '차콜 골드', sage: '세이지 민트',
  rose: '로즈 코랄', sky: '스카이 클린', sand: '샌드 브라운', polaroid: '폴라로이드',
  magazine: '매거진', grid: '모눈 노트', terracotta: '테라코타', lavender: '라벤더',
  olive: '올리브', midnight: '미드나잇',
};

function presetName(preset, presetId) {
  return (preset && preset.name) || CARD_PRESET_NAMES[presetId || state.cardPreset]
    || (preset && preset.label) || '기본 디자인';
}

/* ---------------------------------------------- v4.7.1: 카드 상단 문구 */
// 카드 맨 위 작은 글씨(배지)는 디자인마다 기본 문구가 있고, 화면에서 직접 고칠 수 있다.
//   - 칸에 쓴 글자를 그대로 그린다. 비우면 그 글씨와 밑줄·배지를 아예 그리지 않는다.
//   - 디자인을 바꿀 때 아직 손대지 않았으면 그 디자인의 기본 문구로 따라 바뀌고,
//     한 번 고친 뒤에는 고친 문구를 디자인이 바뀌어도 그대로 쓴다.
//     [디자인 기본] 칩을 누르면 다시 디자인을 따라간다.
const CARD_TOP_MAX = 24;
const CARD_TOP_CHIP_DEFAULT = 'default';
const CARD_TOP_CHIP_NONE = 'none';

function cardTopDefault(preset) {
  if (!preset) return '';
  // 폴라로이드만 카드 위 대신 사진 틀 아래에 문구를 쓴다.
  return String(preset.topText !== undefined ? preset.topText : (preset.label || ''));
}

function cardTopField() {
  return $('#cardTop');
}

function cardTopText(preset) {
  const field = cardTopField();
  const typed = field ? String(field.value || '').replace(/\s+/g, ' ').trim() : '';
  if (typed) return typed.slice(0, CARD_TOP_MAX);
  if (!state.cardTopTouched) return cardTopDefault(preset).slice(0, CARD_TOP_MAX);
  return '';
}

function markCardTopChips() {
  const field = cardTopField();
  const typed = field ? String(field.value || '').replace(/\s+/g, ' ').trim() : '';
  $$('#cardTopChips .top-chip').forEach((node) => {
    const value = node.dataset.top || '';
    let on = false;
    if (value === CARD_TOP_CHIP_DEFAULT) on = !state.cardTopTouched;
    else if (value === CARD_TOP_CHIP_NONE) on = state.cardTopTouched && !typed;
    else on = state.cardTopTouched && typed === value;
    node.classList.toggle('active', on);
    node.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}

function setCardTop(value, options) {
  const opts = options || {};
  const field = cardTopField();
  const text = String(value == null ? '' : value).replace(/\s+/g, ' ').trim().slice(0, CARD_TOP_MAX);
  if (field) field.value = text;
  if (opts.touched !== undefined) state.cardTopTouched = !!opts.touched;
  markCardTopChips();
  drawCard();
  if (!opts.quiet) saveDraftLocal();
}

/* ---------------------------------------------- v4.7.2: 카드 본문 아래 문구 */
// 카드 본문 밑에 작게 들어가는 한 줄(state.cardQuote). v4.7.1까지는 화면에 칸이 없어
// 원고에서 받은 글자만 그려졌다. 이제 칸에 쓴 글자를 그대로 그리고, 비우면 그 줄을 아예 그리지 않는다.
const CARD_QUOTE_MAX = 36;
const CARD_QUOTE_CHIP_NONE = 'none';

function cardQuoteField() {
  return $('#cardQuote');
}

// 칸에 쓴 글이 먼저다. 칸이 없을 때만 예전처럼 state 값을 쓴다.
function cardQuoteText() {
  const field = cardQuoteField();
  const raw = field ? String(field.value || '') : String(state.cardQuote || '');
  return raw.replace(/\s+/g, ' ').trim().slice(0, CARD_QUOTE_MAX);
}

function markCardQuoteChips() {
  const typed = cardQuoteText();
  $$('#cardQuoteChips .quote-chip').forEach((node) => {
    const value = node.dataset.quote || '';
    const on = value === CARD_QUOTE_CHIP_NONE ? !typed : (typed === value);
    node.classList.toggle('active', on);
    node.setAttribute('aria-pressed', on ? 'true' : 'false');
  });
}

// 칸·state·칩을 한 값으로 맞춘다. 카드 다시 그리기와 임시 저장은 부르는 쪽에서 한다.
function putCardQuote(value, options) {
  const opts = options || {};
  const text = String(value == null ? '' : value).replace(/\s+/g, ' ').trim().slice(0, CARD_QUOTE_MAX);
  const field = cardQuoteField();
  if (field) field.value = text;
  state.cardQuote = text;
  markCardQuoteChips();
  if (opts.quiet) return;
  drawCard();
  saveDraftLocal();
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function wrapCanvasText(ctx, text, maxWidth) {
  const lines = [];
  String(text || '').replace(/\r/g, '').split('\n').forEach((para) => {
    const value = para.trim();
    if (!value) return;
    let line = '';
    for (const ch of value) {
      const test = line + ch;
      if (!line || ctx.measureText(test).width <= maxWidth) {
        line = test;
        continue;
      }
      const space = line.lastIndexOf(' ');
      if (space > 0) {
        lines.push(line.slice(0, space).trimEnd());
        line = (line.slice(space + 1) + ch).trimStart();
      } else {
        lines.push(line);
        line = ch;
      }
    }
    if (line) lines.push(line);
  });
  return lines;
}

function clampCanvasLines(ctx, lines, maxLines, maxWidth) {
  if (lines.length <= maxLines) return lines;
  const out = lines.slice(0, maxLines);
  let last = out[maxLines - 1];
  while (last.length > 1 && ctx.measureText(last + '...').width > maxWidth) {
    last = last.slice(0, -1);
  }
  out[maxLines - 1] = last.trimEnd() + '...';
  return out;
}

function fitCanvasText(ctx, text, maxWidth, maxLines, maxSize, minSize, weight, font, ratio) {
  const value = String(text || '').trim();
  const family = font || CARD_FONT;
  const lineRatio = ratio || 1.3;
  if (!value) return { size: maxSize, lines: [], lineHeight: maxSize * lineRatio };
  for (let size = maxSize; size >= minSize; size -= 2) {
    ctx.font = weight + ' ' + size + 'px ' + family;
    const lines = wrapCanvasText(ctx, value, maxWidth);
    if (lines.length <= maxLines) {
      return { size, lines, lineHeight: size * lineRatio };
    }
  }
  ctx.font = weight + ' ' + minSize + 'px ' + family;
  return {
    size: minSize,
    lines: clampCanvasLines(ctx, wrapCanvasText(ctx, value, maxWidth), maxLines, maxWidth),
    lineHeight: minSize * lineRatio,
  };
}

function drawCardDecor(ctx, preset, W, H) {
  ctx.save();
  if (preset.decor === 'circles') {
    ctx.globalAlpha = 0.4;
    ctx.fillStyle = preset.soft;
    ctx.beginPath();
    ctx.arc(W * 0.94, H * 0.08, 130, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(W * 0.03, H * 0.95, 100, 0, Math.PI * 2);
    ctx.fill();
  } else if (preset.decor === 'corner') {
    ctx.globalAlpha = 0.5;
    ctx.strokeStyle = preset.accent;
    ctx.lineWidth = 2;
    const pad = 78;
    [[pad, pad, 1, 1], [W - pad, pad, -1, 1], [pad, H - pad, 1, -1], [W - pad, H - pad, -1, -1]]
      .forEach(([x, y, dx, dy]) => {
        ctx.beginPath();
        ctx.moveTo(x, y + dy * 26);
        ctx.lineTo(x, y);
        ctx.lineTo(x + dx * 26, y);
        ctx.stroke();
      });
  } else if (preset.decor === 'leaf') {
    ctx.globalAlpha = 0.35;
    ctx.fillStyle = preset.accent;
    ctx.beginPath();
    ctx.ellipse(W * 0.9, H * 0.9, 120, 52, -0.6, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 0.22;
    ctx.beginPath();
    ctx.ellipse(W * 0.83, H * 0.78, 74, 30, -0.9, 0, Math.PI * 2);
    ctx.fill();
  } else if (preset.decor === 'dots') {
    ctx.globalAlpha = 0.45;
    ctx.fillStyle = preset.accent;
    for (let row = 0; row < 3; row += 1) {
      for (let col = 0; col < 5; col += 1) {
        ctx.beginPath();
        ctx.arc(W - 120 + col * 20, H - 130 + row * 20, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  } else if (preset.decor === 'rule') {
    ctx.globalAlpha = 0.5;
    ctx.strokeStyle = preset.line;
    ctx.lineWidth = 1;
    const x = W - 262;
    for (let i = 0; i < 3; i += 1) {
      ctx.beginPath();
      ctx.moveTo(x, 120 + i * 22);
      ctx.lineTo(W - 96, 120 + i * 22);
      ctx.stroke();
    }
  } else if (preset.decor === 'band') {
    ctx.globalAlpha = 1;
    ctx.fillStyle = preset.soft;
    ctx.fillRect(0, H - 26, W, 26);
    ctx.fillStyle = preset.line;
    ctx.fillRect(0, H - 26, W, 2);
  }
  ctx.restore();
}

function drawCardFrame(ctx, preset, W, H) {
  if (preset.frame === 'none') return;
  ctx.save();
  ctx.strokeStyle = preset.accent;
  if (preset.frame === 'double') {
    const margin = 40;
    ctx.globalAlpha = 0.28;
    ctx.lineWidth = 1.2;
    ctx.strokeRect(margin, margin, W - margin * 2, H - margin * 2);
    ctx.globalAlpha = 0.13;
    ctx.strokeRect(margin + 9, margin + 9, W - (margin + 9) * 2, H - (margin + 9) * 2);
  } else if (preset.frame === 'thin') {
    const margin = 34;
    ctx.globalAlpha = 0.55;
    ctx.lineWidth = 1.4;
    ctx.strokeRect(margin, margin, W - margin * 2, H - margin * 2);
  } else if (preset.frame === 'round') {
    ctx.globalAlpha = 0.4;
    ctx.lineWidth = 2;
    roundRect(ctx, 34, 34, W - 68, H - 68, 26);
    ctx.stroke();
  } else if (preset.frame === 'frame') {
    ctx.globalAlpha = 0.35;
    ctx.lineWidth = 1.6;
    ctx.strokeRect(34, 34, W - 68, H - 68);
  }
  ctx.restore();
}

/* ---------------------------------------------- v4.6.0: 레이아웃이 다른 카드 디자인 */
function cardTextState() {
  return {
    title: (($('#cardTitle') && $('#cardTitle').value) || '').trim(),
    body: (($('#cardBody') && $('#cardBody').value) || '').trim(),
    sign: (($('#cardSign') && $('#cardSign').value) || '').trim(),
    quote: cardQuoteText(),
  };
}

function cardFamily(preset) {
  return preset.font === 'serif' ? CARD_SERIF : CARD_FONT;
}

function fillCardBackground(ctx, preset, W, H) {
  if (preset.bg === 'solid') {
    ctx.fillStyle = preset.bgTop;
    ctx.fillRect(0, 0, W, H);
    return;
  }
  const gradient = ctx.createLinearGradient(0, 0, W, H);
  gradient.addColorStop(0, preset.bgTop);
  gradient.addColorStop(1, preset.bgBottom);
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, W, H);
}

// 자간을 넣어 그린다. (가운데·오른쪽 정렬도 지원)
function drawSpacedText(ctx, text, x, y, spacing, align) {
  const chars = Array.from(String(text || ''));
  if (!chars.length) return 0;
  const widths = chars.map((ch) => ctx.measureText(ch).width);
  const total = widths.reduce((sum, width) => sum + width, 0) + spacing * (chars.length - 1);
  let cursor = x;
  if (align === 'center') cursor = x - total / 2;
  else if (align === 'right') cursor = x - total;
  const previous = ctx.textAlign;
  ctx.textAlign = 'left';
  chars.forEach((ch, index) => {
    ctx.fillText(ch, cursor, y);
    cursor += widths[index] + spacing;
  });
  ctx.textAlign = previous;
  return total;
}

function fitCardTop(ctx, text, maxWidth, size, weight, family) {
  // v4.7.1: 카드 상단 문구를 카드 폭에 맞춰 한 줄로 줄인다. 긴 문구는 글자를 조금 줄인다.
  return fitCanvasText(ctx, String(text || ''), Math.max(60, maxWidth), 1, size,
    Math.max(9, Math.round(size * 0.7)), weight || '600', family || CARD_FONT);
}

function cardPill(ctx, x, y, w, h, r, fill, stroke, lineWidth) {
  roundRect(ctx, x, y, w, h, r);
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lineWidth || 1;
    ctx.stroke();
  }
}

function drawTape(ctx, x, y, deg, w, h) {
  const width = w || 136;
  const height = h || 34;
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate((deg || 0) * Math.PI / 180);
  ctx.fillStyle = 'rgba(233,214,175,0.9)';
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = 'rgba(196,168,120,0.55)';
  ctx.lineWidth = 1;
  ctx.strokeRect(0.5, 0.5, width - 1, height - 1);
  ctx.restore();
}

function drawFlower(ctx, x, y, r, color) {
  ctx.save();
  ctx.fillStyle = color;
  for (let i = 0; i < 5; i += 1) {
    const angle = (Math.PI * 2 * i) / 5 - Math.PI / 2;
    ctx.beginPath();
    ctx.ellipse(x + Math.cos(angle) * r * 0.62, y + Math.sin(angle) * r * 0.62,
      r * 0.52, r * 0.36, angle, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.beginPath();
  ctx.arc(x, y, r * 0.26, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

/* 1) 폴라로이드 — 도톰한 화이트 프레임, 테이프, 사진 아래 손글씨 캡션 */
function drawPolaroidCard(ctx, preset, W, H, c) {
  ctx.save();
  fillCardBackground(ctx, preset, W, H);
  const glow = ctx.createRadialGradient(W * 0.22, H * 0.12, 30, W * 0.22, H * 0.12, 430);
  glow.addColorStop(0, 'rgba(255,255,255,0.55)');
  glow.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, H);

  const cardX = 88;
  const cardY = 56;
  const cardW = 624;
  const cardH = 668;
  ctx.save();
  ctx.shadowColor = 'rgba(74,52,32,0.32)';
  ctx.shadowBlur = 32;
  ctx.shadowOffsetY = 14;
  ctx.fillStyle = preset.soft;
  ctx.fillRect(cardX, cardY, cardW, cardH);
  ctx.restore();

  const px = cardX + 24;
  const py = cardY + 24;
  const pw = cardW - 48;
  const ph = 452;
  const photo = ctx.createLinearGradient(px, py, px + pw, py + ph);
  photo.addColorStop(0, '#f4e2d3');
  photo.addColorStop(0.55, '#e7ceb9');
  photo.addColorStop(1, '#cdab8f');
  ctx.fillStyle = photo;
  ctx.fillRect(px, py, pw, ph);
  const sheen = ctx.createLinearGradient(px, py, px, py + ph);
  sheen.addColorStop(0, 'rgba(255,255,255,0.42)');
  sheen.addColorStop(0.5, 'rgba(255,255,255,0)');
  ctx.fillStyle = sheen;
  ctx.fillRect(px, py, pw, ph);
  ctx.strokeStyle = 'rgba(255,255,255,0.6)';
  ctx.lineWidth = 1;
  ctx.strokeRect(px + 9, py + 9, pw - 18, ph - 18);

  const family = cardFamily(preset);
  const title = fitCanvasText(ctx, c.title, pw - 92, 3, preset.titleSize, 30, '700', family, 1.24);
  const quote = c.quote ? fitCanvasText(ctx, c.quote, pw - 120, 1, 17, 13, '500', family) : null;
  const blockH = title.lines.length * title.lineHeight + (quote ? 16 + quote.lineHeight : 0);
  let ty = py + (ph - blockH) / 2;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  ctx.fillStyle = preset.ink;
  ctx.font = '700 ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, px + pw / 2, ty);
    ty += title.lineHeight;
  });
  if (quote) {
    ty += 16;
    ctx.fillStyle = 'rgba(74,56,41,0.72)';
    ctx.font = '500 ' + quote.size + 'px ' + family;
    ctx.fillText(quote.lines[0], px + pw / 2, ty);
  }

  if (c.body) {
    const body = fitCanvasText(ctx, c.body, cardW - 132, 2, 25, 17, '400', CARD_SERIF, 1.5);
    ctx.fillStyle = '#5a4636';
    ctx.font = 'italic 400 ' + body.size + 'px ' + CARD_SERIF;
    let by = py + ph + 32;
    body.lines.forEach((line) => {
      ctx.fillText(line, W / 2, by);
      by += body.lineHeight;
    });
  }

  ctx.textAlign = 'left';
  ctx.fillStyle = 'rgba(150,112,86,0.85)';
  // v4.7.1: 사진 틀 아래 작은 문구도 화면에서 고친다. (비우면 그리지 않는다)
  const topText = cardTopText(preset);
  if (topText) {
    const topFit = fitCardTop(ctx, topText, cardW - 200, 12, '500', CARD_FONT);
    ctx.font = '500 ' + topFit.size + 'px ' + CARD_FONT;
    drawSpacedText(ctx, topFit.lines[0], cardX + 26, cardY + cardH - 44, 1.8, 'left');
  }
  if (c.sign) {
    ctx.textAlign = 'right';
    ctx.fillStyle = '#7d5f48';
    ctx.font = 'italic 600 24px ' + CARD_SERIF;
    ctx.fillText('— ' + c.sign, cardX + cardW - 26, cardY + cardH - 54);
  }

  drawTape(ctx, cardX + 34, cardY - 16, -7, 138, 34);
  drawTape(ctx, cardX + cardW - 176, cardY - 12, 5, 138, 34);
  ctx.restore();
}

/* 2) 매거진 — 마스트헤드·이슈 번호·큰 제목·하단 컬러 블록 */
function drawMagazineCard(ctx, preset, W, H, c) {
  ctx.save();
  ctx.fillStyle = preset.bgTop;
  ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = 'rgba(0,0,0,0.028)';
  ctx.lineWidth = 1;
  for (let y = 14; y < H; y += 14) {
    ctx.beginPath();
    ctx.moveTo(0, y + 0.5);
    ctx.lineTo(W, y + 0.5);
    ctx.stroke();
  }
  ctx.fillStyle = preset.accent;
  ctx.fillRect(0, 0, 18, H);

  const family = cardFamily(preset);
  ctx.textBaseline = 'top';
  ctx.textAlign = 'left';

  ctx.textAlign = 'left';
  ctx.fillStyle = preset.ink;
  ctx.font = '800 16px ' + CARD_FONT;
  drawSpacedText(ctx, 'SOSO MAGAZINE', 64, 54, 3.2, 'left');
  ctx.fillStyle = preset.sub;
  ctx.font = '600 13px ' + CARD_FONT;
  drawSpacedText(ctx, 'DEC 2026 · NO.12', W - 64, 57, 1.8, 'right');
  ctx.strokeStyle = preset.ink;
  ctx.lineWidth = 2.4;
  ctx.beginPath();
  ctx.moveTo(64, 96);
  ctx.lineTo(W - 64, 96);
  ctx.stroke();

  ctx.fillStyle = preset.accent;
  ctx.font = '800 13px ' + CARD_FONT;
  // v4.7.1: 카드 상단 문구 — 화면에서 고친 글자를 그린다. 비우면 그리지 않는다.
  const topText = cardTopText(preset);
  if (topText) {
    const topFit = fitCardTop(ctx, topText, W - 190, 13, '800', CARD_FONT);
    ctx.font = '800 ' + topFit.size + 'px ' + CARD_FONT;
    drawSpacedText(ctx, topFit.lines[0].toUpperCase(), 64, 120, 2.4, 'left');
  }

  const title = fitCanvasText(ctx, c.title, W - 128, 3, preset.titleSize, 36, '800', CARD_SERIF, 1.1);
  let y = 152;
  ctx.fillStyle = preset.ink;
  ctx.font = '800 ' + title.size + 'px ' + CARD_SERIF;
  title.lines.forEach((line) => {
    ctx.fillText(line, 64, y);
    y += title.lineHeight;
  });

  y += 12;
  ctx.fillStyle = preset.accent;
  ctx.fillRect(64, y, 64, 5);
  y += 28;

  if (c.body) {
    const body = fitCanvasText(ctx, c.body, 560, 3, 24, 16, '400', CARD_FONT, 1.55);
    ctx.fillStyle = preset.sub;
    ctx.font = '400 ' + body.size + 'px ' + CARD_FONT;
    body.lines.forEach((line) => {
      ctx.fillText(line, 64, y);
      y += body.lineHeight;
    });
  }
  if (c.quote) {
    y += 12;
    ctx.fillStyle = preset.accent;
    ctx.font = '600 18px ' + CARD_FONT;
    ctx.fillText(c.quote, 64, y);
  }

  const blockY = 636;
  ctx.fillStyle = preset.accent;
  ctx.fillRect(0, blockY, W, H - blockY);
  ctx.save();
  ctx.globalAlpha = 0.2;
  ctx.fillStyle = '#fffaf5';
  ctx.font = '800 116px ' + CARD_SERIF;
  ctx.textAlign = 'right';
  ctx.fillText('12', W - 56, blockY + 14);
  ctx.restore();
  ctx.textAlign = 'left';
  ctx.fillStyle = '#fffaf5';
  ctx.font = '800 34px ' + CARD_SERIF;
  ctx.fillText(c.sign || '소소', 64, blockY + 34);
  ctx.save();
  ctx.globalAlpha = 0.85;
  ctx.font = '600 11px ' + CARD_FONT;
  drawSpacedText(ctx, 'EVERYDAY NOTES', 64, blockY + 96, 2.2, 'left');
  ctx.restore();
  ctx.restore();
}

/* 3) 모눈 노트 — 모눈 격자, 빨간 여백선, 인덱스 탭, 체크 박스 */
function drawGridCard(ctx, preset, W, H, c) {
  ctx.save();
  ctx.fillStyle = preset.bgTop;
  ctx.fillRect(0, 0, W, H);
  ctx.lineWidth = 1;
  for (let x = 32; x < W; x += 32) {
    ctx.strokeStyle = (x % 160 === 0) ? 'rgba(63,111,122,0.20)' : 'rgba(63,111,122,0.085)';
    ctx.beginPath();
    ctx.moveTo(x + 0.5, 0);
    ctx.lineTo(x + 0.5, H);
    ctx.stroke();
  }
  for (let y = 32; y < H; y += 32) {
    ctx.strokeStyle = (y % 160 === 0) ? 'rgba(63,111,122,0.20)' : 'rgba(63,111,122,0.085)';
    ctx.beginPath();
    ctx.moveTo(0, y + 0.5);
    ctx.lineTo(W, y + 0.5);
    ctx.stroke();
  }
  ctx.strokeStyle = 'rgba(196,94,74,0.38)';
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.moveTo(104, 0);
  ctx.lineTo(104, H);
  ctx.stroke();

  const family = cardFamily(preset);
  ctx.font = '700 14px ' + CARD_FONT;
  const tabText = cardTopText(preset);
  if (tabText) {
    const tabFit = fitCardTop(ctx, tabText, 260, 14, '700', CARD_FONT);
    const tabLabel = tabFit.lines[0] || '';
    ctx.font = '700 ' + tabFit.size + 'px ' + CARD_FONT;
    const tabW = Math.max(158, ctx.measureText(tabLabel).width + 54);
    cardPill(ctx, 48, 42, tabW, 38, 8, preset.accent, null, 0);
    ctx.fillStyle = 'rgba(63,111,122,0.16)';
    ctx.fillRect(48, 80, tabW, 4);
    ctx.fillStyle = '#f7fbf8';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.font = '700 ' + tabFit.size + 'px ' + CARD_FONT;
    ctx.fillText(tabLabel, 66, 53);
  }

  ctx.fillStyle = 'rgba(63,111,122,0.75)';
  ctx.font = '600 12px ' + CARD_FONT;
  drawSpacedText(ctx, 'NO. 04', W - 128, 54, 1.6, 'right');

  const title = fitCanvasText(ctx, c.title, 596, 3, preset.titleSize, 30, '700', family, 1.3);
  const body = c.body ? fitCanvasText(ctx, c.body, 580, 3, 24, 16, '400', family, 1.55) : null;
  const quote = c.quote ? fitCanvasText(ctx, c.quote, 540, 1, 18, 13, '500', family) : null;
  let y = 158;
  ctx.fillStyle = preset.ink;
  ctx.font = '700 ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, 132, y);
    y += title.lineHeight;
  });

  y += 4;
  ctx.save();
  ctx.globalAlpha = 0.35;
  ctx.fillStyle = '#f2d06b';
  const lastLine = title.lines[title.lines.length - 1] || '';
  const markW = Math.min(320, Math.max(60, ctx.measureText(lastLine).width));
  ctx.fillRect(132, y - 2, markW, 10);
  ctx.restore();
  y += 32;

  if (body) {
    ctx.fillStyle = preset.sub;
    ctx.font = '400 ' + body.size + 'px ' + family;
    body.lines.forEach((line) => {
      ctx.fillText(line, 132, y);
      y += body.lineHeight;
    });
  }
  if (quote) {
    y += 14;
    ctx.fillStyle = preset.accent;
    ctx.font = '500 ' + quote.size + 'px ' + family;
    ctx.fillText(quote.lines[0], 132, y);
  }

  ctx.save();
  ctx.setLineDash([7, 7]);
  ctx.strokeStyle = 'rgba(63,111,122,0.35)';
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  ctx.moveTo(132, 676);
  ctx.lineTo(W - 76, 676);
  ctx.stroke();
  ctx.restore();

  ctx.strokeStyle = preset.accent;
  ctx.lineWidth = 2;
  ctx.strokeRect(132, 702, 18, 18);
  ctx.beginPath();
  ctx.moveTo(135, 711);
  ctx.lineTo(140, 717);
  ctx.lineTo(149, 704);
  ctx.stroke();
  if (c.sign) {
    ctx.fillStyle = preset.accent;
    ctx.font = '600 22px ' + family;
    ctx.fillText(c.sign, 162, 700);
  }
  ctx.fillStyle = 'rgba(63,111,122,0.65)';
  ctx.font = '600 11px ' + CARD_FONT;
  drawSpacedText(ctx, 'GRID NOTE · 2026', W - 76, 706, 1.6, 'right');
  ctx.restore();
}

/* 4) 테라코타 아치 — 따뜻한 클레이 아치와 크림 글자 */
function drawTerracottaCard(ctx, preset, W, H, c) {
  ctx.save();
  ctx.fillStyle = preset.bgTop;
  ctx.fillRect(0, 0, W, H);
  const halo = ctx.createRadialGradient(680, 110, 10, 680, 110, 320);
  halo.addColorStop(0, 'rgba(200,138,99,0.30)');
  halo.addColorStop(1, 'rgba(200,138,99,0)');
  ctx.fillStyle = halo;
  ctx.fillRect(0, 0, W, H);

  const ax = 148;
  const aw = 504;
  const topY = 112;
  const arcR = aw / 2;
  const centerY = topY + arcR;
  ctx.beginPath();
  ctx.moveTo(ax, H);
  ctx.lineTo(ax, centerY);
  ctx.arc(ax + arcR, centerY, arcR, Math.PI, 0, false);
  ctx.lineTo(ax + aw, H);
  ctx.closePath();
  const clay = ctx.createLinearGradient(0, topY, 0, H);
  clay.addColorStop(0, '#ca8a63');
  clay.addColorStop(0.55, '#b6734d');
  clay.addColorStop(1, '#a05b3a');
  ctx.fillStyle = clay;
  ctx.fill();

  const inner = 16;
  const innerR = (aw - inner * 2) / 2;
  ctx.beginPath();
  ctx.moveTo(ax + inner, H - 18);
  ctx.lineTo(ax + inner, centerY + inner);
  ctx.arc(ax + arcR, centerY + inner, innerR, Math.PI, 0, false);
  ctx.lineTo(ax + aw - inner, H - 18);
  ctx.strokeStyle = 'rgba(255,244,230,0.45)';
  ctx.lineWidth = 1.6;
  ctx.stroke();

  const family = cardFamily(preset);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  const title = fitCanvasText(ctx, c.title, 400, 3, preset.titleSize, 30, '700', family, 1.22);
  const body = c.body ? fitCanvasText(ctx, c.body, 440, 3, 22, 15, '400', family, 1.55) : null;
  const quote = c.quote ? fitCanvasText(ctx, c.quote, 420, 1, 17, 13, '500', family) : null;
  const total = title.lines.length * title.lineHeight
    + (body ? 30 + body.lines.length * body.lineHeight : 0)
    + (quote ? 20 + quote.lineHeight : 0);
  let y = Math.max(196, 430 - total / 2);

  const topText = cardTopText(preset);
  if (topText) {
    const topFit = fitCardTop(ctx, topText, 620, 13, '600', CARD_FONT);
    ctx.fillStyle = 'rgba(255,246,236,0.82)';
    ctx.font = '600 ' + topFit.size + 'px ' + CARD_FONT;
    drawSpacedText(ctx, topFit.lines[0], W / 2, y - 46, 2.6, 'center');
  }

  ctx.fillStyle = '#fdf3e7';
  ctx.font = '700 ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, W / 2, y);
    y += title.lineHeight;
  });

  if (body) {
    y += 30;
    ctx.fillStyle = 'rgba(255,246,236,0.9)';
    ctx.font = '400 ' + body.size + 'px ' + family;
    body.lines.forEach((line) => {
      ctx.fillText(line, W / 2, y);
      y += body.lineHeight;
    });
  }
  if (quote) {
    y += 20;
    ctx.fillStyle = 'rgba(255,238,222,0.9)';
    ctx.font = '500 ' + quote.size + 'px ' + family;
    ctx.fillText(quote.lines[0], W / 2, y);
  }

  if (c.sign) {
    ctx.fillStyle = 'rgba(255,244,230,0.92)';
    ctx.font = '600 22px ' + family;
    ctx.fillText(c.sign, W / 2, 704);
    ctx.save();
    ctx.strokeStyle = 'rgba(255,244,230,0.5)';
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(W / 2 - 30, 738);
    ctx.lineTo(W / 2 + 30, 738);
    ctx.stroke();
    ctx.restore();
  }

  ctx.fillStyle = 'rgba(150,84,50,0.85)';
  ctx.font = '600 11px ' + CARD_FONT;
  ctx.textAlign = 'left';
  drawSpacedText(ctx, 'SINCE 2026', 52, 54, 2.2, 'left');
  ctx.beginPath();
  ctx.arc(724, 74, 26, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(176,106,68,0.28)';
  ctx.fill();
  ctx.restore();
}

/* 5) 라벤더 — 연보라 그라데이션, 둥근 화이트 패널, 필 라벨, 꽃 장식 */
function drawLavenderCard(ctx, preset, W, H, c) {
  ctx.save();
  fillCardBackground(ctx, preset, W, H);
  const bloom = ctx.createRadialGradient(120, 700, 20, 120, 700, 340);
  bloom.addColorStop(0, 'rgba(190,168,232,0.35)');
  bloom.addColorStop(1, 'rgba(190,168,232,0)');
  ctx.fillStyle = bloom;
  ctx.fillRect(0, 0, W, H);
  drawFlower(ctx, 708, 704, 30, 'rgba(140,115,196,0.32)');
  drawFlower(ctx, 92, 108, 20, 'rgba(140,115,196,0.22)');

  const px = 80;
  const py = 96;
  const pw = 640;
  const ph = 600;
  ctx.save();
  ctx.shadowColor = 'rgba(96,72,140,0.18)';
  ctx.shadowBlur = 28;
  ctx.shadowOffsetY = 10;
  cardPill(ctx, px, py, pw, ph, 38, 'rgba(255,255,255,0.76)', 'rgba(255,255,255,0.92)', 2);
  ctx.restore();

  const family = cardFamily(preset);
  ctx.font = '700 14px ' + CARD_FONT;
  const label = cardTopText(preset);
  if (label) {
    const labelFit = fitCardTop(ctx, label, 540, 14, '700', CARD_FONT);
    const labelLine = labelFit.lines[0] || '';
    ctx.font = '700 ' + labelFit.size + 'px ' + CARD_FONT;
    const pillW = ctx.measureText(labelLine).width + 54;
    cardPill(ctx, W / 2 - pillW / 2, 72, pillW, 46, 23, preset.accent, null, 0);
    ctx.fillStyle = '#fffaff';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(labelLine, W / 2, 96);
  }

  const title = fitCanvasText(ctx, c.title, 540, 3, preset.titleSize, 30, '700', family, 1.26);
  const body = c.body ? fitCanvasText(ctx, c.body, 470, 3, 23, 15, '400', family, 1.55) : null;
  const quote = c.quote ? fitCanvasText(ctx, c.quote, 440, 1, 17, 13, '500', family) : null;
  const total = title.lines.length * title.lineHeight + (body ? 30 + body.lines.length * body.lineHeight : 0)
    + (quote ? 18 + quote.lineHeight : 0);
  let y = 150 + Math.max(0, (450 - total) / 2);

  ctx.textBaseline = 'top';
  ctx.fillStyle = preset.ink;
  ctx.font = '700 ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, W / 2, y);
    y += title.lineHeight;
  });

  if (body) {
    y += 18;
    ctx.fillStyle = 'rgba(140,115,196,0.55)';
    ctx.fillRect(W / 2 - 16, y + 4, 32, 2.4);
    y += 20;
    ctx.fillStyle = preset.sub;
    ctx.font = '400 ' + body.size + 'px ' + family;
    body.lines.forEach((line) => {
      ctx.fillText(line, W / 2, y);
      y += body.lineHeight;
    });
  }
  if (quote) {
    y += 14;
    ctx.fillStyle = preset.accent;
    ctx.font = '500 ' + quote.size + 'px ' + family;
    ctx.fillText(quote.lines[0], W / 2, y);
  }

  if (c.sign) {
    ctx.fillStyle = preset.accent;
    ctx.font = '600 21px ' + family;
    ctx.fillText('· ' + c.sign + ' ·', W / 2, 634);
  }
  ctx.restore();
}

/* 6) 올리브 린넨 — 올리브 이중 보더, 린넨 결, 올리브 가지 */
function drawOliveCard(ctx, preset, W, H, c) {
  ctx.save();
  ctx.fillStyle = preset.bgTop;
  ctx.fillRect(0, 0, W, H);
  ctx.lineWidth = 1;
  ctx.strokeStyle = 'rgba(107,122,74,0.10)';
  for (let x = 4; x < W; x += 6) {
    ctx.beginPath();
    ctx.moveTo(x + 0.5, 0);
    ctx.lineTo(x + 0.5, H);
    ctx.stroke();
  }
  ctx.strokeStyle = 'rgba(107,122,74,0.055)';
  for (let y = 3; y < H; y += 6) {
    ctx.beginPath();
    ctx.moveTo(0, y + 0.5);
    ctx.lineTo(W, y + 0.5);
    ctx.stroke();
  }

  ctx.strokeStyle = preset.accent;
  ctx.lineWidth = 9;
  ctx.strokeRect(30, 30, W - 60, H - 60);
  ctx.strokeStyle = 'rgba(107,122,74,0.55)';
  ctx.lineWidth = 1.2;
  ctx.strokeRect(48, 48, W - 96, H - 96);
  ctx.fillStyle = preset.accent;
  [[30, 30], [W - 30, 30], [30, H - 30], [W - 30, H - 30]].forEach(([x, y]) => {
    ctx.fillRect(x - 7, y - 7, 14, 14);
  });

  const family = cardFamily(preset);
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  ctx.fillStyle = preset.accent;
  ctx.font = '700 12px ' + CARD_FONT;
  const topText = cardTopText(preset);
  if (topText) {
    const topFit = fitCardTop(ctx, topText, 600, 12, '700', CARD_FONT);
    ctx.font = '700 ' + topFit.size + 'px ' + CARD_FONT;
    drawSpacedText(ctx, topFit.lines[0], 84, 90, 2.4, 'left');
    ctx.fillRect(84, 116, 42, 3);
  }

  const title = fitCanvasText(ctx, c.title, 600, 3, preset.titleSize, 30, '700', family, 1.28);
  let y = 158;
  ctx.fillStyle = preset.ink;
  ctx.font = '700 ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, 84, y);
    y += title.lineHeight;
  });

  if (c.body) {
    y += 22;
    const body = fitCanvasText(ctx, c.body, 540, 3, 23, 15, '400', family, 1.6);
    ctx.fillStyle = preset.sub;
    ctx.font = '400 ' + body.size + 'px ' + family;
    body.lines.forEach((line) => {
      ctx.fillText(line, 84, y);
      y += body.lineHeight;
    });
  }
  if (c.quote) {
    y += 14;
    ctx.fillStyle = preset.accent;
    ctx.font = '600 17px ' + family;
    ctx.fillText(c.quote, 84, y);
  }

  ctx.save();
  ctx.strokeStyle = 'rgba(107,122,74,0.8)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(590, 700);
  ctx.quadraticCurveTo(646, 650, 700, 620);
  ctx.stroke();
  for (let i = 0; i < 5; i += 1) {
    const t = 0.18 + i * 0.17;
    const bx = 590 + (700 - 590) * t + 6;
    const by = 700 - 80 * t + Math.sin(t * Math.PI) * -14;
    ctx.beginPath();
    ctx.ellipse(bx, by - 16, 9, 22, -0.5, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(107,122,74,0.85)';
    ctx.fill();
    ctx.beginPath();
    ctx.ellipse(bx + 20, by + 6, 9, 22, 0.5, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(107,122,74,0.65)';
    ctx.fill();
  }
  ctx.restore();

  ctx.strokeStyle = 'rgba(107,122,74,0.45)';
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  ctx.moveTo(84, 676);
  ctx.lineTo(148, 676);
  ctx.stroke();
  if (c.sign) {
    ctx.fillStyle = preset.ink;
    ctx.font = '600 22px ' + family;
    ctx.fillText(c.sign, 84, 690);
  }
  ctx.fillStyle = 'rgba(107,122,74,0.7)';
  ctx.font = '600 11px ' + CARD_FONT;
  drawSpacedText(ctx, 'OLIVE LINEN', 152, 694, 2, 'left');
  ctx.restore();
}

/* 7) 미드나잇 실버 — 딥 네이비, 실버 라인, 기하 코너 장식 */
function drawMidnightCard(ctx, preset, W, H, c) {
  ctx.save();
  ctx.fillStyle = preset.bgTop;
  ctx.fillRect(0, 0, W, H);
  const night = ctx.createLinearGradient(0, 0, W * 0.4, H);
  night.addColorStop(0, 'rgba(58,82,124,0.55)');
  night.addColorStop(1, 'rgba(6,10,20,0.9)');
  ctx.fillStyle = night;
  ctx.fillRect(0, 0, W, H);

  ctx.strokeStyle = 'rgba(201,214,230,0.13)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(724, 116, 208, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(724, 116, 148, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(724, 116, 88, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = 'rgba(201,214,230,0.30)';
  ctx.lineWidth = 1.2;
  ctx.strokeRect(34, 34, W - 68, H - 68);

  [[34, 34, 1, 1], [W - 34, 34, -1, 1], [34, H - 34, 1, -1], [W - 34, H - 34, -1, -1]]
    .forEach(([x, y, dx, dy]) => {
      ctx.strokeStyle = 'rgba(201,214,230,0.8)';
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.moveTo(x + dx * 8, y + dy * 48);
      ctx.lineTo(x + dx * 8, y + dy * 8);
      ctx.lineTo(x + dx * 48, y + dy * 8);
      ctx.stroke();
      ctx.strokeStyle = 'rgba(201,214,230,0.35)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x + dx * 18, y + dy * 66);
      ctx.lineTo(x + dx * 18, y + dy * 18);
      ctx.lineTo(x + dx * 66, y + dy * 18);
      ctx.stroke();
    });

  const family = cardFamily(preset);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  ctx.fillStyle = preset.accent;
  ctx.font = '600 12.5px ' + CARD_FONT;
  const topText = cardTopText(preset);
  if (topText) {
    const topFit = fitCardTop(ctx, topText, 520, 12.5, '600', CARD_FONT);
    ctx.font = '600 ' + topFit.size + 'px ' + CARD_FONT;
    drawSpacedText(ctx, topFit.lines[0], W / 2, 96, 3.4, 'center');
  }
  ctx.save();
  ctx.translate(W / 2, 128);
  ctx.rotate(Math.PI / 4);
  ctx.strokeStyle = 'rgba(201,214,230,0.6)';
  ctx.lineWidth = 1.2;
  ctx.strokeRect(-6, -6, 12, 12);
  ctx.restore();

  const title = fitCanvasText(ctx, c.title, 560, 3, preset.titleSize, 28, '700', family, 1.28);
  const body = c.body ? fitCanvasText(ctx, c.body, 520, 3, 23, 15, '400', family, 1.6) : null;
  const quote = c.quote ? fitCanvasText(ctx, c.quote, 480, 1, 17, 13, '500', family) : null;
  const total = title.lines.length * title.lineHeight + (body ? 30 + body.lines.length * body.lineHeight : 0)
    + (quote ? 18 + quote.lineHeight : 0);
  let y = 190 + Math.max(0, (400 - total) / 2);

  ctx.fillStyle = preset.ink;
  ctx.font = '700 ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, W / 2, y);
    y += title.lineHeight;
  });

  if (body) {
    y += 24;
    ctx.fillStyle = preset.sub;
    ctx.font = '400 ' + body.size + 'px ' + family;
    body.lines.forEach((line) => {
      ctx.fillText(line, W / 2, y);
      y += body.lineHeight;
    });
  }
  if (quote) {
    y += 14;
    ctx.fillStyle = preset.accent;
    ctx.font = '500 ' + quote.size + 'px ' + family;
    ctx.fillText(quote.lines[0], W / 2, y);
  }

  ctx.strokeStyle = 'rgba(201,214,230,0.4)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(W / 2 - 70, 674);
  ctx.lineTo(W / 2 + 70, 674);
  ctx.stroke();
  if (c.sign) {
    ctx.fillStyle = preset.ink;
    ctx.font = '600 22px ' + family;
    ctx.fillText(c.sign, W / 2, 694);
  }
  ctx.restore();
}

const CARD_STYLE_PAINTERS = {
  polaroid: drawPolaroidCard,
  magazine: drawMagazineCard,
  grid: drawGridCard,
  terracotta: drawTerracottaCard,
  lavender: drawLavenderCard,
  olive: drawOliveCard,
  midnight: drawMidnightCard,
};

function drawCard() {
  const canvas = $('#cardCanvas');
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext('2d');
  const preset = CARD_PRESETS[state.cardPreset] || CARD_PRESETS.cream;
  const W = CARD_SIZE;
  const H = CARD_SIZE;
  canvas.width = W * CARD_SCALE;
  canvas.height = H * CARD_SCALE;
  ctx.setTransform(CARD_SCALE, 0, 0, CARD_SCALE, 0, 0);

  // v4.6.0: 레이아웃이 다른 디자인은 각자의 그리기 함수로 넘긴다.
  if (preset.style && CARD_STYLE_PAINTERS[preset.style]) {
    const content = cardTextState();
    CARD_STYLE_PAINTERS[preset.style](ctx, preset, W, H, content);
    const info = $('#cardInfo');
    if (info) {
      info.textContent = '정사각형 800×800 카드 · 1600×1600 PNG · 제목 ' + content.title.length
        + '자 · 본문 ' + content.body.length + '자 · 디자인 ' + presetName(preset, state.cardPreset);
    }
    return;
  }

  if (preset.bg === 'solid') {
    ctx.fillStyle = preset.bgTop;
    ctx.fillRect(0, 0, W, H);
    const wash = ctx.createLinearGradient(0, H * 0.55, 0, H);
    wash.addColorStop(0, preset.bgTop);
    wash.addColorStop(1, preset.bgBottom);
    ctx.fillStyle = wash;
    ctx.fillRect(0, 0, W, H);
  } else {
    const gradient = ctx.createLinearGradient(0, 0, W, H);
    gradient.addColorStop(0, preset.bgTop);
    gradient.addColorStop(1, preset.bgBottom);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, W, H);
  }

  drawCardDecor(ctx, preset, W, H);
  drawCardFrame(ctx, preset, W, H);

  const left = preset.layout === 'left';
  const align = left ? 'left' : 'center';
  const textX = left ? 96 : W / 2;
  ctx.textAlign = align;
  ctx.textBaseline = 'top';

  if (preset.topLine) {
    ctx.save();
    ctx.fillStyle = preset.topLine;
    ctx.fillRect(96, 92, W - 192, 5);
    ctx.restore();
  }
  if (preset.band) {
    ctx.save();
    ctx.fillStyle = preset.accent;
    ctx.fillRect(0, 0, W, 12);
    ctx.restore();
  }

  ctx.fillStyle = preset.accent;
  ctx.font = '600 ' + Math.round(15 * smallTextScale()) + 'px ' + CARD_FONT;
  const labelY = preset.topLine ? 62 : 58;
  // v4.7.1: 카드 상단 문구는 화면에서 고친 글자를 쓴다. 비우면 글씨·밑줄·배지를 그리지 않는다.
  const labelText = cardTopText(preset);
  const labelFit = labelText
    ? fitCardTop(ctx, labelText, left ? W - 192 : W - 232,
                 Math.round(15 * smallTextScale()), '600', CARD_FONT)
    : null;
  const labelLine = labelFit ? (labelFit.lines[0] || '') : '';
  if (labelLine) {
    ctx.fillStyle = preset.accent;
    ctx.font = '600 ' + labelFit.size + 'px ' + CARD_FONT;
    if (preset.badge) {
      const pillW = ctx.measureText(labelLine).width + 36;
      const pillX = left ? 96 : W / 2 - pillW / 2;
      ctx.save();
      ctx.globalAlpha = 0.9;
      ctx.fillStyle = preset.soft;
      roundRect(ctx, pillX, labelY - 10, pillW, 35, 17);
      ctx.fill();
      ctx.globalAlpha = 0.4;
      ctx.strokeStyle = preset.accent;
      ctx.lineWidth = 1;
      roundRect(ctx, pillX, labelY - 10, pillW, 35, 17);
      ctx.stroke();
      ctx.restore();
      ctx.fillStyle = preset.accent;
    }
    ctx.fillText(labelLine, textX, labelY);

    if (!preset.topLine && !preset.badge) {
      ctx.save();
      ctx.globalAlpha = 0.55;
      ctx.fillStyle = preset.accent;
      if (left) {
        ctx.fillRect(96, 86, 44, 3);
      } else {
        ctx.fillRect(W / 2 - 22, 86, 44, 3);
      }
      ctx.restore();
    }
  }

  const titleText = ($('#cardTitle') && $('#cardTitle').value.trim()) || '';
  const bodyText = ($('#cardBody') && $('#cardBody').value.trim()) || '';
  const signText = ($('#cardSign') && $('#cardSign').value.trim()) || '';
  const quoteText = cardQuoteText();

  const family = preset.font === 'serif' ? CARD_SERIF : CARD_FONT;
  // 정사각형(800×800): 좌우 여백을 넉넉히 두고 제목 3줄·본문 3줄까지 세로로 고르게 담는다.
  const maxTitleW = left ? W - 96 - 104 : W - 200;
  const maxBodyW = left ? W - 96 - 130 : W - 210;
  const maxQuoteW = left ? W - 96 - 150 : W - 230;
  const title = fitCanvasText(ctx, titleText, maxTitleW, 3, preset.titleSize, 34, preset.weight, family);
  const body = bodyText ? fitCanvasText(ctx, bodyText, maxBodyW, 3, 25, 17, '400', family, 1.42) : null;
  const quote = quoteText ? fitCanvasText(ctx, quoteText, maxQuoteW, 1, 18, 14, '500', family) : null;

  const titleY = preset.topLine ? 180 : 172;
  const areaBottom = H - (signText ? 132 : 92);
  const gapAfterTitle = 24;
  const dotSpace = body ? 34 : 0;
  const quoteSpace = quote ? 26 + quote.lineHeight : 0;
  const total = title.lines.length * title.lineHeight + (body
    ? gapAfterTitle + dotSpace + body.lines.length * body.lineHeight : 0) + quoteSpace;
  let y = titleY + Math.max(0, (areaBottom - titleY - total) / 2);

  ctx.fillStyle = preset.ink;
  ctx.font = preset.weight + ' ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, textX, y);
    y += title.lineHeight;
  });

  if (body) {
    y += gapAfterTitle - 8;
    ctx.save();
    ctx.globalAlpha = 0.75;
    ctx.fillStyle = preset.accent;
    if (left) {
      ctx.fillRect(96, y + 2, 32, 3);
    } else {
      ctx.beginPath();
      ctx.arc(W / 2, y + 6, 3.4, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
    y += 25;
    ctx.fillStyle = preset.sub;
    ctx.font = '400 ' + body.size + 'px ' + family;
    body.lines.forEach((line) => {
      ctx.fillText(line, textX, y);
      y += body.lineHeight;
    });
  }

  if (quote) {
    y += 18;
    ctx.fillStyle = preset.accent;
    ctx.font = '500 ' + quote.size + 'px ' + family;
    ctx.fillText(quote.lines[0], textX, y);
  }

  if (signText) {
    ctx.save();
    ctx.globalAlpha = 0.4;
    ctx.strokeStyle = preset.accent;
    ctx.lineWidth = 1.2;
    const signY = H - 94;
    ctx.beginPath();
    if (left) {
      ctx.moveTo(96, signY - 22);
      ctx.lineTo(96 + 52, signY - 22);
    } else {
      ctx.moveTo(W / 2 - 26, signY - 22);
      ctx.lineTo(W / 2 + 26, signY - 22);
    }
    ctx.stroke();
    ctx.restore();
    ctx.fillStyle = preset.accent;
    ctx.font = '600 22px ' + CARD_FONT;
    ctx.textBaseline = 'middle';
    ctx.fillText(signText, left ? 96 : W / 2, signY + 6);
    ctx.textBaseline = 'top';
  }

  const info = $('#cardInfo');
  if (info) {
    info.textContent = '정사각형 800×800 카드 · 1600×1600 PNG · 제목 ' + titleText.length
      + '자 · 본문 ' + bodyText.length + '자 · 글자체 ' + ((CARD_FONTS[state.cardFont] || {}).label || '기본 글꼴');
  }
}

/* ---------------------------------------------- v4.7.0: 3줄 팩폭 요약 카드 */
const FACT_HEADER = '소소의 3줄 팩폭 요약';
const FACT_FOOTER = '직접 써 보고 남긴 솔직한 기록';
const FACT_DEFAULT_LABELS = ['솔직히 이건 흠', '이런 분은 사지 마세요', '내 지갑 재구매 의사'];
const FACT_PERCENT_RE = /(\d{1,3})\s*%/;

// v4.7.1: 3줄 카드의 머리말·맨 아래 문구도 화면에서 고친다. 비우면 그리지 않는다.
function factPhrase(selector, fallback) {
  const field = $(selector);
  if (!field) return String(fallback || '');
  return String(field.value || '').replace(/\s+/g, ' ').trim().slice(0, CARD_TOP_MAX);
}

function factCardTitle() {
  const typed = (($('#cardTitle') && $('#cardTitle').value) || '').trim();
  if (typed) return typed;
  const result = state.result || {};
  const fromImage = (result.card_image && result.card_image.title) || result.card_title || '';
  if (fromImage) return String(fromImage).trim();
  const keyword = ($('#keywordInput') && $('#keywordInput').value.trim()) || '';
  const fallback = simpleCardTitle(keyword) || simpleCardTitle((result.titles || [])[0] || '');
  return fallback || '오늘의 기록';
}

function factTextState() {
  const rows = [];
  for (let index = 1; index <= 3; index += 1) {
    const labelField = $('#factLabel' + index);
    const textField = $('#factText' + index);
    rows.push({
      label: ((labelField && labelField.value) || FACT_DEFAULT_LABELS[index - 1]).trim(),
      text: ((textField && textField.value) || '').trim(),
    });
  }
  return rows;
}

function drawFactCard() {
  const canvas = $('#factCanvas');
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext('2d');
  const preset = CARD_PRESETS[state.cardPreset] || CARD_PRESETS.cream;
  const W = CARD_SIZE;
  const H = CARD_SIZE;
  canvas.width = W * CARD_SCALE;
  canvas.height = H * CARD_SCALE;
  ctx.setTransform(CARD_SCALE, 0, 0, CARD_SCALE, 0, 0);

  fillCardBackground(ctx, preset, W, H);
  // 점 장식(로즈)은 서명 자리와 겹쳐서 이 카드에서는 뺀다.
  if (preset.decor !== 'dots') drawCardDecor(ctx, preset, W, H);
  drawCardFrame(ctx, preset, W, H);

  const family = cardFamily(preset);
  const weight = preset.weight || '700';
  const pad = 76;
  ctx.textBaseline = 'top';
  ctx.textAlign = 'left';

  // 머리말 — 화면에서 고칠 수 있고, 비우면 그리지 않는다. (v4.7.1)
  const headerText = factPhrase('#factTop', FACT_HEADER);
  if (headerText) {
    const headerFit = fitCardTop(ctx, headerText, W - pad * 2, Math.round(13 * smallTextScale()),
                                 '700', CARD_FONT);
    ctx.fillStyle = preset.accent;
    ctx.font = '700 ' + headerFit.size + 'px ' + CARD_FONT;
    ctx.fillText(headerFit.lines[0] || '', pad, 58);
    ctx.save();
    ctx.globalAlpha = 0.55;
    ctx.fillStyle = preset.accent;
    ctx.fillRect(pad, 84, 46, 3);
    ctx.restore();
  }

  // 제목 (제품 이름)
  const titleText = factCardTitle();
  const title = fitCanvasText(ctx, titleText, W - pad * 2, 1, 46, 28, weight, family, 1.16);
  let headBottom = 112;
  ctx.fillStyle = preset.ink;
  ctx.font = weight + ' ' + title.size + 'px ' + family;
  title.lines.forEach((line) => {
    ctx.fillText(line, pad, headBottom);
    headBottom += title.lineHeight;
  });

  // 세 줄 — 번호·이름·내용을 층으로 나누고 구분선으로 끊는다.
  const rows = factTextState();
  const signText = (($('#cardSign') && $('#cardSign').value.trim()) || '소소');
  const x = pad + 62;
  const maxW = W - x - pad;
  const numberFont = CARD_FONT_BASE;
  const regionTop = headBottom + 24;
  const regionBottom = H - 126;

  // 세 칸의 키를 먼저 재고, 남는 자리를 사이사이에 고르게 나눈다.
  const blocks = rows.map((row, index) => {
    const label = fitCanvasText(ctx, row.label, maxW, 1, 18, 13, '700', family);
    const percent = index === 2 ? row.text.match(FACT_PERCENT_RE) : null;
    let body = null;
    if (percent) {
      const rest = row.text.replace(FACT_PERCENT_RE, '').trim();
      body = rest ? fitCanvasText(ctx, rest, maxW - 150, 2, 20, 14, '400', family, 1.38) : null;
    } else if (row.text) {
      body = fitCanvasText(ctx, row.text, maxW, 2, 23, 16, '400', family, 1.42);
    }
    const bodyH = body ? body.lines.length * body.lineHeight : (row.text ? 0 : 22);
    return { row, index, label, percent, body, height: Math.max(label.size + 14 + bodyH, 74) };
  });
  const totalHeight = blocks.reduce((sum, block) => sum + block.height, 0);
  const gap = Math.max(16, (regionBottom - regionTop - totalHeight) / (blocks.length + 1));

  let cursor = regionTop + gap;
  blocks.forEach((block) => {
    const rowTop = cursor;

    ctx.save();
    ctx.globalAlpha = 0.18;
    ctx.fillStyle = preset.accent;
    ctx.beginPath();
    ctx.arc(pad + 19, rowTop + 21, 21, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    ctx.fillStyle = preset.accent;
    ctx.font = '700 15px ' + numberFont;
    ctx.textAlign = 'center';
    ctx.fillText('0' + (block.index + 1), pad + 19, rowTop + 12);
    ctx.textAlign = 'left';

    ctx.fillStyle = preset.accent;
    ctx.font = '700 ' + block.label.size + 'px ' + family;
    ctx.fillText(block.label.lines[0] || block.row.label, x, rowTop + 4);

    const textTop = rowTop + block.label.size + 16;
    if (block.percent) {
      ctx.save();
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'right';
      ctx.fillStyle = preset.accent;
      ctx.font = '700 56px ' + family;
      ctx.fillText(block.percent[1] + '%', W - pad, rowTop + 34);
      ctx.restore();
      if (block.body) {
        ctx.fillStyle = preset.sub;
        ctx.font = '400 ' + block.body.size + 'px ' + family;
        let ty = textTop + 6;
        block.body.lines.forEach((line) => {
          ctx.fillText(line, x, ty);
          ty += block.body.lineHeight;
        });
      }
    } else if (block.body) {
      ctx.fillStyle = preset.ink;
      ctx.font = '400 ' + block.body.size + 'px ' + family;
      let ty = textTop;
      block.body.lines.forEach((line) => {
        ctx.fillText(line, x, ty);
        ty += block.body.lineHeight;
      });
    } else {
      ctx.save();
      ctx.globalAlpha = 0.5;
      ctx.fillStyle = preset.sub;
      ctx.font = '400 17px ' + family;
      ctx.fillText('여기에 한 줄을 써 주세요', x, textTop);
      ctx.restore();
    }

    cursor += block.height + gap;
    if (block.index < 2) {
      const lineY = rowTop + block.height + gap / 2;
      ctx.save();
      ctx.globalAlpha = 0.18;
      ctx.strokeStyle = preset.accent;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pad, lineY);
      ctx.lineTo(W - pad, lineY);
      ctx.stroke();
      ctx.restore();
    }
  });

  // 발꼬리 — 서명
  ctx.save();
  ctx.globalAlpha = 0.22;
  ctx.strokeStyle = preset.accent;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(pad, H - 104);
  ctx.lineTo(W - pad, H - 104);
  ctx.stroke();
  ctx.restore();
  ctx.fillStyle = preset.sub;
  // 맨 아래 문구도 화면에서 고칠 수 있다. (v4.7.1)
  const footerText = factPhrase('#factFooter', FACT_FOOTER);
  if (footerText) {
    const footerFit = fitCardTop(ctx, footerText, W - pad * 2 - 90,
                                 Math.round(15 * smallTextScale()), '500', family);
    ctx.fillStyle = preset.sub;
    ctx.font = '500 ' + footerFit.size + 'px ' + family;
    ctx.fillText(footerFit.lines[0] || '', pad, H - 84);
  }
  ctx.textAlign = 'right';
  ctx.fillStyle = preset.accent;
  ctx.font = '700 17px ' + CARD_FONT;
  ctx.fillText(signText, W - pad, H - 86);
  ctx.textAlign = 'left';

  const info = $('#factInfo');
  if (info) {
    const fontLabel = (CARD_FONTS[state.cardFont] || {}).label || '기본 글꼴';
    info.textContent = '정사각형 800×800 카드 · 1600×1600 PNG · 글자체 ' + fontLabel
      + ' · ' + presetName(preset, state.cardPreset);
  }
}

function renderCardTitleOptions(titles) {
  const pick = $('#cardTitlePick');
  if (!pick) return;
  pick.innerHTML = '';
  pick.appendChild(el('option', { text: '직접 입력', attrs: { value: '' } }));
  (titles || []).forEach((title, index) => {
    pick.appendChild(el('option', { text: (index + 1) + '. ' + title, attrs: { value: String(index) } }));
  });
}

function cardExcerpt(text) {
  let body = String(text || '').replace(/\r/g, '');
  const cut = body.indexOf('[소소의 3줄 팩폭 요약]');
  if (cut >= 0) body = body.slice(0, cut);
  const paragraphs = body.split(/\n{2,}/)
    .map((para) => para.replace(/\n/g, ' ').trim())
    .filter((para) => para && !/^\[사진/.test(para));
  for (const para of paragraphs) {
    const sentences = para.match(/[^.!?。]+[.!?。]?/g) || [para];
    let picked = '';
    for (const sentence of sentences) {
      if (!sentence.trim()) continue;
      if ((picked + sentence).trim().length > 92) break;
      picked += sentence;
      if (picked.trim().length >= 26) break;
    }
    picked = (picked || para).trim();
    if (picked.length > CARD_BODY_MAX) picked = picked.slice(0, CARD_BODY_MAX - 1).trimEnd() + '…';
    if (picked.length >= 10) return picked;
  }
  return '';
}

function simpleCardTitle(value) {
  // v4.5.1: 카드 제목에는 제품(대상) 이름만 넣는다. 부제·후기·용량 같은 군더더기는 걷어 낸다.
  let text = String(value || '').replace(/\s+/g, ' ').trim();
  if (!text) return '';
  text = text.split(/[,|/·:;!?\n]|–|—| - |\(/)[0];
  const words = text.split(' ').map((word) => word.replace(/^[.!?~]+|[.!?~]+$/g, ''))
    .filter((word) => word && !CARD_NOISE_WORDS.has(word) && !CARD_UNIT_RE.test(word));
  if (!words.length || words.length > 3) return '';
  return words.join(' ').slice(0, 24);
}

function setPreset(preset) {
  if (!CARD_PRESETS[preset]) return;
  state.cardPreset = preset;
  $$('#presetRow .preset').forEach((node) => {
    const on = node.dataset.preset === preset;
    node.classList.toggle('active', on);
    node.setAttribute('aria-checked', on ? 'true' : 'false');
  });
  // v4.7.1: 상단 문구를 아직 고치지 않았으면 새 디자인의 기본 문구로 따라간다.
  if (!state.cardTopTouched) {
    const field = cardTopField();
    if (field) field.value = cardTopDefault(CARD_PRESETS[preset]);
    markCardTopChips();
  }
}

function fillCardFromResult(result) {
  if (!result) return;
  const titles = result.titles || [];
  const titlePick = $('#cardTitlePick');
  renderCardTitleOptions(titles);
  if (titlePick) titlePick.value = titles.length ? '0' : '';
  const sourceTitle = ($('#sourceTitle').textContent || '').trim();
  const fallback = sourceTitle && sourceTitle !== '-' ? sourceTitle : '';
  const keyword = ($('#keywordInput') && $('#keywordInput').value.trim()) || '';
  const picked = titles[0] || fallback;
  // 제품 이름만 카드 제목에 넣고, 아니면 고른 제목을 그대로 쓴다.
  const image = result.card_image || {};
  const imageTitle = String(result.card_title || image.title || '').trim();
  const imageLines = Array.isArray(image.lines) ? image.lines.filter(Boolean) : [];
  $('#cardTitle').value = (imageTitle
    || simpleCardTitle(keyword) || simpleCardTitle(picked) || picked).slice(0, CARD_TITLE_MAX);
  $('#cardBody').value = (imageLines.length ? imageLines.join(' ')
    : cardExcerpt($('#bodyText').value || result.body || '')).slice(0, CARD_BODY_MAX);
  drawCard();
}

function cardDraftPayload() {
  const result = state.result || {};
  const titles = result.titles || [];
  const body = (($('#bodyText') && $('#bodyText').value) || result.body || '').trim();
  const title = (titles[0] || ($('#cardTitle') && $('#cardTitle').value) || '').trim();
  return {
    title,
    body,
    tags: result.tags || [],
    keyword: ($('#keywordInput') && $('#keywordInput').value.trim()) || '',
  };
}

function applyCard(card) {
  if (!card) return;
  if (card.title) $('#cardTitle').value = String(card.title).slice(0, CARD_TITLE_MAX);
  if (card.body) $('#cardBody').value = String(card.body).slice(0, CARD_BODY_MAX);
  // v4.7.2: 원고에서 받은 본문 아래 문구도 화면 칸에 채워 바로 고칠 수 있게 한다.
  putCardQuote(card.quote || '', { quiet: true });
  if (card.preset && CARD_PRESETS[card.preset]) setPreset(card.preset);
  const why = $('#cardWhy');
  if (why) {
    why.textContent = card.reason ? '고른 이유: ' + card.reason : '';
    why.classList.toggle('hidden', !card.reason);
  }
  drawCard();
  saveDraftLocal();
}

async function fillCardFromDraft(options) {
  const opts = options || {};
  const draft = cardDraftPayload();
  if (!draft.body && !draft.title) return null;
  if (!opts.quiet) busy(true, '원고를 읽고 카드 글자와 디자인을 고르는 중이에요');
  try {
    const data = await api('/api/card/from-draft', { method: 'POST', body: draft });
    applyCard(data.card);
    if (!opts.quiet && data.message) toast(data.message);
    return data;
  } catch (err) {
    if (!opts.quiet) toast(err.message, 'warn');
    return null;
  } finally {
    if (!opts.quiet) busy(false);
  }
}

['#cardTitle', '#cardBody', '#cardSign'].forEach((selector) => {
  const field = $(selector);
  if (field) field.addEventListener('input', () => { drawCard(); saveDraftLocal(); });
});

// v4.7.1: 카드 상단 문구 — 직접 쓰면 그 글자를 그대로 쓰고, 칩을 누르면 한 번에 바뀐다.
const cardTopInput = cardTopField();
if (cardTopInput) {
  cardTopInput.addEventListener('input', () => {
    state.cardTopTouched = true;
    markCardTopChips();
    drawCard();
    saveDraftLocal();
  });
}

$$('#cardTopChips .top-chip').forEach((chip) => {
  chip.addEventListener('click', () => {
    const value = chip.dataset.top || '';
    if (value === CARD_TOP_CHIP_DEFAULT) {
      const preset = CARD_PRESETS[state.cardPreset] || CARD_PRESETS.cream;
      setCardTop(cardTopDefault(preset), { touched: false });
    } else if (value === CARD_TOP_CHIP_NONE) {
      setCardTop('', { touched: true });
    } else {
      setCardTop(value, { touched: true });
    }
  });
});

['#factTop', '#factFooter'].forEach((selector) => {
  const field = $(selector);
  if (field) field.addEventListener('input', () => { drawFactCard(); saveDraftLocal(); });
});

// v4.7.2: 카드 본문 아래 문구 — 직접 쓰면 그 글자를 그대로 쓰고, 칩을 누르면 한 번에 바뀐다.
const cardQuoteInput = cardQuoteField();
if (cardQuoteInput) {
  cardQuoteInput.addEventListener('input', () => {
    state.cardQuote = cardQuoteText();
    markCardQuoteChips();
    drawCard();
    saveDraftLocal();
  });
}

$$('#cardQuoteChips .quote-chip').forEach((chip) => {
  chip.addEventListener('click', () => {
    const value = chip.dataset.quote || '';
    putCardQuote(value === CARD_QUOTE_CHIP_NONE ? '' : value);
  });
});

$('#cardTitlePick').addEventListener('change', (ev) => {
  const index = ev.target.value;
  const titles = (state.result && state.result.titles) || [];
  if (index === '' || !titles[Number(index)]) return;
  const picked = String(titles[Number(index)]);
  $('#cardTitle').value = (simpleCardTitle(picked) || picked).slice(0, CARD_TITLE_MAX);
  drawCard();
});

$$('#presetRow .preset').forEach((button) => {
  button.addEventListener('click', () => {
    setPreset(button.dataset.preset || 'cream');
    drawCard();
    drawFactCard();
    saveDraftLocal();
  });
});

// v4.7.0: 글자체 고르기 — 일반 카드와 3줄 팩폭 카드에 함께 적용된다.
$$('#fontRow .font-choice').forEach((button) => {
  button.addEventListener('click', () => {
    setCardFont(button.dataset.font || 'system');
  });
});

['#factLabel1', '#factLabel2', '#factLabel3', '#factText1', '#factText2', '#factText3']
  .forEach((selector) => {
    const field = $(selector);
    if (field) field.addEventListener('input', () => { drawFactCard(); saveDraftLocal(); });
  });

function applyFacts(facts) {
  if (!facts) return;
  (facts.items || []).forEach((item, index) => {
    if (index > 2 || !item) return;
    const labelField = $('#factLabel' + (index + 1));
    const textField = $('#factText' + (index + 1));
    if (labelField && item.label) labelField.value = String(item.label).slice(0, 24);
    if (textField) textField.value = String(item.text || '').slice(0, 46);
  });
  drawFactCard();
  saveDraftLocal();
}

async function fillFactFromDraft(options) {
  const opts = options || {};
  const body = (($('#bodyText') && $('#bodyText').value) || '').trim();
  if (!body) {
    if (!opts.quiet) toast('먼저 원고를 만들어 주세요.', 'warn');
    return null;
  }
  if (!opts.quiet) busy(true, '원고에서 팩폭 요약 3줄을 찾는 중이에요');
  try {
    const data = await api('/api/card/facts', {
      method: 'POST',
      body: { body, title: factCardTitle() },
    });
    applyFacts(data.facts);
    if (!opts.quiet && data.facts && data.facts.message) toast(data.facts.message);
    return data.facts;
  } catch (err) {
    if (!opts.quiet) toast(err.message, 'warn');
    return null;
  } finally {
    if (!opts.quiet) busy(false);
  }
}

$('#btnFactFill').addEventListener('click', () => { fillFactFromDraft(); });

$('#btnCardFill').addEventListener('click', async () => {
  if (!state.result && !($('#bodyText').value || '').trim()) {
    toast('먼저 원고를 만들어 주세요.', 'warn');
    return;
  }
  const data = await fillCardFromDraft();
  if (!data) fillCardFromResult(state.result);
});

function canvasBlob(canvas) {
  return new Promise((resolve, reject) => {
    if (!canvas) { reject(new Error('이미지를 만들지 못했어요.')); return; }
    if (canvas.toBlob) {
      canvas.toBlob((blob) => {
        if (blob) resolve(blob);
        else reject(new Error('이미지를 만들지 못했어요.'));
      }, 'image/png');
      return;
    }
    try {
      const dataUrl = canvas.toDataURL('image/png');
      const binary = atob(dataUrl.split(',')[1] || '');
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
      resolve(new Blob([bytes], { type: 'image/png' }));
    } catch (err) {
      reject(err);
    }
  });
}

function cardBlob() {
  return canvasBlob($('#cardCanvas'));
}

function factBlob() {
  return canvasBlob($('#factCanvas'));
}

function cardFileName(prefix) {
  const now = new Date();
  const pad = (value) => String(value).padStart(2, '0');
  return (prefix || '소소-카드-') + now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate())
    + '-' + pad(now.getHours()) + pad(now.getMinutes()) + '.png';
}

function downloadBlob(blob, fileName) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName || cardFileName();
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

$('#btnFactDownload').addEventListener('click', async () => {
  try {
    const blob = await factBlob();
    downloadBlob(blob, cardFileName('소소-팩폭카드-'));
    toast('3줄 팩폭 요약 카드를 PNG로 저장했어요.');
  } catch (err) {
    toast('이미지를 저장하지 못했어요. 잠시 뒤 다시 눌러 주세요.', 'warn');
  }
});

$('#btnFactCopy').addEventListener('click', async () => {
  try {
    const blob = await factBlob();
    if (!navigator.clipboard || typeof window.ClipboardItem === 'undefined') {
      throw new Error('clipboard image not supported');
    }
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
    toast('3줄 팩폭 요약 카드를 클립보드에 복사했어요.');
  } catch (err) {
    try {
      const blob = await factBlob();
      downloadBlob(blob, cardFileName('소소-팩폭카드-'));
      toast('클립보드 복사가 안 돼서 PNG로 저장했어요.', 'warn');
    } catch (err2) {
      toast('이미지를 저장하지 못했어요. 잠시 뒤 다시 눌러 주세요.', 'warn');
    }
  }
});

$('#btnCardDownload').addEventListener('click', async () => {
  try {
    const blob = await cardBlob();
    downloadBlob(blob);
    toast('카드 이미지를 PNG로 저장했어요.');
  } catch (err) {
    toast('이미지를 저장하지 못했어요. 잠시 뒤 다시 눌러 주세요.', 'warn');
  }
});

$('#btnCardCopy').addEventListener('click', async () => {
  try {
    const blob = await cardBlob();
    if (!navigator.clipboard || typeof window.ClipboardItem === 'undefined') {
      throw new Error('clipboard image not supported');
    }
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
    toast('카드 이미지를 클립보드에 복사했어요. 블로그 편집기에 붙여넣으세요.');
  } catch (err) {
    try {
      const blob = await cardBlob();
      downloadBlob(blob);
      toast('이 브라우저는 이미지 복사를 지원하지 않아 PNG로 저장했어요.', 'warn');
    } catch (inner) {
      toast('복사하지 못했어요. [이미지로 저장(PNG)]을 눌러 주세요.', 'warn');
    }
  }
});

$('#btnGoCard').addEventListener('click', () => {
  if (state.result) fillCardFromResult(state.result);
  goTo('sec-card');
  toast('이 원고로 카드를 채웠어요. 글자를 고치면 바로 다시 그려져요.');
});

if ($('#btnDraftToCard')) {
  $('#btnDraftToCard').addEventListener('click', async () => {
    if (!state.result) { toast('먼저 원고를 만들어 주세요.', 'warn'); return; }
    const card = await fillCardFromDraft();
    if (!card) fillCardFromResult(state.result);
    await suggestImages({});
    goTo('sec-card');
    setTimeout(() => $('#cardCanvas').scrollIntoView({ behavior: 'smooth', block: 'center' }), 300);
  });
}

/* =========================================================== 글에 맞는 사진 (v4.1) */
const IMG_KEYWORD_FIELDS = ['#imgKeyword1', '#imgKeyword2', '#imgKeyword3'];

function imageStamp() {
  const now = new Date();
  const pad = (value) => String(value).padStart(2, '0');
  return now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate())
    + '-' + pad(now.getHours()) + pad(now.getMinutes());
}

function imageKeywords() {
  return IMG_KEYWORD_FIELDS
    .map((id) => ($(id) ? $(id).value.trim() : ''))
    .filter(Boolean);
}

function setImageKeywords(list) {
  IMG_KEYWORD_FIELDS.forEach((id, index) => {
    const field = $(id);
    if (field) field.value = (list || [])[index] || '';
  });
}

function articleForImages() {
  const titles = (state.result && state.result.titles) || [];
  const sourceTitle = ($('#sourceTitle') && $('#sourceTitle').textContent.trim()) || '';
  const cardTitle = ($('#cardTitle') && $('#cardTitle').value.trim()) || '';
  const resultBody = ($('#bodyText') && $('#bodyText').value) || '';
  const memo = ($('#memoInput') && $('#memoInput').value.trim()) || '';
  const material = (($('#sourceText') && $('#sourceText').value) || '').slice(0, 2000).trim();
  return {
    title: titles[0] || cardTitle || (sourceTitle && sourceTitle !== '-' ? sourceTitle : ''),
    body: (resultBody || [memo, material].filter(Boolean).join('\n\n')).slice(0, 6000),
    tags: (state.result && state.result.tags) || [],
    keyword: ($('#keywordInput') && $('#keywordInput').value.trim()) || '',
    type: selectedType(),
  };
}

function imageExtension(item) {
  const url = String(item.download_url || '').split('?')[0];
  const match = url.match(/\.([A-Za-z0-9]{2,4})$/);
  const ext = match ? match[1].toLowerCase() : 'jpg';
  return ['jpg', 'jpeg', 'png', 'webp'].includes(ext) ? ext : 'jpg';
}

function downloadUrl(url, name) {
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.rel = 'noopener';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

function downloadBlobAs(blob, name) {
  const url = URL.createObjectURL(blob);
  downloadUrl(url, name);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

function saveFreeImage(item, index) {
  if (item.source === 'ai' && item.data_url) {
    fetch(item.data_url)
      .then((response) => response.blob())
      .then((blob) => {
        downloadBlobAs(blob, '소소-AI사진-' + imageStamp() + '.png');
        toast('AI 사진을 내려받아요. 브라우저 내려받기 폴더를 확인해 주세요.');
      })
      .catch(() => toast('사진을 저장하지 못했어요. 다시 한 번 눌러 주세요.', 'warn'));
    return;
  }
  // 내려받기 프록시는 영문 이름만 쓴다. (브라우저가 한글 파일 이름을 떨어뜨리는 경우가 있어요)
  const name = 'soso-image-' + imageStamp() + '-' + (index + 1) + '.' + imageExtension(item);
  downloadUrl('/api/free-images/download?url=' + encodeURIComponent(item.download_url)
    + '&name=' + encodeURIComponent(name), name);
  toast('사진을 내려받아요. 브라우저 내려받기 폴더를 확인해 주세요.');
}

function imageWhereText(item, index, plan) {
  if (item.placement) return item.placement;
  const note = (plan || [])[item.query_index] || {};
  if (note.placement) return note.placement;
  if (item.source === 'ai') return '글 첫머리나 마무리에 대표 사진으로 어울려요.';
  return '본문 흐름에 맞춰 넣어 보세요.';
}

function shortImageName(title) {
  let name = String(title || '').replace(/^File:/, '').replace(/\.[A-Za-z0-9]{2,5}$/, '');
  name = name.replace(/_/g, ' ').replace(/\s+/g, ' ').trim();
  return name.length > 64 ? name.slice(0, 63).trimEnd() + '…' : name;
}

function imageCard(item, index, plan) {
  const license = item.license || {};
  const badgeKind = license.badge === 'ai' ? 'ai' : (license.badge === 'free' ? 'free' : 'attr');
  const thumb = item.thumb_url || item.data_url || '';
  const title = item.title || (item.source === 'ai' ? 'AI가 만든 사진' : '사진');
  const scene = String(item.scene || '').trim();
  const fileLabel = shortImageName(title);
  const heading = scene || fileLabel;
  const credit = item.source === 'ai'
    ? 'AI 생성 · ' + (item.model || '제미나이')
    : '사진: ' + (item.author || '작성자 미상') + (license.name ? ' · ' + license.name : '');

  const actions = el('div', { className: 'img-actions2' }, [
    el('button', {
      className: 'btn tiny primary',
      text: item.source === 'ai' ? '이미지로 저장(PNG)' : '이미지로 저장',
      attrs: { title: '내 컴퓨터로 내려받기' },
      on: { click: () => saveFreeImage(item, index) },
    }),
  ]);
  if (item.page_url) {
    actions.appendChild(el('a', {
      className: 'btn tiny ghost',
      text: '출처 보기',
      attrs: { href: item.page_url, target: '_blank', rel: 'noreferrer' },
    }));
  }

  return el('figure', { className: 'img-card' }, [
    el('div', { className: 'img-thumb' }, [
      el('img', { attrs: { src: thumb, alt: title, loading: 'lazy', referrerpolicy: 'no-referrer' } }),
      el('span', { className: 'img-src', text: item.source_label || '무료 사진' }),
    ]),
    el('div', { className: 'img-body' }, [
      el('span', { className: 'img-badge ' + badgeKind, text: license.label || '상업적 이용 가능' }),
      el('b', { className: 'img-title', text: heading, attrs: { title: title } }),
      scene && fileLabel !== scene ? el('span', { className: 'img-file', text: fileLabel }) : null,
      el('p', { className: 'img-where', text: imageWhereText(item, index, plan) }),
      el('span', { className: 'img-credit', text: credit }),
      actions,
    ]),
  ]);
}

function renderImages(items, plan) {
  const box = $('#imgGallery');
  if (!box) return;
  const list = items || [];
  state.images.items = list;
  box.innerHTML = '';
  if (!list.length) {
    box.appendChild(el('p', {
      className: 'empty',
      text: '아직 사진이 없어요. [글에 맞는 사진 3장 추천받기] 를 누르면 글에 어울리는 사진을 세 장 골라 드려요.',
    }));
    return;
  }
  list.forEach((item, index) => box.appendChild(imageCard(item, index, plan || state.images.plan)));
}

function renderImagePlan(plan) {
  const box = $('#imgPlan');
  if (!box) return;
  box.innerHTML = '';
  (plan || []).forEach((item, index) => {
    const label = item.scene || item.query_ko || item.query;
    const parts = [];
    if (item.placement) parts.push(item.placement);
    if (item.query && item.query !== item.query_ko && item.query !== label) {
      parts.push('찾을 말: ' + item.query);
    }
    box.appendChild(el('div', {}, [
      el('b', { text: (index + 1) + '. ' + label }),
      el('span', { text: parts.length ? ' · ' + parts.join(' · ') : '' }),
    ]));
  });
}

function applyImageSuggest(data, options) {
  const opts = options || {};
  state.images.plan = data.plan || [];
  setImageKeywords((data.keywords || []).filter((word) => word && word !== 'ai'));
  renderImagePlan(state.images.plan);
  renderImages(data.images || []);
  const status = $('#imgStatus');
  if (status) status.textContent = data.message || '';
  if (data.sources) {
    const labels = { commons: '커먼즈', pexels: '펙셀스', pixabay: '픽사베이', ai: 'AI' };
    const counts = {};
    (data.images || []).forEach((item) => {
      counts[item.source] = (counts[item.source] || 0) + 1;
    });
    const bits = Object.entries(counts).map(([source, count]) => (labels[source] || source) + ' ' + count + '장');
    if (bits.length && status) status.textContent = (data.message || '') + ' (' + bits.join(', ') + ')';
  }
  if (data.notices && data.notices.length) toast(data.notices[0], 'warn');
  if (data.ai && data.ai.error && opts.ai) toast(data.ai.error, 'warn');
  const goButton = $('#btnGoImages');
  const count = (data.images || []).length;
  if (goButton && count) goButton.textContent = '글에 맞는 사진 ' + count + '장 보기';
  if (opts.auto && count) {
    toast('원고에 어울리는 사진 ' + count + '장을 골랐어요. 3번 칸에서 보세요.');
  }
  saveDraftLocal();
}

async function suggestImages(options) {
  const opts = options || {};
  const article = articleForImages();
  if (!article.title && !article.body) {
    toast('먼저 원고를 쓰거나 글 제목을 넣어 주세요.', 'warn');
    return;
  }
  const status = $('#imgStatus');
  if (status) {
    status.textContent = opts.ai
      ? '원고를 읽고 AI 사진과 무료 사진을 함께 준비하는 중이에요...'
      : '글에 맞는 사진을 고르는 중이에요...';
  }
  if (!opts.auto) busy(true, opts.ai ? 'AI 사진을 그리고 있어요. 30초쯤 걸려요' : '글에 어울리는 사진을 고르는 중이에요');
  try {
    const data = await api('/api/free-images/suggest', {
      method: 'POST',
      body: Object.assign({ count: 3, ai: !!opts.ai }, article),
    });
    applyImageSuggest(data, opts);
    return data;
  } catch (err) {
    if (status) status.textContent = err.message;
    toast(err.message, 'warn');
    return null;
  } finally {
    if (!opts.auto) busy(false);
  }
}

async function searchImages() {
  const keywords = imageKeywords();
  if (!keywords.length) { toast('찾을 말을 하나 이상 넣어 주세요.', 'warn'); return; }
  busy(true, '무료 사진을 찾는 중이에요');
  const status = $('#imgStatus');
  if (status) status.textContent = '사진을 찾는 중이에요...';
  try {
    const data = await api('/api/free-images/search', {
      method: 'POST',
      body: { keywords, limit: 12, type: selectedType() },
    });
    state.images.plan = (data.queries || []).map((item) => ({
      query: item.query, query_ko: item.query_ko, scene: item.scene, placement: item.placement,
    }));
    renderImagePlan(state.images.plan);
    renderImages(data.images || []);
    if (status) status.textContent = data.message || '';
    if (data.notices && data.notices.length) toast(data.notices[0], 'warn');
    saveDraftLocal();
  } catch (err) {
    if (status) status.textContent = err.message;
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
}

async function makeAiImage() {
  const article = articleForImages();
  const plan = state.images.plan || [];
  const scene = (plan[0] && (plan[0].scene || plan[0].query_ko || plan[0].query)) || article.title;
  if (!scene && !article.title) {
    toast('먼저 원고를 쓰거나 글 제목을 넣어 주세요.', 'warn');
    return;
  }
  busy(true, 'AI가 사진을 만드는 중이에요. 20초쯤 걸려요');
  const status = $('#imgStatus');
  if (status) status.textContent = 'AI가 사진을 만드는 중이에요...';
  try {
    const data = await api('/api/free-images/ai', {
      method: 'POST',
      body: { scene, title: article.title, placement: (plan[0] && plan[0].placement) || '' },
    });
    const items = [data.image].concat((state.images.items || []).filter((item) => item.source !== 'ai'));
    renderImages(items, state.images.plan);
    if (status) status.textContent = data.message || 'AI 사진을 만들었어요.';
    toast('AI 사진을 한 장 만들었어요. 마음에 들면 [이미지로 저장]을 누르세요.');
  } catch (err) {
    toast(err.message + ' 무료 사진으로 대신 골라 드릴게요.', 'warn');
    if (status) status.textContent = err.message;
    if (!(state.images.items || []).length) {
      const filled = await suggestImages({ auto: true });
      if (filled && (filled.images || []).length && status) {
        status.textContent = 'AI 사진 대신 무료 사진 ' + filled.images.length + '장을 골랐어요.';
      }
    }
  } finally {
    busy(false);
  }
}

if ($('#btnSuggestImages')) {
  $('#btnSuggestImages').addEventListener('click', () => suggestImages());
}
if ($('#btnSuggestImagesAi')) {
  $('#btnSuggestImagesAi').addEventListener('click', () => suggestImages({ ai: true }));
}
if ($('#btnSearchImages')) {
  $('#btnSearchImages').addEventListener('click', searchImages);
}
if ($('#btnAiImage')) {
  $('#btnAiImage').addEventListener('click', makeAiImage);
}
IMG_KEYWORD_FIELDS.forEach((id) => {
  const field = $(id);
  if (!field) return;
  field.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') searchImages(); });
  field.addEventListener('input', saveDraftLocal);
});
if ($('#btnGoImages')) {
  $('#btnGoImages').addEventListener('click', async () => {
    goTo('sec-card');
    if (!(state.images.items || []).length) await suggestImages({ auto: true });
    setTimeout(() => $('#imgCard').scrollIntoView({ behavior: 'smooth', block: 'start' }), 220);
  });
}

/* =========================================================== 보관함 */
function renderPosts(stats) {
  const list = $('#railList');
  if (!list) return;
  list.innerHTML = '';
  const posts = state.posts || [];
  const count = stats ? stats.total : posts.length;
  $('#railCount').textContent = count;
  $('#railCountTop').textContent = count;

  const filtered = state.libFilter === 'all'
    ? posts : posts.filter((post) => post.kind === state.libFilter);
  if (!filtered.length) {
    list.appendChild(el('p', {
      className: 'empty',
      text: posts.length ? '이 종류로 저장한 글이 없어요.' : '저장한 원고와 글감이 여기 쌓여요. 위에서 [보관함에 저장]을 누르면 여기로 와요.',
    }));
    return;
  }
  filtered.forEach((post) => {
    const item = el('div', { className: 'lib-item', on: { click: () => openPost(post.id) } }, [
      el('div', { className: 't', text: post.title }),
      el('div', { className: 'm' }, [
        el('span', { className: 'kind' + (post.kind === '원고' ? ' draft' : ''), text: post.kind }),
        el('span', { text: shortDate(post.updated_at || post.created_at) }),
        el('span', { text: (post.chars || 0).toLocaleString('ko-KR') + '자' }),
        el('span', {
          className: 'del',
          text: '삭제',
          attrs: { title: '보관함에서 지우기' },
          on: {
            click: (ev) => {
              ev.stopPropagation();
              deletePost(post.id, post.title);
            },
          },
        }),
      ]),
    ]);
    list.appendChild(item);
  });
}

$$('#libFilter button').forEach((button) => {
  button.addEventListener('click', () => {
    state.libFilter = button.dataset.filter || 'all';
    $$('#libFilter button').forEach((node) => node.classList.toggle('active', node === button));
    renderPosts();
  });
});

async function loadPosts() {
  try {
    const data = await api('/api/posts');
    state.posts = data.posts || [];
    renderPosts(data.stats);
  } catch (err) {
    toast(err.message, 'warn');
  }
}

async function deletePost(id, title) {
  if (!window.confirm('보관함에서 지울까요?\n\n' + (title || ''))) return;
  try {
    await api('/api/posts/' + id, { method: 'DELETE' });
    await loadPosts();
    toast('지웠어요.');
  } catch (err) {
    toast(err.message, 'warn');
  }
}

async function openPost(id) {
  busy(true, '글을 불러오는 중이에요');
  try {
    const post = await api('/api/posts/' + id);
    if (post.kind === '원고') {
      state.result = {
        titles: post.titles || (post.title ? [post.title] : []),
        body: post.body || '',
        factcheck: post.factcheck || [],
        tags: post.tags || [],
        card_title: post.card_title || '',
        card_body: post.card_body || '',
        internal_links: [],
      };
      renderResult(state.result);
      fillCardFromResult(state.result);
      state.genStatus = '보관함에서 연 원고 · 본문 '
        + (post.body || '').length.toLocaleString('ko-KR') + '자';
      $('#genStatus').textContent = state.genStatus;
    } else {
      state.result = null;
      state.genStatus = '';
      $('#resultBox').classList.add('hidden');
    }
    const source = post.source || {};
    if (source.text || source.title) {
      applySource({
        title: source.title || '',
        description: source.description || '',
        text: source.text || '',
        prices: source.prices || [],
        specs: source.specs || [],
        url: source.url || '',
        final_url: source.url || '',
      });
    }
    if (post.summary && Object.keys(post.summary).length) {
      state.summary = post.summary;
      renderSummary(post.summary);
    }
    $('#memoInput').value = post.memo || '';
    $('#keywordInput').value = '';
    state.photos = [];
    renderPhotos();
    state.resultPostId = post.kind === '원고' ? post.id : null;
    state.materialPostId = post.kind === '글감' ? post.id : null;
    const radio = $('input[name="postType"][value="' + (post.type || 'review') + '"]');
    if (radio) radio.checked = true;
    if (post.options) {
      $('#optFact').checked = post.options.factline !== false;
      $('#optChem').checked = !!post.options.chem_view;
    }
    goTo('sec-write');
    renderImages([], []);
    renderImagePlan([]);
    setImageKeywords([]);
    if ($('#imgStatus')) $('#imgStatus').textContent = '원고를 열었어요. [글에 맞는 사진 3장 추천받기] 로 다시 골라 보세요.';
    toast('보관함에서 열었어요.');
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
}

/* =========================================================== 글감 수집 */
async function loadSources() {
  try {
    const data = await api('/api/sources');
    state.sources = data.sources || [];
    renderSources();
  } catch (err) {
    toast(err.message, 'warn');
  }
}

function renderSources() {
  const list = $('#sourceList');
  if (!list) return;
  list.innerHTML = '';
  if (!state.sources.length) {
    list.appendChild(el('p', { className: 'empty', text: '소스가 없어요. 아래에서 추가해 주세요.' }));
    return;
  }
  state.sources.forEach((source) => {
    const isPub = source.type === 'pubdata';
    list.appendChild(el('div', { className: 'source-item' }, [
      el('span', { className: 'kind pill ' + (isPub ? 'on-soft' : ''), text: isPub ? '공공데이터' : 'RSS' }),
      el('div', { className: 'info' }, [
        el('b', { text: source.name || '이름 없는 소스' }),
        el('span', { text: source.url, attrs: { title: source.url } }),
      ]),
      el('button', {
        className: 'btn tiny primary',
        text: '불러오기',
        on: { click: () => fetchFeed(source) },
      }),
      el('button', {
        className: 'btn tiny ghost danger',
        text: '삭제',
        on: { click: () => removeSource(source) },
      }),
    ]));
  });
}

async function fetchFeed(source) {
  busy(true, '글감을 가져오는 중이에요');
  try {
    const data = await api('/api/feeds/fetch', {
      method: 'POST',
      body: { id: source.id, url: source.url, type: source.type, name: source.name },
    });
    renderFeed(data.feed);
    toast(data.message || '글감을 가져왔어요.');
  } catch (err) {
    toast(err.message, 'warn');
    $('#feedList').innerHTML = '';
    $('#feedList').appendChild(el('p', { className: 'empty', text: err.message }));
    $('#feedTitle').textContent = source.name || '가져온 글감';
  } finally {
    busy(false);
  }
}

function renderFeed(feed) {
  $('#feedTitle').textContent = feed.name || '가져온 글감';
  $('#feedMeta').textContent = (feed.count || 0) + '개 · ' + (feed.fetched_at || '');
  const list = $('#feedList');
  list.innerHTML = '';
  if (!(feed.items || []).length) {
    list.appendChild(el('p', { className: 'empty', text: '가져온 항목이 없어요.' }));
    return;
  }
  feed.items.forEach((item) => {
    const actions = el('div', { className: 'acts' }, [
      el('button', {
        className: 'btn tiny primary',
        text: '글감으로',
        on: {
          click: () => {
            applySource({
              title: item.title || '',
              description: item.description || '',
              text: [item.title, item.date, item.description, item.link].filter(Boolean).join('\n'),
              prices: [],
              specs: [],
              url: item.link || '',
              final_url: item.link || '',
            });
            goTo('sec-material');
            toast('글감으로 담았어요. 2번 칸에서 내 메모를 더해 주세요.');
          },
        },
      }),
      el('button', {
        className: 'btn tiny ghost',
        text: '복사',
        on: { click: () => copyText((item.title || '') + '\n' + (item.link || ''), '글감을') },
      }),
    ]);
    list.appendChild(el('div', { className: 'feed-item' }, [
      el('div', { className: 'txt' }, [
        el('b', { text: item.title || '(제목 없음)' }),
        item.description ? el('p', { text: item.description }) : null,
        el('div', { className: 'meta', text: [item.source, item.date].filter(Boolean).join(' · ') }),
      ]),
      actions,
    ]));
  });
}

async function removeSource(source) {
  if (!window.confirm('이 소스를 목록에서 지울까요?\n\n' + (source.name || source.url))) return;
  try {
    const data = await api('/api/sources', { method: 'POST', body: { action: 'delete', id: source.id } });
    state.sources = data.sources || [];
    renderSources();
    toast('지웠어요.');
  } catch (err) {
    toast(err.message, 'warn');
  }
}

$('#btnAddSource').addEventListener('click', async () => {
  const url = $('#newSourceUrl').value.trim();
  if (!url) { toast('주소를 넣어 주세요.', 'warn'); return; }
  try {
    const data = await api('/api/sources', {
      method: 'POST',
      body: {
        action: 'add',
        name: $('#newSourceName').value.trim(),
        type: $('#newSourceType').value,
        url,
      },
    });
    state.sources = data.sources || [];
    renderSources();
    $('#newSourceUrl').value = '';
    $('#newSourceName').value = '';
    toast('소스를 추가했어요.');
  } catch (err) {
    toast(err.message, 'warn');
  }
});

$('#btnResetSources').addEventListener('click', async () => {
  if (!window.confirm('소스 목록을 기본값으로 되돌릴까요?')) return;
  try {
    const data = await api('/api/sources', { method: 'POST', body: { action: 'reset' } });
    state.sources = data.sources || [];
    renderSources();
    toast('기본값으로 되돌렸어요.');
  } catch (err) {
    toast(err.message, 'warn');
  }
});

/* =========================================================== 키워드 */
$('#btnAnalyze').addEventListener('click', analyzeKeywords);
$('#kwInput').addEventListener('keydown', (ev) => { if (ev.key === 'Enter') analyzeKeywords(); });

async function analyzeKeywords() {
  const query = $('#kwInput').value.trim();
  if (!query) { toast('키워드를 넣어 주세요.', 'warn'); $('#kwInput').focus(); return; }
  const button = $('#btnAnalyze');
  button.disabled = true;
  busy(true, '검색량과 문서수를 비교하는 중이에요');
  $('#kwStatus').textContent = '';
  try {
    const data = await api('/api/keywords/board', { method: 'POST', body: { query } });
    state.kw = data;
    renderKwSummary(data);
    renderKwTable(data);
    renderKwPicks(data);
    renderKwTitles(data);
    renderBench(data.blog);
    const warnings = (data.warnings || []).filter(Boolean);
    $('#kwStatus').textContent = warnings.length ? warnings.join(' / ')
      : '분석 완료 · ' + new Date().toLocaleTimeString('ko-KR');
    if (!(data.rows || []).length) {
      toast('검색량을 불러오지 못했어요. 설정의 네이버 키를 확인해 주세요.', 'warn');
    } else {
      toast(data.message || '키워드를 비교했어요.');
    }
  } catch (err) {
    toast(err.message, 'warn');
    $('#kwStatus').textContent = err.message;
  } finally {
    button.disabled = false;
    busy(false);
  }
}

function renderKwSummary(data) {
  const box = $('#kwSummary');
  if (!box) return;
  box.innerHTML = '';
  const rows = data.rows || [];
  if (!rows.length) return;
  const main = rows.find((row) => row.keyword.toLowerCase() === (data.query || '').toLowerCase()) || rows[0];
  const stats = [
    { k: '월간 검색량', v: (main.total || 0).toLocaleString('ko-KR'),
      s: 'PC ' + (main.pc || 0).toLocaleString('ko-KR') + ' · 모바일 ' + (main.mobile || 0).toLocaleString('ko-KR') },
    { k: '네이버 문서수', v: main.docs ? main.docs.toLocaleString('ko-KR') : '-',
      s: main.docs ? main.grade_text : '검색 키가 있으면 채워져요' },
    { k: '검색량÷문서수', v: main.ratio ? main.ratio.toFixed(2) : '-',
      s: main.docs ? '클수록 틈새 키워드' : '문서수 확인 전' },
    { k: '비교한 키워드', v: rows.length + '개',
      s: '추천 ' + ((data.recommended || []).length) + '개' },
  ];
  stats.forEach((stat) => {
    box.appendChild(el('div', { className: 'kw-stat' }, [
      el('span', { className: 'k', text: stat.k }),
      el('span', { className: 'v', text: stat.v }),
      el('span', { className: 's', text: stat.s }),
    ]));
  });
}

function renderBench(blog) {
  const box = $('#blogTop');
  box.innerHTML = '';
  if (!blog || !(blog.items || []).length) {
    box.appendChild(el('p', {
      className: 'empty',
      text: '상위 글을 불러오지 못했어요. 설정에서 네이버 Open API 키를 확인해 주세요.',
    }));
    return;
  }
  blog.items.forEach((item, index) => {
    box.appendChild(el('div', { className: 'bench-item' }, [
      el('div', { className: 'top' }, [
        el('span', { className: 'rank', text: String(index + 1) }),
        el('b', { text: item.title }),
      ]),
      item.description ? el('p', { text: item.description }) : null,
      el('div', { className: 'meta' }, [
        el('span', { text: item.blogger || '' }),
        el('span', { text: item.date || '' }),
        el('a', {
          href: item.link,
          target: '_blank',
          rel: 'noreferrer',
          text: '글 열기',
          attrs: { style: 'margin-left:auto' },
        }),
        el('button', {
          className: 'btn tiny ghost',
          text: '링크 복사',
          on: { click: () => copyText(item.link, '링크를') },
        }),
      ]),
    ]));
  });
}

function competitionClass(level) {
  if (!level) return '';
  if (level.indexOf('낮') >= 0) return 'low';
  if (level.indexOf('높') >= 0) return 'high';
  return 'mid';
}

function renderKwTable(data) {
  const box = $('#kwTable');
  if (!box) return;
  box.innerHTML = '';
  const rows = (data && data.rows) || [];
  if (!rows.length) {
    box.appendChild(el('p', {
      className: 'empty',
      text: '연관 키워드를 불러오지 못했어요. 설정에서 네이버 검색광고 API 키를 확인해 주세요.',
    }));
    $('#kwMeta').textContent = '';
    return;
  }
  $('#kwMeta').textContent = rows.length + '개 · ' + (data.has_docs ? '문서수 비교 포함' : '검색량만');
  const maxRatio = Math.max.apply(null, rows.map((row) => row.ratio || 0).concat([0.0001]));
  const table = el('table', { className: 'kw' });
  const thead = el('thead');
  const headRow = el('tr');
  ['키워드', '월 검색량', '문서수', '검색량÷문서', '경쟁도', ''].forEach((label) => {
    headRow.appendChild(el('th', { text: label }));
  });
  thead.appendChild(headRow);
  table.appendChild(thead);
  const tbody = el('tbody');
  rows.forEach((row) => {
    const tr = el('tr');
    tr.appendChild(el('td', {}, [el('b', { text: row.keyword })]));
    tr.appendChild(el('td', { className: 'num' }, [
      el('b', { text: (row.total || 0).toLocaleString('ko-KR') }),
      el('div', {
        className: 'small muted',
        text: 'PC ' + (row.pc || 0).toLocaleString('ko-KR') + ' · 모바일 ' + (row.mobile || 0).toLocaleString('ko-KR'),
      }),
    ]));
    tr.appendChild(el('td', { className: 'num',
      text: row.docs ? row.docs.toLocaleString('ko-KR') : '-' }));
    const ratio = el('td', { className: 'ratio' });
    ratio.appendChild(el('b', { text: row.ratio ? row.ratio.toFixed(2) : '-' }));
    ratio.appendChild(el('span', {
      className: 'grade ' + (row.level || 'none'),
      text: row.level ? ({ low: '틈새', mid: '보통', high: '치열' }[row.level] || '-') : '미확인',
    }));
    if (row.ratio) {
      const bar = el('span', { className: 'bar' });
      bar.appendChild(el('span', { attrs: {
        style: 'width:' + Math.max(4, Math.round((row.ratio / maxRatio) * 100)) + '%' } }));
      ratio.appendChild(bar);
    }
    tr.appendChild(ratio);
    const comp = el('td');
    comp.appendChild(el('span', {
      className: 'comp ' + competitionClass(row.competition),
      text: row.competition || '-',
    }));
    tr.appendChild(comp);
    const act = el('td', { className: 'acts' });
    act.appendChild(el('button', {
      className: 'btn tiny ghost',
      text: '원고에',
      attrs: { title: '이 키워드를 원고 칸에 넣기' },
      on: { click: () => useKeyword(row.keyword) },
    }));
    act.appendChild(el('button', {
      className: 'btn tiny ghost',
      text: '제목에',
      attrs: { title: '이 키워드로 제목을 만들기' },
      on: { click: () => useTitle(row.keyword + ' 총정리') },
    }));
    tr.appendChild(act);
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  box.appendChild(table);
}

function renderKwPicks(data) {
  const box = $('#kwPicks');
  if (!box) return;
  box.innerHTML = '';
  const rows = data.rows || [];
  if (!rows.length) {
    box.appendChild(el('p', { className: 'empty', text: '분석하면 추천 키워드가 여기에 나와요.' }));
    return;
  }
  const byWord = new Map(rows.map((row) => [row.keyword, row]));
  const groups = [
    ['추천', (data.recommended || []).map((row) => row.keyword)],
    ['경쟁 낮음', data.tiny || []],
    ['세부 키워드', data.long_tail || []],
  ];
  const seen = new Set();
  groups.forEach(([label, words]) => {
    const list = Array.from(new Set(words)).filter((word) => word && !seen.has(word));
    if (!list.length) return;
    list.forEach((word) => seen.add(word));
    const group = el('div', { className: 'kw-pick-group' }, [
      el('span', { className: 'small muted', text: label }),
    ]);
    const chips = el('div', { className: 'kw-picks-row' });
    list.forEach((word) => {
      const row = byWord.get(word) || {};
      const button = el('button', {
        className: 'pick',
        attrs: { title: word + ' · 원고 칸에 넣기' },
        on: { click: () => useKeyword(word) },
      }, [
        el('span', { text: word }),
        row.total ? el('b', { text: (row.total || 0).toLocaleString('ko-KR') }) : null,
      ]);
      chips.appendChild(button);
    });
    group.appendChild(chips);
    box.appendChild(group);
  });
}

function renderKwTitles(data) {
  const list = $('#kwTitles');
  if (!list) return;
  list.innerHTML = '';
  const titles = (data && data.titles) || [];
  if (!titles.length) {
    list.appendChild(el('li', { className: 'empty', text: '키워드를 분석하면 제목 조합이 나와요.' }));
    return;
  }
  titles.forEach((title) => {
    list.appendChild(el('li', {}, [
      el('button', {
        className: 'idea',
        text: title,
        attrs: { title: '이 제목을 원고 제목에 넣기' },
        on: { click: () => useTitle(title) },
      }),
      el('button', {
        className: 'btn tiny ghost copy',
        text: '복사',
        on: { click: () => copyText(title, '제목을') },
      }),
    ]));
  });
}

function useKeyword(keyword) {
  $('#keywordInput').value = keyword;
  switchView('studio', { keepScroll: true });
  goTo('sec-write', '#memoInput');
  saveDraftLocal();
  updateGenerateStatus();
  toast('검색어를 2번 칸에 넣었어요. 메모를 더해 주세요.');
}

function useTitle(title) {
  $('#titleHintInput').value = title;
  switchView('studio', { keepScroll: true });
  goTo('sec-write', '#memoInput');
  saveDraftLocal();
  toast('제목에 넣을 말을 2번 칸에 넣었어요.');
}

/* =========================================================== 내 블로그 */
async function loadBlogPosts() {
  try {
    const data = await api('/api/blog/posts');
    state.blog = { posts: data.posts || [], fetched_at: data.fetched_at, blog_id: data.blog_id };
    $('#blogRss').textContent = data.rss;
    renderBlog();
  } catch (err) {
    /* 캐시가 없으면 조용히 넘어간다 */
  }
}

function renderBlog() {
  const posts = state.blog.posts || [];
  $('#blogMeta').textContent = state.blog.fetched_at
    ? '마지막 불러온 때 ' + state.blog.fetched_at + ' · ' + posts.length + '개'
    : '아직 불러오지 않았어요.';
  const list = $('#blogList');
  list.innerHTML = '';
  if (!posts.length) {
    list.appendChild(el('p', { className: 'empty', text: '최신 글 불러오기를 눌러 주세요.' }));
    return;
  }
  posts.forEach((post) => {
    list.appendChild(el('div', { className: 'feed-item' }, [
      el('div', { className: 'txt' }, [
        el('b', { text: post.title || '(제목 없음)' }),
        el('p', { text: (post.description || '').slice(0, 180) }),
        el('div', { className: 'meta', text: post.date || '' }),
      ]),
      el('div', { className: 'acts' }, [
        el('button', {
          className: 'btn tiny primary',
          text: '보고 쓰기',
          on: {
            click: () => {
              applySource({
                title: post.title || '',
                description: post.description || '',
                text: [post.title, post.description].filter(Boolean).join('\n'),
                prices: [],
                specs: [],
                url: post.link || '',
                final_url: post.link || '',
              });
              goTo('sec-write', '#memoInput');
              toast('내 글을 글감으로 담았어요.');
            },
          },
        }),
        el('button', {
          className: 'btn tiny ghost',
          text: '복사',
          on: { click: () => copyText((post.title || '') + '\n' + (post.link || ''), '제목과 링크를') },
        }),
      ]),
    ]));
  });
}

$('#btnSyncBlog').addEventListener('click', async () => {
  busy(true, '내 블로그 RSS를 불러오는 중이에요');
  try {
    const data = await api('/api/blog/sync', { method: 'POST', body: {} });
    state.blog = { posts: data.posts || [], fetched_at: data.fetched_at, blog_id: data.blog_id };
    renderBlog();
    toast(data.message || '불러왔어요.');
    if (data.blog_id && state.config) state.config.blog_id = data.blog_id;
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

$('#btnRelated').addEventListener('click', async () => {
  const text = $('#relatedInput').value.trim();
  if (text.length < 5) { toast('찾을 내용을 조금 더 넣어 주세요.', 'warn'); return; }
  busy(true, '내 글과 겹치는 부분을 찾는 중이에요');
  try {
    const data = await api('/api/blog/related', { method: 'POST', body: { text } });
    const box = $('#relatedList');
    box.innerHTML = '';
    if (!(data.related || []).length) {
      box.appendChild(el('p', { className: 'empty', text: '내 블로그 글을 먼저 불러와 주세요.' }));
    } else {
      data.related.forEach((post) => {
        box.appendChild(el('li', {}, [
          el('div', { className: 'txt' }, [
            el('b', { text: post.title }),
            el('span', { text: (post.link || '') + (post.fallback ? ' · 최신 글' : ' · 겹치는 말 ' + post.score) }),
          ]),
          el('button', {
            className: 'btn tiny ghost',
            text: '복사',
            on: { click: () => copyText(post.title + '\n' + post.link, '제목과 링크를') },
          }),
        ]));
      });
    }
  } catch (err) {
    toast(err.message, 'warn');
  } finally {
    busy(false);
  }
});

/* =========================================================== 임시 저장 */
let draftTimer = null;
function saveDraftLocal() {
  clearTimeout(draftTimer);
  draftTimer = setTimeout(() => {
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify({
        url: $('#urlInput').value,
        paste: $('#pasteInput').value,
        type: selectedType(),
        memo: $('#memoInput').value,
        keyword: $('#keywordInput').value,
        titleHint: $('#titleHintInput').value,
        factline: $('#optFact').checked,
        chem: $('#optChem').checked,
        sourceTitle: state.source ? $('#sourceTitle').textContent : '',
        sourceText: $('#sourceText').value,
        sourceDesc: state.source ? $('#sourceDesc').textContent : '',
        sourceUrl: state.source ? (state.source.final_url || state.source.url || '') : '',
        cardTitle: $('#cardTitle').value,
        cardBody: $('#cardBody').value,
        cardSign: $('#cardSign').value,
        cardPreset: state.cardPreset,
        cardFont: state.cardFont,
        cardQuote: cardQuoteText(),
        cardTop: ($('#cardTop') || {}).value || '',
        cardTopTouched: !!state.cardTopTouched,
        factTop: ($('#factTop') || {}).value || '',
        factFooter: ($('#factFooter') || {}).value || '',
        factLabels: [1, 2, 3].map((n) => (($('#factLabel' + n) || {}).value || '')),
        factTexts: [1, 2, 3].map((n) => (($('#factText' + n) || {}).value || '')),
        length: ($('#lengthSelect') && $('#lengthSelect').value) || 'rich',
        imgKeywords: imageKeywords(),
        savedAt: new Date().toISOString(),
      }));
    } catch (err) { /* 저장 공간이 없으면 넘어간다 */ }
  }, 350);
}

function restoreDraft() {
  let draft = null;
  try { draft = JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null'); } catch (err) { draft = null; }
  if (!draft) return;
  if (draft.memo) $('#memoInput').value = draft.memo;
  if (draft.keyword) $('#keywordInput').value = draft.keyword;
  if (draft.titleHint) $('#titleHintInput').value = draft.titleHint;
  if (draft.url) $('#urlInput').value = draft.url;
  if (draft.paste) $('#pasteInput').value = draft.paste;
  const radio = $('input[name="postType"][value="' + (draft.type || 'review') + '"]');
  if (radio) radio.checked = true;
  $('#optFact').checked = draft.factline !== false;
  $('#optChem').checked = !!draft.chem;
  if (draft.cardTitle) $('#cardTitle').value = draft.cardTitle;
  if (draft.cardBody) $('#cardBody').value = draft.cardBody;
  if (draft.cardSign) $('#cardSign').value = draft.cardSign;
  // v4.7.2: 빈 값('표시 안 함')도 그대로 되살린다.
  if (typeof draft.cardQuote === 'string') putCardQuote(draft.cardQuote, { quiet: true });
  // v4.7.1: 빈 값('표시 안 함')도 그대로 되살린다.
  if (typeof draft.cardTop === 'string') {
    state.cardTopTouched = !!draft.cardTopTouched;
    const topField = cardTopField();
    if (topField) topField.value = draft.cardTop.slice(0, CARD_TOP_MAX);
    markCardTopChips();
  }
  if (typeof draft.factTop === 'string' && $('#factTop')) {
    $('#factTop').value = draft.factTop.slice(0, CARD_TOP_MAX);
  }
  if (typeof draft.factFooter === 'string' && $('#factFooter')) {
    $('#factFooter').value = draft.factFooter.slice(0, CARD_TOP_MAX);
  }
  if (draft.length && $('#lengthSelect')) $('#lengthSelect').value = draft.length;
  if (draft.cardPreset && CARD_PRESETS[draft.cardPreset]) {
    setPreset(draft.cardPreset);
  }
  if (draft.cardFont && CARD_FONTS[draft.cardFont]) {
    setCardFont(draft.cardFont, { quiet: true });
  }
  if (Array.isArray(draft.factLabels)) {
    draft.factLabels.forEach((label, index) => {
      const field = $('#factLabel' + (index + 1));
      if (field && label) field.value = String(label).slice(0, 24);
    });
  }
  if (Array.isArray(draft.factTexts)) {
    draft.factTexts.forEach((text, index) => {
      const field = $('#factText' + (index + 1));
      if (field) field.value = String(text || '').slice(0, 46);
    });
  }
  if (Array.isArray(draft.imgKeywords) && draft.imgKeywords.length) {
    setImageKeywords(draft.imgKeywords);
  }
  if (draft.sourceText && draft.sourceText.length > 20) {
    applySource({      title: draft.sourceTitle || '',
      description: draft.sourceDesc || '',
      text: draft.sourceText,
      prices: [],
      specs: [],
      url: draft.sourceUrl || '',
      final_url: draft.sourceUrl || '',
    });
  }
}

/* =========================================================== 시작 */
async function syncVersion() {
  try {
    const data = await api('/api/health');
    if (data.version) {
      $('#appVersion').textContent = 'v' + data.version;
      $('#appVersion').title = '지금 실행 중인 버전 v' + data.version;
      document.title = '소소 블로그 스튜디오 v' + data.version;
    }
  } catch (err) {
    /* 화면에 적힌 버전을 그대로 둔다 */
  }
}

async function init() {
  setupJumpSpy();
  restoreDraft();
  markCardTopChips();
  markCardQuoteChips();
  drawCard();
  drawFactCard();
  if (document.fonts && document.fonts.ready) {
    // 글꼴 파일을 다 불러온 뒤 한 번 더 그린다. (처음에 기본 글꼴로 그려졌을 수 있어서)
    document.fonts.ready.then(() => { drawCard(); drawFactCard(); }).catch(() => null);
  }
  await syncVersion();
  await loadConfig();
  await loadExamples();
  await loadPosts();
  await loadSources();
  await loadBlogPosts();
  renderPhotos();
  updateGenerateStatus();
  updateSourceCount();
  drawCard();
  drawFactCard();
}

init();

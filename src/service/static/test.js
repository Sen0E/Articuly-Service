'use strict';

const STORAGE_KEY = 'service_test_console_v1';

const state = {
  tokens: null,
  user: null,
  scenarios: [],
  lastEvaluation: null,
  lastTts: null,
  lastTtsUrl: null,
  generatedSentences: [],
  retrievedSentences: [],
  currentConversation: null,
  authCooldownTimer: null,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[char]));
}

function formatTime(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString('zh-CN', { hour12: false });
}

function formatNumber(value, digits = 2) {
  const number = Number(value);
  if (!Number.isFinite(number) || number < 0) return '--';
  return number.toFixed(digits);
}

function toast(message, type = 'info') {
  const container = $('#toasts');
  if (!container) return;
  const item = document.createElement('div');
  item.className = `toast ${type}`;
  item.textContent = message;
  container.appendChild(item);
  window.setTimeout(() => item.remove(), 4200);
}

function setBusy(button, busy, text) {
  if (!button) return;
  if (busy) {
    if (!button.dataset.label) button.dataset.label = button.textContent;
    button.disabled = true;
    if (text) button.textContent = text;
  } else {
    button.disabled = false;
    if (button.dataset.label) {
      button.textContent = button.dataset.label;
      delete button.dataset.label;
    }
  }
}

function requireLogin() {
  if (state.tokens && state.tokens.access_token) return true;
  toast('请先在“登录与用户”页面登录', 'error');
  return false;
}

function authHeader() {
  const headers = {};
  if (state.tokens && state.tokens.access_token) {
    headers.Authorization = `Bearer ${state.tokens.access_token}`;
  }
  return headers;
}

async function errorFromResponse(response) {
  let text = '';
  try {
    text = await response.text();
  } catch (_) {
    text = '';
  }
  let detail = text || `HTTP ${response.status}`;
  try {
    const payload = JSON.parse(text);
    if (payload && payload.detail) {
      detail = typeof payload.detail === 'string'
        ? payload.detail
        : JSON.stringify(payload.detail);
    }
  } catch (_) {
    // 保留原始文本
  }
  const error = new Error(detail);
  error.status = response.status;
  return error;
}

async function request(path, options = {}) {
  const {
    method = 'GET',
    body,
    auth = true,
    headers: extraHeaders = {},
  } = options;
  const headers = { ...extraHeaders };
  let requestBody;
  if (body instanceof FormData) {
    requestBody = body;
  } else if (body !== undefined && body !== null) {
    headers['Content-Type'] = 'application/json';
    requestBody = JSON.stringify(body);
  }
  if (auth) {
    Object.assign(headers, authHeader());
  }
  const response = await fetch(path, { method, headers, body: requestBody });
  if (!response.ok) {
    throw await errorFromResponse(response);
  }
  if (response.status === 204) return null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    const text = await response.text();
    return text ? JSON.parse(text) : null;
  }
  const text = await response.text();
  return text || null;
}

/* ------------------------------ 认证与用户 ------------------------------ */

function loadStoredAuth() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (saved && typeof saved === 'object') {
      state.tokens = saved.tokens || null;
      state.user = saved.user || null;
    }
  } catch (_) {
    state.tokens = null;
    state.user = null;
  }
}

function persistAuth() {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ tokens: state.tokens, user: state.user }),
    );
  } catch (_) {
    // 忽略本地存储失败
  }
}

function updateAuthUI() {
  const loggedIn = Boolean(state.tokens && state.tokens.access_token);
  const userBadge = $('#user-badge');
  userBadge.textContent = loggedIn
    ? (state.user && state.user.email ? state.user.email : '已登录')
    : '未登录';
  userBadge.className = `badge ${loggedIn ? 'badge-success' : 'badge-muted'}`;

  const status = $('#auth-status');
  if (loggedIn) {
    const user = state.user;
    const userLine = user
      ? `邮箱：${escapeHtml(user.email)}（用户 ID：${escapeHtml(user.id)}）`
      : '已保存 Token，用户信息尚未加载';
    status.innerHTML = `<strong>已登录</strong><br>${userLine}<br><span class="hint">access_token 与 refresh_token 已保存在浏览器本地。</span>`;
  } else {
    status.textContent = '尚未登录';
  }

  if (!loggedIn) {
    state.scenarios = [];
    state.currentConversation = null;
    renderScenarioList();
    renderConversation();
    renderConversationList([]);
  }
}

function setTokens(tokens) {
  state.tokens = tokens;
  persistAuth();
  updateAuthUI();
}

function clearAuth(silent = false) {
  state.tokens = null;
  state.user = null;
  persistAuth();
  updateAuthUI();
  if (!silent) toast('已退出登录', 'info');
}

function startCooldown(seconds = 60) {
  const button = $('#btn-send-code');
  if (state.authCooldownTimer) window.clearInterval(state.authCooldownTimer);
  let remaining = seconds;
  button.disabled = true;
  button.textContent = `${remaining}s 后重发`;
  state.authCooldownTimer = window.setInterval(() => {
    remaining -= 1;
    if (remaining <= 0) {
      window.clearInterval(state.authCooldownTimer);
      state.authCooldownTimer = null;
      button.disabled = false;
      button.textContent = '发送验证码';
    } else {
      button.textContent = `${remaining}s 后重发`;
    }
  }, 1000);
}

async function sendCode() {
  const email = $('#auth-email').value.trim();
  if (!email) {
    toast('请填写邮箱', 'error');
    return;
  }
  const button = $('#btn-send-code');
  setBusy(button, true, '发送中...');
  try {
    const data = await request('/auth/send-code', {
      method: 'POST',
      auth: false,
      body: { email },
    });
    $('#auth-raw').textContent = JSON.stringify(data, null, 2);
    toast('验证码已发送，请检查邮箱（10 分钟内有效）', 'success');
    startCooldown(60);
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    if (!state.authCooldownTimer) setBusy(button, false);
  }
}

async function registerUser() {
  const email = $('#auth-email').value.trim();
  const password = $('#auth-password').value;
  const code = $('#auth-code').value.trim();
  if (!email || !password || !code) {
    toast('请填写邮箱、密码和验证码', 'error');
    return;
  }
  const button = $('#btn-register');
  setBusy(button, true, '注册中...');
  try {
    const user = await request('/auth/register', {
      method: 'POST',
      auth: false,
      body: { email, password, code },
    });
    $('#auth-raw').textContent = JSON.stringify(user, null, 2);
    toast('注册成功，请点击“登录”', 'success');
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

async function loginUser() {
  const email = $('#auth-email').value.trim();
  const password = $('#auth-password').value;
  if (!email || !password) {
    toast('请填写邮箱和密码', 'error');
    return;
  }
  const button = $('#btn-login');
  setBusy(button, true, '登录中...');
  try {
    const tokens = await request('/auth/login', {
      method: 'POST',
      auth: false,
      body: { email, password },
    });
    setTokens(tokens);
    $('#auth-raw').textContent = JSON.stringify({
      token_type: tokens.token_type,
      expires_in: tokens.expires_in,
      access_token: '已保存到本地',
      refresh_token: '已保存到本地',
    }, null, 2);
    await fetchMe(true);
    await loadScenarios(true);
    await loadConversationList(true);
    toast('登录成功', 'success');
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

async function fetchMe(silent = false) {
  if (!state.tokens || !state.tokens.access_token) {
    if (!silent) toast('请先登录', 'error');
    return null;
  }
  try {
    const user = await request('/users/me');
    state.user = user;
    persistAuth();
    updateAuthUI();
    if (!silent) {
      $('#auth-raw').textContent = JSON.stringify(user, null, 2);
      toast('已获取当前用户信息', 'success');
    }
    return user;
  } catch (error) {
    if (error.status === 401) {
      clearAuth(true);
      toast('登录状态已失效，请重新登录', 'error');
    } else if (!silent) {
      toast(error.message, 'error');
    }
    return null;
  }
}

async function refreshTokens() {
  if (!state.tokens || !state.tokens.refresh_token) {
    toast('当前没有 refresh_token，请先登录', 'error');
    return;
  }
  const button = $('#btn-refresh');
  setBusy(button, true, '刷新中...');
  try {
    const tokens = await request('/auth/refresh', {
      method: 'POST',
      auth: false,
      body: { refresh_token: state.tokens.refresh_token },
    });
    setTokens(tokens);
    $('#auth-raw').textContent = JSON.stringify({
      token_type: tokens.token_type,
      expires_in: tokens.expires_in,
      access_token: '已更新并保存',
      refresh_token: '已更新并保存',
    }, null, 2);
    await fetchMe(true);
    toast('Token 刷新成功，旧 refresh_token 已失效', 'success');
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

/* ------------------------------ 健康检查 ------------------------------ */

async function checkHealth() {
  const badge = $('#health-badge');
  badge.textContent = '服务检查中';
  badge.className = 'badge badge-muted';
  try {
    const data = await request('/health', { auth: false });
    badge.textContent = data && data.status === 'ok' ? '服务正常' : '服务异常';
    badge.className = `badge ${data && data.status === 'ok' ? 'badge-success' : 'badge-danger'}`;
  } catch (error) {
    badge.textContent = '服务不可用';
    badge.className = 'badge badge-danger';
  }
}

/* ------------------------------ 语音评测 ------------------------------ */

function updateSpeechFileLabel() {
  const input = $('#speech-audio');
  const label = $('#speech-file-name');
  if (input.files && input.files[0]) {
    const file = input.files[0];
    label.textContent = `已选择：${file.name}（${(file.size / 1024).toFixed(1)} KB）`;
  } else {
    label.textContent = '未选择文件';
  }
}

function updateLastTtsButton() {
  const button = $('#btn-use-last-tts');
  if (state.lastTts) button.classList.remove('hidden');
  else button.classList.add('hidden');
  const toSpeechButton = $('#btn-tts-to-speech');
  if (toSpeechButton) toSpeechButton.classList.toggle('hidden', !state.lastTts);
}

function fillFeedbackFromEvaluation() {
  if (!state.lastEvaluation) return;
  $('#fb-ref-text').value = state.lastEvaluation.ref_text || '';
  $('#fb-eval-mode').value = String(state.lastEvaluation.eval_mode);
  $('#fb-engine').value = state.lastEvaluation.server_engine_type || '16k_en';
  $('#fb-result-json').value = JSON.stringify(state.lastEvaluation.result, null, 2);
  $('#fb-source-hint').textContent = '已载入最近一次语音评测结果，可直接生成点评或修改 JSON。';
}

function renderSpeechResult(data) {
  const result = data.result || {};
  const mode = Number($('#speech-mode').value);
  const engine = $('#speech-engine').value;
  state.lastEvaluation = {
    result,
    ref_text: $('#speech-ref-text').value.trim(),
    eval_mode: mode,
    server_engine_type: engine,
  };

  $('#speech-result-empty').classList.add('hidden');
  $('#speech-result').classList.remove('hidden');
  $('#btn-speech-to-feedback').classList.remove('hidden');
  $('#score-suggested').textContent = formatNumber(result.SuggestedScore);
  $('#score-accuracy').textContent = formatNumber(result.PronAccuracy);
  $('#score-fluency').textContent = formatNumber(result.PronFluency);
  $('#score-completion').textContent = formatNumber(result.PronCompletion);
  $('#speech-meta').textContent = `模式 ${mode} · 引擎 ${engine} · voice_id：${data.voice_id || '-'}`;

  const words = Array.isArray(result.Words) ? result.Words : [];
  const tbody = $('#speech-words');
  const tableWrap = tbody.closest('.table-wrap');
  const empty = $('#speech-words-empty');
  if (!words.length) {
    tableWrap.classList.add('hidden');
    empty.classList.remove('hidden');
  } else {
    tableWrap.classList.remove('hidden');
    empty.classList.add('hidden');
    tbody.innerHTML = words.map((word) => `
      <tr>
        <td>${escapeHtml(word.Word)}</td>
        <td>${escapeHtml(word.ReferenceWord)}</td>
        <td>${escapeHtml(formatNumber(word.PronAccuracy))}</td>
        <td>${escapeHtml(formatNumber(word.PronFluency, 3))}</td>
        <td>${escapeHtml(word.MatchTag)}</td>
        <td>${escapeHtml(word.KeywordTag)}</td>
      </tr>
    `).join('');
  }
  $('#speech-raw').textContent = JSON.stringify(data, null, 2);
  fillFeedbackFromEvaluation();
}

async function evaluateSpeech() {
  if (!requireLogin()) return;
  const fileInput = $('#speech-audio');
  const file = fileInput.files && fileInput.files[0];
  if (!file) {
    toast('请选择音频文件', 'error');
    return;
  }
  const mode = $('#speech-mode').value;
  const refText = $('#speech-ref-text').value.trim();
  if (mode !== '3' && !refText) {
    toast('当前评测模式需要填写参考文本', 'error');
    return;
  }
  const form = new FormData();
  form.append('audio', file);
  form.append('ref_text', refText);
  form.append('text_mode', $('#speech-text-mode').value);
  form.append('server_engine_type', $('#speech-engine').value);
  form.append('eval_mode', mode);
  form.append('score_coeff', $('#speech-score-coeff').value || '1');
  const keyword = $('#speech-keyword').value.trim();
  if (keyword) form.append('keyword', keyword);
  const voiceFormat = $('#speech-format').value;
  if (voiceFormat !== '') form.append('voice_format', voiceFormat);

  const button = $('#btn-speech-eval');
  setBusy(button, true, '评测中...');
  try {
    const data = await request('/speech/evaluate', {
      method: 'POST',
      body: form,
    });
    renderSpeechResult(data);
    toast('语音评测完成', 'success');
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

function useLastTtsForSpeech() {
  if (!state.lastTts) {
    toast('还没有可用的 TTS 音频', 'error');
    return;
  }
  const fileInput = $('#speech-audio');
  const file = new File(
    [state.lastTts.blob],
    state.lastTts.filename,
    { type: state.lastTts.mime || 'application/octet-stream' },
  );
  const transfer = new DataTransfer();
  transfer.items.add(file);
  fileInput.files = transfer.files;
  updateSpeechFileLabel();
  const extension = state.lastTts.filename.split('.').pop().toLowerCase();
  const formatMap = { pcm: '0', wav: '1', mp3: '2', speex: '4' };
  if (formatMap[extension] !== undefined) {
    $('#speech-format').value = formatMap[extension];
  }
  switchTab('speech');
  toast('已填入刚才 TTS 生成的音频', 'success');
}

/* ------------------------------ 大模型点评 ------------------------------ */

const SAMPLE_RESULT = {
  SuggestedScore: 88.5,
  PronAccuracy: 89.0,
  PronFluency: 0.86,
  PronCompletion: 1.0,
  Words: [
    {
      Word: 'hello',
      ReferenceWord: 'hello_0',
      PronAccuracy: 89.0,
      PronFluency: 0.86,
      MatchTag: 0,
      KeywordTag: 0,
    },
  ],
};

function fillFeedbackSample() {
  $('#fb-ref-text').value = 'hello';
  $('#fb-eval-mode').value = '1';
  $('#fb-engine').value = '16k_en';
  $('#fb-result-json').value = JSON.stringify(SAMPLE_RESULT, null, 2);
  $('#fb-source-hint').textContent = '已填入示例评测结果，可直接点击生成点评。';
}

function buildFeedbackPayload() {
  let result;
  try {
    result = JSON.parse($('#fb-result-json').value);
  } catch (_) {
    toast('评测结果 JSON 格式不正确', 'error');
    return null;
  }
  if (!result || typeof result !== 'object' || Array.isArray(result)) {
    toast('评测结果必须是一个 JSON 对象', 'error');
    return null;
  }
  return {
    result,
    ref_text: $('#fb-ref-text').value.trim(),
    eval_mode: Number($('#fb-eval-mode').value),
    server_engine_type: $('#fb-engine').value,
  };
}

function clearFeedbackOutputs() {
  $('#feedback-result-empty').classList.add('hidden');
  $('#feedback-result').classList.add('hidden');
  $('#feedback-stream-wrap').classList.add('hidden');
  $('#feedback-comment').textContent = '';
  $('#feedback-corrections').innerHTML = '';
  $('#feedback-suggestions').innerHTML = '';
  $('#feedback-stream').textContent = '';
  $('#feedback-reasoning').textContent = '';
  $('#feedback-reasoning-wrap').classList.add('hidden');
  $('#feedback-stream-status').textContent = '';
}

function renderFeedbackResult(data) {
  $('#feedback-result-empty').classList.add('hidden');
  $('#feedback-stream-wrap').classList.add('hidden');
  $('#feedback-result').classList.remove('hidden');
  $('#feedback-comment').textContent = data.comment || '';
  const corrections = Array.isArray(data.corrections) ? data.corrections : [];
  const correctionsEl = $('#feedback-corrections');
  if (!corrections.length) {
    correctionsEl.innerHTML = '<div class="empty">没有需要纠正的项目</div>';
  } else {
    correctionsEl.innerHTML = corrections.map((item) => `
      <div class="correction-item">
        <strong>${escapeHtml(item.word || '')}</strong>
        <p>问题：${escapeHtml(item.issue || '')}</p>
        <p>建议：${escapeHtml(item.suggestion || '')}</p>
      </div>
    `).join('');
  }
  const suggestions = Array.isArray(data.suggestions) ? data.suggestions : [];
  $('#feedback-suggestions').innerHTML = suggestions.length
    ? suggestions.map((item) => `<li>${escapeHtml(item)}</li>`).join('')
    : '<li>暂无额外建议</li>';
}

async function generateFeedback() {
  if (!requireLogin()) return;
  const payload = buildFeedbackPayload();
  if (!payload) return;
  const button = $('#btn-feedback');
  setBusy(button, true, '生成中...');
  try {
    const data = await request('/speech/feedback', {
      method: 'POST',
      body: payload,
    });
    clearFeedbackOutputs();
    renderFeedbackResult(data);
    toast('点评生成完成', 'success');
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

async function streamFeedback() {
  if (!requireLogin()) return;
  const payload = buildFeedbackPayload();
  if (!payload) return;
  const button = $('#btn-feedback-stream');
  setBusy(button, true, '流式生成中...');
  clearFeedbackOutputs();
  $('#feedback-stream-wrap').classList.remove('hidden');
  $('#feedback-stream-status').textContent = '正在连接流式输出...';
  const startedAt = performance.now();
  let content = '';
  let reasoning = '';
  let eventCount = 0;
  let doneSeen = false;

  const processBlock = (block) => {
    for (const rawLine of block.split('\n')) {
      if (!rawLine.startsWith('data:')) continue;
      const dataText = rawLine.slice(5).trim();
      if (!dataText) continue;
      if (dataText === '[DONE]') {
        doneSeen = true;
        continue;
      }
      let event;
      try {
        event = JSON.parse(dataText);
      } catch (_) {
        continue;
      }
      if (event.error) throw new Error(String(event.error));
      eventCount += 1;
      if (event.reasoning_content) {
        reasoning += event.reasoning_content;
        $('#feedback-reasoning-wrap').classList.remove('hidden');
        $('#feedback-reasoning').textContent = reasoning;
        $('#feedback-reasoning').scrollTop = $('#feedback-reasoning').scrollHeight;
      }
      if (event.content) {
        content += event.content;
        $('#feedback-stream').textContent = content;
        $('#feedback-stream').scrollTop = $('#feedback-stream').scrollHeight;
      }
      $('#feedback-stream-status').textContent = `生成中，已收到 ${eventCount} 个事件...`;
    }
  };

  try {
    const response = await fetch('/speech/feedback/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeader() },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw await errorFromResponse(response);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index;
      while ((index = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, index);
        buffer = buffer.slice(index + 2);
        processBlock(block);
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) processBlock(buffer);
    const elapsed = ((performance.now() - startedAt) / 1000).toFixed(2);
    $('#feedback-stream-status').textContent = `流式完成，用时 ${elapsed} 秒，共 ${eventCount} 个事件${doneSeen ? '，已收到 [DONE]' : ''}。`;
    if (!content && !reasoning) {
      $('#feedback-stream').textContent = '流式响应结束，但没有返回文本内容。';
    }
    toast('流式点评完成', 'success');
  } catch (error) {
    $('#feedback-stream-status').textContent = `流式生成失败：${error.message}`;
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

/* ------------------------------ 句子生成与检索 ------------------------------ */

function sentenceCard(item, index, kind) {
  const distance = item.distance === null || item.distance === undefined
    ? ''
    : `<span>向量距离 ${escapeHtml(Number(item.distance).toFixed(4))}</span>`;
  const topic = item.topic
    ? `<span class="badge badge-info">${escapeHtml(item.topic)}</span>`
    : '';
  const difficulty = item.difficulty
    ? `<span class="badge badge-muted">${escapeHtml(item.difficulty)}</span>`
    : '';
  return `
    <article class="sentence-card">
      <div class="sentence-text">${escapeHtml(item.sentence)}</div>
      <div class="sentence-translation">${escapeHtml(item.translation)}</div>
      <div class="sentence-meta">
        <div class="sentence-meta-left">${topic}${difficulty}${distance}</div>
        <button class="btn btn-secondary btn-sm btn-play-sentence" type="button"
          data-kind="${kind}" data-index="${index}">TTS 朗读</button>
      </div>
    </article>
  `;
}

function renderGeneratedSentences() {
  const container = $('#gen-result');
  const empty = $('#gen-empty');
  if (!state.generatedSentences.length) {
    empty.classList.remove('hidden');
    container.innerHTML = '';
    return;
  }
  empty.classList.add('hidden');
  container.innerHTML = state.generatedSentences
    .map((item, index) => sentenceCard(item, index, 'generated'))
    .join('');
}

function renderRetrievedSentences() {
  const container = $('#ret-result');
  const empty = $('#ret-empty');
  if (!state.retrievedSentences.length) {
    empty.classList.remove('hidden');
    container.innerHTML = '';
    return;
  }
  empty.classList.add('hidden');
  container.innerHTML = state.retrievedSentences
    .map((item, index) => sentenceCard(item, index, 'retrieved'))
    .join('');
}

async function generateSentences() {
  if (!requireLogin()) return;
  const topic = $('#gen-topic').value.trim();
  if (!topic) {
    toast('请填写主题', 'error');
    return;
  }
  const difficulty = $('#gen-difficulty').value;
  const count = Number($('#gen-count').value);
  const button = $('#btn-gen-sentences');
  setBusy(button, true, '生成中...');
  $('#gen-empty').textContent = '正在调用大模型生成并写入知识库，请稍候...';
  $('#gen-empty').classList.remove('hidden');
  $('#gen-result').innerHTML = '';
  try {
    const data = await request('/sentences/generate', {
      method: 'POST',
      body: { topic, difficulty, count },
    });
    state.generatedSentences = data.sentences || [];
    renderGeneratedSentences();
    toast(`已生成 ${state.generatedSentences.length} 条句子`, 'success');
  } catch (error) {
    $('#gen-empty').textContent = '输入主题和数量后生成句子';
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

async function retrieveSentences() {
  if (!requireLogin()) return;
  const body = {
    limit: Number($('#ret-limit').value),
  };
  const topic = $('#ret-topic').value.trim();
  const difficulty = $('#ret-difficulty').value;
  const query = $('#ret-query').value.trim();
  if (topic) body.topic = topic;
  if (difficulty) body.difficulty = difficulty;
  if (query) body.query = query;
  const button = $('#btn-retrieve');
  setBusy(button, true, query ? '语义检索中...' : '检索中...');
  $('#ret-empty').textContent = '正在检索知识库...';
  $('#ret-empty').classList.remove('hidden');
  $('#ret-result').innerHTML = '';
  try {
    const data = await request('/sentences/retrieve', {
      method: 'POST',
      body,
    });
    state.retrievedSentences = data.sentences || [];
    if (!state.retrievedSentences.length) {
      $('#ret-empty').textContent = '知识库中没有符合条件的句子';
    }
    renderRetrievedSentences();
    toast(`检索到 ${state.retrievedSentences.length} 条句子`, 'success');
  } catch (error) {
    $('#ret-empty').textContent = '填写条件后点击“检索句子”';
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

async function playSentence(text, button) {
  if (!requireLogin()) return;
  setBusy(button, true, '合成中...');
  try {
    const response = await fetch('/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeader() },
      body: JSON.stringify({ text, format: 'mp3' }),
    });
    if (!response.ok) throw await errorFromResponse(response);
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    audio.addEventListener('ended', () => URL.revokeObjectURL(url), { once: true });
    try {
      await audio.play();
      toast('开始播放 TTS 音频', 'info');
    } catch (_) {
      URL.revokeObjectURL(url);
      toast('浏览器阻止了自动播放，请到“文字转语音”页面合成并点击播放器', 'error');
    }
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

/* ------------------------------ 文字转语音 ------------------------------ */

function renderTtsResult(blob, filename, info) {
  if (state.lastTtsUrl) URL.revokeObjectURL(state.lastTtsUrl);
  const url = URL.createObjectURL(blob);
  state.lastTtsUrl = url;
  state.lastTts = {
    blob,
    filename,
    mime: blob.type || 'audio/mpeg',
  };
  $('#tts-empty').classList.add('hidden');
  $('#tts-result').classList.remove('hidden');
  const audio = $('#tts-audio');
  audio.src = url;
  const download = $('#tts-download');
  download.href = url;
  download.download = filename;
  $('#tts-info').textContent = info;
  updateLastTtsButton();
}

async function synthesizeTts(stream) {
  if (!requireLogin()) return;
  const text = $('#tts-text').value.trim();
  if (!text) {
    toast('请填写合成文本', 'error');
    return;
  }
  const format = $('#tts-format').value;
  const body = {
    text,
    format,
    speed: Number($('#tts-speed').value),
    volume: Number($('#tts-volume').value),
  };
  const referenceId = $('#tts-reference').value.trim();
  if (referenceId) body.reference_id = referenceId;

  const button = stream ? $('#btn-tts-stream') : $('#btn-tts');
  setBusy(button, true, stream ? '流式合成中...' : '合成中...');
  const startedAt = performance.now();
  try {
    const response = await fetch(stream ? '/tts/stream' : '/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeader() },
      body: JSON.stringify(body),
    });
    if (!response.ok) throw await errorFromResponse(response);
    let blob;
    let chunkCount = 0;
    if (stream) {
      const reader = response.body.getReader();
      const chunks = [];
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        chunkCount += 1;
      }
      blob = new Blob(chunks, {
        type: response.headers.get('content-type') || 'application/octet-stream',
      });
    } else {
      blob = await response.blob();
    }
    const elapsed = ((performance.now() - startedAt) / 1000).toFixed(2);
    const filename = `speech.${format}`;
    let info = `${stream ? `流式接收 ${chunkCount} 块，` : ''}${(blob.size / 1024).toFixed(1)} KB，类型 ${blob.type || '-'}，耗时 ${elapsed} 秒`;
    if (format === 'pcm') {
      info += '。pcm 为原始音频，浏览器通常不能直接播放，请下载后处理。';
    }
    renderTtsResult(blob, filename, info);
    toast('语音合成完成', 'success');
  } catch (error) {
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

/* ------------------------------ 场景自由对话 ------------------------------ */

function renderScenarioList() {
  const container = $('#scenario-list');
  if (!state.tokens || !state.tokens.access_token) {
    container.innerHTML = '<div class="empty">登录后加载预设场景</div>';
    return;
  }
  if (!state.scenarios.length) {
    container.innerHTML = '<div class="empty">暂无预设场景，请点击“刷新场景”</div>';
    return;
  }
  container.innerHTML = state.scenarios.map((scenario) => `
    <article class="scenario-card">
      <div>
        <h4>${escapeHtml(scenario.title)}</h4>
        <div class="scenario-id">${escapeHtml(scenario.id)}</div>
      </div>
      <div class="scenario-desc">${escapeHtml(scenario.background)}</div>
      <div class="scenario-roles">
        <span class="badge badge-info">AI：${escapeHtml(scenario.ai_role)}</span>
        <span class="badge badge-muted">你：${escapeHtml(scenario.user_role)}</span>
      </div>
      <div class="scenario-task"><strong>任务：</strong>${escapeHtml(scenario.task)}</div>
      <ul class="scenario-req">
        ${(scenario.requirements || []).map((item) => `<li>${escapeHtml(item)}</li>`).join('')}
      </ul>
      <button class="btn btn-primary btn-sm btn-start-scenario" type="button"
        data-scenario-id="${escapeHtml(scenario.id)}">开始这个场景</button>
    </article>
  `).join('');
}

async function loadScenarios(silent = false) {
  if (!state.tokens || !state.tokens.access_token) {
    renderScenarioList();
    return;
  }
  try {
    const data = await request('/conversations/scenarios');
    state.scenarios = data.scenarios || [];
    renderScenarioList();
  } catch (error) {
    if (!silent) toast(error.message, 'error');
  }
}

function setCurrentConversation(data) {
  if (!data) {
    state.currentConversation = null;
    return;
  }
  state.currentConversation = {
    id: data.conversation_id,
    scenario: data.scenario,
    messages: data.messages || [],
    task: data.task || {
      completed: false,
      progress: '',
      missing: [],
      hint: '',
    },
    created_at: data.created_at,
    updated_at: data.updated_at,
    expires_at: data.expires_at,
  };
}

function renderConversation() {
  const conversation = state.currentConversation;
  const title = $('#conv-title');
  const meta = $('#conv-meta');
  const taskPanel = $('#conv-task-panel');
  const messagesEl = $('#conv-messages');
  const input = $('#conv-input');
  const sendButton = $('#btn-send-conv');
  const deleteButton = $('#btn-delete-conv');

  if (!conversation) {
    title.textContent = '自由对话';
    meta.textContent = state.tokens ? '选择上方场景开始对话' : '请先登录';
    taskPanel.classList.add('hidden');
    messagesEl.innerHTML = '<div class="empty">尚未开始对话</div>';
    input.value = '';
    input.disabled = true;
    sendButton.disabled = true;
    deleteButton.classList.add('hidden');
    return;
  }

  title.textContent = conversation.scenario ? conversation.scenario.title : '自由对话';
  const roles = conversation.scenario
    ? `AI：${conversation.scenario.ai_role} · 你：${conversation.scenario.user_role}`
    : '';
  const expires = conversation.expires_at
    ? ` · 有效至 ${formatTime(conversation.expires_at)}`
    : '';
  meta.textContent = `${roles}${expires}`;
  deleteButton.classList.remove('hidden');

  const task = conversation.task || {};
  taskPanel.classList.remove('hidden');
  taskPanel.classList.toggle('completed', Boolean(task.completed));
  const statusBadge = $('#conv-task-status');
  statusBadge.textContent = task.completed ? '任务已完成' : '任务进行中';
  statusBadge.className = `badge ${task.completed ? 'badge-success' : 'badge-warning'}`;
  $('#conv-task-progress').textContent = task.progress || '';
  const missingList = $('#conv-task-missing');
  const missing = Array.isArray(task.missing) ? task.missing : [];
  if (!missing.length) {
    missingList.innerHTML = '<li>全部要求已满足</li>';
  } else {
    missingList.innerHTML = missing.map((item) => `<li>${escapeHtml(item)}</li>`).join('');
  }
  $('#conv-task-hint').textContent = task.hint || '';

  const messages = conversation.messages || [];
  if (!messages.length) {
    messagesEl.innerHTML = '<div class="empty">还没有消息</div>';
  } else {
    messagesEl.innerHTML = messages.map((message) => `
      <div class="message ${message.role === 'user' ? 'user' : 'assistant'}">
        <div class="message-role">${message.role === 'user' ? '你' : 'AI'}</div>
        <div class="message-content">${escapeHtml(message.content)}</div>
        <div class="message-time">${escapeHtml(formatTime(message.created_at))}</div>
      </div>
    `).join('');
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }
  input.disabled = false;
  sendButton.disabled = false;
}

function renderConversationList(items) {
  const container = $('#conv-list');
  if (!state.tokens || !state.tokens.access_token) {
    container.innerHTML = '<div class="empty">登录后查看对话</div>';
    return;
  }
  if (!items || !items.length) {
    container.innerHTML = '<div class="empty">暂无对话</div>';
    return;
  }
  const currentId = state.currentConversation ? state.currentConversation.id : null;
  container.innerHTML = items.map((item) => `
    <div class="conv-list-item ${item.conversation_id === currentId ? 'current' : ''}">
      <div class="conv-list-title">${escapeHtml(item.scenario_title)}</div>
      <div class="conv-list-meta">
        <span class="badge ${item.task_completed ? 'badge-success' : 'badge-muted'}">${item.task_completed ? '已完成' : '进行中'}</span>
        <span>${escapeHtml(item.message_count)} 条消息</span>
        <span>${escapeHtml(formatTime(item.updated_at))}</span>
      </div>
      <div class="conv-list-actions">
        <button class="btn btn-secondary btn-sm btn-open-conv" type="button"
          data-conversation-id="${escapeHtml(item.conversation_id)}">打开</button>
        <button class="btn btn-ghost btn-sm btn-delete-conv-item" type="button"
          data-conversation-id="${escapeHtml(item.conversation_id)}">删除</button>
      </div>
    </div>
  `).join('');
}

async function loadConversationList(silent = false) {
  if (!state.tokens || !state.tokens.access_token) {
    renderConversationList([]);
    return;
  }
  try {
    const data = await request('/conversations');
    renderConversationList(data.conversations || []);
  } catch (error) {
    if (!silent) toast(error.message, 'error');
  }
}

async function createConversation(scenarioId) {
  if (!requireLogin()) return;
  try {
    const data = await request('/conversations', {
      method: 'POST',
      body: { scenario_id: scenarioId },
    });
    setCurrentConversation({
      ...data,
      created_at: data.created_at || new Date().toISOString(),
      updated_at: data.updated_at || new Date().toISOString(),
    });
    renderConversation();
    await loadConversationList(true);
    toast('对话已创建，可以开始聊天了', 'success');
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function loadConversation(conversationId) {
  if (!requireLogin()) return;
  try {
    const data = await request(`/conversations/${encodeURIComponent(conversationId)}`);
    setCurrentConversation(data);
    renderConversation();
    await loadConversationList(true);
  } catch (error) {
    if (error.status === 404) {
      state.currentConversation = null;
      renderConversation();
      await loadConversationList(true);
    }
    toast(error.message, 'error');
  }
}

async function sendConversationMessage() {
  if (!requireLogin()) return;
  const input = $('#conv-input');
  const content = input.value.trim();
  if (!content) {
    toast('请输入消息内容', 'error');
    return;
  }
  const conversation = state.currentConversation;
  if (!conversation) {
    toast('请先选择场景开始对话', 'error');
    return;
  }
  const button = $('#btn-send-conv');
  setBusy(button, true, '回复中...');
  try {
    const data = await request(
      `/conversations/${encodeURIComponent(conversation.id)}/messages`,
      { method: 'POST', body: { content } },
    );
    const userMessage = {
      role: 'user',
      content,
      created_at: new Date().toISOString(),
    };
    conversation.messages = conversation.messages || [];
    conversation.messages.push(userMessage, data.reply);
    conversation.task = data.task;
    conversation.expires_at = data.expires_at;
    input.value = '';
    renderConversation();
    if (data.task && data.task.just_completed) {
      toast('任务已完成！', 'success');
    } else if (data.task && data.task.completed) {
      toast('任务已完成，可以继续练习或结束对话', 'info');
    }
    await loadConversationList(true);
  } catch (error) {
    if (error.status === 404) {
      state.currentConversation = null;
      renderConversation();
      await loadConversationList(true);
    }
    toast(error.message, 'error');
  } finally {
    setBusy(button, false);
  }
}

async function refreshCurrentConversation() {
  if (!state.currentConversation) {
    toast('当前没有打开的对话', 'info');
    return;
  }
  await loadConversation(state.currentConversation.id);
}

async function deleteConversation(conversationId) {
  if (!requireLogin()) return;
  if (!window.confirm('确定结束并删除这个对话吗？')) return;
  try {
    await request(`/conversations/${encodeURIComponent(conversationId)}`, {
      method: 'DELETE',
    });
    if (state.currentConversation && state.currentConversation.id === conversationId) {
      state.currentConversation = null;
      renderConversation();
    }
    await loadConversationList(true);
    toast('对话已结束并删除', 'success');
  } catch (error) {
    toast(error.message, 'error');
  }
}

/* ------------------------------ 标签与初始化 ------------------------------ */

function switchTab(name) {
  $$('.tab-btn').forEach((button) => {
    button.classList.toggle('active', button.dataset.tab === name);
  });
  $$('.tab-panel').forEach((panel) => {
    panel.classList.toggle('active', panel.id === `tab-${name}`);
  });
  if (name === 'conversation' && state.tokens && state.tokens.access_token) {
    if (!state.scenarios.length) loadScenarios(true);
    loadConversationList(true);
  }
  if (name === 'speech') updateLastTtsButton();
}

function bindTabs() {
  $$('.tab-btn').forEach((button) => {
    button.addEventListener('click', () => switchTab(button.dataset.tab));
  });
}

function bindAuth() {
  $('#btn-send-code').addEventListener('click', sendCode);
  $('#btn-register').addEventListener('click', registerUser);
  $('#btn-login').addEventListener('click', loginUser);
  $('#btn-me').addEventListener('click', () => fetchMe(false));
  $('#btn-refresh').addEventListener('click', refreshTokens);
  $('#btn-logout').addEventListener('click', () => clearAuth(false));
}

function bindSpeech() {
  $('#speech-audio').addEventListener('change', updateSpeechFileLabel);
  $('#btn-speech-eval').addEventListener('click', evaluateSpeech);
  $('#btn-use-last-tts').addEventListener('click', useLastTtsForSpeech);
  $('#btn-speech-to-feedback').addEventListener('click', () => {
    fillFeedbackFromEvaluation();
    switchTab('feedback');
    toast('已带入评测结果，可以生成点评', 'info');
  });
}

function bindFeedback() {
  $('#btn-feedback').addEventListener('click', generateFeedback);
  $('#btn-feedback-stream').addEventListener('click', streamFeedback);
  $('#btn-feedback-sample').addEventListener('click', fillFeedbackSample);
}

function bindSentences() {
  $('#btn-gen-sentences').addEventListener('click', generateSentences);
  $('#btn-retrieve').addEventListener('click', retrieveSentences);
  const playHandler = (event) => {
    const button = event.target.closest('.btn-play-sentence');
    if (!button) return;
    const list = button.dataset.kind === 'generated'
      ? state.generatedSentences
      : state.retrievedSentences;
    const item = list[Number(button.dataset.index)];
    if (item) playSentence(item.sentence, button);
  };
  $('#gen-result').addEventListener('click', playHandler);
  $('#ret-result').addEventListener('click', playHandler);
}

function bindTts() {
  $('#btn-tts').addEventListener('click', () => synthesizeTts(false));
  $('#btn-tts-stream').addEventListener('click', () => synthesizeTts(true));
  $('#btn-tts-to-speech').addEventListener('click', useLastTtsForSpeech);
}

function bindConversation() {
  $('#scenario-list').addEventListener('click', (event) => {
    const button = event.target.closest('.btn-start-scenario');
    if (button) createConversation(button.dataset.scenarioId);
  });
  $('#conv-list').addEventListener('click', (event) => {
    const openButton = event.target.closest('.btn-open-conv');
    if (openButton) {
      loadConversation(openButton.dataset.conversationId);
      return;
    }
    const deleteButton = event.target.closest('.btn-delete-conv-item');
    if (deleteButton) {
      deleteConversation(deleteButton.dataset.conversationId);
    }
  });
  $('#btn-send-conv').addEventListener('click', sendConversationMessage);
  $('#conv-input').addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
      event.preventDefault();
      sendConversationMessage();
    }
  });
  $('#btn-refresh-conv').addEventListener('click', refreshCurrentConversation);
  $('#btn-delete-conv').addEventListener('click', () => {
    if (state.currentConversation) deleteConversation(state.currentConversation.id);
  });
  $('#btn-refresh-conv-list').addEventListener('click', () => loadConversationList(false));
  $('#btn-load-scenarios').addEventListener('click', () => loadScenarios(false));
}

async function init() {
  loadStoredAuth();
  bindTabs();
  bindAuth();
  bindSpeech();
  bindFeedback();
  bindSentences();
  bindTts();
  bindConversation();
  $('#health-badge').addEventListener('click', checkHealth);
  updateAuthUI();
  fillFeedbackSample();
  updateLastTtsButton();
  renderConversation();
  await checkHealth();

  if (state.tokens && state.tokens.access_token) {
    const user = await fetchMe(true);
    if (user) {
      await loadScenarios(true);
      await loadConversationList(true);
    }
  }
}

window.addEventListener('DOMContentLoaded', init);

'use strict';

/* ========= Настройки API ========= */
const API_BASE = '/api/v1';

/* ========= DOM ========= */
const rulesList = document.querySelector('.rules-list');

/* Редактирование существующего правила */
const editModal = document.getElementById('rule-config-modal');
const editFieldSelect = document.getElementById('edit-field-select');
const opSelect = document.getElementById('op-select');
const thresholdInput = document.getElementById('threshold-input');
const cancelBtn = document.getElementById('cancel-btn');
const saveBtn = document.getElementById('save-btn');

/* Добавление нового правила */
const addModal = document.getElementById('add-rule-modal');
const addRuleBtn = document.getElementById('add-rule-btn');
const addNameInput = document.getElementById('rule-name-input');
const addFieldSelect = document.getElementById('add-field-select');
const addOpSelect = document.getElementById('add-op-select');
const addThresholdInput = document.getElementById('add-threshold-input');
const addCancelBtn = document.getElementById('add-cancel-btn');
const addSaveBtn = document.getElementById('add-save-btn');

/* ========= Состояние ========= */
let RULES = [];
let currentRuleId = null;

/* ========= Утилиты ========= */
function toggleIndicator(el, enabled) {
  if (!el) return;
  if (enabled) { el.classList.add('is-on'); el.setAttribute('aria-checked','true'); }
  else { el.classList.remove('is-on'); el.setAttribute('aria-checked','false'); }
}
function byId(id){ return RULES.find(r => String(r.id) === String(id)); }
function replaceRuleInState(rule){
  const idx = RULES.findIndex(r => r.id === rule.id);
  if (idx >= 0) RULES[idx] = rule; else RULES.push(rule);
}

/* ========= API ========= */
async function api(path, opts = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method: opts.method || 'GET',
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    credentials: 'include'
  });
  if (!res.ok) {
    const text = await res.text().catch(()=> '');
    throw new Error(`${res.status} ${res.statusText}: ${text || 'API error'}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

const RulesAPI = {
  list: () => api('/rules/'),
  create: (payload) => api('/rules/', { method:'POST', body: payload }),
  update: (id, payload) => api(`/rules/${id}`, { method:'PUT', body: payload }),
  toggle: (id, enabled) => api(`/rules/${id}/toggle?enabled=${enabled}`, { method:'POST' }),
  remove: (id) => api(`/rules/${id}`, { method:'DELETE' })
};

/* ========= RuleResponse <-> UI ========= */
function toUI(ruleResp){
  const cfg = ruleResp?.config || {};
  return {
    id: ruleResp.id,
    name: ruleResp.name ?? '',
    enabled: ruleResp.enabled ?? true,
    field: cfg.field ?? 'timestamp',
    op: cfg.op ?? '>',
    value: Number(cfg.value ?? 10)
  };
}
function toCreatePayload({name, field, op, value, enabled}){
  return { name: name ?? '', type: 'threshold', config: { field, op, value }, enabled: !!enabled };
}
function toUpdatePayload({field, op, value}){ return { config: { field, op, value } }; }

/* ========= Рендер правил ========= */
function ruleItemHTML(rule) {
  const title = (rule.name || 'Без названия');
  const onClass = rule.enabled ? 'is-on' : '';
  const aria = rule.enabled ? 'true' : 'false';
  return `
    <div class="rule-item" data-rule="${rule.id}">
      <button class="rule-btn" type="button" data-rule="${rule.id}">
        <span>${title}</span>
        <span class="rule-status ${onClass}" role="checkbox"
              aria-checked="${aria}"
              tabindex="0" aria-label="Включить правило"></span>
      </button>
      <button class="rule-delete" type="button" data-rule="${rule.id}" aria-label="Удалить правило ${title}"></button>
    </div>
  `.trim();
}
function renderRules() {
  rulesList.innerHTML = [...RULES].sort((a,b)=>Number(a.id)-Number(b.id)).map(ruleItemHTML).join('\n');
}

/* ========= Делегирование по правилам ========= */
rulesList.addEventListener('click', async (e) => {
  const delBtn = e.target.closest('.rule-delete');
  if (delBtn) {
    const id = delBtn.dataset.rule;
    const backup = RULES.slice();
    RULES = RULES.filter(r => String(r.id)!==String(id));
    renderRules();
    try { await RulesAPI.remove(id); }
    catch (err){ console.error(err); RULES = backup; renderRules(); alert('Не удалось удалить правило'); }
    return;
  }

  const indicator = e.target.closest('.rule-status');
  const btn = e.target.closest('.rule-btn');
  if (indicator && btn) {
    e.stopPropagation();
    const id = btn.dataset.rule;
    const rule = byId(id); if (!rule) return;
    const old = rule.enabled;
    rule.enabled = !old;
    toggleIndicator(indicator, rule.enabled);
    try { await RulesAPI.toggle(id, rule.enabled); }
    catch (err){ console.error(err); rule.enabled = old; toggleIndicator(indicator, old); alert('Не удалось изменить статус правила'); }
    return;
  }

  if (btn) openEditModal(btn.dataset.rule);
});

rulesList.addEventListener('keydown', (e) => {
  const indicator = e.target.closest('.rule-status');
  const btn = e.target.closest('.rule-btn');
  if (indicator && btn && (e.key === ' ' || e.key === 'Spacebar' || e.key === 'Enter')) {
    e.preventDefault(); e.stopPropagation(); indicator.click();
  }
});

/* ========= Редактирование ========= */
function openEditModal(id) {
  const rule = byId(id); if (!rule) return;
  currentRuleId = rule.id;
  if (editFieldSelect) editFieldSelect.value = rule.field;
  opSelect.value = rule.op;
  thresholdInput.value = rule.value;
  editModal.classList.add('is-open');
  editModal.setAttribute('aria-hidden','false');
  setTimeout(() => thresholdInput.focus(), 0);
}
function closeEditModal() {
  editModal.classList.remove('is-open');
  editModal.setAttribute('aria-hidden','true');
  currentRuleId = null;
}
async function saveEditModal() {
  if (currentRuleId == null) return;
  const field = editFieldSelect ? editFieldSelect.value : 'timestamp';
  const op = opSelect.value;
  const value = Number(thresholdInput.value)||0;

  const rule = byId(currentRuleId);
  const backup = { field: rule.field, op: rule.op, value: rule.value };
  Object.assign(rule, { field, op, value });
  renderRules();

  try {
    const updated = await RulesAPI.update(currentRuleId, toUpdatePayload({field,op,value}));
    if (updated && updated.id!=null) replaceRuleInState(toUI(updated));
    closeEditModal();
  } catch (err){
    console.error(err);
    Object.assign(rule, backup);
    renderRules();
    alert('Не удалось сохранить изменения');
  }
}
saveBtn.addEventListener('click', saveEditModal);
cancelBtn.addEventListener('click', closeEditModal);
editModal.addEventListener('click', (e) => { if (e.target.classList.contains('modal__backdrop')) closeEditModal(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && editModal.classList.contains('is-open')) closeEditModal(); });
thresholdInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') saveEditModal(); });

/* ========= Добавление ========= */
function openAddModal() {
  addNameInput.value = '';
  addFieldSelect.value = 'timestamp';
  addOpSelect.value = '>';
  addThresholdInput.value = 10;
  addModal.classList.add('is-open');
  addModal.setAttribute('aria-hidden','false');
  setTimeout(()=> addNameInput.focus(), 0);
}
function closeAddModal() { addModal.classList.remove('is-open'); addModal.setAttribute('aria-hidden','true'); }
async function saveAddModal() {
  const payload = toCreatePayload({
    name: (addNameInput.value||'').trim(),
    field: addFieldSelect.value,
    op: addOpSelect.value,
    value: Number(addThresholdInput.value)||0,
    enabled: true
  });

  try {
    const created = await RulesAPI.create(payload);
    RULES.push(toUI(created));
    renderRules();
    closeAddModal();
  } catch (err){
    console.error(err);
    alert('Не удалось создать правило');
  }
}
addRuleBtn?.addEventListener('click', openAddModal);
addSaveBtn?.addEventListener('click', saveAddModal);
addCancelBtn?.addEventListener('click', closeAddModal);
addModal?.addEventListener('click', (e) => { if (e.target.classList.contains('modal__backdrop')) closeAddModal(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && addModal.classList.contains('is-open')) closeAddModal(); });
addThresholdInput?.addEventListener('keydown', (e) => { if (e.key === 'Enter') saveAddModal(); });

/* ========= Инициализация правил ========= */
async function initRules(){
  try {
    const list = await RulesAPI.list();
    RULES = Array.isArray(list) ? list.map(toUI) : [];
    renderRules();
  } catch (err){
    console.error(err);
    alert('Не удалось загрузить правила');
  }
}

/* ========= Транзакции (таблица) ========= */
const TX_POLL_MS = 3000;
const TX_LIMIT   = 10;
let   txTimer    = null;
let   txAbort    = null;

const txBody = document.getElementById('tx-body');

function fmtAmount(v) {
  if (v == null || v === '') return '';
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : String(v);
}
function safe(v){ return v == null ? '' : String(v); }

// нормализация (берём status в последний столбец)
function normalizeTx(raw) {
  const t = raw?.transaction ? raw.transaction : raw;
  const payload = t?.payload || {};
  const result  = t?.result || {};

  const transaction_id =
    t?.tx_id ?? t?.transaction_id ?? payload.transaction_id ?? payload.id ?? '';

  const timestamp =
    payload.timestamp ?? t?.created_at ?? t?.timestamp ?? payload.time ?? '';

  const sender_account =
    payload.sender_account ?? payload.from_account ?? payload.source_account ?? '';

  const receiver_account =
    payload.receiver_account ?? payload.to_account ?? payload.destination_account ?? '';

  const amount = payload.amount ?? t?.amount ?? '';

  const transaction_type =
    payload.transaction_type ?? payload.type ?? t?.type ?? '';

  const status =
    t?.status ?? raw?.status ?? (typeof result.alert !== 'undefined' ? (result.alert ? 'alert' : 'done') : '');

  return {
    transaction_id,
    timestamp,
    sender_account,
    receiver_account,
    amount,
    transaction_type,
    status
  };
}

function txRowHTML(raw) {
  const tx = normalizeTx(raw);
  // добавляем data-tx-id и класс для делегирования клика
  return `<tr class="tx-row" data-tx-id="${safe(tx.transaction_id)}">
    <td>${safe(tx.transaction_id)}</td>
    <td>${safe(tx.timestamp)}</td>
    <td>${safe(tx.sender_account)}</td>
    <td>${safe(tx.receiver_account)}</td>
    <td>${fmtAmount(tx.amount)}</td>
    <td>${safe(tx.transaction_type)}</td>
    <td>${safe(tx.status)}</td>
  </tr>`;
}

async function fetchTransactions() {
  if (txAbort) txAbort.abort();
  txAbort = new AbortController();
  const url = `${API_BASE}/transactions/?limit=${TX_LIMIT}`;
  const res = await fetch(url, { signal: txAbort.signal });
  if (!res.ok) {
    const text = await res.text().catch(()=> '');
    throw new Error(`${res.status} ${res.statusText}: ${text || 'transactions fetch error'}`);
  }
  return res.json();
}

function sortByTimestampDesc(list) {
  return [...list].sort((a,b) => {
    const aN = normalizeTx(a);
    const bN = normalizeTx(b);
    const ta = Date.parse(aN.timestamp || '') || 0;
    const tb = Date.parse(bN.timestamp || '') || 0;
    return tb - ta;
  });
}

async function renderTransactionsOnce() {
  if (!txBody) return;
  try {
    const raw = await fetchTransactions();
    const list = Array.isArray(raw) ? raw : (Array.isArray(raw.items) ? raw.items : []);
    const top = sortByTimestampDesc(list).slice(0, TX_LIMIT);

    if (top.length === 0) {
      txBody.innerHTML = `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Нет данных</td></tr>`;
      return;
    }

    txBody.innerHTML = top.map(txRowHTML).join('');
  } catch (e) {
    console.error('Transactions update failed:', e);
    txBody.innerHTML = `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Ошибка загрузки</td></tr>`;
  }
}

function startTransactionsPolling() {
  stopTransactionsPolling();
  renderTransactionsOnce();
  txTimer = setInterval(renderTransactionsOnce, TX_POLL_MS);
}
function stopTransactionsPolling() {
  if (txTimer) { clearInterval(txTimer); txTimer = null; }
  if (txAbort) { txAbort.abort(); txAbort = null; }
}
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') startTransactionsPolling();
  else stopTransactionsPolling();
});

/* ====== КЛИК ПО СТРОКЕ: Переход на страницу деталей ====== */
txBody?.addEventListener('click', (e) => {
  const tr = e.target.closest('tr.tx-row');
  if (!tr) return;
  const txId = tr.dataset.txId;
  if (!txId) return;
  // отдаём страницу app/static/transactions.html через твой роутер
  window.location.href = `/api/v1/admin/transactions?tx_id=${encodeURIComponent(txId)}`;
});

/* ========= Старт ========= */
(async function init(){
  await initRules();
  startTransactionsPolling();
})();

/* ===== Экспорт CSV: кнопка + модалка ===== */
(function setupExportUI(){
  const API_BASE = '/api/v1';
  const header = document.querySelector('.table-header#table-title');
  if (!header) return;

  // Обёртка заголовка + кнопка
  header.style.display = 'flex';
  header.style.alignItems = 'center';
  header.style.justifyContent = 'space-between';
  header.style.gap = '12px';

  const titleSpan = document.createElement('span');
  titleSpan.textContent = header.textContent.trim() || 'Транзакции';
  header.textContent = '';
  header.appendChild(titleSpan);

  const btn = document.createElement('button');
  btn.className = 'btn';
  btn.type = 'button';
  btn.textContent = 'Скачать';
  header.appendChild(btn);

  // Модалка
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.id = 'export-modal';
  modal.setAttribute('aria-hidden','true');
  modal.innerHTML = `
    <div class="modal__backdrop" data-close></div>
    <div class="modal__dialog" role="dialog" aria-modal="true" aria-labelledby="export-title">
      <h2 id="export-title" style="margin-top:0">Скачать</h2>

      <div class="modal__row">
        <label class="modal__label" for="export-limit-input">Сколько последних транзакций?</label>
        <input type="number" id="export-limit-input" class="modal__input" value="10000" min="1" step="1" />
        <div style="color:var(--subtle); font-size:14px; margin-top:6px;">
          ≤ 10000 — из Redis, > 10000 — из БД
        </div>
      </div>

      <div class="modal__actions" style="display:flex; gap:8px; justify-content:flex-end;">
        <button type="button" class="btn" id="export-cancel">Отмена</button>
        <button type="button" class="btn" id="export-last">Скачать последние N</button>
        <button type="button" class="btn btn-primary" id="export-all">Скачать все</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);

  function openModal(){
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden','false');
    const inp = modal.querySelector('#export-limit-input');
    setTimeout(()=> inp && inp.select(), 0);
  }
  function closeModal(){
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden','true');
  }

  // Построение URL экспорта
  function buildUrl({source, limit}){
    const u = new URL(`${API_BASE}/admin/export/csv`, window.location.origin);
    u.searchParams.set('source', source);     // 'redis' | 'db'
    u.searchParams.set('limit', String(limit));
    return u.toString().replace(window.location.origin, ''); // относительный путь
  }

  // Триггер скачивания
  function download(url){
    // простой способ: редирект на streaming endpoint
    window.location.href = url;
  }

  // Обработчики модалки
  modal.addEventListener('click', (e)=>{
    if (e.target.matches('.modal__backdrop,[data-close]')) closeModal();
  });
  document.addEventListener('keydown', (e)=>{
    if (e.key === 'Escape' && modal.classList.contains('is-open')) closeModal();
  });

  btn.addEventListener('click', openModal);

  modal.querySelector('#export-cancel').addEventListener('click', closeModal);

  modal.querySelector('#export-last').addEventListener('click', ()=>{
    const v = parseInt(modal.querySelector('#export-limit-input').value, 10);
    const n = Number.isFinite(v) && v > 0 ? v : 10000;
    const source = n <= 10000 ? 'redis' : 'db';
    download(buildUrl({source, limit: n}));
    closeModal();
  });

  modal.querySelector('#export-all').addEventListener('click', ()=>{
    // «все» — берем из БД большим лимитом
    const BIG = 99999999;
    download(buildUrl({source:'db', limit: BIG}));
    closeModal();
  });
})();


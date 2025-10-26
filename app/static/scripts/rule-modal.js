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

/* ========= Транзакции (таблица) с пагинацией ========= */
const TX_PAGE_SIZE   = 10;
const TX_TOTAL_PAGES = 100; // как просил
const TX_POLL_MS     = 3000;

let   txTimer   = null;
let   txAbort   = null;
let   txPage    = 1;

const txBody  = document.getElementById('tx-body');
const tableCardEl = document.querySelector('.table-card');
let   txPagerEl = null;

/* утилиты */
function fmtAmount(v) {
  if (v == null || v === '') return '';
  const n = Number(v);
  return Number.isFinite(n) ? n.toFixed(2) : String(v);
}
function safe(v){ return v == null ? '' : String(v); }

/* нормализация входа (под твою таблицу) */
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

/* API: берём страницу через skip/limit */
async function fetchTransactionsPage(page) {
  if (txAbort) txAbort.abort();
  txAbort = new AbortController();

  const skip = (page - 1) * TX_PAGE_SIZE;
  const url = `${API_BASE}/transactions/?skip=${skip}&limit=${TX_PAGE_SIZE}`;
  const res = await fetch(url, { signal: txAbort.signal });
  if (!res.ok) {
    const text = await res.text().catch(()=> '');
    throw new Error(`${res.status} ${res.statusText}: ${text || 'transactions fetch error'}`);
  }
  return res.json();
}

/* сортируем по timestamp (на всякий) */
function sortByTimestampDesc(list) {
  return [...list].sort((a,b) => {
    const aN = normalizeTx(a);
    const bN = normalizeTx(b);
    const ta = Date.parse(aN.timestamp || '') || 0;
    const tb = Date.parse(bN.timestamp || '') || 0;
    return tb - ta;
  });
}

/* рендер одной страницы */
async function renderTransactionsPage(page) {
  if (!txBody) return;
  try {
    const raw = await fetchTransactionsPage(page);
    const list = Array.isArray(raw) ? raw : (Array.isArray(raw.items) ? raw.items : []);

    const rows = sortByTimestampDesc(list);
    if (rows.length === 0) {
      txBody.innerHTML = `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Нет данных</td></tr>`;
      return;
    }
    txBody.innerHTML = rows.map(txRowHTML).join('');
  } catch (e) {
    console.error('Transactions update failed:', e);
    txBody.innerHTML = `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Ошибка загрузки</td></tr>`;
  }
}

/* пэйджер */
function buildPager() {
  if (!tableCardEl) return;
  // если уже есть — не пересоздаём
  txPagerEl = tableCardEl.querySelector('.tx-pager');
  if (!txPagerEl) {
    txPagerEl = document.createElement('div');
    txPagerEl.className = 'tx-pager';
    txPagerEl.style.cssText = `
      display:flex; flex-wrap:wrap; gap:6px;
      border-top:1px solid var(--muted);
      padding:10px 14px; justify-content:center;
    `;
    // вставляем пэйджер ПОСЛЕ таблицы
    const wrap = tableCardEl.querySelector('.table-wrap');
    (wrap?.parentNode || tableCardEl).appendChild(txPagerEl);
  }
  txPagerEl.innerHTML = '';

  for (let i = 1; i <= TX_TOTAL_PAGES; i++) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = String(i);
    btn.style.cssText = `
      min-width:36px; height:32px;
      padding:0 8px; cursor:pointer;
      border:1px solid var(--muted); border-radius:8px;
      background:${i===txPage ? 'var(--btn-hover)' : 'var(--btn)'};
      color:${i===txPage ? 'var(--text)' : 'inherit'};
    `;
    btn.addEventListener('click', () => {
      txPage = i;
      renderTransactionsPage(txPage);
      // подсветку обновим без пересборки всего — но проще перерисовать:
      buildPager();
    });
    txPagerEl.appendChild(btn);
  }
}

/* автообновление текущей страницы */
function startTransactionsPolling() {
  stopTransactionsPolling();
  renderTransactionsPage(txPage);
  txTimer = setInterval(() => renderTransactionsPage(txPage), TX_POLL_MS);
}
function stopTransactionsPolling() {
  if (txTimer) { clearInterval(txTimer); txTimer = null; }
  if (txAbort) { txAbort.abort(); txAbort = null; }
}

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible') startTransactionsPolling();
  else stopTransactionsPolling();
});

/* клик по строке = переход в детали */
txBody?.addEventListener('click', (e) => {
  const tr = e.target.closest('tr.tx-row');
  if (!tr) return;
  const txId = tr.dataset.txId;
  if (txId) window.location.href = `/api/v1/admin/transactions?tx_id=${encodeURIComponent(txId)}`;
});

/* инициализация таблицы + пэйджера */
(function initTransactionsWithPager(){
  buildPager();
  startTransactionsPolling();
})();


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

/* ===== Экспорт CSV (упрощённый): "Скачать" + 2 кнопки ===== */
(function setupExportSimple(){
  const API_BASE = '/api/v1';
  const REDIS_LIMIT = 10000;
  const DB_LIMIT_ALL = 5000000;

  const header = document.querySelector('.table-header#table-title');
  if (!header) return;

  // делаем шапку флексом и переносим исходный текст в <span/>
  header.style.display = 'flex';
  header.style.alignItems = 'center';
  header.style.justifyContent = 'space-between';
  header.style.gap = '12px';
  const titleText = header.textContent.trim() || 'Транзакции';
  header.textContent = '';
  header.appendChild(Object.assign(document.createElement('span'), { textContent: titleText }));

  // "просто слово скачать" (делаем как ссылку)
  const linkBtn = document.createElement('button');
  linkBtn.type = 'button';
  linkBtn.textContent = 'Скачать';
  linkBtn.style.background = 'none';
  linkBtn.style.border = 'none';
  linkBtn.style.padding = '0';
  linkBtn.style.cursor = 'pointer';
  linkBtn.style.color = 'var(--subtle)';
  linkBtn.style.textDecoration = 'underline';
  linkBtn.style.font = 'inherit';
  header.appendChild(linkBtn);

  // модалка
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.id = 'export-modal';
  modal.setAttribute('aria-hidden','true');
  modal.innerHTML = `
    <div class="modal__backdrop" data-close></div>
    <div class="modal__dialog" role="dialog" aria-modal="true" aria-labelledby="export-title">
      <h2 id="export-title" style="margin-top:0">Скачать</h2>

      <div class="modal__row" style="color:var(--subtle); font-size:14px;">
        Выберите вариант выгрузки CSV.
      </div>

      <div class="modal__actions" style="display:flex; gap:8px; justify-content:flex-end;">
        <button type="button" class="btn" id="export-cancel">Отмена</button>
        <button type="button" class="btn" id="export-last">Скачать последние</button>
        <button type="button" class="btn btn-primary" id="export-all">Скачать все</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);

  function openModal(){
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden','false');
  }
  function closeModal(){
    modal.classList.remove('is-open');
    modal.setAttribute('aria-hidden','true');
  }
  function buildUrl({source, limit}){
    const u = new URL(`${API_BASE}/admin/export/csv`, window.location.origin);
    u.searchParams.set('source', source); // 'redis' | 'db'
    u.searchParams.set('limit', String(limit));
    return u.toString().replace(window.location.origin, '');
  }
  function download(url){
    window.location.href = url; // стрим начнётся сразу
  }

  // события
  linkBtn.addEventListener('click', openModal);
  modal.addEventListener('click', (e)=>{
    if (e.target.matches('.modal__backdrop,[data-close]')) closeModal();
  });
  document.addEventListener('keydown', (e)=>{
    if (e.key === 'Escape' && modal.classList.contains('is-open')) closeModal();
  });
  modal.querySelector('#export-cancel').addEventListener('click', closeModal);

  // «Скачать последние» — всегда Redis с лимитом 10000
  modal.querySelector('#export-last').addEventListener('click', ()=>{
    download(buildUrl({source:'redis', limit: REDIS_LIMIT}));
    closeModal();
  });

  // «Скачать все» — из БД лимитом 5 000 000
  modal.querySelector('#export-all').addEventListener('click', ()=>{
    download(buildUrl({source:'db', limit: DB_LIMIT_ALL}));
    closeModal();
  });
})();

/* ====== STATS v4: 2x2 сетка (таблица, правила / диаграмма, итоги) ====== */
(function setupStats2x2(){
  const API_BASE = '/api/v1';
  const POLL_MS  = 5000;

  // ключи -> русские подписи
  const ORDER = [
    ['processing','В обработке'],
    ['done','Завершено'],
    ['alerted','Сработали алерты'],
    ['reviewed','Проверено']
  ];

  // убрать старые вставки
  document.querySelectorAll('.stats-row,.stats-chart-card,.rules-stats-card').forEach(n=>n.remove());

  const container = document.querySelector('.page__container') || document.querySelector('.container');
  const tableCard = document.querySelector('.table-card');   // твоя основная таблица (первая)
  const rulesCard = document.querySelector('.rules-card');   // блок правил (справа)

  if (!container || !tableCard || !rulesCard) return;

  // левая НИЖНЯЯ — диаграмма
  const chartCard = document.createElement('article');
  chartCard.className = 'table-card stats-chart-card';
  chartCard.innerHTML = `
    <div class="table-header" style="display:flex;align-items:center;justify-content:space-between;">
      <span>Статистика за период</span>
      <span id="stats-total" style="color:var(--subtle);font-weight:500;font-size:14px;"></span>
    </div>
    <div class="stats-chart-body" style="padding:16px 18px 18px;">
      <div id="bars" style="display:flex;align-items:flex-end;gap:18px;height:220px;padding:8px 4px;"></div>
      <div id="bars-labels" style="display:flex;gap:18px;justify-content:space-between;margin-top:10px;font-size:13px;color:var(--subtle);"></div>
    </div>
  `;

  // правая НИЖНЯЯ — итоги
  const totalsCard = document.createElement('article');
  totalsCard.className = 'table-card rules-stats-card';
  totalsCard.innerHTML = `
    <div class="table-header">Итоги</div>
    <div style="padding:12px 16px;">
      <table style="width:100%;border-collapse:collapse;font-size:14px;">
        <tbody id="rules-stats-tbody"></tbody>
      </table>
    </div>
  `;

  // порядок DOM: таблица, правила, диаграмма, итоги
  // (грид сам разложит: верхний ряд — первые два, нижний — следующие два)
  if (rulesCard.nextSibling){
    container.insertBefore(chartCard, rulesCard.nextSibling);
  } else {
    container.appendChild(chartCard);
  }
  container.appendChild(totalsCard);

  // бежевые цвета столбиков, прямые (без скруглений)
  const COLORS = {
    processing: '#F0E6DC',
    done:       '#E8DBCF',
    alerted:    '#E6D6C8',
    reviewed:   '#E1D2C3'
  };

  async function fetchStats(){
    const res = await fetch(`${API_BASE}/transactions/stats`);
    if (!res.ok){
      const t = await res.text().catch(()=> '');
      throw new Error(`${res.status} ${res.statusText}: ${t}`);
    }
    return res.json();
  }

  function renderBars(stats){
    const barsEl   = chartCard.querySelector('#bars');
    const labelsEl = chartCard.querySelector('#bars-labels');
    const totalEl  = chartCard.querySelector('#stats-total');

    const vals  = ORDER.map(([k]) => Number(stats?.[k] || 0));
    const max   = Math.max(1, ...vals);
    const total = Number(stats?.total ?? vals.reduce((a,b)=>a+b,0));

    totalEl.textContent = `итого: ${total}`;
    barsEl.innerHTML = '';
    labelsEl.innerHTML = '';

    ORDER.forEach(([key, ru], i) => {
      const v = vals[i];
      const hPct = Math.round((v / max) * 100);

      const wrap = document.createElement('div');
      wrap.style.cssText = 'flex:1 1 0;display:flex;align-items:flex-end;justify-content:center;';

      const bar = document.createElement('div');
      bar.style.cssText = `
        width: 100%;
        max-width: 64px;
        height: ${hPct}%;
        background: ${COLORS[key] || '#E8DBCF'};
        border: 1px solid var(--muted);
        border-radius: 0; /* без скруглений */
        box-shadow: inset 0 4px 10px rgba(0,0,0,.04);
        display:flex;align-items:flex-end;justify-content:center;
      `;

      const tag = document.createElement('div');
      tag.textContent = v;
      tag.style.cssText = `
        margin:8px;
        padding:2px 8px;
        font-size:12px;
        background:#fff;
        border:1px solid var(--muted);
        border-radius:8px;
      `;
      if (hPct > 15 && v > 0) bar.appendChild(tag);

      wrap.appendChild(bar);
      barsEl.appendChild(wrap);

      const lbl = document.createElement('div');
      lbl.textContent = ru;
      lbl.style.cssText = 'flex:1 1 0;text-align:center;';
      labelsEl.appendChild(lbl);
    });
  }

  function renderTotals(stats){
    const tb = totalsCard.querySelector('#rules-stats-tbody');
    tb.innerHTML = '';
    ORDER.concat([['total','Итого']]).forEach(([k, ru]) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="padding:10px 0;border-bottom:1px solid var(--muted);color:var(--subtle);">${ru}</td>
        <td style="padding:10px 0;border-bottom:1px solid var(--muted);text-align:right;font-weight:600;">${Number(stats?.[k]||0)}</td>
      `;
      tb.appendChild(tr);
    });
  }

  async function updateOnce(){
    try{
      const stats = await fetchStats();
      renderBars(stats);
      renderTotals(stats);
    }catch(e){
      console.error('stats fetch failed', e);
    }
  }

  let timer=null;
  function start(){ stop(); updateOnce(); timer=setInterval(updateOnce, POLL_MS); }
  function stop(){ if (timer){ clearInterval(timer); timer=null; } }

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') start();
    else stop();
  });

  start();
})();

(function addLogsLink(){
  const head = document.querySelector('.table-header#table-title') || document.querySelector('.table-header');
  if (!head) return;

  // создаём ссылку
  const a = document.createElement('a');
  a.textContent = 'История логов';
  a.href = '/static/logs.html';          // <-- т.к. index.html лежит в static
  a.className = 'btn';
  a.style.marginRight = '8px';

  // если есть контейнер для "Скачать", ставим ссылку перед ним
  const downloadBlock = document.getElementById('download-controls');
  if (downloadBlock && downloadBlock.parentNode === head){
    head.insertBefore(a, downloadBlock);
  } else {
    head.appendChild(a);
  }
})();

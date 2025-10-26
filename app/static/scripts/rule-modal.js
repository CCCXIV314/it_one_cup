'use strict';

/* ===================== НАСТРОЙКИ ===================== */
const API_BASE = '/api/v1';

/* =================================================================
   БЛОК ПРАВИЛ
================================================================= */
const rulesList = document.querySelector('.rules-list');

/* Модалки редактирования */
const editModal = document.getElementById('rule-config-modal');
const editFieldSelect = document.getElementById('edit-field-select');
const opSelect = document.getElementById('op-select');
const thresholdInput = document.getElementById('threshold-input');
const cancelBtn = document.getElementById('cancel-btn');
const saveBtn = document.getElementById('save-btn');

/* Модалка добавления */
const addModal = document.getElementById('add-rule-modal');
const addRuleBtn = document.getElementById('add-rule-btn');
const addNameInput = document.getElementById('rule-name-input');
const addFieldSelect = document.getElementById('add-field-select');
const addOpSelect = document.getElementById('add-op-select');
const addThresholdInput = document.getElementById('add-threshold-input');
const addCancelBtn = document.getElementById('add-cancel-btn');
const addSaveBtn = document.getElementById('add-save-btn');

/* Состояние правил */
let RULES = [];
let currentRuleId = null;

/* Утилиты */
function toggleIndicator(el, enabled){
  if (!el) return;
  if (enabled){ el.classList.add('is-on'); el.setAttribute('aria-checked','true'); }
  else { el.classList.remove('is-on'); el.setAttribute('aria-checked','false'); }
}
function byId(id){ return RULES.find(r => String(r.id) === String(id)); }
function replaceRuleInState(rule){
  const i = RULES.findIndex(r => r.id === rule.id);
  if (i >= 0) RULES[i] = rule; else RULES.push(rule);
}

/* API helper */
async function api(path, opts = {}){
  const res = await fetch(`${API_BASE}${path}`, {
    method: opts.method || 'GET',
    headers: { 'Content-Type':'application/json', ...(opts.headers||{}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
    credentials: 'include'
  });
  if (!res.ok){
    const t = await res.text().catch(()=> '');
    throw new Error(`${res.status} ${res.statusText}: ${t || 'API error'}`);
  }
  return res.status === 204 ? null : res.json();
}

const RulesAPI = {
  list:   () => api('/rules/'),
  create: (payload)           => api('/rules/', { method:'POST', body: payload }),
  update: (id, payload)       => api(`/rules/${id}`, { method:'PUT',  body: payload }),
  toggle: (id, enabled)       => api(`/rules/${id}/toggle?enabled=${enabled}`, { method:'POST' }),
  remove: (id)                => api(`/rules/${id}`, { method:'DELETE' })
};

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
  return { name: name ?? '', type:'threshold', enabled: !!enabled, config:{ field, op, value } };
}
function toUpdatePayload({field, op, value}){ return { config:{ field, op, value } }; }

/* Разметка одного правила */
function ruleItemHTML(rule){
  const title = rule.name || 'Без названия';
  const onClass = rule.enabled ? 'is-on' : '';
  const aria = rule.enabled ? 'true' : 'false';
  return `
    <div class="rule-item" data-rule="${rule.id}">
      <button class="rule-btn" type="button" data-rule="${rule.id}">
        <span>${title}</span>
        <span class="rule-status ${onClass}" role="checkbox" aria-checked="${aria}" tabindex="0" aria-label="Включить правило"></span>
      </button>
      <button class="rule-delete" type="button" data-rule="${rule.id}" aria-label="Удалить правило ${title}"></button>
    </div>
  `.trim();
}

/* Рендер + ограничение до 10 видимых (остальное — скролл) */
function renderRules(){
  if (!rulesList) return;
  rulesList.innerHTML = [...RULES].sort((a,b)=>Number(a.id)-Number(b.id)).map(ruleItemHTML).join('\n');

  // ограничим высоту примерно на 10 элементов
  const items = rulesList.querySelectorAll('.rule-item');
  const visible = Math.min(10, items.length);
  if (items.length){
    const firstH = items[0].getBoundingClientRect().height || 56;
    const gap = parseFloat(getComputedStyle(rulesList).gap || '12');
    const totalH = visible * firstH + (visible - 1) * gap;
    rulesList.style.maxHeight = `${totalH}px`;
    rulesList.style.overflowY = items.length > 10 ? 'auto' : 'hidden';
  }
}

/* Делегирование по кликам в списке правил */
rulesList?.addEventListener('click', async (e)=>{
  const del = e.target.closest('.rule-delete');
  if (del){
    const id = del.dataset.rule;
    const backup = RULES.slice();
    RULES = RULES.filter(r => String(r.id)!==String(id));
    renderRules();
    try{ await RulesAPI.remove(id); }
    catch(err){ console.error(err); RULES = backup; renderRules(); alert('Не удалось удалить правило'); }
    return;
  }
  const indicator = e.target.closest('.rule-status');
  const btn = e.target.closest('.rule-btn');
  if (indicator && btn){
    e.stopPropagation();
    const id = btn.dataset.rule;
    const rule = byId(id); if (!rule) return;
    const old = rule.enabled;
    rule.enabled = !old;
    toggleIndicator(indicator, rule.enabled);
    try{ await RulesAPI.toggle(id, rule.enabled); }
    catch(err){ console.error(err); rule.enabled = old; toggleIndicator(indicator, old); alert('Не удалось изменить статус'); }
    return;
  }
  if (btn) openEditModal(btn.dataset.rule);
});
rulesList?.addEventListener('keydown', (e)=>{
  const indicator = e.target.closest('.rule-status');
  const btn = e.target.closest('.rule-btn');
  if (indicator && btn && (e.key===' ' || e.key==='Spacebar' || e.key==='Enter')){
    e.preventDefault(); e.stopPropagation(); indicator.click();
  }
});

/* Модалки правил */
function openEditModal(id){
  const rule = byId(id); if (!rule) return;
  currentRuleId = rule.id;
  if (editFieldSelect) editFieldSelect.value = rule.field;
  opSelect.value = rule.op;
  thresholdInput.value = rule.value;
  editModal.classList.add('is-open'); editModal.setAttribute('aria-hidden','false');
  setTimeout(()=> thresholdInput.focus(), 0);
}
function closeEditModal(){ editModal.classList.remove('is-open'); editModal.setAttribute('aria-hidden','true'); currentRuleId = null; }
async function saveEditModal(){
  if (currentRuleId == null) return;
  const field = editFieldSelect ? editFieldSelect.value : 'timestamp';
  const op = opSelect.value;
  const value = Number(thresholdInput.value)||0;

  const rule = byId(currentRuleId);
  const backup = { field: rule.field, op: rule.op, value: rule.value };
  Object.assign(rule, { field, op, value }); renderRules();

  try{
    const updated = await RulesAPI.update(currentRuleId, toUpdatePayload({field,op,value}));
    if (updated && updated.id!=null) replaceRuleInState(toUI(updated));
    closeEditModal();
  }catch(err){
    console.error(err);
    Object.assign(rule, backup); renderRules();
    alert('Не удалось сохранить изменения');
  }
}
saveBtn?.addEventListener('click', saveEditModal);
cancelBtn?.addEventListener('click', closeEditModal);
editModal?.addEventListener('click', (e)=>{ if (e.target.classList.contains('modal__backdrop')) closeEditModal(); });
document.addEventListener('keydown', (e)=>{ if (e.key==='Escape' && editModal?.classList.contains('is-open')) closeEditModal(); });
thresholdInput?.addEventListener('keydown', (e)=>{ if (e.key==='Enter') saveEditModal(); });

function openAddModal(){
  addNameInput.value = '';
  addFieldSelect.value = 'timestamp';
  addOpSelect.value = '>';
  addThresholdInput.value = 10;
  addModal.classList.add('is-open'); addModal.setAttribute('aria-hidden','false');
  setTimeout(()=> addNameInput.focus(), 0);
}
function closeAddModal(){ addModal.classList.remove('is-open'); addModal.setAttribute('aria-hidden','true'); }
async function saveAddModal(){
  const payload = toCreatePayload({
    name:(addNameInput.value||'').trim(),
    field:addFieldSelect.value, op:addOpSelect.value,
    value:Number(addThresholdInput.value)||0, enabled:true
  });
  try{
    const created = await RulesAPI.create(payload);
    RULES.push(toUI(created)); renderRules(); closeAddModal();
  }catch(err){ console.error(err); alert('Не удалось создать правило'); }
}
addRuleBtn?.addEventListener('click', openAddModal);
addSaveBtn?.addEventListener('click', saveAddModal);
addCancelBtn?.addEventListener('click', closeAddModal);
addModal?.addEventListener('click', (e)=>{ if (e.target.classList.contains('modal__backdrop')) closeAddModal(); });
document.addEventListener('keydown', (e)=>{ if (e.key==='Escape' && addModal?.classList.contains('is-open')) closeAddModal(); });
addThresholdInput?.addEventListener('keydown', (e)=>{ if (e.key==='Enter') saveAddModal(); });

async function initRules(){
  try{
    const list = await RulesAPI.list();
    RULES = Array.isArray(list) ? list.map(toUI) : [];
    renderRules();
  }catch(err){ console.error(err); alert('Не удалось загрузить правила'); }
}

/* =================================================================
   ТРАНЗАКЦИИ: ЖИВАЯ ПАГИНАЦИЯ (10/стр, до 1000 стр), «В КОНЕЦ»
================================================================= */
const TX_PAGE_SIZE = 10;
const TX_MAX_PAGES = 1000;
const TX_POLL_MS   = 3000;

let txPage = 1;

// knownTotalPages — минимально известное кол-во страниц (растёт по мере поступления данных)
let knownTotalPages = 1;
// exactTotalPages  — точное число страниц (когда сможем вычислить)
let exactTotalPages = null;

const pageCache = new Map(); // page -> rows[]

let txTimer = null;
let txAbort = null;

const txBody = document.getElementById('tx-body');
const tableCardEl = document.querySelector('.table-card');
let pagerRoot = null;

/* Утилиты таблицы */
function fmtAmount(v){ if (v == null || v === '') return ''; const n = Number(v); return Number.isFinite(n) ? n.toFixed(2) : String(v); }
function safe(v){ return v == null ? '' : String(v); }

function normalizeTx(raw){
  const t = raw?.transaction ? raw.transaction : raw;
  const p = t?.payload || {};
  const r = t?.result || {};
  return {
    transaction_id: t?.tx_id ?? t?.transaction_id ?? p.transaction_id ?? p.id ?? '',
    timestamp:      p.timestamp ?? t?.created_at ?? t?.timestamp ?? p.time ?? '',
    sender_account: p.sender_account ?? p.from_account ?? p.source_account ?? '',
    receiver_account: p.receiver_account ?? p.to_account ?? p.destination_account ?? '',
    amount:         p.amount ?? t?.amount ?? '',
    transaction_type: p.transaction_type ?? p.type ?? t?.type ?? '',
    status:         t?.status ?? raw?.status ?? (typeof r.alert !== 'undefined' ? (r.alert ? 'alert' : 'done') : ''),
  };
}
function txRowHTML(raw){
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
function sortByTimestampDesc(list){
  return [...list].sort((a,b)=>{
    const aN = normalizeTx(a), bN = normalizeTx(b);
    const ta = Date.parse(aN.timestamp||'')||0, tb = Date.parse(bN.timestamp||'')||0;
    return tb - ta;
  });
}

/* Фетч страницы (пробуем skip/offset/page), возвращаем данные + total-хинт */
async function fetchPageFromServer(page){
  if (txAbort) txAbort.abort();
  txAbort = new AbortController();

  const size = TX_PAGE_SIZE;
  const skip = (page - 1) * size;

  const variants = [
    `${API_BASE}/transactions/?skip=${skip}&limit=${size}`,
    `${API_BASE}/transactions/?offset=${skip}&limit=${size}`,
    `${API_BASE}/transactions/?page=${page}&limit=${size}`,
  ];

  let data=null, res=null, lastErr=null;
  for (const url of variants){
    try{
      res = await fetch(url, { signal: txAbort.signal });
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      data = await res.json();
      break;
    }catch(e){ lastErr = e; }
  }
  if (data == null) throw lastErr || new Error('transactions fetch error');

  const items = Array.isArray(data) ? data
              : Array.isArray(data.items) ? data.items
              : Array.isArray(data.data) ? data.data
              : [];

  const rows = sortByTimestampDesc(items);

  // тотал из заголовков/тела, если бэк его отдаёт
  let hdrTotal = null;
  try {
    const v = res?.headers?.get('X-Total-Count') || res?.headers?.get('X-Total');
    if (v != null) hdrTotal = Number(v);
    if (!Number.isFinite(hdrTotal)) hdrTotal = null;
  } catch {}
  const bodyTotal = Number(data.total ?? data.count ?? '');
  const totalHint = Number.isFinite(bodyTotal) ? bodyTotal : hdrTotal;

  return { rows, totalHint, skip };
}

/* Отрисовка и поддержка числа страниц */
async function renderPage(page){
  // из кэша или сетки
  let cached = pageCache.get(page);
  let totalHint = null, skip = (page-1)*TX_PAGE_SIZE;

  if (!cached){
    const resp = await fetchPageFromServer(page);
    cached = resp.rows;
    totalHint = resp.totalHint;
    skip = resp.skip;
    pageCache.set(page, cached);
  }

  // рисуем
  txBody.innerHTML = cached.length
    ? cached.map(txRowHTML).join('')
    : `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Нет данных</td></tr>`;

  // если сервер сообщил total — зафиксируем точное
  if (Number.isFinite(totalHint)){
    const pages = Math.max(1, Math.ceil(totalHint / TX_PAGE_SIZE));
    exactTotalPages  = Math.min(pages, TX_MAX_PAGES);
    knownTotalPages  = Math.max(knownTotalPages, exactTotalPages);
    renderPager(); highlightPager(); return;
  }

  // иначе «появление» страниц по факту
  if (cached.length === TX_PAGE_SIZE){
    // на этой странице ровно 10 — значит потенциально есть следующая
    if (page + 1 > knownTotalPages && knownTotalPages < TX_MAX_PAGES){
      knownTotalPages = page + 1;
      renderPager();
    }
    // уточним «в конец» фоном
    if (exactTotalPages == null) discoverTotalPages();
  } else {
    // страница неполная — это последняя
    exactTotalPages = page;
    knownTotalPages = Math.max(knownTotalPages, exactTotalPages);
    renderPager();
  }
  highlightPager();
}

/* Поиск последней страницы (экспонента + бинарный) */
let discovering = false;
async function discoverTotalPages(){
  if (discovering || exactTotalPages != null) return;
  discovering = true;
  try{
    let lo = 1;
    let hi = Math.max(knownTotalPages, 2);

    let list = pageCache.get(hi) || (await fetchPageFromServer(hi)).rows;
    pageCache.set(hi, list);

    while (list.length === TX_PAGE_SIZE && hi < TX_MAX_PAGES){
      lo = hi;
      hi = Math.min(TX_MAX_PAGES, hi * 2);
      list = pageCache.get(hi) || (await fetchPageFromServer(hi)).rows;
      pageCache.set(hi, list);
    }

    // бинарный поиск первой неполной страницы
    let left = lo + 1, right = hi, lastFull = lo;
    while (left <= right){
      const mid = Math.floor((left + right) / 2);
      const midList = pageCache.get(mid) || (await fetchPageFromServer(mid)).rows;
      pageCache.set(mid, midList);

      if (midList.length === TX_PAGE_SIZE){ lastFull = mid; left = mid + 1; }
      else { right = mid - 1; }
    }

    const next = pageCache.get(lastFull + 1) || (await fetchPageFromServer(lastFull + 1)).rows;
    pageCache.set(lastFull + 1, next);

    exactTotalPages = next.length < TX_PAGE_SIZE ? (lastFull + 1) : Math.min(TX_MAX_PAGES, lastFull + 2);
    knownTotalPages = Math.max(knownTotalPages, exactTotalPages);
    renderPager();
    highlightPager();
  }catch(e){
    console.warn('discoverTotalPages failed:', e);
  }finally{
    discovering = false;
  }
}

/* Пейджер */
function ensurePagerRoot(){
  if (!tableCardEl) return null;
  if (!pagerRoot){
    pagerRoot = document.createElement('div');
    pagerRoot.className = 'tx-pager';
    Object.assign(pagerRoot.style, {
      display:'flex', flexWrap:'wrap', gap:'6px',
      borderTop:'1px solid var(--muted)', padding:'10px 14px',
      justifyContent:'center', background:'var(--card)', userSelect:'none'
    });
    const wrap = tableCardEl.querySelector('.table-wrap');
    (wrap?.parentNode || tableCardEl).appendChild(pagerRoot);

    pagerRoot.addEventListener('click', (e)=>{
      const btn = e.target.closest('button[data-page-action],button[data-page-index],span[data-page-index]');
      if (!btn) return;

      if (btn.dataset.pageAction === 'first') return gotoPage(1);
      if (btn.dataset.pageAction === 'prev')  return gotoPage(txPage - 1);
      if (btn.dataset.pageAction === 'next')  return gotoPage(txPage + 1);
      if (btn.dataset.pageAction === 'last'){
        if (exactTotalPages != null) gotoPage(exactTotalPages);
        else discoverTotalPages().then(()=> { if (exactTotalPages) gotoPage(exactTotalPages); });
        return;
      }

      const idx = Number(btn.dataset.pageIndex || 1);
      gotoPage(idx);
    });

    document.addEventListener('keydown', (e)=>{
      if (e.key === 'ArrowLeft')  gotoPage(txPage - 1);
      if (e.key === 'ArrowRight') gotoPage(txPage + 1);
    });
  }
  return pagerRoot;
}

function makeBtn(label, {action=null, index=null, disabled=false, current=false}={}){
  const el = document.createElement(disabled ? 'span' : 'button');
  el.textContent = label;
  if (!disabled) el.type = 'button';
  if (action) el.dataset.pageAction = action;
  if (index)  el.dataset.pageIndex  = String(index);
  Object.assign(el.style, {
    minWidth:'26px', height:'28px', padding:'0 6px',
    border:'1px solid var(--muted)', borderRadius:'8px',
    background: current ? 'var(--btn-hover)' : 'var(--btn)',
    cursor: disabled ? 'default' : 'pointer',
    font:'inherit', fontSize:'13px', lineHeight:'1',
    fontWeight: current ? '600' : '400'
  });
  return el;
}

function renderPager(){
  const root = ensurePagerRoot(); if (!root) return;

  const pages = exactTotalPages ?? knownTotalPages;
  const total = Math.max(1, Math.min(TX_MAX_PAGES, pages));

  root.innerHTML = '';
  root.append(
    makeBtn('«', {action:'first'}),
    makeBtn('‹', {action:'prev'})
  );

  // если страниц немного — показываем все; если много — компактный вид
  if (total <= 100){
    for (let i=1;i<=total;i++)
      root.append(makeBtn(String(i), {index:i, current:i===txPage}));
  } else {
    const add = (i)=> root.append(makeBtn(String(i), {index:i, current:i===txPage}));
    add(1); add(2); add(3);
    root.append(makeBtn('…', {disabled:true}));
    const start = Math.max(4, txPage-2);
    const end   = Math.min(total-3, txPage+2);
    for (let i=start; i<=end; i++) add(i);
    root.append(makeBtn('…', {disabled:true}));
    add(total-2); add(total-1); add(total);
  }

  root.append(
    makeBtn('›', {action:'next'}),
    makeBtn('»', {action:'last'})
  );
}

function highlightPager(){
  if (!pagerRoot) return;
  pagerRoot.querySelectorAll('[data-page-index]').forEach(el=>{
    const i = Number(el.dataset.pageIndex);
    const current = (i === txPage);
    el.style.background = current ? 'var(--btn-hover)' : 'var(--btn)';
    el.style.fontWeight = current ? '600' : '400';
    if (current) el.setAttribute('aria-current','page'); else el.removeAttribute('aria-current');
  });
}

function gotoPage(p){
  const bound = exactTotalPages ?? knownTotalPages;
  const clamped = Math.max(1, Math.min(p, bound));
  if (clamped === txPage) return;
  txPage = clamped;
  renderPage(txPage);
}

/* Поллинг текущей страницы */
async function updateCurrentPage(){
  try{
    pageCache.delete(txPage); // чтобы подтянуть свежие строки
    await renderPage(txPage);
  }catch(e){
    console.error('Transactions update failed:', e);
    txBody.innerHTML = `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Ошибка загрузки</td></tr>`;
  }
}
function startTransactions(){
  stopTransactions();
  renderPager();
  renderPage(txPage);
  txTimer = setInterval(updateCurrentPage, TX_POLL_MS);
}
function stopTransactions(){
  if (txTimer){ clearInterval(txTimer); txTimer = null; }
  if (txAbort){ txAbort.abort(); txAbort = null; }
}

/* переход в детали по клику */
txBody?.addEventListener('click', (e)=>{
  const tr = e.target.closest('tr.tx-row');
  if (!tr) return;
  const txId = tr.dataset.txId;
  if (txId) window.location.href = `/api/v1/admin/transactions?tx_id=${encodeURIComponent(txId)}`;
});

/* =================================================================
   КНОПКА «СКАЧАТЬ» + МОДАЛКА
================================================================= */
(function setupExport(){
  const REDIS_LIMIT = 10000;
  const DB_LIMIT_ALL = 5000000;

  const header = document.querySelector('.table-header#table-title');
  if (!header) return;

  header.style.display = 'flex';
  header.style.alignItems = 'center';
  header.style.justifyContent = 'space-between';
  header.style.gap = '12px';

  const titleText = header.textContent.trim() || 'Транзакции';
  header.textContent = '';

  const titleSpan = document.createElement('span');
  titleSpan.textContent = titleText;
  header.appendChild(titleSpan);

  // кнопка «История логов»
  const logsA = document.createElement('a');
  logsA.textContent = 'История логов';
  logsA.href = '/static/logs.html';
  logsA.className = 'btn';
  logsA.style.marginRight = '8px';
  header.appendChild(logsA);

  // «Скачать»
  const linkBtn = document.createElement('button');
  Object.assign(linkBtn, { type:'button', textContent:'Скачать' });
  Object.assign(linkBtn.style, {
    background:'none', border:'none', padding:'0', cursor:'pointer',
    color:'var(--subtle)', textDecoration:'underline', font:'inherit'
  });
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
      <div class="modal__row" style="color:var(--subtle); font-size:14px;">Выберите вариант выгрузки CSV.</div>
      <div class="modal__actions" style="display:flex; gap:8px; justify-content:flex-end;">
        <button type="button" class="btn" id="export-cancel">Отмена</button>
        <button type="button" class="btn" id="export-last">Скачать последние</button>
        <button type="button" class="btn btn-primary" id="export-all">Скачать все</button>
      </div>
    </div>`;
  document.body.appendChild(modal);

  const open = ()=>{ modal.classList.add('is-open'); modal.setAttribute('aria-hidden','false'); };
  const close= ()=>{ modal.classList.remove('is-open'); modal.setAttribute('aria-hidden','true'); };
  const buildUrl = ({source, limit})=>{
    const u = new URL(`${API_BASE}/admin/export/csv`, window.location.origin);
    u.searchParams.set('source', source);
    u.searchParams.set('limit', String(limit));
    return u.toString().replace(window.location.origin,'');
  };
  const download = (url)=>{ window.location.href = url; };

  linkBtn.addEventListener('click', open);
  modal.addEventListener('click', (e)=>{ if (e.target.matches('.modal__backdrop,[data-close]')) close(); });
  document.addEventListener('keydown', (e)=>{ if (e.key==='Escape' && modal.classList.contains('is-open')) close(); });
  modal.querySelector('#export-cancel').addEventListener('click', close);
  modal.querySelector('#export-last').addEventListener('click', ()=>{ download(buildUrl({source:'redis', limit: REDIS_LIMIT})); close(); });
  modal.querySelector('#export-all').addEventListener('click',  ()=>{ download(buildUrl({source:'db', limit: DB_LIMIT_ALL})); close();  });
})();

/* =================================================================
   СТАТИСТИКА (диаграмма + итоги) — заметная разница 0 vs 2
================================================================= */
(function setupStats(){
  const POLL_MS = 5000;

  const ORDER = [
    ['processing','В обработке'],
    ['done','Завершено'],
    ['alerted','Сработали алерты'],
    ['reviewed','Проверено']
  ];

  // чистим возможные старые вставки
  document.querySelectorAll('.stats-chart-card,.rules-stats-card').forEach(n=>n.remove());

  const container = document.querySelector('.page__container') || document.querySelector('.container');
  const rulesCard = document.querySelector('.rules-card');
  if (!container || !rulesCard) return;

  // диаграмма (лево-низ)
  const chartCard = document.createElement('article');
  chartCard.className = 'table-card stats-chart-card';
  chartCard.innerHTML = `
    <div class="table-header" style="display:flex;align-items:center;justify-content:space-between;">
      <span>Статистика за период</span>
      <span id="stats-total" style="color:var(--subtle);font-weight:500;font-size:14px;"></span>
    </div>
    <div class="stats-chart-body" style="padding:16px 18px 18px;">
      <div id="bars" style="display:flex;align-items:flex-end;gap:22px;height:220px;padding:8px 4px;"></div>
      <div id="bars-labels" style="display:flex;gap:22px;justify-content:space-between;margin-top:10px;font-size:13px;color:var(--subtle);"></div>
    </div>`;
  // итоги (право-низ)
  const totalsCard = document.createElement('article');
  totalsCard.className = 'table-card rules-stats-card';
  totalsCard.innerHTML = `
    <div class="table-header">Итоги</div>
    <div style="padding:12px 16px;">
      <table style="width:100%;border-collapse:collapse;font-size:14px;">
        <tbody id="rules-stats-tbody"></tbody>
      </table>
    </div>`;

  if (rulesCard.nextSibling) container.insertBefore(chartCard, rulesCard.nextSibling);
  else container.appendChild(chartCard);
  container.appendChild(totalsCard);

  const COLORS = { processing:'#F0E6DC', done:'#E8DBCF', alerted:'#E6D6C8', reviewed:'#E1D2C3' };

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

    const areaHeight = 200; // полезная высота
    const zeroPx     = 6;   // нулевой — тонкая полоска
    const minNonZero = 34;  // любой ненулевой — минимум 34px (чётко выше нуля)

    ORDER.forEach(([key, ru], i)=>{
      const v = vals[i];
      const hPx = v === 0 ? zeroPx : Math.max(minNonZero, Math.round((v / max) * areaHeight));

      const wrap = document.createElement('div');
      wrap.style.cssText = 'flex:1 1 0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;';

      const bar = document.createElement('div');
      bar.style.cssText = `
        width: 100%;
        max-width: 64px;
        height: ${hPx}px;
        background: ${COLORS[key] || '#E8DBCF'};
        border: 1px solid var(--muted);
        border-radius: 0; /* без скруглений */
        box-shadow: inset 0 4px 10px rgba(0,0,0,.04);
        display:flex;align-items:flex-end;justify-content:center;`;

      const chip = document.createElement('div');
      chip.textContent = v;
      chip.style.cssText = 'margin:8px;padding:2px 8px;font-size:12px;background:#fff;border:1px solid var(--muted);border-radius:8px;';

      if (hPx >= 32) { bar.appendChild(chip); }
      else {
        const spacer = document.createElement('div');
        spacer.style.height = `${32 - hPx}px`;
        wrap.appendChild(spacer);
        wrap.appendChild(chip);
      }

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
    ORDER.concat([['total','Итого']]).forEach(([k, ru])=>{
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="padding:10px 0;border-bottom:1px solid var(--muted);color:var(--subtle);">${ru}</td>
        <td style="padding:10px 0;border-bottom:1px solid var(--muted);text-align:right;font-weight:600;">${Number(stats?.[k]||0)}</td>`;
      tb.appendChild(tr);
    });
  }

  async function updateOnce(){
    try{
      const stats = await fetchStats();
      renderBars(stats);
      renderTotals(stats);
    }catch(e){ console.error('stats fetch failed', e); }
  }

  let timer=null;
  function start(){ stop(); updateOnce(); timer=setInterval(updateOnce, POLL_MS); }
  function stop(){ if (timer){ clearInterval(timer); timer=null; } }

  document.addEventListener('visibilitychange', ()=>{ if (document.visibilityState==='visible') start(); else stop(); });
  start();
})();

/* =================================================================
   ССЫЛКА НА ЛОГИ (дублируем на случай, если хедер еще не модифицирован)
================================================================= */
(function addLogsLinkFallback(){
  const head = document.querySelector('.table-header#table-title') || document.querySelector('.table-header');
  if (!head) return;
  if (head.querySelector('a[href="/static/logs.html"]')) return;
  const a = document.createElement('a');
  a.textContent = 'История логов';
  a.href = '/static/logs.html';
  a.className = 'btn';
  a.style.marginLeft = '8px';
  head.appendChild(a);
})();

/* =================================================================
   СТАРТ
================================================================= */
(async function initPage(){
  await initRules();
  startTransactions();
  document.addEventListener('visibilitychange', ()=>{
    if (document.visibilityState === 'visible') startTransactions();
    else stopTransactions();
  });
})();

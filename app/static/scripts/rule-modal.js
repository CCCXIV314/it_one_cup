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

/* ===== ТАБЛИЦА: ПАГИНАЦИЯ 10/стр, до 1000 стр, «в конец» ===== */
(function tablePagerV2(){
  const API = (typeof API_BASE !== 'undefined') ? API_BASE : '/api/v1';
  const PAGE_SIZE = 10;
  const MAX_PAGES = 1000;
  const POLL_MS = 3000;

  let page = 1;
  let totalPages = 1;   // считаем точно по /transactions/stats
  let timer = null;
  let abort = null;

  const body = document.getElementById('tx-body');
  const card = document.querySelector('.table-card');
  let pager = null;

  function safe(v){ return v == null ? '' : String(v); }
  function fmtAmount(v){ if (v == null || v==='') return ''; const n = Number(v); return Number.isFinite(n) ? n.toFixed(2) : String(v); }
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
  function rowHTML(raw){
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

  async function fetchPage(p){
    if (abort) abort.abort();
    abort = new AbortController();
    const skip = (p - 1) * PAGE_SIZE;
    const urls = [
      `${API}/transactions/?skip=${skip}&limit=${PAGE_SIZE}`,
      `${API}/transactions/?offset=${skip}&limit=${PAGE_SIZE}`,
      `${API}/transactions/?page=${p}&limit=${PAGE_SIZE}`
    ];
    let lastErr = null;
    for (const url of urls){
      try{
        const res = await fetch(url, { signal: abort.signal });
        if (!res.ok) throw new Error(res.statusText);
        const data = await res.json();
        return Array.isArray(data) ? data
             : Array.isArray(data.items) ? data.items
             : Array.isArray(data.data) ? data.data
             : [];
      }catch(e){ lastErr = e; }
    }
    throw lastErr || new Error('transactions fetch error');
  }

  async function fetchTotalPages(){
    try{
      const res = await fetch(`${API}/transactions/stats`);
      if (!res.ok) return;
      const stats = await res.json();
      const total = Number(stats?.total || 0);
      const pages = Math.max(1, Math.min(MAX_PAGES, Math.ceil(total / PAGE_SIZE)));
      if (pages !== totalPages){
        totalPages = pages;
        renderPager();
      }
    }catch(_){}
  }

  function ensurePager(){
    if (!card) return null;
    if (!pager){
      pager = document.createElement('div');
      pager.className = 'tx-pager';
      Object.assign(pager.style, {
        display:'flex', gap:'6px', flexWrap:'wrap',
        justifyContent:'center', padding:'10px 14px',
        borderTop:'1px solid var(--muted)', userSelect:'none'
      });
      const wrap = card.querySelector('.table-wrap');
      (wrap?.parentNode || card).appendChild(pager);

      pager.addEventListener('click', (e)=>{
        const b = e.target.closest('button[data-act],button[data-i]');
        if (!b) return;
        if (b.dataset.act==='first') return goto(1);
        if (b.dataset.act==='prev')  return goto(page-1);
        if (b.dataset.act==='next')  return goto(page+1);
        if (b.dataset.act==='last')  return goto(totalPages);
        if (b.dataset.i) return goto(Number(b.dataset.i));
      });

      document.addEventListener('keydown', (e)=>{
        if (e.key === 'ArrowLeft')  goto(page-1);
        if (e.key === 'ArrowRight') goto(page+1);
      });
    }
    return pager;
  }

  function btn(label, {act=null, i=null, current=false}={}){
    const el = document.createElement('button');
    el.type = 'button';
    el.textContent = label;
    if (act) el.dataset.act = act;
    if (i)   el.dataset.i = String(i);
    Object.assign(el.style, {
      minWidth:'28px', height:'28px', padding:'0 6px',
      border:'1px solid var(--muted)', borderRadius:'8px',
      background: current ? 'var(--btn-hover)' : 'var(--btn)',
      cursor:'pointer', font:'inherit', fontSize:'13px',
      fontWeight: current ? '600' : '400'
    });
    return el;
  }
  function dot(){
    const s=document.createElement('span'); s.textContent='…';
    Object.assign(s.style,{padding:'0 6px', color:'var(--subtle)'});
    return s;
  }

  function renderPager(){
    const root = ensurePager(); if (!root) return;
    root.innerHTML = '';
    root.append(btn('«',{act:'first'}), btn('‹',{act:'prev'}));

    if (totalPages <= 12){
      for (let i=1;i<=totalPages;i++) root.append(btn(String(i), {i, current:i===page}));
    } else {
      const add = (i)=> root.append(btn(String(i), {i, current:i===page}));
      add(1);
      if (page > 4) root.append(dot());
      const from = Math.max(2, page-2);
      const to   = Math.min(totalPages-1, page+2);
      for (let i=from;i<=to;i++) add(i);
      if (page < totalPages-3) root.append(dot());
      add(totalPages);
    }

    root.append(btn('›',{act:'next'}), btn('»',{act:'last'}));
  }

  function highlight(){
    pager?.querySelectorAll('button[data-i]').forEach(b=>{
      const current = Number(b.dataset.i) === page;
      b.style.background = current ? 'var(--btn-hover)' : 'var(--btn)';
      b.style.fontWeight = current ? '600' : '400';
      if (current) b.setAttribute('aria-current','page'); else b.removeAttribute('aria-current');
    });
  }

  async function render(){
    await fetchTotalPages();              // узнаём точное число страниц
    try{
      const arr = await fetchPage(page);  // рисуем текущую
      body.innerHTML = arr.length
        ? arr.map(rowHTML).join('')
        : `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Нет данных</td></tr>`;
      highlight();
      // показать всплывашки для alerted
      try{ handleAlertToasts(arr); }catch(_){}
      // триггерим событие для фильтров — они сами подстроятся
      document.dispatchEvent(new CustomEvent('tx:page-rendered'));
    }catch(e){
      console.error(e);
      body.innerHTML = `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Ошибка загрузки</td></tr>`;
      document.dispatchEvent(new CustomEvent('tx:page-rendered'));
    }
  }

  function goto(p){
    const clamped = Math.max(1, Math.min(p, totalPages));
    if (clamped === page) return;
    page = clamped;
    render();
  }

  function start(){
    stop();
    renderPager();
    render();
    timer = setInterval(render, POLL_MS);
  }
  function stop(){
    if (timer){ clearInterval(timer); timer=null; }
    if (abort){ abort.abort(); abort=null; }
  }

  document.addEventListener('visibilitychange', ()=> {
    if (document.visibilityState === 'visible') start();
    else stop();
  });

  start();
})();

/* =================================================================
   ALERTED POPUPS над таблицей (минимальные тосты)
================================================================= */
(function attachAlertedPopups(){
  const API = (typeof API_BASE !== 'undefined') ? API_BASE : '/api/v1';
  const card = document.querySelector('.table-card');
  if (!card) return;

  // контейнер для тостов
  let layer = null;
  const SHOWN = new Set(); // tx_id -> shown

  function ensureLayer(){
    if (layer) return layer;
    // позиционирование
    const cs = getComputedStyle(card);
    if (cs.position === 'static') card.style.position = 'relative';
    layer = document.createElement('div');
    layer.id = 'alerted-layer';
    Object.assign(layer.style, {
      position:'absolute', top:'8px', right:'8px', zIndex:'9998',
      display:'flex', flexDirection:'column', gap:'8px', alignItems:'flex-end',
      pointerEvents:'none'
    });
    card.appendChild(layer);
    return layer;
  }

  function makeToast({ tx_id }){
    const root = ensureLayer();
    const box = document.createElement('div');
    Object.assign(box.style, {
      pointerEvents:'auto',
      background:'#fff', border:'1px solid var(--muted)', borderRadius:'10px',
      padding:'8px 10px', boxShadow:'0 10px 24px rgba(0,0,0,.08)',
      display:'flex', alignItems:'center', gap:'8px', cursor:'pointer',
      minWidth:'96px'
    });

    const badge = document.createElement('span');
    badge.textContent = 'ALERTED';
    Object.assign(badge.style, {
      fontSize:'11px', fontWeight:'700',
      border:'1px solid var(--muted)', borderRadius:'999px',
      padding:'2px 8px', background:'#F8F5F2', color:'#333'
    });

    const title = document.createElement('span');
    title.textContent = `tx ${tx_id}`;
    Object.assign(title.style, { fontWeight:'600' });

    const close = document.createElement('button');
    close.type='button'; close.textContent='×';
    Object.assign(close.style, {
      marginLeft:'auto', border:'1px solid var(--muted)', borderRadius:'8px',
      width:'22px', height:'22px', cursor:'pointer', background:'var(--btn)'
    });

    // маленькое модальное окно для текста уведомления
    const details = document.createElement('div');
    Object.assign(details.style, {
      position:'absolute', top:'100%', right:'0', marginTop:'6px',
      background:'#fff', border:'1px solid var(--muted)', borderRadius:'10px',
      boxShadow:'0 12px 28px rgba(0,0,0,.10)', padding:'10px 12px',
      maxWidth:'360px', minWidth:'260px', zIndex:'10000', display:'none'
    });
    const detailsText = document.createElement('div');
    Object.assign(detailsText.style, { whiteSpace:'pre-wrap' });
    details.appendChild(detailsText);

    async function openDetails(){
      try{
        const res = await fetch(`${API}/notifications/by-tx/${encodeURIComponent(tx_id)}`);
        if (res.ok){
          const data = await res.json();
          detailsText.textContent = String(data?.message || '');
        } else {
          detailsText.textContent = 'Нет текста уведомления';
        }
      }catch(_){ detailsText.textContent = 'Ошибка загрузки уведомления'; }
      details.style.display = 'block';
    }

    function closeDetails(){ details.style.display = 'none'; }

    box.addEventListener('click', (e)=>{
      if (e.target === close) return; // кнопка закрытия
      if (details.style.display === 'block') closeDetails(); else openDetails();
    });
    close.addEventListener('click', (e)=>{ e.stopPropagation(); box.remove(); });

    box.append(badge, title, close, details);
    root.appendChild(box);

    // авто-скрытие через 12s и ограничение по количеству
    setTimeout(()=> box.remove(), 12000);
    const items = root.querySelectorAll(':scope > div');
    if (items.length > 6) items[0].remove();
  }

  // функция будет вызываться из pager рендера
  window.handleAlertToasts = function(arr){
    if (!Array.isArray(arr) || !arr.length) return;
    for (const raw of arr){
      // позаимствуем normalizeTx из tablePagerV2 — здесь её нет, так что восстановим быстро
      const t = raw?.transaction ? raw.transaction : raw;
      const p = t?.payload || {};
      const r = t?.result || {};
      const tx = {
        transaction_id: t?.tx_id ?? t?.transaction_id ?? p.transaction_id ?? p.id ?? '',
        status: t?.status ?? raw?.status ?? (typeof r.alert !== 'undefined' ? (r.alert ? 'alert' : 'done') : ''),
      };
      const isAlert = String(tx.status).toLowerCase() === 'alerted' || String(tx.status).toLowerCase() === 'alert';
      const id = String(tx.transaction_id || '');
      if (isAlert && id && !SHOWN.has(id)){
        SHOWN.add(id);
        makeToast({ tx_id: id });
      }
    }
  };
})();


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
  // tablePagerV2 уже стартует сам; этот вызов оставляем пустым, чтобы ничего не ломать.
})();

/* =================================================================
   EXCEL-ФИЛЬТРЫ ДЛЯ ВСЕЙ ТАБЛИЦЫ (НЕ ЛЕЗЕТ В ПРАВИЛА И СЕРВЕРНЫЙ ПЕЙДЖЕР)
   — фильтруют весь датасет (все страницы), показывают только совпавшие строки
   — при активном фильтре оригинальный tbody и пейджер скрываются, рендерится свой
   — при сбросе всё возвращается в исходное состояние
   — фильтры на колонках 3..7 (индексы 2..6)
================================================================= */
(function excelFiltersFullTable(){
  const API = (typeof API_BASE !== 'undefined') ? API_BASE : '/api/v1';
  const PAGE_SIZE = 10;

  const tableCard = document.querySelector('.table-card');
  const thead = tableCard?.querySelector('thead');
  const tbody = document.getElementById('tx-body');
  if (!tableCard || !thead || !tbody) return;

  // не ставим дважды
  if (thead.dataset.excelFullInstalled === '1') return;
  thead.dataset.excelFullInstalled = '1';

  // --- STATE ---
  let allData = null;          // [] нормализованных tx
  let loadingAll = null;       // промис загрузки всех данных
  let filteredMode = false;    // активен ли режим фильтра
  let filteredData = [];       // текущий отфильтрованный массив
  let filteredPage = 1;        // текущая страница в режиме фильтра
  const active = { 2:null, 3:null, 4:null, 5:null, 6:null }; // Set | null

  // --- HELPERS (нормализация / отрисовка) ---
  const safe = (v)=> v==null ? '' : String(v);
  const fmtAmount = (v)=> (v==null || v==='') ? '' : (Number(v).toFixed(2));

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
  function rowHTML(tx){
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
  function valueForCol(tx, idx){
    switch(idx){
      case 2: return safe(tx.sender_account);
      case 3: return safe(tx.receiver_account);
      case 4: return fmtAmount(tx.amount);
      case 5: return safe(tx.transaction_type);
      case 6: return safe(tx.status);
      default: return '';
    }
  }

  // --- LOAD ALL DATA (разово, с кэшем) ---
  async function fetchStatsTotal(){
    try{
      const r = await fetch(`${API}/transactions/stats`);
      if (!r.ok) return 0;
      const s = await r.json();
      return Number(s?.total || 0);
    }catch{ return 0; }
  }
  async function fetchSlice(skip, limit){
    const variants = [
      `${API}/transactions/?skip=${skip}&limit=${limit}`,
      `${API}/transactions/?offset=${skip}&limit=${limit}`,
      `${API}/transactions/?page=${Math.floor(skip/limit)+1}&limit=${limit}`
    ];
    for (const url of variants){
      try{
        const r = await fetch(url);
        if (!r.ok) continue;
        const data = await r.json();
        const items = Array.isArray(data) ? data
                    : Array.isArray(data.items) ? data.items
                    : Array.isArray(data.data) ? data.data
                    : [];
        return items.map(normalizeTx);
      }catch(_){}
    }
    return [];
  }
  async function loadAll(){
    if (allData) return allData;
    if (loadingAll) return loadingAll;

    loadingAll = (async ()=>{
      const total = await fetchStatsTotal();
      if (!total){ allData = []; return allData; }
      const pages = Math.ceil(total / PAGE_SIZE);
      const acc = [];
      for (let p=0; p<pages; p++){
        // eslint-disable-next-line no-await-in-loop
        const part = await fetchSlice(p*PAGE_SIZE, PAGE_SIZE);
        acc.push(...part);
      }
      allData = acc;
      return allData;
    })();

    return loadingAll;
  }

  // --- FILTER RENDER LAYER (overlay tbody + свой pager) ---
  let tbodyFiltered = null;
  let pagerFiltered = null;
  const originalPager = tableCard.querySelector('.tx-pager');

  function ensureFilteredLayer(){
    if (!tbodyFiltered){
      tbodyFiltered = document.createElement('tbody');
      tbodyFiltered.id = 'tx-body-filtered';
      const table = tbody.closest('table');
      table.appendChild(tbodyFiltered);
      // клики по строке — как у тебя
      tbodyFiltered.addEventListener('click', (e)=>{
        const tr = e.target.closest('tr.tx-row');
        if (!tr) return;
        const txId = tr.dataset.txId;
        if (txId) window.location.href = `/api/v1/admin/transactions?tx_id=${encodeURIComponent(txId)}`;
      });
    }
    if (!pagerFiltered){
      pagerFiltered = document.createElement('div');
      pagerFiltered.className = 'tx-pager tx-pager--filtered';
      Object.assign(pagerFiltered.style, {
        display:'flex', gap:'6px', flexWrap:'wrap',
        justifyContent:'center', padding:'10px 14px',
        borderTop:'1px solid var(--muted)', userSelect:'none'
      });
      // ставим после оригинального пейджера, чтобы макет не ломать
      (originalPager?.parentNode || tableCard).appendChild(pagerFiltered);
    }
  }

  function btn(label, onClick, current=false){
    const b = document.createElement('button');
    b.type='button'; b.textContent = label;
    Object.assign(b.style, {
      minWidth:'28px', height:'28px', padding:'0 6px',
      border:'1px solid var(--muted)', borderRadius:'8px',
      background: current ? 'var(--btn-hover)' : 'var(--btn)',
      cursor:'pointer', font:'inherit', fontSize:'13px',
      fontWeight: current ? '600' : '400'
    });
    b.addEventListener('click', onClick);
    return b;
  }

  function renderFilteredPager(totalPages){
    if (!pagerFiltered) return;
    pagerFiltered.innerHTML = '';
    pagerFiltered.append(
      btn('«', ()=> gotoFiltered(1)),
      btn('‹', ()=> gotoFiltered(filteredPage-1))
    );

    // компакт: 1 ... n-2 n-1 n n+1 n+2 ... last
    if (totalPages <= 12){
      for (let i=1;i<=totalPages;i++){
        pagerFiltered.append(btn(String(i), ()=> gotoFiltered(i), i===filteredPage));
      }
    } else {
      const dot = ()=> {
        const s=document.createElement('span'); s.textContent='…';
        Object.assign(s.style,{padding:'0 6px', color:'var(--subtle)'}); return s;
      };
      const add = (i)=> pagerFiltered.append(btn(String(i), ()=> gotoFiltered(i), i===filteredPage));
      add(1);
      if (filteredPage > 4) pagerFiltered.append(dot());
      const from = Math.max(2, filteredPage-2);
      const to   = Math.min(totalPages-1, filteredPage+2);
      for (let i=from;i<=to;i++) add(i);
      if (filteredPage < totalPages-3) pagerFiltered.append(dot());
      add(totalPages);
    }

    pagerFiltered.append(
      btn('›', ()=> gotoFiltered(filteredPage+1)),
      btn('»', ()=> gotoFiltered(totalPages))
    );
  }

  function renderFilteredBody(){
    ensureFilteredLayer();
    const start = (filteredPage - 1) * PAGE_SIZE;
    const chunk = filteredData.slice(start, start + PAGE_SIZE);
    tbodyFiltered.innerHTML = chunk.length
      ? chunk.map(rowHTML).join('')
      : `<tr><td colspan="7" style="text-align:center; color: var(--subtle);">Нет данных</td></tr>`;
  }

  function gotoFiltered(p){
    const totalPages = Math.max(1, Math.ceil(filteredData.length / PAGE_SIZE));
    filteredPage = Math.min(Math.max(1,p), totalPages);
    renderFilteredBody();
    renderFilteredPager(totalPages);
  }

  function enterFilteredMode(data){
    filteredData = data.slice();
    filteredPage = 1;
    ensureFilteredLayer();
    // прячем оригинал, показываем наш слой
    tbody.style.display = 'none';
    if (originalPager) originalPager.style.display = 'none';
    tbodyFiltered.style.display = '';
    pagerFiltered.style.display = '';
    filteredMode = true;
    gotoFiltered(1);
  }

  function exitFilteredMode(){
    if (!filteredMode) return;
    // показываем оригинал, скрываем наш слой
    tbody.style.display = '';
    if (originalPager) originalPager.style.display = '';
    if (tbodyFiltered) tbodyFiltered.remove();
    if (pagerFiltered) pagerFiltered.remove();
    tbodyFiltered = null;
    pagerFiltered = null;
    filteredMode = false;
  }

  // если серверный пейджер что-то перерисовал — удерживаем наш слой поверх
  document.addEventListener('tx:page-rendered', ()=>{
    if (!filteredMode) return;
    // убедимся, что оригинальный слой скрыт
    tbody.style.display = 'none';
    if (originalPager) originalPager.style.display = 'none';
    if (tbodyFiltered) tbodyFiltered.style.display = '';
    if (pagerFiltered) pagerFiltered.style.display = '';
  });

  // --- ПРИМЕНЕНИЕ ФИЛЬТРОВ ---
  function anyFilterOn(){
    return [2,3,4,5,6].some(i => active[i] !== null);
  }

  async function applyFilters(){
    if (!anyFilterOn()){
      exitFilteredMode();
      return;
    }
    const data = await loadAll();
    const filtered = data.filter(tx=>{
      for (const idx of [2,3,4,5,6]){
        const set = active[idx];
        if (!set) continue;
        const raw = valueForCol(tx, idx);
        const val = raw === '' ? '(Пустые)' : raw;
        if (!set.has(val)) return false;
      }
      return true;
    });
    enterFilteredMode(filtered);
  }

  // --- UI фильтров в заголовках ---
  function addFilterToTH(th, colIdx){
    // сохранили исходный текст
    const labelText = th.textContent.trim();
    th.textContent = '';
    const wrap = document.createElement('div');
    wrap.style.cssText = 'display:flex;align-items:center;justify-content:center;gap:6px;';
    const label = document.createElement('span'); label.textContent = labelText;
    const btn = document.createElement('button');
    btn.type='button'; btn.textContent='▾'; btn.title='Фильтр';
    btn.style.cssText='border:1px solid var(--muted);background:var(--btn);border-radius:6px;padding:0 6px;height:22px;cursor:pointer;font-size:12px;';
    wrap.append(label, btn);
    th.appendChild(wrap);

    // дропдаун
    const dd = document.createElement('div');
    dd.className = 'flt-dd';
    dd.style.cssText = `
      position:absolute; top:100%; left:50%; transform:translateX(-50%);
      z-index:9999; background:#fff; border:1px solid var(--muted); border-radius:10px;
      box-shadow:0 10px 30px rgba(0,0,0,.1); padding:10px; min-width:260px; display:none;
      max-height:300px; overflow:auto;`;
    th.style.position='relative';
    th.appendChild(dd);

    // чтобы клик внутри дропдауна не закрывал его
    dd.addEventListener('click', (e)=> e.stopPropagation());

    function closeAll(){
      document.querySelectorAll('.flt-dd').forEach(el=> el.style.display='none');
    }

    async function open(){
      // открываем
      closeAll();
      dd.style.display='block';
      dd.innerHTML = '<div style="color:var(--subtle);padding:6px 4px;">Собираю значения…</div>';

      // значения из ВСЕГО датасета
      const data = await loadAll();
      const set = new Set(); let empty=false;
      data.forEach(tx=>{
        const v = valueForCol(tx, colIdx);
        if (v === '') empty = true; else set.add(v);
      });
      const values = [...set].sort((a,b)=> String(a).localeCompare(String(b),'ru'));
      if (empty) values.unshift('(Пустые)');

      dd.innerHTML = '';

      // (Выделить все)
      const topRow = document.createElement('label');
      topRow.style.cssText='display:flex;align-items:center;gap:8px;margin-bottom:8px;font-weight:600;';
      const allCb = document.createElement('input'); allCb.type='checkbox';
      allCb.checked = (active[colIdx] === null);
      topRow.append(allCb, document.createTextNode('(Выделить все)'));
      dd.appendChild(topRow);

      const list = document.createElement('div');
      list.style.cssText='display:flex;flex-direction:column;gap:6px;margin-bottom:10px;';
      dd.appendChild(list);

      const cbs = [];
      const chosen = active[colIdx];
      values.forEach(v=>{
        const row = document.createElement('label');
        row.style.cssText='display:flex;align-items:center;gap:8px;';
        const cb = document.createElement('input'); cb.type='checkbox'; cb.dataset.val = v;
        cb.checked = chosen ? chosen.has(v) : true;
        row.append(cb, document.createTextNode(v));
        list.appendChild(row);
        cbs.push(cb);
      });

      allCb.addEventListener('change', ()=> cbs.forEach(cb=> cb.checked = allCb.checked));

      const actions=document.createElement('div');
      actions.style.cssText='display:flex;justify-content:flex-end;gap:8px;';
      const reset=document.createElement('button'); reset.type='button'; reset.textContent='Сбросить'; reset.className='btn';
      const apply=document.createElement('button'); apply.type='button'; apply.textContent='Применить'; apply.className='btn btn-primary';
      actions.append(reset, apply);
      dd.appendChild(actions);

      reset.onclick = ()=>{ active[colIdx] = null; dd.style.display='none'; applyFilters(); };
      apply.onclick = ()=>{
        const picked = new Set(cbs.filter(cb=>cb.checked).map(cb=>cb.dataset.val));
        active[colIdx] = (picked.size === values.length) ? null : picked;
        dd.style.display='none';
        applyFilters();
      };
    }

    btn.addEventListener('click', (e)=>{ e.stopPropagation(); open(); });
    // закрывать, если кликнули вне текущего TH
    document.addEventListener('click', (e)=>{
      if (!th.contains(e.target)) dd.style.display='none';
    });
  }

  // прикручиваем фильтры на колонки 3..7
  const ths = thead.querySelectorAll('th');
  ths.forEach((th, i)=>{ if (i >= 2) addFilterToTH(th, i); });

})();

/* === FIX: клики по строкам транзакций + тосты не блокируют клики === */
(function restoreTxRowClicks(){
  // делаем тост-слой «прозрачным» для кликов по таблице
  const toastRoot = document.querySelector('.table-card .toast-root');
  if (toastRoot) {
    toastRoot.style.pointerEvents = 'none';
    // сами тосты и их кнопки остаются кликабельными
    toastRoot.querySelectorAll('.toast, .toast *').forEach(el => {
      el.style.pointerEvents = 'auto';
    });
  }

  // глобальное делегирование — работает при любых перерисовках tbody
  document.addEventListener('click', (e)=>{
    // не реагируем на клики внутри хэдера/фильтров
    if (e.target.closest('thead') || e.target.closest('.flt-dd')) return;

    // если клик по строке в обычном (нефильтрованном) tbody
    let tr = e.target.closest('tr.tx-row');
    const inMainTbody = tr && tr.closest('#tx-body');
    const inFilteredTbody = tr && tr.closest('#tx-body-filtered');

    if (!inMainTbody && !inFilteredTbody) return;

    const txId = tr.dataset.txId || (tr.children[0]?.textContent || '').trim();
    if (!txId) return;

    // переход к деталям
    window.location.href = `/api/v1/admin/transactions?tx_id=${encodeURIComponent(txId)}`;
  });
})();

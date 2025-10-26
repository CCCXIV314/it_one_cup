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
   ===== ФИЛЬТРЫ (excel-style) для колонок 3..7 текущей страницы =====
   — ничего в твоей логике не меняем: просто скрываем/показываем строки.
================================================================= */
(function installExcelLikeFilters(){
  const thead = document.querySelector('.table-card thead');
  const tbody = document.getElementById('tx-body');
  if (!thead || !tbody) return;
  if (thead.dataset.filtersInstalled === '1') return;
  thead.dataset.filtersInstalled = '1';

  // активные фильтры: индекс колонки -> Set выбранных значений (null = все)
  const filters = { 2:null, 3:null, 4:null, 5:null, 6:null };

  // кнопка в ячейку заголовка
  function addButton(th, colIdx){
    const wrap = document.createElement('div');
    wrap.style.cssText = 'display:flex;align-items:center;justify-content:center;gap:6px;';
    const title = document.createElement('span');
    title.textContent = th.textContent.trim();
    th.textContent = '';
    wrap.appendChild(title);

    const btn = document.createElement('button');
    btn.type='button';
    btn.textContent='▾';
    btn.title='Фильтр';
    btn.style.cssText='border:1px solid var(--muted);background:var(--btn);border-radius:6px;padding:0 6px;height:22px;cursor:pointer;font-size:12px;';
    wrap.appendChild(btn);

    const dd = document.createElement('div');
    dd.className='flt-dd';
    dd.style.cssText = `
      position:absolute; top:100%; left:50%; transform:translateX(-50%);
      z-index:1000; background:#fff; border:1px solid var(--muted); border-radius:10px;
      box-shadow:0 10px 30px rgba(0,0,0,.1); padding:10px; min-width:220px; display:none;
      max-height:260px; overflow:auto;`;
    th.style.position='relative';
    th.appendChild(dd);

    btn.addEventListener('click', (e)=>{
      e.stopPropagation();
      closeAll();
      buildDropdown(dd, colIdx);
      dd.style.display='block';
    });
    document.addEventListener('click', ()=> dd.style.display='none', {capture:true});

    th.appendChild(wrap);
  }

  function closeAll(){ document.querySelectorAll('.flt-dd').forEach(d=> d.style.display='none'); }

  function collectValues(colIdx){
    const set = new Set();
    let hasEmpty=false;
    tbody.querySelectorAll('tr').forEach(tr=>{
      const td = tr.children[colIdx];
      if (!td) return;
      let val = (td.textContent || '').trim();
      if (val === '') hasEmpty = true;
      else set.add(val);
    });
    const arr = [...set].sort((a,b)=> String(a).localeCompare(String(b),'ru'));
    if (hasEmpty) arr.unshift('(Пустые)');
    return arr;
  }

  function buildDropdown(dd, colIdx){
    const allValues = collectValues(colIdx);
    const chosenSet = filters[colIdx]; // null === все
    dd.innerHTML='';

    const allRow = document.createElement('label');
    allRow.style.cssText='display:flex;align-items:center;gap:8px;margin-bottom:8px;font-weight:600;';
    const allCb = document.createElement('input'); allCb.type='checkbox';
    allCb.checked = (chosenSet === null);
    allRow.append(allCb, document.createTextNode('(Выделить все)'));
    dd.appendChild(allRow);

    const list = document.createElement('div');
    list.style.cssText='display:flex;flex-direction:column;gap:6px;margin-bottom:10px;';
    dd.appendChild(list);

    const cbs = [];
    allValues.forEach(v=>{
      const row=document.createElement('label');
      row.style.cssText='display:flex;align-items:center;gap:8px;';
      const cb=document.createElement('input'); cb.type='checkbox'; cb.dataset.val=v;
      cb.checked = (chosenSet === null) ? true : chosenSet.has(v);
      row.append(cb, document.createTextNode(v));
      list.appendChild(row);
      cbs.push(cb);
    });

    allCb.addEventListener('change', ()=>{ cbs.forEach(cb => cb.checked = allCb.checked); });

    const actions=document.createElement('div');
    actions.style.cssText='display:flex;justify-content:flex-end;gap:8px;';
    const reset=document.createElement('button'); reset.type='button'; reset.textContent='Сбросить'; reset.className='btn';
    const apply=document.createElement('button'); apply.type='button'; apply.textContent='Применить'; apply.className='btn btn-primary';
    actions.append(reset, apply);
    dd.appendChild(actions);

    reset.addEventListener('click', ()=>{
      filters[colIdx] = null;
      dd.style.display='none';
      applyFilters();
    });
    apply.addEventListener('click', ()=>{
      const picked = new Set(cbs.filter(cb=>cb.checked).map(cb=>cb.dataset.val));
      if (picked.size === allValues.length) filters[colIdx] = null;
      else filters[colIdx] = picked;
      dd.style.display='none';
      applyFilters();
    });
  }

  function applyFilters(){
    const rows = tbody.querySelectorAll('tr');
    rows.forEach(tr=>{
      let ok = true;
      for (const idx of [2,3,4,5,6]){
        const set = filters[idx];
        if (set === null) continue;
        const td = tr.children[idx];
        const raw = (td?.textContent || '').trim();
        const val = raw === '' ? '(Пустые)' : raw;
        if (!set.has(val)){ ok = false; break; }
      }
      tr.style.display = ok ? '' : 'none';
    });
  }

  // вешаем кнопки на колонки 3..7 (индексы 2..6)
  const ths = thead.querySelectorAll('th');
  ths.forEach((th, i)=>{ if (i>=2) addButton(th, i); });

  // когда таблица перерисована пагинатором — пере-применяем активные фильтры
  document.addEventListener('tx:page-rendered', applyFilters);

  // плюс наблюдаем за прямыми изменениями tbody (на всякий)
  const mo = new MutationObserver(()=> applyFilters());
  mo.observe(tbody, { childList:true });
})();


/* =================================================================
   EXCEL-ФИЛЬТРЫ ДЛЯ ВСЕЙ ТАБЛИЦЫ (НЕ ТРОГАЕТ ПРАВИЛА)
   Работает с window.TxPager, если он есть. Иначе включает свою локальную пагинацию.
================================================================= */
(function excelFiltersForWholeTable(){
  const API_BASE = window.API_BASE || '/api/v1';
  const PAGE_SIZE = (window.TxPager && window.TxPager.getPageSize) ? window.TxPager.getPageSize() : 10;

  const thead = document.querySelector('.table-card thead');
  const tbody = document.getElementById('tx-body');
  if (!thead || !tbody) return;
  if (thead.dataset.excelFiltersInstalled === '1') return;
  thead.dataset.excelFiltersInstalled = '1';

  // ------- helpers -------
  const fmtAmount = (v)=> (v==null || v==='') ? '' : (Number(v).toFixed(2));
  const safe = (v)=> v==null ? '' : String(v);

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
  // значение поля по индексу колонки (0-based) для фильтрации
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

  // ------- загрузка всех данных (1 раз кэшируем) -------
  let allDataCache = null;
  let loadingAll = null;

  async function fetchStatsTotal(){
    try{
      const r = await fetch(`${API_BASE}/transactions/stats`);
      if (!r.ok) return 0;
      const s = await r.json();
      return Number(s?.total || 0);
    }catch{ return 0; }
  }
  async function fetchPage(skip, limit){
    const variants = [
      `${API_BASE}/transactions/?skip=${skip}&limit=${limit}`,
      `${API_BASE}/transactions/?offset=${skip}&limit=${limit}`,
      `${API_BASE}/transactions/?page=${Math.floor(skip/limit)+1}&limit=${limit}`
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
    if (allDataCache) return allDataCache;
    if (loadingAll) return loadingAll;

    // если пэйджер уже умеет префетчить — используем его
    if (window.TxPager && window.TxPager.prefetchAll){
      loadingAll = window.TxPager.prefetchAll().then(arr => {
        allDataCache = Array.isArray(arr) ? arr.slice() : [];
        return allDataCache;
      });
      return loadingAll;
    }

    // иначе сами тянем все страницы
    loadingAll = (async ()=>{
      const total = await fetchStatsTotal();
      if (!total){ allDataCache = []; return allDataCache; }
      const pages = Math.ceil(total / PAGE_SIZE);
      const acc = [];
      for (let p=0; p<pages; p++){
        const part = await fetchPage(p*PAGE_SIZE, PAGE_SIZE);
        acc.push(...part);
      }
      allDataCache = acc;
      return allDataCache;
    })();
    return loadingAll;
  }

  // ------- применение фильтров -------
  const activeFilters = { 2:null, 3:null, 4:null, 5:null, 6:null }; // Set значений или null

  function anyFilterOn(){
    return [2,3,4,5,6].some(i => activeFilters[i] !== null);
  }

  function applyToTable(filtered){
    // если есть наш пэйджер — используем его штатно
    if (window.TxPager && window.TxPager.setExternalData){
      window.TxPager.setExternalData(filtered);
      return;
    }

    // fallback: простая локальная пагинация (не ломая макет)
    const pagerRoot = ensureFallbackPager();
    let page = 1;
    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    function render(){
      const start = (page-1)*PAGE_SIZE;
      const rows = filtered.slice(start, start+PAGE_SIZE);
      tbody.innerHTML = rows.length
        ? rows.map(rowHTML).join('')
        : `<tr><td colspan="7" style="text-align:center;color:var(--subtle);">Нет данных</td></tr>`;
      renderPager();
    }
    function goto(p){ page = Math.min(Math.max(1,p), totalPages); render(); }
    function btn(label, act){
      const b = document.createElement('button');
      b.textContent = label; b.type='button';
      b.style.cssText='min-width:28px;height:28px;border:1px solid var(--muted);border-radius:8px;background:var(--btn);cursor:pointer;';
      b.onclick = act; return b;
    }
    function renderPager(){
      if (!pagerRoot) return;
      pagerRoot.innerHTML = '';
      pagerRoot.append(btn('«', ()=>goto(1)), btn('‹', ()=>goto(page-1)));
      for(let i=1;i<=totalPages;i++){
        const b = btn(String(i), ()=>goto(i));
        if (i===page){ b.style.background='var(--btn-hover)'; b.style.fontWeight='600'; }
        pagerRoot.append(b);
      }
      pagerRoot.append(btn('›', ()=>goto(page+1)), btn('»', ()=>goto(totalPages)));
    }
    function ensureFallbackPager(){
      // ищем уже существующий пэйджер под таблицей
      let pr = document.querySelector('.table-card .tx-pager');
      if (!pr){
        const card = document.querySelector('.table-card');
        pr = document.createElement('div');
        pr.className = 'tx-pager';
        Object.assign(pr.style,{display:'flex',gap:'6px',justifyContent:'center',padding:'10px 14px',borderTop:'1px solid var(--muted)'});
        (card || tbody.parentElement).appendChild(pr);
      }
      return pr;
    }
    render();
  }

  async function applyFilters(){
    if (!anyFilterOn()){
      // сброс — вернуть серверную пагинацию, если есть
      if (window.TxPager && window.TxPager.clearExternalData){
        window.TxPager.clearExternalData();
      } else {
        // без пэйджера перерисуем текущую страницу как есть (ничего не делаем)
      }
      return;
    }
    const all = await loadAll();
    const filtered = all.filter(tx=>{
      for (const idx of [2,3,4,5,6]){
        const set = activeFilters[idx];
        if (!set) continue;
        const raw = valueForCol(tx, idx);
        const val = raw === '' ? '(Пустые)' : raw;
        if (!set.has(val)) return false;
      }
      return true;
    });
    applyToTable(filtered);
  }

  // ------- UI выпадашек на заголовках -------
  function buildDropdown(th, colIdx){
    const dd = document.createElement('div');
    dd.className = 'flt-dd';
    dd.style.cssText = `
      position:absolute; top:100%; left:50%; transform:translateX(-50%);
      z-index:1000; background:#fff; border:1px solid var(--muted); border-radius:10px;
      box-shadow:0 10px 30px rgba(0,0,0,.1); padding:10px; min-width:260px; display:none;
      max-height:300px; overflow:auto;`;
    th.style.position='relative';
    th.appendChild(dd);

    let builtOnce = false;

    async function open(){
      closeAll();
      dd.style.display='block';

      if (builtOnce) return;
      builtOnce = true;

      const placeholder = document.createElement('div');
      placeholder.textContent = 'Сканирую таблицу…';
      placeholder.style.cssText='color:var(--subtle);padding:6px 4px;';
      dd.appendChild(placeholder);

      const all = await loadAll();
      const set = new Set(); let empty=false;
      for (const tx of all){
        const v = valueForCol(tx, colIdx);
        if (!v) empty = true; else set.add(v);
      }
      const values = [...set].sort((a,b)=> String(a).localeCompare(String(b),'ru'));
      if (empty) values.unshift('(Пустые)');

      dd.innerHTML = '';

      const topRow = document.createElement('label');
      topRow.style.cssText='display:flex;align-items:center;gap:8px;margin-bottom:8px;font-weight:600;';
      const allCb = document.createElement('input'); allCb.type='checkbox';
      // если фильтр не активен — по умолчанию все
      allCb.checked = activeFilters[colIdx] === null;
      topRow.append(allCb, document.createTextNode('(Выделить все)'));
      dd.appendChild(topRow);

      const list = document.createElement('div');
      list.style.cssText='display:flex;flex-direction:column;gap:6px;margin-bottom:10px;';
      dd.appendChild(list);

      const cbs = [];
      const chosen = activeFilters[colIdx];
      values.forEach(v=>{
        const lab=document.createElement('label');
        lab.style.cssText='display:flex;align-items:center;gap:8px;';
        const cb=document.createElement('input'); cb.type='checkbox'; cb.dataset.val=v;
        cb.checked = chosen ? chosen.has(v) : true;
        lab.append(cb, document.createTextNode(v));
        list.appendChild(lab);
        cbs.push(cb);
      });

      allCb.addEventListener('change', ()=> cbs.forEach(cb=> cb.checked = allCb.checked));

      const actions=document.createElement('div');
      actions.style.cssText='display:flex;justify-content:flex-end;gap:8px;';
      const reset=document.createElement('button'); reset.type='button'; reset.textContent='Сбросить'; reset.className='btn';
      const apply=document.createElement('button'); apply.type='button'; apply.textContent='Применить'; apply.className='btn btn-primary';
      actions.append(reset, apply);
      dd.appendChild(actions);

      reset.onclick = ()=>{ activeFilters[colIdx] = null; dd.style.display='none'; applyFilters(); };
      apply.onclick = ()=>{
        const picked = new Set(cbs.filter(cb=>cb.checked).map(cb=>cb.dataset.val));
        if (picked.size === values.length) activeFilters[colIdx] = null;
        else activeFilters[colIdx] = picked;
        dd.style.display='none';
        applyFilters();
      };
    }

    const btn = document.createElement('button');
    btn.type='button'; btn.textContent='▾'; btn.title='Фильтр';
    btn.style.cssText='border:1px solid var(--muted);background:var(--btn);border-radius:6px;padding:0 6px;height:22px;cursor:pointer;font-size:12px;margin-left:6px;';
    btn.addEventListener('click', (e)=>{ e.stopPropagation(); open(); });

    th.appendChild(btn);
    document.addEventListener('click', ()=> dd.style.display='none', {capture:true});
  }

  function closeAll(){ document.querySelectorAll('.flt-dd').forEach(d=> d.style.display='none'); }

  // добавляем кнопки фильтра на все колонки, кроме первых двух
  const ths = thead.querySelectorAll('th');
  ths.forEach((th, i)=>{
    if (i < 2) return;
    // оборачиваем заголовок, чтобы кнопка не ломала текст
    const label = th.firstChild ? th.firstChild.textContent.trim() : th.textContent.trim();
    th.textContent = label;
    buildDropdown(th, i);
  });

  // если кликают по строке — оставляем твоё поведение
  tbody.addEventListener('click', (e)=>{
    const tr = e.target.closest('tr.tx-row');
    if (!tr) return;
    const txId = tr.dataset.txId;
    if (txId) window.location.href = `/api/v1/admin/transactions?tx_id=${encodeURIComponent(txId)}`;
  });

})();


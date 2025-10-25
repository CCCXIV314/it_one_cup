'use strict';

const API_BASE = '/api/v1';

function qs(name){
  const m = new URLSearchParams(window.location.search);
  return m.get(name);
}

function el(tag, attrs={}, ...children){
  const node = document.createElement(tag);
  Object.entries(attrs||{}).forEach(([k,v])=>{
    if (k === 'class') node.className = v;
    else if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  });
  for (const ch of children){
    if (ch == null) continue;
    if (typeof ch === 'string') node.appendChild(document.createTextNode(ch));
    else node.appendChild(ch);
  }
  return node;
}

function fmtDate(x){
  if (!x && x!==0) return '';
  if (typeof x === 'string') {
    const d = new Date(x);
    return isNaN(d) ? x : d.toISOString();
  }
  if (typeof x === 'number') {
    const ms = x < 1e12 ? Math.round(x*1000) : Math.round(x);
    const d = new Date(ms);
    return isNaN(d) ? String(x) : d.toISOString();
  }
  return String(x);
}

async function fetchTx(txId){
  const res = await fetch(`${API_BASE}/transactions/${encodeURIComponent(txId)}`);
  if (!res.ok){
    const t = await res.text().catch(()=> '');
    throw new Error(`${res.status} ${res.statusText}: ${t}`);
  }
  return res.json();
}

function card(title, contentEl){
  return el('article', { class: 'table-card', style: 'padding:18px; gap:8px; display:flex; flex-direction:column;' },
    el('div', { class:'table-header' }, title),
    contentEl
  );
}

function row(label, value){
  return el('div', { style:'display:flex; gap:12px; align-items:baseline; padding:6px 0; border-bottom:1px solid var(--muted);' },
    el('div', { style:'min-width:220px; color:var(--subtle);' }, label),
    el('div', {}, value==null ? '' : String(value))
  );
}

/* ===== Карточка 1: сами поля транзакции + ДОБАВЛЕНО result ===== */
function buildMetaCard(t){
  const box = el('div');

  // верх — meta по транзакции
  box.append(
    row('Tx ID', t.tx_id),
    row('Correlation ID', t.correlation_id),
    row('Status', t.status),
    row('Created at', fmtDate(t.created_at)),
    row('Updated at', fmtDate(t.updated_at)),
    row('Processed at', fmtDate(t.processed_at)),
  );

  // середина — payload
  const p = t.payload || {};
  box.append(
    row('Amount', p.amount),
    row('From account', p.from_account || p.sender_account),
    row('To account', p.to_account || p.receiver_account),
    row('Type', p.type || p.transaction_type),
    row('Merchant category', p.merchant_category),
    row('Location', p.location),
    row('Device used', p.device_used),
    row('IP', p.ip_address),
    row('Device hash', p.device_hash),
    row('Timestamp', fmtDate(p.timestamp))
  );

  // низ — ДОБАВЛЕН result (alerts / score / alert)
  const r = t.result || {};
  const alerts = Array.isArray(r.alerts) ? r.alerts.join(', ') : (r.alerts ?? '');
  const score  = (r.score ?? '') === '' ? '' : String(r.score);
  const alert  = (r.alert === true ? 'true' : (r.alert === false ? 'false' : ''));

  box.append(
    row('result.alerts', alerts),
    row('result.score', score),
    row('result.alert', alert)
  );

  return card('Транзакция', box);
}

/* ===== Карточка 2: логи ===== */
function buildLogsCard(logs){
  const wrap = el('div');
  if (!Array.isArray(logs) || logs.length===0){
    wrap.append(row('Логи', 'Нет записей'));
    return card('Логи обработки', wrap);
  }
  logs.forEach((entry)=>{
    // формат из Loki: entry.ts, entry.msg, entry.json, entry.labels
    const lab = entry.labels || {};
    const jsn = entry.json || {};
    const msg = lab.message || jsn.message || entry.msg || '';
    const lvl = lab.level || jsn.level || '';
    const mod = lab.module || jsn.module || '';
    const fn  = lab.function || jsn.function || '';
    const ln  = lab.lineno || jsn.lineno || '';
    const file= lab.filename || jsn.pathname || '';
    const tsRaw = lab.timestamp || jsn.timestamp || entry.ts;
    const time = fmtDate(tsRaw);

    const item = el('div', { style:'padding:10px 0; border-bottom:1px dashed var(--muted);' },
      el('div', { style:'display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap;' },
        el('strong', {}, msg),
        el('span', { style:'color:var(--subtle);' }, time)
      ),
      el('div', { style:'margin-top:6px; color:var(--subtle); font-size:14px;' },
        [lvl && `level=${lvl}`, mod && `module=${mod}`, fn && `func=${fn}`, ln && `line=${ln}`].filter(Boolean).join(' · ')
      ),
      file ? el('div', { style:'margin-top:4px; font-size:13px; color:var(--subtle);' }, file) : el('span')
    );
    wrap.append(item);
  });
  return card('Логи обработки', wrap);
}

function ensureRoot(){
  let root = document.getElementById('tx-root');
  if (!root){
    root = el('main', { id:'tx-root', class:'page tx-page' });
    const container = el('section', { class:'container', id:'tx-container', style:'display:flex; flex-direction:column; gap:20px;' });
    root.append(container);
    document.body.innerHTML = '';
    document.body.appendChild(root);
  }
  return document.getElementById('tx-container') || root;
}

async function init(){
  const txId = qs('tx_id');
  const container = ensureRoot();

  // кнопка назад
  const back = el('div', { style:'margin-bottom:10px;' },
    el('button', { class:'btn', onclick:()=> history.back() }, '← Назад')
  );
  container.append(back);

  if (!txId){
    container.append(card('Ошибка', el('div', {}, 'tx_id не передан в query-параметрах')));
    return;
  }

  try {
    const data = await fetchTx(txId);
    const t = data.transaction || {};
    const logs = data.logs || [];

    container.append(
      buildMetaCard(t),
      buildLogsCard(logs)
    );
  } catch (e){
    console.error(e);
    container.append(card('Ошибка загрузки', el('div', {}, String(e.message || e))));
  }
}

init();

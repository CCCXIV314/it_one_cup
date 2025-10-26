// /static/scripts/logs.js
'use strict';

const API_BASE = '/api';              // прокси на Loki/Prometheus уже у тебя есть
const DEFAULT_LOGQL = '{job="app"} | json';  // базовый фильтр, при желании поправь
const HISTORY_LIMIT = 200;

function $(sel, root=document){ return root.querySelector(sel); }
function el(tag, attrs={}, ...kids){
  const n = document.createElement(tag);
  for (const [k,v] of Object.entries(attrs||{})){
    if (k === 'class') n.className = v;
    else if (k === 'style' && typeof v === 'object') Object.assign(n.style, v);
    else if (k.startsWith('on') && typeof v === 'function') n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const k of kids){ if (k!=null) n.append(k.nodeType? k : document.createTextNode(String(k))); }
  return n;
}

function ensureLayout(){
  // Если на странице нет контейнеров — создадим левую/правую колонки
  let root = $('#logs-root');
  if (!root){
    root = el('main', { id:'logs-root', class:'tx-page' });
    const grid = el('section', { class:'tx-cards', style:{ gridTemplateColumns: 'repeat(12, minmax(0,1fr))' }});
    // ЛОГИ (слева)
    const logsCard = el('article', { class:'card card--logs', style:{ gridColumn:'span 8' } },
      el('div', { class:'table-header', style:{ marginBottom: '8px' } }, 'История логов (реальное время)'),
      el('div', { id:'logs-list', class:'logs-raw', style:{ height: '70vh' } })
    );
    // МЕТРИКИ (справа)
    const metricsCard = el('article', { class:'card', style:{ gridColumn:'span 4', display:'flex', flexDirection:'column', gap:'12px' } },
      el('div', { class:'table-header' }, 'Сервисные метрики'),
      el('div', { id:'metrics-now' }),
      el('div', { id:'metrics-range' })
    );

    grid.append(logsCard, metricsCard);
    root.append(grid);
    document.body.innerHTML = '';
    document.body.appendChild(root);
  }
  return { list: $('#logs-list'), mNow: $('#metrics-now'), mRange: $('#metrics-range') };
}

function fmtWhen(x){
  try{
    if (typeof x === 'number') {
      const ms = x < 1e12 ? Math.round(x*1000) : Math.round(x);
      return new Date(ms).toISOString();
    }
    if (typeof x === 'string') {
      const d = new Date(x);
      if (!Number.isNaN(+d)) return d.toISOString();
      const asNum = Number(x);
      if (Number.isFinite(asNum)){ return fmtWhen(asNum); }
      return x;
    }
  }catch(e){/*noop*/}
  return String(x ?? '');
}

function lineClass(level){
  const l = String(level||'').toUpperCase();
  if (l.includes('ERR')) return 'error';
  if (l.includes('WARN')) return 'warn';
  return 'info';
}

function renderLogLine(entry){
  // Поддерживаем форматы: Loki {ts,msg,json,labels} и сырой текст
  let ts = entry?.ts ?? entry?.timestamp ?? entry?.time ?? entry?.labels?.timestamp ?? entry?.json?.timestamp;
  let level = entry?.labels?.level ?? entry?.json?.level ?? '';
  let text = entry?.labels?.message ?? entry?.json?.message ?? entry?.msg ?? entry?.line ?? entry?.message ?? '';

  // Если msg — это JSON-строка, вытаскиваем message/level/timestamp
  if (text && typeof text === 'string' && text.trim().startsWith('{')){
    try{
      const j = JSON.parse(text);
      text  = j.message ?? text;
      level = level || j.level;
      ts    = ts ?? j.timestamp;
    }catch(_){/* оставим как есть */}
  }

  const p = el('p', { class: `log-line ${lineClass(level)}` },
    `[${fmtWhen(ts)}] `,
    text
  );
  return p;
}

function isAtBottom(scroller){
  return scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 4;
}
function smartAppend(scroller, node){
  const stayDown = isAtBottom(scroller);
  scroller.appendChild(node);
  if (stayDown) scroller.scrollTop = scroller.scrollHeight;
}

async function fetchHistory(query, limit=HISTORY_LIMIT){
  const u = new URL(`${API_BASE}/logs`, window.location.origin);
  u.searchParams.set('query', query);
  u.searchParams.set('limit', String(limit));
  const r = await fetch(u.toString());
  if (!r.ok) throw new Error(`history ${r.status}`);
  const data = await r.json(); // ожидаем { logs: [...] } или [...]
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.logs)) return data.logs;
  return [];
}

function startStream(query, onLine){
  const u = new URL(`${API_BASE}/logs/stream`, window.location.origin);
  u.searchParams.set('query', query);
  const es = new EventSource(u.toString());

  es.onmessage = (evt)=>{
    // Некоторые прокси отправляют каждый лог как JSON-строку,
    // иногда – плейн-текст. Разбираем без паники.
    let payload = evt.data;
    try{
      const j = JSON.parse(payload);
      // может быть либо объект лога, либо массив
      if (Array.isArray(j)) j.forEach(x => onLine(x));
      else onLine(j);
    }catch(_){
      // сырая строка
      onLine({ msg: payload });
    }
  };
  es.onerror = ()=>{ /* сеть/таймаут — браузер сам переподключит */ };
  return es;
}

async function init(){
  const { list, mNow, mRange } = ensureLayout();

  // 1) История в начало
  try{
    const hist = await fetchHistory(DEFAULT_LOGQL, HISTORY_LIMIT);
    // историю выводим в прямом порядке (старые вверх)
    for (const h of hist){ smartAppend(list, renderLogLine(h)); }
  }catch(e){
    smartAppend(list, el('p', { class:'log-line warn' }, `Не удалось загрузить историю: ${e.message||e}`));
  }

  // 2) Реальное время
  startStream(DEFAULT_LOGQL, (item)=>{
    smartAppend(list, renderLogLine(item));
  });

  // 3) Метрики (пример: текущая RPS и ошибка за 1м)
  const qNow = 'sum(rate(http_requests_total[1m]))';
  const qErr = 'sum(rate(http_requests_errors_total[1m]))';
  const qP95 = 'histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))';

  async function promNow(q){
    const u = new URL(`${API_BASE}/metrics`, window.location.origin);
    u.searchParams.set('query', q);
    const r = await fetch(u.toString());
    if (!r.ok) throw new Error(`metrics now ${r.status}`);
    const j = await r.json();
    return j?.data?.result?.[0]?.value?.[1] ?? null;
  }

  async function promRange(q, rangeSec=1800, step=15){
    const now = Math.floor(Date.now()/1000);
    const u = new URL(`${API_BASE}/metrics`, window.location.origin);
    u.searchParams.set('query', q);
    u.searchParams.set('start', String(now - rangeSec));
    u.searchParams.set('end', String(now));
    u.searchParams.set('step', String(step));
    const r = await fetch(u.toString());
    if (!r.ok) throw new Error(`metrics range ${r.status}`);
    const j = await r.json();
    return j?.data?.result?.[0]?.values ?? [];
  }

  async function renderMetrics(){
    try{
      const [rps, err, p95] = await Promise.all([
        promNow(qNow),
        promNow(qErr),
        promNow(qP95),
      ]);
      mNow.innerHTML = `
        <div class="kv">
          <dt>RPS (1m)</dt><dd>${rps ? Number(rps).toFixed(3) : '—'}</dd>
          <dt>Errors/s (1m)</dt><dd>${err ? Number(err).toFixed(3) : '—'}</dd>
          <dt>P95 (s)</dt><dd>${p95 ? Number(p95).toFixed(3) : '—'}</dd>
        </div>
      `;
    }catch(e){
      mNow.textContent = `Ошибка метрик: ${e.message||e}`;
    }
    // Диапазон просто показываем последнюю точку как справку
    try{
      const values = await promRange(qNow, 15*60, 15);
      if (values.length){
        const last = values[values.length-1][1];
        mRange.textContent = `RPS (посл. 15м): ${Number(last).toFixed(3)}`;
      } else {
        mRange.textContent = 'RPS (посл. 15м): —';
      }
    }catch(e){
      mRange.textContent = `Ошибка диапазона: ${e.message||e}`;
    }
  }
  await renderMetrics();
  setInterval(renderMetrics, 5000);
}

document.addEventListener('DOMContentLoaded', init);

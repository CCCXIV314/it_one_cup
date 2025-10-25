'use strict';

const API_BASE = '/api/v1';

function safe(v){ return v==null ? '' : String(v); }
function fmtDate(x){
  if (x==null) return '';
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
function el(tag, cls, text){
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text!=null) e.textContent = text;
  return e;
}
function getTxId(){
  const u = new URL(location.href);
  return u.searchParams.get('id') || u.searchParams.get('tx_id');
}

async function getTx(id){
  const r = await fetch(`${API_BASE}/transactions/${encodeURIComponent(id)}`);
  if (!r.ok) throw new Error(await r.text().catch(()=>r.statusText));
  return r.json();
}

function levelClass(item){
  const lvl = (item?.labels?.level || item?.json?.level || item?.level || '').toString().toUpperCase();
  if (lvl.includes('ERR')) return 'error';
  if (lvl.includes('WARN')) return 'warn';
  return 'info';
}

function render(root, data){
  const tx = data?.transaction || {};
  const payload = tx.payload || {};
  root.innerHTML = '';

  // Кнопка назад + заголовок
  const back = el('button','tx-back','← Назад');
  back.onclick = ()=> history.length>1 ? history.back() : location.href='/api/v1/admin';
  root.appendChild(back);

  const header = el('div','tx-header');
  header.append(
    el('div','tx-title', `Транзакция ${safe(tx.tx_id)}`),
    el('div','tx-meta', `Статус: ${safe(tx.status)} • Correlation: ${safe(tx.correlation_id)}`),
    el('div','tx-meta', `Создана: ${fmtDate(tx.created_at)} • Обновлена: ${fmtDate(tx.updated_at)}`)
  );
  root.appendChild(header);

  // Сетка карточек
  const grid = el('div','tx-cards');

  // Payload/meta
  const cardPayload = el('section','card card--payload');
  cardPayload.append(el('h3', null, 'Payload'));
  const kv1 = el('dl','kv');
  [
    ['amount', payload.amount],
    ['from_account', payload.from_account || payload.sender_account],
    ['to_account', payload.to_account || payload.receiver_account],
    ['type', payload.type || payload.transaction_type],
    ['merchant_category', payload.merchant_category],
    ['location', payload.location],
    ['device_used', payload.device_used],
    ['ip_address', payload.ip_address],
    ['device_hash', payload.device_hash],
    ['timestamp', fmtDate(payload.timestamp)],
  ].forEach(([k,v])=>{
    kv1.append(el('dt',null,k), el('dd',null,safe(v)));
  });
  cardPayload.append(kv1);

  const cardMeta = el('section','card card--meta');
  cardMeta.append(el('h3', null, 'Meta'));
  const kv2 = el('dl','kv');
  [
    ['tx_id', tx.tx_id],
    ['status', tx.status],
    ['correlation_id', tx.correlation_id],
    ['created_at', fmtDate(tx.created_at)],
    ['processed_at', fmtDate(tx.processed_at)],
    ['updated_at', fmtDate(tx.updated_at)],
    ['reviewed_at', fmtDate(tx.reviewed_at)],
  ].forEach(([k,v])=> kv2.append(el('dt',null,k), el('dd',null,safe(v))));
  cardMeta.append(kv2);

  // Логи: raw текст строками
  const cardLogs = el('section','card card--logs');
  cardLogs.append(el('h3', null, 'Логи (raw)'));
  const box = el('div','logs-raw');

  const logs = Array.isArray(data.logs) ? data.logs : [];
  if (logs.length === 0){
    box.append(el('pre','log-line info','Нет логов'));
  } else {
    logs.forEach(item=>{
      let text = '';
      if (typeof item?.msg === 'string' && item.msg.trim()) {
        text = item.msg;
      } else {
        try { text = JSON.stringify(item, null, 2); }
        catch { text = String(item); }
      }
      const line = el('pre', `log-line ${levelClass(item)}`);
      line.textContent = text;
      box.append(line);
    });
  }
  cardLogs.append(box);

  grid.append(cardPayload, cardMeta, cardLogs);
  root.appendChild(grid);
}

(async function init(){
  const id = getTxId();
  const root = document.getElementById('tx-root');
  if (!root) return;
  try{
    const data = await getTx(id);
    render(root, data);
  }catch(e){
    root.innerHTML = `<p style="color:#c53030">Не удалось загрузить транзакцию: ${e.message||e}</p>`;
    console.error(e);
  }
})();

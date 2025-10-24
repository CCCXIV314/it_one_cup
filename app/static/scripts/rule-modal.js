'use strict';

/* ===== Константы и ключи ===== */
const DEFAULTS = { name: '', field: 'Timestamp', op: '>', value: 10, enabled: false };
const LS_KEY = 'finradar_rule_state_v2';

/* ===== Ссылки на DOM ===== */
const rulesList = document.querySelector('.rules-list');

/* Модалка редактирования существующего правила */
const editModal = document.getElementById('rule-config-modal');
const opSelect = document.getElementById('op-select');
const thresholdInput = document.getElementById('threshold-input');
const cancelBtn = document.getElementById('cancel-btn');
const saveBtn = document.getElementById('save-btn');

/* Модалка добавления нового правила */
const addModal = document.getElementById('add-rule-modal');
const addRuleBtn = document.getElementById('add-rule-btn');
const addNameInput = document.getElementById('rule-name-input');
const addOpSelect = document.getElementById('add-op-select');
const addThresholdInput = document.getElementById('add-threshold-input');
const addCancelBtn = document.getElementById('add-cancel-btn');
const addSaveBtn = document.getElementById('add-save-btn');

/* ===== Память (рантайм) ===== */
// RULE_STATE: Map<string, {name, field, op, value, enabled}>
const RULE_STATE = new Map();
let currentBtn = null; // активная .rule-btn при редактировании
let nextId = 6;        // после 1..5

/* ===== LocalStorage ===== */
function loadFromLS() {
  try {
    const raw = localStorage.getItem(LS_KEY);
    if (!raw) return;
    const data = JSON.parse(raw); // { entries: [[id, state], ...], nextId: N }
    if (data && Array.isArray(data.entries)) {
      RULE_STATE.clear();
      for (const [id, state] of data.entries) {
        RULE_STATE.set(String(id), {
          name: state?.name ?? '',
          field: state?.field ?? DEFAULTS.field,
          op: state?.op ?? DEFAULTS.op,
          value: Number(state?.value ?? DEFAULTS.value),
          enabled: Boolean(state?.enabled)
        });
      }
      nextId = Number(data.nextId) || 6;
    }
  } catch { /* игнор */ }
}

function saveToLS() {
  const entries = [...RULE_STATE.entries()];
  localStorage.setItem(LS_KEY, JSON.stringify({ entries, nextId }));
}

function getRuleState(id) {
  if (!RULE_STATE.has(id)) RULE_STATE.set(id, { ...DEFAULTS, name: `Новое правило` });
  return RULE_STATE.get(id);
}

/* ===== Утилиты ===== */
function setFieldRadios(name, value) {
  document.querySelectorAll(`input[name="${name}"]`).forEach(r => { r.checked = (r.value === value); });
}
function getCheckedRadio(name, fallback) {
  const r = document.querySelector(`input[name="${name}"]:checked`);
  return r ? r.value : fallback;
}
function toggleIndicator(el, enabled) {
  if (enabled) {
    el.classList.add('is-on'); el.setAttribute('aria-checked', 'true');
  } else {
    el.classList.remove('is-on'); el.setAttribute('aria-checked', 'false');
  }
}

/* ===== Рендер ===== */
function ruleItemHTML(id, name, enabled) {
  return `
    <div class="rule-item" data-rule="${id}">
      <button class="rule-btn" type="button" data-rule="${id}">
        <span>${name || `Новое правило`}</span>
        <span class="rule-status" role="checkbox"
              aria-checked="${enabled ? 'true' : 'false'}"
              tabindex="0" aria-label="Включить правило"></span>
      </button>
      <button class="rule-delete" type="button" data-rule="${id}" aria-label="Удалить правило ${name || id}"></button>
    </div>
  `.trim();
}

function renderRules() {
  const items = [...RULE_STATE.entries()]
    .sort((a,b) => Number(a[0]) - Number(b[0]))
    .map(([id, st]) => ruleItemHTML(id, st.name, st.enabled))
    .join('\n');
  rulesList.innerHTML = items;
}

/* ===== Делегирование событий по списку правил ===== */
rulesList.addEventListener('click', (e) => {
  const delBtn = e.target.closest('.rule-delete');
  if (delBtn) {
    const id = delBtn.dataset.rule;
    RULE_STATE.delete(id);
    saveToLS();
    renderRules();
    return;
  }

  const indicator = e.target.closest('.rule-status');
  const btn = e.target.closest('.rule-btn');

  if (indicator && btn) {
    e.stopPropagation();
    const id = btn.dataset.rule;
    const st = getRuleState(id);
    st.enabled = !st.enabled;
    toggleIndicator(indicator, st.enabled);
    saveToLS();
    return;
  }

  if (btn) openEditModal(btn);
});

rulesList.addEventListener('keydown', (e) => {
  const indicator = e.target.closest('.rule-status');
  const btn = e.target.closest('.rule-btn');
  if (indicator && btn && (e.key === ' ' || e.key === 'Spacebar' || e.key === 'Enter')) {
    e.preventDefault(); e.stopPropagation();
    const id = btn.dataset.rule;
    const st = getRuleState(id);
    st.enabled = !st.enabled;
    toggleIndicator(indicator, st.enabled);
    saveToLS();
  }
});

/* ===== Редактирование существующего правила ===== */
function openEditModal(btn) {
  currentBtn = btn;
  const id = btn.dataset.rule;
  const st = getRuleState(id);

  setFieldRadios('field', st.field);
  opSelect.value = st.op;
  thresholdInput.value = st.value;

  editModal.classList.add('is-open');
  editModal.setAttribute('aria-hidden', 'false');
  setTimeout(() => thresholdInput.focus(), 0);
}
function closeEditModal() {
  editModal.classList.remove('is-open');
  editModal.setAttribute('aria-hidden', 'true');
  if (currentBtn) currentBtn.focus();
  currentBtn = null;
}
function saveEditModal() {
  if (!currentBtn) return;
  const id = currentBtn.dataset.rule;
  const st = getRuleState(id);

  st.field = getCheckedRadio('field', DEFAULTS.field);
  st.op = opSelect.value;
  st.value = Number(thresholdInput.value) || 0;

  saveToLS();
  closeEditModal();
}

/* Кнопки модалки редактирования */
saveBtn.addEventListener('click', saveEditModal);
cancelBtn.addEventListener('click', closeEditModal);
editModal.addEventListener('click', (e) => {
  if (e.target.classList.contains('modal__backdrop')) closeEditModal();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && editModal.classList.contains('is-open')) closeEditModal();
});
thresholdInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') saveEditModal();
});

/* ===== Создание нового правила ===== */
function openAddModal() {
  addNameInput.value = 'Новое правило'; // пусть пользователь сам введёт (или останется пустым)

  setFieldRadios('add_field', 'Timestamp');
  addOpSelect.value = '>';
  addThresholdInput.value = 10;

  addModal.classList.add('is-open');
  addModal.setAttribute('aria-hidden', 'false');
  setTimeout(() => addNameInput.focus(), 0);
}
function closeAddModal() {
  addModal.classList.remove('is-open');
  addModal.setAttribute('aria-hidden', 'true');
  if (addRuleBtn) addRuleBtn.focus();
}
function saveAddModal() {
  const idNum = (nextId || (Math.max(0, ...[...RULE_STATE.keys()].map(k => +k || 0)) + 1));
  const id = String(idNum);
  const name = (addNameInput.value || `Новое правило`).trim();

  const state = {
    name,
    field: getCheckedRadio('add_field', 'Timestamp'),
    op: addOpSelect.value,
    value: Number(addThresholdInput.value) || 0,
    enabled: true
  };

  RULE_STATE.set(id, state);
  nextId = idNum + 1;
  saveToLS();
  renderRules();
  closeAddModal();
}

/* Кнопки модалки добавления */
if (addRuleBtn) addRuleBtn.addEventListener('click', openAddModal);
if (addSaveBtn) addSaveBtn.addEventListener('click', saveAddModal);
if (addCancelBtn) addCancelBtn.addEventListener('click', closeAddModal);
addModal.addEventListener('click', (e) => {
  if (e.target.classList.contains('modal__backdrop')) closeAddModal();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && addModal.classList.contains('is-open')) closeAddModal();
});
addThresholdInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') saveAddModal();
});

/* ===== Старт ===== 
(function init(){
  loadFromLS();

  // Если пусто — создать 5 базовых правил 1..5
  if (RULE_STATE.size === 0) {
    for (let i = 1; i <= 5; i++) {
      RULE_STATE.set(String(i), {
        name: `Правило ${i}`,
        field: DEFAULTS.field,
        op: DEFAULTS.op,
        value: DEFAULTS.value,
        enabled: false
      });
    }
    nextId = 6;
    saveToLS();
  } else {
    const maxId = Math.max(...[...RULE_STATE.keys()].map(k => Number(k) || 0), 5);
    if (!nextId || nextId <= maxId) nextId = maxId + 1;
  }

  renderRules();
})(); */

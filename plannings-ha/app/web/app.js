'use strict';

const DAYS = ['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi','Dimanche'];
const DAYS_SHORT = ['Lun','Mar','Mer','Jeu','Ven','Sam','Dim'];
const MODE_LABEL = {
  off:'Arrêt', heat:'Chauffage', cool:'Froid', fan_only:'Ventilation',
  dry:'Déshumidification', heat_cool:'Auto', auto:'Auto', on:'Marche'
};

const S = { entities: [], entity: null, schedules: [], schedule: null, tile: null, draft: null };

const $ = (id) => document.getElementById(id);

async function api(path, opts) {
  const r = await fetch(path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opts || {}));
  const txt = await r.text();
  let data = {};
  try { data = txt ? JSON.parse(txt) : {}; } catch (e) { data = { raw: txt }; }
  if (!r.ok) throw new Error(data.error || ('HTTP ' + r.status));
  return data;
}

function keyOf(dow, hour) { return dow + '-' + hour; }
function dayHour(key) { const p = key.split('-'); return [parseInt(p[0],10), parseInt(p[1],10)]; }

function tileLabel(action) {
  if (!action) return '';
  if (action.action === 'off') return 'OFF';
  if (action.action === 'on') return 'ON';
  if (action.action === 'climate') {
    const m = action.hvac;
    let t = { heat:'CH', cool:'FR', fan_only:'VEN', dry:'DESH', heat_cool:'AUTO', auto:'AUTO', off:'OFF' }[m] || (m||'').toUpperCase();
    if (action.temp != null) t += '\n' + action.temp + '°';
    return t;
  }
  return '?';
}

function tileClass(action) {
  if (!action) return 'empty';
  if (action.action === 'off') return 'off';
  if (action.action === 'on') return 'on';
  if (action.action === 'climate') return action.hvac || 'auto';
  return 'auto';
}

/* ---------------- grid ---------------- */
function renderGrid() {
  const g = $('grid');
  g.innerHTML = '';
  g.appendChild(el('div', 'corner'));
  for (let h = 0; h < 24; h++) g.appendChild(el('div', 'gh', String(h).padStart(2,'0') + 'h'));
  const slots = (S.schedule && S.schedule.slots) || {};
  for (let d = 0; d < 7; d++) {
    g.appendChild(el('div', 'gd', DAYS_SHORT[d]));
    for (let h = 0; h < 24; h++) {
      const k = keyOf(d, h);
      const a = slots[k];
      const cls = 'tile ' + tileClass(a);
      const t = el('div', cls, tileLabel(a));
      t.title = DAYS[d] + ' ' + h + 'h — ' + (a ? labelOf(a) : 'aucun créneau');
      t.onclick = () => openTile(d, h);
      t.style.whiteSpace = 'pre-line';
      g.appendChild(t);
    }
  }
  $('hint').textContent = S.schedule
    ? (S.schedule.enabled ? 'planning actif' : 'planning désactivé') +
      (S.schedule.active ? ' · sélectionné' : ' · non sélectionné')
    : 'aucun planning pour cette entité';
  $('chk-enabled').checked = !!(S.schedule && S.schedule.enabled);
  renderScheduleSelect();
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function labelOf(a) {
  if (!a) return 'aucun créneau';
  if (a.action === 'off') return 'Arrêt';
  if (a.action === 'on') return 'Marche';
  const bits = [MODE_LABEL[a.hvac] || a.hvac];
  if (a.temp != null) bits.push(a.temp + '°');
  if (a.fan) bits.push('ventil. ' + a.fan);
  if (a.preset) bits.push('preset ' + a.preset);
  return bits.join(' · ');
}

/* ---------------- selects ---------------- */
function renderEntitySelect() {
  const sel = $('sel-entity');
  sel.innerHTML = '';
  S.entities.forEach((e) => {
    const o = document.createElement('option');
    o.value = e.entity_id;
    o.textContent = e.name + '  (' + e.state + ')';
    sel.appendChild(o);
  });
  if (S.entity) sel.value = S.entity.entity_id;
}

function renderScheduleSelect() {
  const sel = $('sel-schedule');
  sel.innerHTML = '';
  const none = document.createElement('option');
  none.value = '';
  none.textContent = S.schedules.length ? '— choisir un planning —' : '— aucun planning —';
  sel.appendChild(none);
  S.schedules.forEach((s) => {
    const o = document.createElement('option');
    o.value = s.id;
    o.textContent = s.name + (s.active ? '  ✓' : '') + (s.enabled ? '' : '  (off)');
    sel.appendChild(o);
  });
  if (S.schedule) sel.value = S.schedule.id;
}

/* ---------------- tile editor ---------------- */
function openTile(d, h) {
  if (!S.schedule) { alert('Crée d\'abord un planning pour cette entité.'); return; }
  S.tile = { dow: d, hour: h };
  const k = keyOf(d, h);
  S.draft = JSON.parse(JSON.stringify(S.schedule.slots[k] || null));
  $('tile-title').textContent = DAYS[d] + ' · ' + String(h).padStart(2,'0') + ':00 — ' + S.entity.name;
  buildActionChips();
  fillEditor();
  $('view-grid').classList.add('hidden');
  $('view-tile').classList.remove('hidden');
  loadLive();
}

function buildActionChips() {
  const box = $('action-list');
  box.innerHTML = '';
  const dom = (S.entity || {}).domain;
  const choices = [];
  if (dom === 'climate') {
    choices.push({ id: 'off', label: 'Arrêt', mk: () => ({ action: 'off' }) });
    (S.entity.hvac_modes || ['heat','cool','fan_only']).forEach((m) => {
      if (m === 'off') return;
      choices.push({ id: 'm_' + m, label: MODE_LABEL[m] || m,
        mk: () => ({ action: 'climate', hvac: m, temp: null, fan: null, preset: null }) });
    });
  } else {
    choices.push({ id: 'off', label: 'Arrêt', mk: () => ({ action: 'off' }) });
    choices.push({ id: 'on', label: 'Marche', mk: () => ({ action: 'on' }) });
  }
  choices.push({ id: 'none', label: 'Aucun créneau', mk: () => null });
  S.choices = choices;
  choices.forEach((c) => {
    const b = el('button', 'chip', c.label);
    b.dataset.cid = c.id;
    b.onclick = () => { S.draft = c.mk(); fillEditor(); };
    box.appendChild(b);
  });
}

function currentChoiceId() {
  if (!S.draft) return 'none';
  if (S.draft.action === 'off') return 'off';
  if (S.draft.action === 'on') return 'on';
  if (S.draft.action === 'climate') return 'm_' + S.draft.hvac;
  return 'none';
}

function fillEditor() {
  const cid = currentChoiceId();
  Array.from($('action-list').children).forEach((b) => {
    b.classList.toggle('sel', b.dataset.cid === cid);
  });
  const isClimate = S.draft && S.draft.action === 'climate';
  const hv = isClimate ? S.draft.hvac : null;
  const wantsTemp = isClimate && ['heat','cool','heat_cool','auto'].indexOf(hv) >= 0;
  $('f-temp').style.display = wantsTemp ? '' : 'none';
  $('f-fan').style.display = isClimate ? '' : 'none';
  $('f-preset').style.display = (isClimate && (S.entity.preset_modes || []).length) ? '' : 'none';

  if (wantsTemp) {
    const t = (S.draft.temp != null) ? S.draft.temp : (S.entity.temperature != null ? S.entity.temperature : 19);
    $('in-temp').value = t;
    $('in-temp').min = S.entity.min_temp != null ? S.entity.min_temp : 10;
    $('in-temp').max = S.entity.max_temp != null ? S.entity.max_temp : 30;
    $('in-temp').step = S.entity.target_temp_step || 0.5;
    $('temp-max').textContent = 'min ' + $('in-temp').min + '° / max ' + $('in-temp').max + '°';
  }
  if (isClimate) {
    fillSelect($('in-fan'), S.entity.fan_modes || [], S.draft.fan);
    fillSelect($('in-preset'), S.entity.preset_modes || [], S.draft.preset);
  }
}

function fillSelect(sel, values, current) {
  sel.innerHTML = '';
  const keep = document.createElement('option');
  keep.value = '';
  keep.textContent = '— inchangé —';
  sel.appendChild(keep);
  values.forEach((v) => {
    const o = document.createElement('option');
    o.value = v; o.textContent = v;
    sel.appendChild(o);
  });
  sel.value = current || '';
}

function collectDraft() {
  if (!S.draft) return null;
  if (S.draft.action === 'climate') {
    if (['heat','cool','heat_cool','auto'].indexOf(S.draft.hvac) >= 0) {
      S.draft.temp = parseFloat($('in-temp').value);
    } else {
      S.draft.temp = null;
    }
    S.draft.fan = $('in-fan').value || null;
    S.draft.preset = $('in-preset').value || null;
  }
  return S.draft;
}

async function saveTile() {
  const a = collectDraft();
  const k = keyOf(S.tile.dow, S.tile.hour);
  await api('api/schedules/' + S.schedule.id + '/slot', {
    method: 'POST', body: JSON.stringify({ key: k, action: a })
  });
  await reloadSchedule();
  backToGrid();
}

async function clearTile() {
  const k = keyOf(S.tile.dow, S.tile.hour);
  await api('api/schedules/' + S.schedule.id + '/slot', {
    method: 'POST', body: JSON.stringify({ key: k, action: null })
  });
  await reloadSchedule();
  backToGrid();
}

function backToGrid() {
  $('view-tile').classList.add('hidden');
  $('view-grid').classList.remove('hidden');
  renderGrid();
}

async function fillDay() {
  const a = collectDraft();
  if (!a) { alert('Choisis d\'abord une action.'); return; }
  if (!confirm('Appliquer ce réglage aux 24 heures de ' + DAYS[S.tile.dow] + ' ?')) return;
  for (let h = 0; h < 24; h++) {
    await api('api/schedules/' + S.schedule.id + '/slot', {
      method: 'POST', body: JSON.stringify({ key: keyOf(S.tile.dow, h), action: a })
    });
  }
  await reloadSchedule();
  backToGrid();
}

async function fillAllDays() {
  const a = collectDraft();
  if (!a) { alert('Choisis d\'abord une action.'); return; }
  if (!confirm('Appliquer ce réglage à ' + S.tile.hour + 'h tous les jours ?')) return;
  for (let d = 0; d < 7; d++) {
    await api('api/schedules/' + S.schedule.id + '/slot', {
      method: 'POST', body: JSON.stringify({ key: keyOf(d, S.tile.hour), action: a })
    });
  }
  await reloadSchedule();
  backToGrid();
}

/* ---------------- live state ---------------- */
async function loadLive() {
  try {
    const d = await api('api/entities');
    const e = (d.entities || []).find((x) => x.entity_id === S.entity.entity_id);
    if (e) $('tile-live').textContent = 'état actuel : ' + e.state +
      (e.temperature != null ? ' · consigne ' + e.temperature + '°' : '');
  } catch (err) { /* silencieux */ }
}

/* ---------------- schedules ---------------- */
async function loadEntities() {
  const d = await api('api/entities');
  S.entities = d.entities || [];
  if (!S.entity && S.entities.length) S.entity = S.entities[0];
  renderEntitySelect();
}

async function loadSchedules(keepId) {
  if (!S.entity) return;
  const d = await api('api/schedules?entity_id=' + encodeURIComponent(S.entity.entity_id));
  S.schedules = d.schedules || [];
  if (keepId) S.schedule = S.schedules.find((s) => s.id === keepId) || S.schedules[0] || null;
  else S.schedule = S.schedules.find((s) => s.active) || S.schedules[0] || null;
  renderScheduleSelect();
  renderGrid();
}

async function reloadSchedule() {
  if (!S.schedule) return;
  const d = await api('api/schedules/' + S.schedule.id);
  S.schedule = d.schedule;
  const i = S.schedules.findIndex((s) => s.id === S.schedule.id);
  if (i >= 0) S.schedules[i] = S.schedule;
}

async function onEntityChange() {
  const id = $('sel-entity').value;
  S.entity = S.entities.find((e) => e.entity_id === id) || null;
  await loadSchedules(null);
}

async function onScheduleChange() {
  const id = $('sel-schedule').value;
  if (!id) { S.schedule = null; renderGrid(); return; }
  S.schedule = S.schedules.find((s) => s.id === id) || null;
  if (S.schedule && !S.schedule.active) {
    await api('api/schedules/' + S.schedule.id + '/activate', { method: 'POST', body: '{}' });
    await loadSchedules(S.schedule.id);
  } else {
    renderGrid();
  }
}

async function newSchedule() {
  if (!S.entity) return;
  const name = prompt('Nom du nouveau planning :', 'Planning ' + (S.schedules.length + 1));
  if (!name) return;
  const d = await api('api/schedules', { method: 'POST', body: JSON.stringify({ entity_id: S.entity.entity_id, name: name }) });
  await loadSchedules(d.schedule.id);
}

async function saveSchedule() {
  if (!S.schedule) { alert('Aucun planning à sauvegarder.'); return; }
  const name = prompt('Nom du planning :', S.schedule.name);
  if (name === null) return;
  const d = await api('api/schedules/' + S.schedule.id, {
    method: 'PUT',
    body: JSON.stringify({ name: name, slots: S.schedule.slots, enabled: $('chk-enabled').checked })
  });
  S.schedule = d.schedule;
  await loadSchedules(S.schedule.id);
  $('hint').textContent = 'sauvegardé';
}

async function duplicateSchedule() {
  if (!S.schedule) return;
  const name = prompt('Nom de la copie :', S.schedule.name + ' (copie)');
  if (!name) return;
  const d = await api('api/schedules/' + S.schedule.id + '/duplicate', { method: 'POST', body: JSON.stringify({ name: name }) });
  await loadSchedules(d.schedule.id);
}

async function deleteSchedule() {
  if (!S.schedule) return;
  if (!confirm('Supprimer le planning « ' + S.schedule.name + ' » ?')) return;
  await api('api/schedules/' + S.schedule.id, { method: 'DELETE' });
  S.schedule = null;
  await loadSchedules(null);
}

async function toggleEnabled() {
  if (!S.schedule) { $('chk-enabled').checked = false; return; }
  const d = await api('api/schedules/' + S.schedule.id, {
    method: 'PUT', body: JSON.stringify({ enabled: $('chk-enabled').checked })
  });
  S.schedule = d.schedule;
  await loadSchedules(S.schedule.id);
}

/* ---------------- engine ---------------- */
async function loadStatus() {
  const c = await api('api/config');
  const eng = c.engine || {};
  const be = $('badge-engine'), bs = $('badge-sim');
  be.textContent = eng.engine_enabled ? 'moteur actif' : 'moteur arrêté';
  be.className = 'badge' + (eng.engine_enabled ? ' on' : '');
  bs.textContent = eng.dry_run ? 'simulation' : 'réel';
  bs.className = 'badge' + (eng.dry_run ? ' sim' : ' on');
  $('btn-engine').textContent = eng.engine_enabled ? 'Arrêter le moteur' : 'Démarrer le moteur';
  $('btn-sim').textContent = eng.dry_run ? 'Passer en réel' : 'Repasser en simulation';
  if (eng.last_error) $('hint').textContent = 'moteur : ' + eng.last_error;
}

async function toggleEngine() {
  const c = await api('api/config');
  const on = !(c.engine || {}).engine_enabled;
  if (on && !confirm('Démarrer le moteur ? Il appliquera les créneaux du planning sélectionné (en ' +
      ((c.engine || {}).dry_run ? 'simulation' : 'RÉEL') + ').')) return;
  await api('api/settings', { method: 'POST', body: JSON.stringify({ engine_enabled: on }) });
  await loadStatus();
}

async function toggleSim() {
  const c = await api('api/config');
  const dry = !(c.engine || {}).dry_run;
  if (!dry && !confirm('Passer en mode RÉEL : les créneaux piloteront vraiment les climatisations. Continuer ?')) return;
  await api('api/settings', { method: 'POST', body: JSON.stringify({ dry_run: dry }) });
  await loadStatus();
}

/* ---------------- log ---------------- */
function fmtTs(ts) {
  const d = new Date(ts * 1000);
  return d.toLocaleString('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

async function loadLog() {
  const d = await api('api/log?limit=120');
  const lines = (d.log || []).map((r) =>
    fmtTs(r.ts) + '  ' + (r.ok ? '  ' : '! ') + (r.entity_id || '') + '  ' + r.message);
  $('log').textContent = lines.length ? lines.join('\n') : '(journal vide)';
}

/* ---------------- init ---------------- */
function bind() {
  $('sel-entity').onchange = onEntityChange;
  $('sel-schedule').onchange = onScheduleChange;
  $('btn-new').onclick = newSchedule;
  $('btn-save').onclick = saveSchedule;
  $('btn-duplicate').onclick = duplicateSchedule;
  $('btn-delete').onclick = deleteSchedule;
  $('chk-enabled').onchange = toggleEnabled;
  $('btn-engine').onclick = toggleEngine;
  $('btn-sim').onclick = toggleSim;
  $('btn-back').onclick = backToGrid;
  $('btn-tile-save').onclick = saveTile;
  $('btn-tile-clear').onclick = clearTile;
  $('btn-to-day').onclick = fillDay;
  $('btn-to-days').onclick = fillAllDays;
  $('btn-log').onclick = async () => {
    $('logbox').classList.toggle('hidden');
    if (!$('logbox').classList.contains('hidden')) await loadLog();
  };
  $('btn-log-refresh').onclick = loadLog;
  Array.from(document.querySelectorAll('[data-temp]')).forEach((b) => {
    b.onclick = () => {
      const v = parseFloat($('in-temp').value || '19') + parseFloat(b.dataset.temp);
      const min = parseFloat($('in-temp').min || '10'), max = parseFloat($('in-temp').max || '30');
      $('in-temp').value = Math.min(max, Math.max(min, Math.round(v * 2) / 2));
    };
  });
}

async function init() {
  bind();
  try {
    await loadStatus();
    await loadEntities();
    await loadSchedules(null);
  } catch (e) {
    $('hint').textContent = 'erreur : ' + e.message;
  }
}

init();

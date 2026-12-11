'use strict';

/* =========================================================
   Plannings HA — plannings multi-entités, créneaux au quart
   d'heure, couleurs par entité, thème Home Assistant.
   ========================================================= */

const DAYS = ['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi','Dimanche'];
const DAYS_SHORT = ['Lun','Mar','Mer','Jeu','Ven','Sam','Dim'];
const MODE_LABEL = {
  off:'Arrêt', heat:'Chauffage', cool:'Froid', fan_only:'Ventilation',
  dry:'Déshumidification', heat_cool:'Auto', auto:'Auto', on:'Marche'
};
const MODE_SHORT = {
  off:'OFF', heat:'CH', cool:'FR', fan_only:'VEN', dry:'DESH',
  heat_cool:'AUTO', auto:'AUTO', on:'ON'
};
const QUARTERS = [0, 15, 30, 45];

const S = { entities: [], plans: [], plan: null, tile: null, draft: null, editEntity: null };

const $ = (id) => document.getElementById(id);
const pad = (n) => String(n).padStart(2, '0');
const clone = (o) => (o == null ? null : JSON.parse(JSON.stringify(o)));

async function api(path, opts) {
  const r = await fetch(path, Object.assign({ headers: { 'Content-Type': 'application/json' } }, opts || {}));
  const txt = await r.text();
  let data = {};
  try { data = txt ? JSON.parse(txt) : {}; } catch (e) { data = { raw: txt }; }
  if (!r.ok) throw new Error(data.error || ('HTTP ' + r.status));
  return data;
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

/* ---------------- entités / couleurs ---------------- */
function entityInfo(eid) {
  return S.entities.find((x) => x.entity_id === eid) ||
    { entity_id: eid, name: eid, domain: eid.split('.')[0], color: '#4da3ff' };
}
function entityName(eid) { return entityInfo(eid).name; }
function colorOf(eid) { return entityInfo(eid).color || '#4da3ff'; }

function luminance(color) {
  let r, g, b;
  const s = String(color || '').trim();
  const m = s.match(/rgba?\(([^)]+)\)/);
  if (m) {
    const p = m[1].split(',').map((x) => parseFloat(x));
    r = p[0]; g = p[1]; b = p[2];
  } else if (/^#[0-9a-f]{6}$/i.test(s)) {
    const n = parseInt(s.slice(1), 16);
    r = (n >> 16) & 255; g = (n >> 8) & 255; b = n & 255;
  } else {
    return 0.2;
  }
  const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
}
function contrast(color) { return luminance(color) > 0.45 ? '#10151d' : '#ffffff'; }

/* ---------------- libellés ---------------- */
function shortLabel(a) {
  if (!a) return '';
  if (a.action === 'off') return 'OFF';
  if (a.action === 'on') return 'ON';
  if (a.action === 'climate') {
    let t = MODE_SHORT[a.hvac] || (a.hvac || '').toUpperCase();
    if (a.temp != null) t += a.temp + '°';
    return t;
  }
  return '?';
}
function labelOf(a) {
  if (!a) return 'aucun créneau';
  const pre = a.minute ? 'dès ' + pad(a.minute) + ' · ' : '';
  if (a.action === 'off') return pre + 'Arrêt';
  if (a.action === 'on') return pre + 'Marche';
  const bits = [MODE_LABEL[a.hvac] || a.hvac];
  if (a.temp != null) bits.push(a.temp + '°');
  if (a.fan) bits.push('ventil. ' + a.fan);
  if (a.preset) bits.push('preset ' + a.preset);
  return pre + bits.join(' · ');
}

function keyOf(dow, hour) { return dow + '-' + hour; }
function slotGroup(dow, hour) {
  if (!S.plan) return {};
  return (S.plan.slots || {})[keyOf(dow, hour)] || {};
}

/* ---------------- grille ---------------- */
function renderGrid() {
  const g = $('grid');
  g.innerHTML = '';
  g.appendChild(el('div', 'corner'));
  for (let h = 0; h < 24; h++) g.appendChild(el('div', 'gh', pad(h) + 'h'));

  const ents = S.plan ? S.plan.entities : [];
  for (let d = 0; d < 7; d++) {
    g.appendChild(el('div', 'gd', DAYS_SHORT[d]));
    for (let h = 0; h < 24; h++) {
      const group = slotGroup(d, h);
      const present = ents.filter((e) => group[e]);
      const t = el('div', 'tile' + (present.length ? '' : ' empty'));
      present.forEach((eid) => {
        const a = group[eid];
        const b = el('div', 'band');
        b.style.background = colorOf(eid);
        b.style.color = contrast(colorOf(eid));
        const clock = a.minute ? pad(a.minute) + "'" : '';
        const txt = present.length === 1 ? shortLabel(a)
          : (a.action === 'climate' ? (MODE_SHORT[a.hvac] || '') : (a.action === 'on' ? 'ON' : 'OFF'));
        b.textContent = clock + txt;
        b.title = entityName(eid) + ' — ' + labelOf(a);
        t.appendChild(b);
      });
      t.title = DAYS[d] + ' ' + pad(h) + ':00 — ' + (present.length
        ? present.map((e) => entityName(e) + ' : ' + labelOf(group[e])).join('\n')
        : 'aucun créneau');
      t.onclick = () => openTile(d, h);
      g.appendChild(t);
    }
  }
  updateHint();
  $('chk-enabled').checked = !!(S.plan && S.plan.active);
  $('chk-enabled').title = (S.plan && S.plan.active && S.plan.helper_state === 'off')
    ? 'Actif en base, mais suspendu par son switch HA (à ne décocher que pour le désactiver vraiment)'
    : 'Active ou désactive ce planning (et son switch HA)';
}

function updateHint() {
  if (!S.plan) { $('hint').textContent = 'aucun planning — clique sur « Nouveau »'; return; }
  const n = Object.keys(S.plan.slots || {}).length;
  $('hint').textContent = S.plan.name + ' · ' + S.plan.entities.length + ' entité(s) · ' +
    n + ' créneau(x)' + (S.plan.active ? ' · actif' : ' · inactif');
}

/* ---------------- barre des entités (couleurs) ---------------- */
function renderEntitiesBar() {
  const box = $('entities-bar');
  box.innerHTML = '';
  if (!S.plan) { box.classList.add('hidden'); return; }
  box.classList.remove('hidden');

  S.plan.entities.forEach((eid) => {
    const info = entityInfo(eid);
    const chip = el('label', 'echip');
    const inp = document.createElement('input');
    inp.type = 'color';
    inp.value = colorOf(eid);
    inp.title = 'couleur de ' + info.name;
    const tag = el('span', 'ename', info.name);
    tag.style.background = colorOf(eid);
    tag.style.color = contrast(colorOf(eid));
    inp.oninput = () => { tag.style.background = inp.value; tag.style.color = contrast(inp.value); };
    inp.onchange = async () => {
      try {
        await api('api/colors', { method: 'POST', body: JSON.stringify({ entity_id: eid, color: inp.value }) });
        const ent = S.entities.find((x) => x.entity_id === eid);
        if (ent) ent.color = inp.value;
        renderAll();
      } catch (e) { alert('Couleur refusée : ' + e.message); }
    };
    chip.appendChild(inp);
    chip.appendChild(tag);
    if (S.plan.entities.length > 1) {
      const x = el('button', 'x', '×');
      x.title = 'Retirer cette entité du planning';
      x.onclick = async (ev) => {
        ev.preventDefault();
        if (!confirm('Retirer « ' + info.name + ' » et tous ses créneaux de ce planning ?')) return;
        const d = await api('api/schedules/' + S.plan.id + '/entities',
          { method: 'POST', body: JSON.stringify({ entity_id: eid, op: 'remove' }) });
        adoptPlan(d.schedule);
      };
      chip.appendChild(x);
    }
    box.appendChild(chip);
  });

  const avail = S.entities.filter((e) => !S.plan.entities.includes(e.entity_id));
  if (avail.length) {
    const sel = document.createElement('select');
    sel.className = 'addent';
    sel.appendChild(new Option('＋ ajouter une entité…', ''));
    avail.forEach((e) => sel.appendChild(new Option(e.name + ' (' + e.state + ')', e.entity_id)));
    sel.onchange = async () => {
      if (!sel.value) return;
      const d = await api('api/schedules/' + S.plan.id + '/entities',
        { method: 'POST', body: JSON.stringify({ entity_id: sel.value, op: 'add' }) });
      adoptPlan(d.schedule);
    };
    box.appendChild(sel);
  }
}

/* ---------------- liste des plannings sauvegardés ---------------- */
function renderPlanList() {
  const box = $('plan-list');
  box.innerHTML = '';
  if (!S.plans.length) {
    box.appendChild(el('div', 'plans-empty', 'Aucun planning sauvegardé. Clique sur « Nouveau » pour en créer un.'));
    return;
  }
  S.plans.forEach((p) => {
    const gated = !!p.active && p.helper_state === 'off';
    const running = !!p.active && !gated;
    const row = el('div', 'plan-row' + (S.plan && S.plan.id === p.id ? ' cur' : '') + (running ? ' active' : ''));
    const sw = document.createElement('input');
    sw.type = 'checkbox';
    sw.className = 'pact';
    sw.checked = running;
    sw.disabled = gated;
    sw.title = gated ? 'Suspendu par son switch HA (Tempo) — la coche = tourne maintenant'
                     : (running ? 'Désactiver ce planning' : 'Activer ce planning');
    sw.onclick = (ev) => ev.stopPropagation();
    sw.onchange = async (ev) => {
      ev.stopPropagation();
      const ok = await setPlanActive(p, sw.checked);
      if (!ok) renderPlanList();
    };
    const dots = el('div', 'dots');
    p.entities.forEach((eid) => {
      const d = el('span', 'pdot');
      d.style.background = colorOf(eid);
      dots.appendChild(d);
    });
    const main = el('div', 'pmain');
    main.appendChild(el('div', 'pname', p.name));
    const n = Object.keys(p.slots || {}).length;
    main.appendChild(el('div', 'pmeta',
      (p.entities.length ? p.entities.map(entityName).join(' · ') : 'aucune entité') +
      ' — ' + n + ' créneau(x)' +
      (running ? ' · actif' : (gated ? ' · suspendu (switch HA off)' : ' · inactif'))));
    row.appendChild(sw);
    row.appendChild(dots);
    row.appendChild(main);
    if (running) row.appendChild(el('span', 'pbadge', '★ moteur'));
    if (gated) row.appendChild(el('span', 'pbadge off', '⏸ switch off'));
    row.onclick = () => recallPlan(p.id);
    box.appendChild(row);
  });
}

/* La coche ne vaut que si l'état du switch est frais : on relit /api/schedules
   périodiquement (Tempo coupe le switch sans passer par l'UI) et on ne redessine
   que la liste, pour ne pas écraser un créneau en cours d'édition. */
async function refreshGates() {
  try {
    const d = await api('api/schedules');
    let changed = false;
    (d.schedules || []).forEach((r) => {
      const p = S.plans.find((x) => x.id === r.id);
      if (!p) return;
      if (p.helper_state !== r.helper_state || !!p.active !== !!r.active) {
        p.helper_state = r.helper_state;
        p.active = r.active;
        changed = true;
      }
    });
    if (changed) renderPlanList();
  } catch (e) { /* hors ligne : on garde l'affichage courant */ }
}

function renderPlanSelect() {
  const sel = $('sel-plan');
  sel.innerHTML = '';
  const none = new Option(S.plans.length ? '— choisir un planning —' : '— aucun planning —', '');
  sel.appendChild(none);
  S.plans.forEach((p) => {
    sel.appendChild(new Option(p.name + (p.active ? '  ★' : ''), p.id));
  });
  if (S.plan) sel.value = S.plan.id;
}

function renderAll() {
  renderPlanSelect();
  renderGrid();
  renderEntitiesBar();
  renderPlanList();
}

/* ---------------- chargement ---------------- */
async function loadEntities(force) {
  const d = await api('api/entities' + (force ? '?force=1' : ''));
  S.entities = d.entities || [];
}

async function loadPlans() {
  const d = await api('api/schedules');
  S.plans = d.schedules || [];
}

function adoptPlan(p) {
  S.plan = p || null;
  if (!p) { renderAll(); return; }
  const i = S.plans.findIndex((x) => x.id === p.id);
  if (i >= 0) S.plans[i] = p; else S.plans.push(p);
  renderAll();
}

async function refreshAll(keepId) {
  await loadPlans();
  const keep = keepId && S.plans.find((x) => x.id === keepId);
  const cur = !keep && S.plan && S.plans.find((x) => x.id === S.plan.id);
  const p = keep || cur || S.plans.find((x) => x.active) || S.plans[0] || null;
  adoptPlan(p);
}

async function reloadPlan() {
  if (!S.plan) return;
  const d = await api('api/schedules/' + S.plan.id);
  adoptPlan(d.schedule);
}

async function recallPlan(id) {
  // Sélectionner un planning ne l'active plus : on l'ouvre seulement pour l'éditer.
  const p = S.plans.find((x) => x.id === id);
  if (!p) return;
  adoptPlan(p);
}

async function onPlanSelect() {
  const id = $('sel-plan').value;
  if (!id) { S.plan = null; renderAll(); return; }
  await recallPlan(id);
}

/* ---------------- actions planning ---------------- */
async function newSchedule() {
  const name = prompt('Nom du nouveau planning :', 'Planning ' + (S.plans.length + 1));
  if (!name) return;
  // un planning neuf démarre vide : aucune entité liée, aucun créneau, pas activé
  const d = await api('api/schedules', { method: 'POST', body: JSON.stringify({ name: name }) });
  await loadPlans();
  adoptPlan(d.schedule);
}

async function saveSchedule() {
  if (!S.plan) { alert('Aucun planning à renommer.'); return; }
  const name = prompt('Nom du planning :', S.plan.name);
  if (name === null) return;
  const d = await api('api/schedules/' + S.plan.id, { method: 'PUT', body: JSON.stringify({ name: name }) });
  adoptPlan(d.schedule);
}

async function duplicateSchedule() {
  if (!S.plan) return;
  const name = prompt('Nom de la copie :', S.plan.name + ' (copie)');
  if (!name) return;
  const d = await api('api/schedules/' + S.plan.id + '/duplicate', { method: 'POST', body: JSON.stringify({ name: name }) });
  await loadPlans();
  adoptPlan(d.schedule);
}

async function deleteSchedule() {
  if (!S.plan) return;
  if (!confirm('Supprimer le planning « ' + S.plan.name + ' » ?')) return;
  const id = S.plan.id;
  await api('api/schedules/' + id, { method: 'DELETE' });
  S.plan = null;
  await refreshAll(null);
}

async function setPlanActive(p, on) {
  if (on) {
    const peers = S.plans.filter((o) => o.id !== p.id && o.active &&
      (o.entities || []).some((e) => (p.entities || []).includes(e)));
    if (peers.length) {
      const names = peers.map((o) => '« ' + o.name + ' »').join(', ');
      if (!confirm(p.name + ' pilote la même entité que ' + names +
          ', déjà actif. Activer les deux ? Les deux créneaux seront envoyés.')) return false;
    }
  }
  const d = await api('api/schedules/' + p.id + '/active', {
    method: 'POST', body: JSON.stringify({ active: !!on })
  });
  const i = S.plans.findIndex((x) => x.id === p.id);
  if (i >= 0) {
    S.plans[i] = d.schedule;
    // le switch suit la bascule (sync_switch côté serveur) : l'état effectif est connu
    S.plans[i].helper_state = (d.schedule.helper && d.schedule.helper.entity_id)
      ? (on ? 'on' : 'off') : null;
  }
  if (S.plan && S.plan.id === p.id) S.plan = d.schedule;
  renderAll();
  return true;
}

async function toggleEnabled() {
  if (!S.plan) { $('chk-enabled').checked = false; return; }
  if (!(await setPlanActive(S.plan, $('chk-enabled').checked))) {
    $('chk-enabled').checked = !!S.plan.active;
  }
}

/* ---------------- éditeur de créneau ---------------- */
function openTile(d, h) {
  if (!S.plan) { alert('Crée d\'abord un planning.'); return; }
  if (!S.plan.entities.length) { alert('Ajoute d\'abord une entité à ce planning (menu sous la grille).'); return; }
  const group = clone(slotGroup(d, h)) || {};
  const present = S.plan.entities.filter((e) => group[e]);
  S.tile = { dow: d, hour: h, group: group };
  S.editEntity = present[0] || S.plan.entities[0];
  S.draft = clone(group[S.editEntity] || null);
  renderSlotEditor();
  $('view-grid').classList.add('hidden');
  $('view-tile').classList.remove('hidden');
}

function renderSlotEditor() {
  const d = S.tile.dow, h = S.tile.hour;
  $('tile-title').textContent = DAYS[d] + ' · ' + pad(h) + ':00 – ' + pad(h) + ':59';

  const sel = $('sel-slot-entity');
  sel.innerHTML = '';
  S.plan.entities.forEach((eid) => {
    sel.appendChild(new Option(entityName(eid) + (S.tile.group[eid] ? '  ●' : ''), eid));
  });
  const avail = S.entities.filter((e) => !S.plan.entities.includes(e.entity_id));
  if (avail.length) {
    const og = document.createElement('optgroup');
    og.label = 'Ajouter au planning';
    avail.forEach((e) => og.appendChild(new Option('＋ ' + e.name, 'add:' + e.entity_id)));
    sel.appendChild(og);
  }
  sel.value = S.editEntity;

  $('slot-color').style.background = colorOf(S.editEntity);
  $('sel-minute').value = String((S.draft && S.draft.minute) || 0);
  buildActionChips();
  fillEditor();
  loadLive();
}

function buildActionChips() {
  const box = $('action-list');
  box.innerHTML = '';
  const info = entityInfo(S.editEntity);
  const choices = [];
  if (info.domain === 'climate') {
    choices.push({ id: 'off', label: 'Arrêt', mk: () => ({ action: 'off' }) });
    (info.hvac_modes || ['heat', 'cool', 'fan_only']).forEach((m) => {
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
    b.onclick = () => {
      S.draft = c.mk();
      if (S.draft) S.draft.minute = parseInt($('sel-minute').value, 10) || 0;
      fillEditor();
    };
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
  const info = entityInfo(S.editEntity);
  const isClimate = S.draft && S.draft.action === 'climate';
  const hv = isClimate ? S.draft.hvac : null;
  const wantsTemp = isClimate && ['heat', 'cool', 'heat_cool', 'auto'].indexOf(hv) >= 0;
  $('f-temp').style.display = wantsTemp ? '' : 'none';
  $('f-fan').style.display = (isClimate && (info.fan_modes || []).length) ? '' : 'none';
  $('f-preset').style.display = (isClimate && (info.preset_modes || []).length) ? '' : 'none';

  if (wantsTemp) {
    const t = (S.draft.temp != null) ? S.draft.temp : (info.temperature != null ? info.temperature : 19);
    const inp = $('in-temp');
    inp.value = t;
    inp.min = info.min_temp != null ? info.min_temp : 10;
    inp.max = info.max_temp != null ? info.max_temp : 30;
    inp.step = info.target_temp_step || 0.5;
    $('temp-max').textContent = 'min ' + inp.min + '° / max ' + inp.max + '°';
  }
  if (isClimate) {
    fillSelect($('in-fan'), info.fan_modes || [], S.draft.fan);
    fillSelect($('in-preset'), info.preset_modes || [], S.draft.preset);
  }
}

function fillSelect(sel, values, current) {
  sel.innerHTML = '';
  sel.appendChild(new Option('— inchangé —', ''));
  values.forEach((v) => sel.appendChild(new Option(v, v)));
  sel.value = current || '';
}

function collectDraft() {
  if (!S.draft) return null;
  S.draft.minute = parseInt($('sel-minute').value, 10) || 0;
  if (S.draft.action === 'climate') {
    if (['heat', 'cool', 'heat_cool', 'auto'].indexOf(S.draft.hvac) >= 0) {
      S.draft.temp = parseFloat($('in-temp').value);
    } else {
      S.draft.temp = null;
    }
    S.draft.fan = $('in-fan').value || null;
    S.draft.preset = $('in-preset').value || null;
  }
  return S.draft;
}

function stashDraft() {
  if (!S.tile || !S.editEntity) return;
  const a = collectDraft();
  if (a) S.tile.group[S.editEntity] = clone(a); else delete S.tile.group[S.editEntity];
}

async function onSlotEntityChange() {
  const v = $('sel-slot-entity').value;
  if (v.startsWith('add:')) {
    const eid = v.slice(4);
    stashDraft();
    const d = await api('api/schedules/' + S.plan.id + '/entities',
      { method: 'POST', body: JSON.stringify({ entity_id: eid, op: 'add' }) });
    adoptPlan(d.schedule);
    S.editEntity = eid;
    S.draft = S.tile.group[eid] ? clone(S.tile.group[eid]) : null;
    renderSlotEditor();
    return;
  }
  stashDraft();
  S.editEntity = v;
  S.draft = S.tile.group[v] ? clone(S.tile.group[v]) : null;
  renderSlotEditor();
}

async function postSlot(key, action) {
  await api('api/schedules/' + S.plan.id + '/slot', {
    method: 'POST',
    body: JSON.stringify({ key: key, entity_id: S.editEntity, action: action })
  });
}

async function saveTile() {
  const a = collectDraft();
  await postSlot(keyOf(S.tile.dow, S.tile.hour), a);
  await reloadPlan();
  backToGrid();
}

async function clearTile() {
  await postSlot(keyOf(S.tile.dow, S.tile.hour), null);
  await reloadPlan();
  backToGrid();
}

async function fillDay() {
  const a = collectDraft();
  if (!a) { alert('Choisis d\'abord une action.'); return; }
  if (!confirm('Appliquer ce réglage aux 24 heures de ' + DAYS[S.tile.dow] + ' pour ' + entityName(S.editEntity) + ' ?')) return;
  for (let h = 0; h < 24; h++) await postSlot(keyOf(S.tile.dow, h), a);
  await reloadPlan();
  backToGrid();
}

async function fillAllDays() {
  const a = collectDraft();
  if (!a) { alert('Choisis d\'abord une action.'); return; }
  if (!confirm('Appliquer ce réglage à ' + pad(S.tile.hour) + 'h tous les jours pour ' + entityName(S.editEntity) + ' ?')) return;
  for (let d = 0; d < 7; d++) await postSlot(keyOf(d, S.tile.hour), a);
  await reloadPlan();
  backToGrid();
}

function backToGrid() {
  $('view-tile').classList.add('hidden');
  $('view-grid').classList.remove('hidden');
  renderAll();
}

async function loadLive() {
  try {
    const d = await api('api/entities?force=1');
    const e = (d.entities || []).find((x) => x.entity_id === S.editEntity);
    if (e) {
      $('tile-live').textContent = 'état actuel : ' + e.state +
        (e.temperature != null ? ' · consigne ' + e.temperature + '°' : '');
    }
  } catch (err) { /* silencieux */ }
}

/* ---------------- moteur ---------------- */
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
  if (on && !confirm('Démarrer le moteur ? Il appliquera les créneaux des plannings actifs (en ' +
      ((c.engine || {}).dry_run ? 'simulation' : 'RÉEL') + ').')) return;
  await api('api/settings', { method: 'POST', body: JSON.stringify({ engine_enabled: on }) });
  await loadStatus();
}

async function toggleSim() {
  const c = await api('api/config');
  const dry = !(c.engine || {}).dry_run;
  if (!dry && !confirm('Passer en mode RÉEL : les créneaux piloteront vraiment les appareils. Continuer ?')) return;
  await api('api/settings', { method: 'POST', body: JSON.stringify({ dry_run: dry }) });
  await loadStatus();
}

/* ---------------- journal ---------------- */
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

/* ---------------- thème Home Assistant ---------------- */
const THEME_MAP = {
  '--bg': '--primary-background-color',
  '--panel': '--card-background-color',
  '--panel2': '--secondary-background-color',
  '--txt': '--primary-text-color',
  '--muted': '--secondary-text-color',
  '--acc': '--primary-color',
  '--line': '--divider-color'
};

function readParentTheme() {
  try {
    const doc = (window.parent && window.parent !== window) ? window.parent.document : null;
    if (!doc) return null;
    const cs = getComputedStyle(doc.documentElement);
    const out = {};
    Object.keys(THEME_MAP).forEach((ours) => {
      const v = cs.getPropertyValue(THEME_MAP[ours]).trim();
      if (v) out[ours] = v;
    });
    return Object.keys(out).length ? out : null;
  } catch (e) {
    return null;
  }
}

function applyTheme() {
  const root = document.documentElement;
  const vars = readParentTheme();
  if (vars) {
    Object.keys(vars).forEach((k) => root.style.setProperty(k, vars[k]));
    root.dataset.theme = 'ha';
  } else {
    Object.keys(THEME_MAP).forEach((k) => root.style.removeProperty(k));
    root.dataset.theme = 'fallback';
  }
  const bg = getComputedStyle(root).getPropertyValue('--bg').trim() || '#11151c';
  root.dataset.mode = luminance(bg) < 0.5 ? 'dark' : 'light';
}

function watchTheme() {
  applyTheme();
  try {
    const doc = (window.parent && window.parent !== window) ? window.parent.document : null;
    if (doc) {
      new MutationObserver(() => applyTheme()).observe(doc.documentElement,
        { attributes: true, attributeFilter: ['style', 'class', 'theme'] });
    }
  } catch (e) { /* iframe hors origine : thème par défaut */ }
  try {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);
  } catch (e) { /* navigateur ancien */ }
  setInterval(applyTheme, 5000);
  setInterval(refreshGates, 15000);
}

/* ---------------- init ---------------- */
function bind() {
  $('sel-plan').onchange = onPlanSelect;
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
  $('sel-slot-entity').onchange = onSlotEntityChange;
  $('sel-minute').onchange = () => {
    if (!S.draft) return;
    S.draft.minute = parseInt($('sel-minute').value, 10) || 0;
  };
  $('btn-log').onclick = async () => {
    $('logbox').classList.toggle('hidden');
    if (!$('logbox').classList.contains('hidden')) await loadLog();
  };
  $('btn-log-close').onclick = () => $('logbox').classList.add('hidden');
  $('btn-log-refresh').onclick = loadLog;
  Array.from(document.querySelectorAll('[data-temp]')).forEach((b) => {
    b.onclick = () => {
      const inp = $('in-temp');
      const v = parseFloat(inp.value || '19') + parseFloat(b.dataset.temp);
      const min = parseFloat(inp.min || '10'), max = parseFloat(inp.max || '30');
      inp.value = Math.min(max, Math.max(min, Math.round(v * 2) / 2));
    };
  });
}

async function init() {
  bind();
  watchTheme();
  try {
    await loadStatus();
    await loadEntities(true);
    await loadPlans();
    const p = S.plans.find((x) => x.active) || S.plans[0] || null;
    adoptPlan(p);
  } catch (e) {
    $('hint').textContent = 'erreur : ' + e.message;
    renderAll();
  }
}

init();

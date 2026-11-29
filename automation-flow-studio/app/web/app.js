/* Application : état, API, palette, inspecteur, vues Visuel et YAML. */
(function () {

const BASE = location.pathname.endsWith("/")
  ? location.pathname
  : location.pathname.replace(/[^/]*$/, "");

const State = {
  flow: null,
  selected: null,
  options: {},
  haAvailable: false,
  yamlDirty: false,
  graph: null
};

/* ------------------------------- utilitaires ------------------------------ */
function uid() {
  return "afs-" + Math.random().toString(36).slice(2, 8);
}
function esc(t) { return window.escHtml(t); }

async function api(path, options) {
  const response = await fetch(BASE + path, Object.assign({
    headers: { "Content-Type": "application/json" }
  }, options || {}));
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }
  if (response.status === 401 && data && (data.login_required || data.setup_required)) {
    location.href = data.setup_required ? "/setup" : "/login";
    throw new Error("Session fermée : redirection vers la connexion.");
  }
  if (!response.ok) throw new Error((data && data.error) || text || response.statusText);
  return data;
}

async function safeConfig() {
  try { return await api("api/config"); } catch (error) { return null; }
}

let toastTimer = null;
function toast(message, isError) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.toggle("error", !!isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 4200);
}

/* --------------------------------- modèle -------------------------------- */
function emptyFlow() {
  return {
    id: uid(), name: "Nouvelle automatisation", description: "",
    mode: "single", max: 10,
    options: { syntax: State.options.syntax || "modern", head_conditions: false },
    nodes: [], edges: []
  };
}

function newId() {
  let max = 0;
  State.flow.nodes.forEach(n => { const v = parseInt(n.id, 10); if (v > max) max = v; });
  return String(max + 1);
}
function newEdgeId() {
  return "e" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
}
function getNode(id) { return State.flow.nodes.find(n => n.id === id); }
function childrenOf(nodeId, port) {
  return State.flow.edges
    .filter(e => e.from === nodeId && (e.from_port || "out") === port)
    .map(e => getNode(e.to))
    .filter(Boolean);
}
function defaultKind(key) {
  const parts = key.split(".");
  return parts.length > 1 ? parts[1] : parts[0];
}
function makeNode(key, x, y) {
  const parts = key.split(".");
  const type = parts[0];
  const data = { kind: defaultKind(key) };
  if (type === "trigger") data.kind = parts[1];
  if (type === "condition") data.kind = parts[1];
  if (type === "action") data.kind = parts[1];
  if (type === "choose") data.branches = [{ kind: "state", label: "Branche 1" }];
  if (type === "parallel") data.count = 2;
  if (type === "repeat") { data.mode = "count"; data.count = 1; }
  if (type === "note") data.note = "";
  return { id: newId(), type: type, data: data, position: { x: x, y: y } };
}

/* ------------------------------ rendu graphe ------------------------------ */
function refreshGraph() {
  State.graph.setData(State.flow.nodes, State.flow.edges);
  renderVisual();
  compileNow();
}

function renderNode(node) { State.graph.updateNode(node); }

/* -------------------------------- palette -------------------------------- */
function renderPalette() {
  const host = document.getElementById("palette");
  host.innerHTML = "";
  PALETTE.forEach(([group, keys]) => {
    const box = document.createElement("div");
    box.className = "pal-group";
    box.innerHTML = "<h4>" + esc(group) + "</h4>";
    keys.forEach(key => {
      const def = NODE_DEFS[key];
      const item = document.createElement("div");
      item.className = "pal-item";
      item.innerHTML = '<span class="ic">' + (def.icon || "•") + '</span>' + esc(def.label);
      item.onclick = () => {
        const x = 120 + Math.random() * 240;
        const y = 80 + State.flow.nodes.length * 40;
        const node = makeNode(key, Math.round(x), Math.round(y));
        State.flow.nodes.push(node);
        State.graph.renderAll();
        State.graph.select(node.id);
        showInspector(node.id);
        renderVisual();
        compileNow();
      };
      box.appendChild(item);
    });
    host.appendChild(box);
  });
}

/* ------------------------------- inspecteur ------------------------------- */
function fieldWidget(field, value, onChange) {
  const wrap = document.createElement("div");
  wrap.className = "field" + (field.t === "bool" ? " chk" : "");
  const label = document.createElement("label");
  label.textContent = field.l;
  let input;

  switch (field.t) {
    case "textarea":
    case "yaml":
      input = document.createElement("textarea");
      input.rows = field.rows || 4;
      if (field.t === "yaml") input.spellcheck = false;
      break;
    case "select":
      input = document.createElement("select");
      (field.o || []).forEach(option => {
        const opt = document.createElement("option");
        opt.value = option; opt.textContent = option;
        input.appendChild(opt);
      });
      break;
    case "bool":
      input = document.createElement("input");
      input.type = "checkbox";
      input.checked = !!value;
      break;
    case "number":
      input = document.createElement("input");
      input.type = "number";
      break;
    default:
      input = document.createElement("input");
      input.type = "text";
      break;
  }

  if (field.t === "entity") { input.setAttribute("list", "dl-entities"); }
  if (field.t === "service") { input.setAttribute("list", "dl-services"); }
  if (field.ph) input.placeholder = field.ph;

  if (field.t !== "bool") input.value = value == null ? "" : value;

  input.addEventListener("input", () => {
    onChange(field.t === "bool" ? input.checked : input.value);
  });

  if (field.t === "bool") {
    wrap.appendChild(input); wrap.appendChild(label);
  } else {
    wrap.appendChild(label); wrap.appendChild(input);
  }
  return wrap;
}

function renderFieldList(host, def, data, onChange) {
  (def.fields || []).forEach(field => {
    host.appendChild(fieldWidget(field, data[field.k], value => {
      data[field.k] = value;
      onChange();
    }));
  });
}

function showInspector(nodeId) {
  State.selected = nodeId;
  const host = document.getElementById("inspector");
  host.innerHTML = "";
  const node = getNode(nodeId);
  if (!node) {
    host.innerHTML = '<div class="empty">Sélectionnez un nœud dans le schéma pour ' +
      'éditer ses paramètres.<br><br>Cliquez un élément de la palette pour l\'ajouter, ' +
      'puis reliez les ports <b>●</b> entre eux.</div>';
    return;
  }
  const key = defKey(node);
  const def = nodeDef(node);

  const title = document.createElement("div");
  title.className = "insp-title";
  title.innerHTML = '<span>' + (def.icon || "•") + '</span><span>' + esc(def.label) + '</span>';
  host.appendChild(title);

  const typeSel = document.createElement("div");
  typeSel.className = "field";
  const tl = document.createElement("label");
  tl.textContent = "Type de nœud";
  const ts = document.createElement("select");
  Object.keys(NODE_DEFS)
    .filter(k => k.split(".")[0] === node.type)
    .forEach(k => {
      const opt = document.createElement("option");
      opt.value = k; opt.textContent = NODE_DEFS[k].label;
      ts.appendChild(opt);
    });
  if (!ts.options.length) {
    const opt = document.createElement("option");
    opt.value = key; opt.textContent = def.label;
    ts.appendChild(opt);
  }
  ts.value = key;
  ts.onchange = () => {
    node.data.kind = defaultKind(ts.value);
    State.graph.updateNode(node);
    showInspector(node.id);
    renderVisual();
    compileNow();
  };
  typeSel.appendChild(tl); typeSel.appendChild(ts);
  host.appendChild(typeSel);

  const apply = () => {
    State.graph.updateNode(node);
    renderVisual();
    compileNow();
  };

  renderFieldList(host, def, node.data, apply);

  if (key === "choose") {
    const box = document.createElement("div");
    box.className = "subform";
    const head = document.createElement("div");
    head.className = "subform-head";
    head.innerHTML = "<strong>Branches</strong>";
    const add = document.createElement("button");
    add.className = "mini"; add.textContent = "+ branche";
    add.onclick = () => {
      node.data.branches = node.data.branches || [];
      node.data.branches.push({ kind: "state", label: "Branche " + (node.data.branches.length + 1) });
      State.graph.updateNode(node);
      showInspector(node.id);
      renderVisual();
      compileNow();
    };
    head.appendChild(add);
    box.appendChild(head);

    (node.data.branches || []).forEach((branch, index) => {
      const sub = document.createElement("div");
      sub.className = "subform";
      const sh = document.createElement("div");
      sh.className = "subform-head";
      sh.innerHTML = "<strong>" + esc(branch.label || ("Branche " + (index + 1))) + "</strong>";
      const rm = document.createElement("button");
      rm.className = "mini"; rm.textContent = "✕";
      rm.onclick = () => {
        node.data.branches.splice(index, 1);
        State.graph.updateNode(node);
        showInspector(node.id);
        renderVisual();
        compileNow();
      };
      sh.appendChild(rm);
      sub.appendChild(sh);

      sub.appendChild(fieldWidget({ k: "label", l: "Libellé", t: "text" }, branch.label,
        v => { branch.label = v; apply(); }));

      const kinds = Object.keys(NODE_DEFS).filter(k => k.indexOf("condition.") === 0);
      const kindSel = document.createElement("select");
      kinds.forEach(k => {
        const opt = document.createElement("option");
        opt.value = k.split(".")[1]; opt.textContent = NODE_DEFS[k].label;
        kindSel.appendChild(opt);
      });
      kindSel.value = branch.kind || "state";
      const kwrap = document.createElement("div");
      kwrap.className = "field";
      const kl = document.createElement("label");
      kl.textContent = "Condition";
      kwrap.appendChild(kl); kwrap.appendChild(kindSel);
      kindSel.onchange = () => {
        branch.kind = kindSel.value;
        State.graph.updateNode(node);
        showInspector(node.id);
        renderVisual();
        compileNow();
      };
      sub.appendChild(kwrap);

      const cdef = NODE_DEFS["condition." + (branch.kind || "state")];
      if (cdef) renderFieldList(sub, cdef, branch, () => { apply(); });
      box.appendChild(sub);
    });
    host.appendChild(box);
  }

  if (key === "parallel") {
    const box = document.createElement("div");
    box.className = "field";
    box.innerHTML = '<div class="hint">Chaque port correspond à une branche exécutée en parallèle.</div>';
    host.appendChild(box);
  }
}

/* ------------------------------ vue Visuelle ------------------------------ */
function visualBlock(node, depth, path) {
  const def = nodeDef(node);
  const key = defKey(node);
  const wrap = document.createElement("div");
  wrap.className = "vblock";

  const head = document.createElement("div");
  head.className = "vhead";
  head.innerHTML = '<span>' + (def.icon || "•") + '</span>' +
    '<span class="vtitle">' + esc(def.label) + '</span>' +
    '<span class="vsub">' + esc(def.sub ? def.sub(node.data || {}) : "") + '</span>' +
    '<span class="tag">' + esc(node.type) + '</span>';
  head.onclick = () => {
    State.graph.select(node.id);
    showInspector(node.id);
    document.querySelector('.tab[data-view="schema"]').click();
  };
  wrap.appendChild(head);

  const body = document.createElement("div");
  body.className = "vbody";
  const fieldsHost = document.createElement("div");
  renderFieldList(fieldsHost, def, node.data, () => {
    State.graph.updateNode(node);
    compileNow();
  });
  body.appendChild(fieldsHost);

  const ports = portsOf(key, node.data);
  ports.out.forEach(port => {
    const kids = childrenOf(node.id, port);
    if (!kids.length) return;
    const label = document.createElement("div");
    label.className = "vport-label";
    label.textContent = (ports.labels && ports.labels[port]) || port;
    body.appendChild(label);
    kids.forEach(kid => {
      if (path.indexOf(kid.id) >= 0) {
        const loop = document.createElement("div");
        loop.className = "empty";
        loop.textContent = "↺ boucle vers " + kid.id;
        body.appendChild(loop);
        return;
      }
      body.appendChild(visualBlock(kid, depth + 1, path.concat([kid.id])));
    });
  });

  wrap.appendChild(body);
  return wrap;
}

function renderVisual() {
  const host = document.getElementById("visual");
  host.innerHTML = "";
  const triggers = State.flow.nodes.filter(n => n.type === "trigger");
  if (!triggers.length) {
    host.innerHTML = '<div class="empty">Aucun déclencheur. Ajoutez-en un depuis ' +
      'la vue <b>Schéma</b>.</div>';
    return;
  }
  triggers.forEach(trig => host.appendChild(visualBlock(trig, 0, [trig.id])));
}

/* --------------------------------- YAML ---------------------------------- */
let compileTimer = null;
function compileNow() {
  clearTimeout(compileTimer);
  compileTimer = setTimeout(compileRequest, 350);
}

async function compileRequest() {
  try {
    const data = await api("api/compile", {
      method: "POST",
      body: JSON.stringify({ flow: State.flow, options: State.flow.options })
    });
    const log = document.getElementById("yaml-log");
    log.innerHTML = "";
    if (!data.ok) {
      log.innerHTML = '<div class="err">✕ ' + esc(data.error) + '</div>';
      return;
    }
    if (!State.yamlDirty) document.getElementById("yaml").value = data.yaml;
    (data.warnings || []).forEach(w => {
      log.innerHTML += '<div class="warn">⚠ ' + esc(w) + '</div>';
    });
    if (data.ok && !(data.warnings || []).length) {
      log.innerHTML = '<div class="ok">✓ Schéma compilé sans avertissement</div>';
    }
  } catch (error) {
    document.getElementById("yaml-log").innerHTML =
      '<div class="err">✕ ' + esc(error.message) + '</div>';
  }
}

async function applyYaml() {
  const text = document.getElementById("yaml").value;
  try {
    const data = await api("api/parse", {
      method: "POST",
      body: JSON.stringify({ yaml: text })
    });
    if (!data.ok) { toast(data.error, true); return; }
    State.flow = data.flow;
    State.yamlDirty = false;
    document.getElementById("flow-name").value = State.flow.name;
    syncOptionsToUi();
    refreshGraph();
    toast("YAML importé dans le schéma (" + data.count + " automatisation(s) détectée(s)).");
  } catch (error) {
    toast(error.message, true);
  }
}

/* --------------------------------- options -------------------------------- */
function syncOptionsToUi() {
  const opts = State.flow.options || {};
  document.getElementById("opt-syntax").value = opts.syntax || "modern";
  document.getElementById("opt-head").checked = !!opts.head_conditions;
  document.getElementById("opt-mode").value = State.flow.mode || "single";
}

function bindOptions() {
  document.getElementById("opt-syntax").onchange = e => {
    State.flow.options.syntax = e.target.value; compileNow();
  };
  document.getElementById("opt-head").onchange = e => {
    State.flow.options.head_conditions = e.target.checked; compileNow();
  };
  document.getElementById("opt-mode").onchange = e => {
    State.flow.mode = e.target.value; compileNow();
  };
}

/* ---------------------------------- flux --------------------------------- */
async function loadFlowList(selectId) {
  try {
    const data = await api("api/flows");
    const sel = document.getElementById("flow-list");
    sel.innerHTML = '<option value="">— schémas enregistrés —</option>';
    (data.flows || []).forEach(f => {
      const opt = document.createElement("option");
      opt.value = f.id; opt.textContent = f.name;
      sel.appendChild(opt);
    });
    if (selectId) sel.value = selectId;
  } catch (e) { /* silencieux */ }
}

async function saveFlow() {
  State.flow.name = document.getElementById("flow-name").value || "Sans nom";
  try {
    const data = await api("api/flows", {
      method: "POST", body: JSON.stringify({ flow: State.flow })
    });
    State.flow = data.flow;
    localStorage.setItem("afs.lastFlow", State.flow.id);
    await loadFlowList(State.flow.id);
    toast("Schéma enregistré : " + State.flow.name);
  } catch (error) { toast(error.message, true); }
}

async function openFlow(id) {
  try {
    const data = await api("api/flows/" + encodeURIComponent(id));
    State.flow = data.flow;
    State.yamlDirty = false;
    document.getElementById("flow-name").value = State.flow.name;
    syncOptionsToUi();
    refreshGraph();
    localStorage.setItem("afs.lastFlow", State.flow.id);
  } catch (error) { toast(error.message, true); }
}

/* --------------------------------- réglages ------------------------------- */
function settingsFormHtml(data) {
  const env = data.env_locked || {};
  if (data.supervisor_mode) {
    return `
    <div class="settings-form">
      <p class="muted">Réglages enregistrés dans <code>${esc(data.settings_file)}</code>
        (droits 600). Les variables d'environnement gardent la priorité si elles sont posées.</p>

      <h4>Compte d'accès</h4>
      ${env.auth ? `<p class="muted">Identifiant et mot de passe sont pilotés par
        l'environnement (AFS_AUTH_USER / AFS_AUTH_PASSWORD) : non modifiables ici.</p>` : ""}
      <div class="row">
        <label>Identifiant
          <input id="set-user" type="text" value="${esc(data.user)}" ${env.auth ? "disabled" : ""}>
        </label>
      </div>
      ${env.auth ? "" : `
      <div class="row">
        <label>Mot de passe actuel
          <input id="set-current" type="password" autocomplete="current-password">
        </label>
        <label>Nouveau mot de passe
          <input id="set-new" type="password" autocomplete="new-password" placeholder="inchangé">
        </label>
        <label>Confirmation
          <input id="set-confirm" type="password" autocomplete="new-password">
        </label>
      </div>
      <p class="muted">Le mot de passe actuel n'est demandé que pour renommer le compte
        ou changer le mot de passe.</p>`}

      <h4>Connexion Home Assistant</h4>
      <p class="muted">Add-on : connexion fournie automatiquement par le Supervisor
        (<code>http://supervisor/core/api</code>). Aucune URL ni jeton à saisir,
        aucun jeton n'est enregistré.</p>
      <div class="auth-actions">
        <button type="button" class="btn" id="set-test">Tester la connexion</button>
      </div>
      <p id="set-status" class="auth-status"></p>
    </div>`;
  }
  const tokenBadge = data.ha_token_set
    ? `<span class="hint">(un jeton est déjà enregistré — laisser vide pour le conserver)</span>`
    : `<span class="hint">(aucun jeton enregistré)</span>`;
  return `
    <div class="settings-form">
      <p class="muted">Réglages enregistrés dans <code>${esc(data.settings_file)}</code>
        (droits 600). Les variables d'environnement gardent la priorité si elles sont posées.</p>

      <h4>Compte d'accès</h4>
      ${env.auth ? `<p class="muted">Identifiant et mot de passe sont pilotés par
        l'environnement (AFS_AUTH_USER / AFS_AUTH_PASSWORD) : non modifiables ici.</p>` : ""}
      <div class="row">
        <label>Identifiant
          <input id="set-user" type="text" value="${esc(data.user)}" ${env.auth ? "disabled" : ""}>
        </label>
      </div>
      ${env.auth ? "" : `
      <div class="row">
        <label>Mot de passe actuel
          <input id="set-current" type="password" autocomplete="current-password">
        </label>
        <label>Nouveau mot de passe
          <input id="set-new" type="password" autocomplete="new-password" placeholder="inchangé">
        </label>
        <label>Confirmation
          <input id="set-confirm" type="password" autocomplete="new-password">
        </label>
      </div>
      <p class="muted">Le mot de passe actuel n'est demandé que pour renommer le compte
        ou changer le mot de passe.</p>`}

      <h4>Connexion Home Assistant</h4>
      ${env.ha_url || env.ha_token ? `<p class="muted">URL et/ou jeton viennent de
        l'environnement (AFS_HA_URL / AFS_HA_TOKEN) : ils restent prioritaires.</p>` : ""}
      <label>URL de l'API <span class="hint">(doit finir par /api)</span>
        <input id="set-ha-url" type="text" value="${esc(data.ha_url)}"
               placeholder="http://homeassistant.local:8123/api">
      </label>
      <label>Jeton d'accès longue durée ${tokenBadge}
        <input id="set-ha-token" type="password" autocomplete="off" placeholder="inchangé">
      </label>
      <div class="auth-actions">
        <button type="button" class="btn" id="set-test">Tester la connexion</button>
      </div>
      <p id="set-status" class="auth-status"></p>
    </div>`;
}

function settingsPayload() {
  const payload = {};
  const urlField = document.getElementById("set-ha-url");
  const tokenField = document.getElementById("set-ha-token");
  if (urlField) payload.ha_url = urlField.value;
  if (tokenField) payload.ha_token = tokenField.value;
  const userField = document.getElementById("set-user");
  const newField = document.getElementById("set-new");
  if (userField && !userField.disabled) payload.user = userField.value;
  if (newField) {
    payload.current_password = document.getElementById("set-current").value;
    payload.new_password = newField.value;
    payload.new_password_confirm = document.getElementById("set-confirm").value;
  }
  return payload;
}

async function submitSettings(force) {
  let payload;
  try {
    const body = settingsPayload();
    body.force = !!force;
    const response = await fetch(BASE + "api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    payload = await response.json();
  } catch (error) { toast("Erreur réseau : " + error.message, true); return; }

  if (!payload.ok) {
    toast(payload.error || "Réglages non enregistrés.", true);
    if (payload.can_force) {
      openModal("Connexion Home Assistant", `
        <p class="auth-warn">${esc(payload.error)}</p>
        <p class="muted">Enregistrer quand même ? L'éditeur restera utilisable pour le schéma
          et le YAML, mais sans échange avec Home Assistant.</p>`, () => submitSettings(true));
    }
    return;
  }
  const check = payload.ha_check;
  (payload.warnings || []).forEach(w => toast(w, true));
  toast(check ? "Réglages enregistrés. " + check.message : "Réglages enregistrés.");
  State.haAvailable = !!payload.ha_token_set;
  const cfg = await safeConfig();   // ha_available peut changer après réglage
  if (cfg) State.haAvailable = !!cfg.ha_available;
}

async function openSettings() {
  let data;
  try { data = await api("api/settings"); } catch (error) { toast(error.message, true); return; }
  openModal("Réglages", settingsFormHtml(data), () => submitSettings(false));
  document.getElementById("set-test").onclick = async () => {
    const status = document.getElementById("set-status");
    status.className = "auth-status";
    status.textContent = "Test en cours…";
    try {
      const result = await api("api/settings/test", {
        method: "POST",
        body: JSON.stringify({
          ha_url: (document.getElementById("set-ha-url") || {}).value || "",
          ha_token: (document.getElementById("set-ha-token") || {}).value || ""
        })
      });
      status.textContent = result.message;
      status.className = "auth-status " + (result.ok ? "ok" : "error");
    } catch (error) {
      status.textContent = error.message;
      status.className = "auth-status error";
    }
  };
}

async function logout() {
  try { await api("api/logout", { method: "POST" }); } catch (error) { /* session déjà fermée */ }
  location.href = "/login";
}

/* ------------------------------- déploiement ------------------------------ */
function openModal(title, html, onOk) {
  const modal = document.getElementById("modal");
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = html;
  modal.classList.remove("hidden");
  document.getElementById("modal-ok").classList.remove("hidden");
  document.getElementById("modal-cancel").onclick = () => modal.classList.add("hidden");
  document.getElementById("modal-ok").onclick = () => {
    modal.classList.add("hidden");
    onOk && onOk();
  };
}

async function deploy() {
  State.flow.name = document.getElementById("flow-name").value || "Sans nom";
  let preview = "";
  try {
    const data = await api("api/compile", {
      method: "POST", body: JSON.stringify({ flow: State.flow, options: State.flow.options })
    });
    if (!data.ok) { toast(data.error, true); return; }
    preview = data.yaml;
  } catch (error) { toast(error.message, true); return; }

  const mode = State.options.deploy_mode || "api";
  openModal(
    "Déployer l'automatisation",
    '<p style="color:#93a1b0;font-size:12px">Mode : <b>' + esc(mode) +
    '</b> — ' + (State.haAvailable ? "API Home Assistant disponible" : "API indisponible") +
    '</p><textarea readonly>' + esc(preview) + '</textarea>',
    async () => {
      try {
        const data = await api("api/deploy", {
          method: "POST",
          body: JSON.stringify({
            flow: State.flow, options: State.flow.options, mode: mode
          })
        });
        if (!data.ok) { toast(data.error, true); return; }
        toast(data.message || "Déployé.");
        document.getElementById("yaml-log").innerHTML =
          '<div class="ok">✓ ' + esc(data.message || "Déployé") + '</div>';
      } catch (error) { toast(error.message, true); }
    }
  );
}

/* --------------------------------- import -------------------------------- */
function importYaml() {
  openModal(
    "Importer une automatisation (YAML)",
    '<p style="color:#93a1b0;font-size:12px">Collez le contenu d\'une automatisation ' +
    '(ou d\'une liste d\'automatisations : la première sera utilisée).</p>' +
    '<textarea id="import-text" placeholder="alias: Ma lumière\ntriggers:\n  - trigger: state\n    ..."></textarea>',
    async () => {
      const text = document.getElementById("import-text").value;
      if (!text.trim()) return;
      try {
        const data = await api("api/parse", {
          method: "POST", body: JSON.stringify({ yaml: text })
        });
        if (!data.ok) { toast(data.error, true); return; }
        State.flow = data.flow;
        State.yamlDirty = false;
        document.getElementById("flow-name").value = State.flow.name;
        syncOptionsToUi();
        refreshGraph();
        toast("Automatisation importée.");
      } catch (error) { toast(error.message, true); }
    }
  );
}

/* ---------------------------- chargement depuis HA ------------------------ */
function orphanMessage(item) {
  const cause = item.config_id
    ? "sa configuration n'est plus lisible via l'API Home Assistant (elle a " +
      "probablement été supprimée alors que l'entité est restée dans le registre " +
      "— état « " + (item.state || "?") + " »)"
    : "elle n'a aucun identifiant de configuration (automatisation déclarée en " +
      "YAML sans « id: »)";
  return "« " + item.alias + " » (" + item.entity_id + ") ne peut pas être chargée : " +
    cause + ". Elle reste affichée dans cette liste pour mémoire. Vérifiez-la dans " +
    "Home Assistant (Paramètres → Automatisations), puis relancez « Charger depuis HA ».";
}

async function loadHaAutomation(item) {
  try {
    const data = await api("api/ha/automations/" + encodeURIComponent(item.id));
    if (!data.ok) {
      toast(/404|introuvable|illisible/i.test(data.error || "")
        ? orphanMessage(item) : data.error, true);
      return;
    }
    document.getElementById("modal").classList.add("hidden");
    if (data.flow) {
      State.flow = data.flow;
      State.yamlDirty = false;
      State.flow.name = State.flow.name || item.alias;
      document.getElementById("flow-name").value = State.flow.name;
      syncOptionsToUi();
      refreshGraph();
      showInspector(null);
      State.graph.fit();
      toast("Chargée depuis HA : " + item.alias +
        " — modifiez puis « Enregistrer » ou « Déployer ».");
    } else {
      document.querySelector('.tab[data-view="yaml"]').click();
      document.getElementById("yaml").value = data.yaml;
      State.yamlDirty = true;
      toast(data.warning || "YAML chargé — cliquez « Appliquer au schéma ».", true);
    }
  } catch (error) { toast(error.message, true); }
}

async function openHaPicker() {
  if (!State.haAvailable) {
    toast("API Home Assistant indisponible : renseignez AFS_HA_TOKEN " +
      "(ou SUPERVISOR_TOKEN) puis relancez AFS.", true);
    return;
  }
  const modal = document.getElementById("modal");
  document.getElementById("modal-title").textContent = "Charger depuis HA";
  const body = document.getElementById("modal-body");
  body.innerHTML = '<p style="color:#93a1b0;font-size:12px">Lecture de Home Assistant…</p>';
  modal.classList.remove("hidden");
  document.getElementById("modal-cancel").onclick = () => modal.classList.add("hidden");
  const okButton = document.getElementById("modal-ok");
  okButton.onclick = null;
  okButton.classList.add("hidden");

  let data;
  try {
    data = await api("api/ha/automations");
  } catch (error) {
    body.innerHTML = '<p class="ha-err">✕ ' + esc(error.message) + "</p>" +
      '<p style="color:#93a1b0;font-size:12px">Vérifiez AFS_HA_URL / AFS_HA_TOKEN.</p>';
    okButton.onclick = () => modal.classList.add("hidden");
    okButton.classList.remove("hidden");
    return;
  }

  const orphanCount = (data.automations || []).filter(a => a.loadable === false).length;

  body.innerHTML =
    '<p style="color:#93a1b0;font-size:12px">' + (data.count || 0) +
    " automatisation(s) lue(s) dans Home Assistant" +
    (orphanCount ? " — dont " + orphanCount + " non chargeable(s) (⚠)" : "") +
    ". Cliquez pour ouvrir le " +
    "graphe — <b>le schéma en cours est remplacé</b> (les schémas enregistrés " +
    "et les automatisations de HA ne sont pas touchés tant que vous ne déployez pas).</p>" +
    '<input id="ha-filter" placeholder="Filtrer par nom ou identifiant…">' +
    '<div class="ha-list" id="ha-list"></div>';

  const list = document.getElementById("ha-list");
  const render = (filter) => {
    const needle = (filter || "").toLowerCase();
    const items = (data.automations || []).filter(a =>
      !needle ||
      String(a.alias).toLowerCase().indexOf(needle) >= 0 ||
      String(a.id).indexOf(needle) >= 0);
    list.innerHTML = "";
    if (!items.length) {
      list.innerHTML = '<div class="empty">Aucune correspondance.</div>';
      return;
    }
    items.forEach(a => {
      const orphan = a.loadable === false;
      const row = document.createElement("button");
      row.className = "ha-item" + (a.state === "on" ? " on" : "") +
        (orphan ? " orphan" : "");
      row.innerHTML = '<span class="ha-alias">' + esc(a.alias) + "</span>" +
        '<span class="ha-meta">' + esc(a.state || "?") + " · " + esc(a.id) + "</span>" +
        (orphan ? '<span class="ha-warn">⚠ non chargeable : ' +
          (a.config_id ? "configuration introuvable via l'API (entité restée dans " +
            "le registre après suppression de l'automatisation)" :
            "aucun identifiant de configuration (automatisation déclarée en YAML " +
            "sans <code>id:</code>)") + "</span>" : "");
      row.onclick = () => {
        if (orphan) { toast(orphanMessage(a), true); return; }
        loadHaAutomation(a);
      };
      list.appendChild(row);
    });
  };
  render("");
  document.getElementById("ha-filter").addEventListener("input", e => render(e.target.value));
}

/* ------------------------------- référentiels ----------------------------- */
async function loadDatalists() {
  try {
    const data = await api("api/entities");
    if (data.ok) {
      document.getElementById("dl-entities").innerHTML =
        data.entities.map(e => '<option value="' + esc(e.entity_id) + '">' +
          esc(e.name) + '</option>').join("");
    }
  } catch (e) { /* hors ligne */ }
  try {
    const data = await api("api/services");
    if (data.ok) {
      document.getElementById("dl-services").innerHTML =
        data.services.map(s => '<option value="' + esc(s) + '"></option>').join("");
    }
  } catch (e) { /* hors ligne */ }
}

/* ---------------------------------- init --------------------------------- */
function bindTabs() {
  document.querySelectorAll(".tab").forEach(tab => {
    tab.onclick = () => {
      document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
      document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById("view-" + tab.dataset.view).classList.add("active");
      if (tab.dataset.view === "visual") renderVisual();
      if (tab.dataset.view === "yaml") compileNow();
    };
  });
}

async function init() {
  bindTabs();
  bindOptions();

  try {
    const cfg = await safeConfig();
    if (cfg) {
      State.options = cfg.options || {};
      State.haAvailable = !!cfg.ha_available;
      if (State.options.syntax) {
        document.getElementById("opt-syntax").value = State.options.syntax;
      }
    }
  } catch (e) { /* valeurs par défaut */ }

  State.graph = new Graph(document.getElementById("graph"), {
    onSelect: id => showInspector(id),
    onDelete: id => {
      State.flow.nodes = State.flow.nodes.filter(n => n.id !== id);
      State.flow.edges = State.flow.edges.filter(e => e.from !== id && e.to !== id);
      refreshGraph();
      showInspector(null);
    },
    onEdgeDelete: id => {
      State.flow.edges = State.flow.edges.filter(e => e.id !== id);
      State.graph.setEdges(State.flow.edges);
      renderVisual();
      compileNow();
    },
    onConnect: (fromId, fromPort, toId) => {
      const dup = State.flow.edges.some(e =>
        e.from === fromId && (e.from_port || "out") === fromPort && e.to === toId);
      if (dup) return;
      State.flow.edges.push({
        id: newEdgeId(), from: fromId, from_port: fromPort, to: toId
      });
      State.graph.setEdges(State.flow.edges);
      renderVisual();
      compileNow();
    },
    onNodeMoved: () => compileNow()
  });

  renderPalette();
  bindOptions();

  document.getElementById("flow-name").addEventListener("input", e => {
    State.flow.name = e.target.value;
    State.flow.id = State.flow.id || uid();
  });

  document.getElementById("btn-new").onclick = () => {
    State.flow = emptyFlow();
    State.yamlDirty = false;
    document.getElementById("flow-name").value = State.flow.name;
    syncOptionsToUi();
    refreshGraph();
    showInspector(null);
  };
  document.getElementById("btn-save").onclick = saveFlow;
  document.getElementById("btn-import").onclick = importYaml;
  document.getElementById("btn-ha").onclick = openHaPicker;
  document.getElementById("btn-deploy").onclick = deploy;
  document.getElementById("btn-settings").onclick = openSettings;
  document.getElementById("btn-logout").onclick = logout;
  document.getElementById("btn-recompile").onclick = () => {
    State.yamlDirty = false; compileNow();
  };
  document.getElementById("btn-apply").onclick = applyYaml;
  document.getElementById("btn-copy").onclick = async () => {
    await navigator.clipboard.writeText(document.getElementById("yaml").value);
    toast("YAML copié.");
  };
  document.getElementById("flow-list").onchange = e => {
    if (e.target.value) openFlow(e.target.value);
  };
  document.getElementById("yaml").addEventListener("input", () => {
    State.yamlDirty = true;
  });
  document.getElementById("g-fit").onclick = () => State.graph.fit();
  document.getElementById("g-in").onclick = () => {
    const r = document.getElementById("graph").getBoundingClientRect();
    State.graph.zoomAt(r.left + r.width / 2, r.top + r.height / 2, 1.15);
  };
  document.getElementById("g-out").onclick = () => {
    const r = document.getElementById("graph").getBoundingClientRect();
    State.graph.zoomAt(r.left + r.width / 2, r.top + r.height / 2, 0.87);
  };

  document.addEventListener("keydown", e => {
    const tag = (e.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;
    if ((e.key === "Delete" || e.key === "Backspace") && State.selected) {
      e.preventDefault();
      const id = State.selected;
      State.flow.nodes = State.flow.nodes.filter(n => n.id !== id);
      State.flow.edges = State.flow.edges.filter(x => x.from !== id && x.to !== id);
      refreshGraph();
      showInspector(null);
    }
  });

  /* chargement initial */
  const last = localStorage.getItem("afs.lastFlow");
  State.flow = emptyFlow();
  document.getElementById("flow-name").value = State.flow.name;
  syncOptionsToUi();
  refreshGraph();
  showInspector(null);
  loadFlowList(last);
  if (last) openFlow(last);
  loadDatalists();
  State.graph.fit();
}

document.addEventListener("DOMContentLoaded", init);
})();

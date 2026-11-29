/* Définition des nœuds : ports, champs, sous-titres. */

const NODE_W = 252, HEAD_H = 46, ROW_H = 26, PAD_B = 8;

const NODE_DEFS = {
  /* ---------------------------- DÉCLENCHEURS ---------------------------- */
  "trigger.state": {
    label: "État", icon: "🔔", group: "Déclencheurs",
    sub: d => [d.entity_id, d.to ? "→ " + d.to : ""].filter(Boolean).join(" "),
    fields: [
      { k: "entity_id", l: "Entité", t: "entity", req: 1 },
      { k: "from", l: "De (état)", t: "text" },
      { k: "to", l: "Vers (état)", t: "text" },
      { k: "for", l: "Depuis (durée)", t: "duration", ph: "00:05:00" },
      { k: "attribute", l: "Attribut", t: "text" },
      { k: "id", l: "Identifiant (trigger.id)", t: "text" },
    ]
  },
  "trigger.numeric_state": {
    label: "Seuil numérique", icon: "🔔", group: "Déclencheurs",
    sub: d => [d.entity_id, d.above ? "> " + d.above : "", d.below ? "< " + d.below : ""].filter(Boolean).join(" "),
    fields: [
      { k: "entity_id", l: "Entité", t: "entity", req: 1 },
      { k: "above", l: "Au-dessus de", t: "text" },
      { k: "below", l: "En dessous de", t: "text" },
      { k: "for", l: "Depuis (durée)", t: "duration", ph: "00:02:00" },
    ]
  },
  "trigger.time": {
    label: "Heure", icon: "🕒", group: "Déclencheurs",
    sub: d => d.at || "",
    fields: [{ k: "at", l: "À (HH:MM:SS, séparés par virgule)", t: "text", ph: "07:00:00" }]
  },
  "trigger.sun": {
    label: "Soleil", icon: "🌅", group: "Déclencheurs",
    sub: d => [d.event, d.offset].filter(Boolean).join(" "),
    fields: [
      { k: "event", l: "Événement", t: "select", o: ["sunrise", "sunset"] },
      { k: "offset", l: "Décalage", t: "duration", ph: "-00:30:00" },
    ]
  },
  "trigger.zone": {
    label: "Zone", icon: "📍", group: "Déclencheurs",
    sub: d => [d.entity_id, d.event, d.zone].filter(Boolean).join(" "),
    fields: [
      { k: "entity_id", l: "Entité", t: "entity" },
      { k: "zone", l: "Zone", t: "entity", ph: "zone.maison" },
      { k: "event", l: "Événement", t: "select", o: ["enter", "leave"] },
    ]
  },
  "trigger.mqtt": {
    label: "MQTT", icon: "📡", group: "Déclencheurs",
    sub: d => d.topic || "",
    fields: [
      { k: "topic", l: "Topic", t: "text" },
      { k: "payload", l: "Payload", t: "text" },
      { k: "value_template", l: "Value template", t: "text" },
    ]
  },
  "trigger.template": {
    label: "Template", icon: "🧮", group: "Déclencheurs",
    sub: d => (d.value_template || "").slice(0, 34),
    fields: [{ k: "value_template", l: "Template", t: "textarea", rows: 4 }]
  },
  "trigger.time_pattern": {
    label: "Motif horaire", icon: "⏲", group: "Déclencheurs",
    sub: d => [d.hours && d.hours + "h", d.minutes && d.minutes + "m"].filter(Boolean).join(" "),
    fields: [
      { k: "hours", l: "Heures", t: "text", ph: "/1" },
      { k: "minutes", l: "Minutes", t: "text", ph: "/15" },
      { k: "seconds", l: "Secondes", t: "text" },
    ]
  },
  "trigger.webhook": {
    label: "Webhook", icon: "🪝", group: "Déclencheurs",
    sub: d => d.webhook_id || "",
    fields: [{ k: "webhook_id", l: "Identifiant", t: "text" }]
  },
  "trigger.event": {
    label: "Événement", icon: "📣", group: "Déclencheurs",
    sub: d => d.event_type || "",
    fields: [
      { k: "event_type", l: "Type d'événement", t: "text" },
      { k: "event_data", l: "event_data (YAML)", t: "yaml", rows: 4 },
    ]
  },
  "trigger.homeassistant": {
    label: "Démarrage HA", icon: "🚀", group: "Déclencheurs",
    sub: d => d.event || "",
    fields: [{ k: "event", l: "Événement", t: "select", o: ["start", "shutdown"] }]
  },

  /* ----------------------------- CONDITIONS ----------------------------- */
  "condition.state": {
    label: "État", icon: "❓", group: "Conditions",
    sub: d => [d.entity_id, d.state].filter(Boolean).join(" = "),
    fields: [
      { k: "entity_id", l: "Entité", t: "entity", req: 1 },
      { k: "state", l: "État attendu", t: "text" },
      { k: "for", l: "Depuis (durée)", t: "duration" },
      { k: "attribute", l: "Attribut", t: "text" },
    ]
  },
  "condition.numeric_state": {
    label: "Seuil", icon: "❓", group: "Conditions",
    sub: d => [d.entity_id, d.above, d.below].filter(Boolean).join(" "),
    fields: [
      { k: "entity_id", l: "Entité", t: "entity" },
      { k: "above", l: "Au-dessus de", t: "text" },
      { k: "below", l: "En dessous de", t: "text" },
    ]
  },
  "condition.template": {
    label: "Template", icon: "🧮", group: "Conditions",
    sub: d => (d.value_template || "").slice(0, 34),
    fields: [{ k: "value_template", l: "Template", t: "textarea", rows: 4 }]
  },
  "condition.time": {
    label: "Plage horaire", icon: "🕒", group: "Conditions",
    sub: d => [d.after, d.before].filter(Boolean).join(" → "),
    fields: [
      { k: "after", l: "Après", t: "text", ph: "08:00:00" },
      { k: "before", l: "Avant", t: "text", ph: "22:00:00" },
      { k: "weekday", l: "Jours", t: "text", ph: "mon, tue, wed" },
    ]
  },
  "condition.sun": {
    label: "Soleil", icon: "🌅", group: "Conditions",
    sub: d => [d.after, d.before].filter(Boolean).join(" → "),
    fields: [
      { k: "after", l: "Après", t: "select", o: ["sunrise", "sunset"] },
      { k: "before", l: "Avant", t: "select", o: ["sunrise", "sunset"] },
      { k: "after_offset", l: "Décalage après", t: "duration" },
      { k: "before_offset", l: "Décalage avant", t: "duration" },
    ]
  },
  "condition.zone": {
    label: "Zone", icon: "📍", group: "Conditions",
    sub: d => [d.entity_id, d.zone].filter(Boolean).join(" ∈ "),
    fields: [
      { k: "entity_id", l: "Entité", t: "entity" },
      { k: "zone", l: "Zone", t: "entity", ph: "zone.maison" },
    ]
  },
  "condition.trigger": {
    label: "Déclencheur (id)", icon: "🔔", group: "Conditions",
    sub: d => d.id || "",
    fields: [{ k: "id", l: "trigger.id", t: "text" }]
  },
  "condition.and": {
    label: "ET (toutes)", icon: "∧", group: "Conditions",
    sub: () => "liste de conditions",
    fields: [{ k: "raw", l: "Conditions (YAML)", t: "yaml", rows: 8 }]
  },
  "condition.or": {
    label: "OU (au moins une)", icon: "∨", group: "Conditions",
    sub: () => "liste de conditions",
    fields: [{ k: "raw", l: "Conditions (YAML)", t: "yaml", rows: 8 }]
  },
  "condition.not": {
    label: "NON", icon: "¬", group: "Conditions",
    sub: () => "liste de conditions",
    fields: [{ k: "raw", l: "Conditions (YAML)", t: "yaml", rows: 8 }]
  },
  "condition.raw": {
    label: "Condition (YAML)", icon: "❓", group: "Conditions",
    sub: () => "brut",
    fields: [{ k: "raw", l: "Condition(s) (YAML)", t: "yaml", rows: 8 }]
  },

  /* ------------------------------- ACTIONS ------------------------------ */
  "action.service": {
    label: "Appeler un service", icon: "⚙️", group: "Actions",
    sub: d => [d.action, d.entity_id].filter(Boolean).join(" "),
    fields: [
      { k: "action", l: "Service", t: "service", req: 1, ph: "light.turn_on" },
      { k: "entity_id", l: "Entité(s)", t: "entity", ph: "light.salon, light.cuisine" },
      { k: "device_id", l: "Appareil(s)", t: "text" },
      { k: "area_id", l: "Zone(s)", t: "text" },
      { k: "data", l: "data (YAML)", t: "yaml", rows: 4, ph: "brightness: 120" },
    ]
  },
  "action.delay": {
    label: "Attendre", icon: "⏱", group: "Actions",
    sub: d => d.delay || "",
    fields: [{ k: "delay", l: "Durée", t: "duration", req: 1, ph: "00:00:30" }]
  },
  "action.wait_template": {
    label: "Attendre un template", icon: "⏳", group: "Actions",
    sub: d => (d.wait_template || "").slice(0, 34),
    fields: [
      { k: "wait_template", l: "Template", t: "textarea", rows: 3 },
      { k: "timeout", l: "Timeout", t: "duration" },
      { k: "continue_on_timeout", l: "Continuer après timeout", t: "bool" },
    ]
  },
  "action.wait_for_trigger": {
    label: "Attendre un déclencheur", icon: "⏳", group: "Actions",
    sub: () => "wait_for_trigger",
    fields: [
      { k: "wait_for_trigger", l: "Déclencheurs (YAML)", t: "yaml", rows: 6 },
      { k: "timeout", l: "Timeout", t: "duration" },
      { k: "continue_on_timeout", l: "Continuer après timeout", t: "bool" },
    ]
  },
  "action.variables": {
    label: "Variables", icon: "𝑥", group: "Actions",
    sub: () => "variables",
    fields: [{ k: "variables", l: "Variables (YAML)", t: "yaml", rows: 5 }]
  },
  "action.stop": {
    label: "Arrêter", icon: "⛔", group: "Actions",
    sub: d => d.message || "",
    fields: [
      { k: "message", l: "Message", t: "text" },
      { k: "error", l: "Marquer en erreur", t: "bool" },
    ]
  },

  /* --------------------------- CONTRÔLE DU FLUX ------------------------- */
  "choose": {
    label: "Choix multiple", icon: "⑂", group: "Contrôle du flux",
    sub: d => (d.branches || []).length + " branche(s)",
    fields: [], dynamic: "choose"
  },
  "parallel": {
    label: "En parallèle", icon: "⇉", group: "Contrôle du flux",
    sub: d => (d.count || 2) + " branches",
    fields: [{ k: "count", l: "Nombre de branches", t: "number" }]
  },
  "repeat": {
    label: "Répéter", icon: "↻", group: "Contrôle du flux",
    sub: d => d.mode === "count" ? (d.count || 1) + "×" : d.mode,
    fields: [
      { k: "mode", l: "Type", t: "select", o: ["count", "while", "until", "for_each"] },
      { k: "count", l: "Nombre de répétitions", t: "number" },
      { k: "for_each", l: "for_each (liste)", t: "text" },
      { k: "while", l: "Condition while (YAML)", t: "yaml", rows: 4 },
      { k: "until", l: "Condition until (YAML)", t: "yaml", rows: 4 },
    ]
  },
  "note": {
    label: "Commentaire", icon: "📝", group: "Divers",
    sub: d => (d.note || "").slice(0, 40),
    fields: [{ k: "note", l: "Texte", t: "textarea", rows: 3 }]
  }
};

const PALETTE = [
  ["Déclencheurs", ["trigger.state", "trigger.numeric_state", "trigger.time",
    "trigger.sun", "trigger.zone", "trigger.mqtt", "trigger.template",
    "trigger.time_pattern", "trigger.webhook", "trigger.event",
    "trigger.homeassistant"]],
  ["Conditions", ["condition.state", "condition.numeric_state", "condition.template",
    "condition.time", "condition.sun", "condition.zone", "condition.trigger",
    "condition.and", "condition.or", "condition.not", "condition.raw"]],
  ["Actions", ["action.service", "action.delay", "action.wait_template",
    "action.wait_for_trigger", "action.variables", "action.stop"]],
  ["Contrôle du flux", ["choose", "parallel", "repeat"]],
  ["Divers", ["note"]]
];

/* ------------------------------------------------------------------ */
function defKey(node) {
  const direct = node.type + "." + (node.data && node.data.kind || node.type);
  if (NODE_DEFS[direct]) return direct;
  if (NODE_DEFS[node.type]) return node.type;
  return "note";
}
function nodeDef(node) {
  return NODE_DEFS[defKey(node)] || NODE_DEFS.note;
}
function portsOf(key, data) {
  data = data || {};
  if (key.indexOf("condition.") === 0) {
    return { in: ["in"], out: ["true", "false"],
             labels: { in: "", true: "Vrai", false: "Faux" } };
  }
  if (key === "choose") {
    const n = Math.max(1, (data.branches || []).length);
    const out = [];
    const labels = { in: "" };
    for (let i = 0; i < n; i++) { out.push("b" + i); labels["b" + i] = "B" + (i + 1); }
    out.push("default"); labels["default"] = "Défaut";
    return { in: ["in"], out: out, labels: labels };
  }
  if (key === "parallel") {
    const n = Math.max(2, parseInt(data.count || 2, 10) || 2);
    const out = [];
    for (let i = 0; i < n; i++) out.push("p" + i);
    return { in: ["in"], out: out, labels: { in: "" } };
  }
  if (key === "repeat") {
    return { in: ["in"], out: ["body", "out"],
             labels: { in: "", body: "Séquence", out: "Suite" } };
  }
  if (key === "note") return { in: [], out: [], labels: {} };
  if (key === "action.stop") return { in: ["in"], out: [], labels: { in: "" } };
  return { in: ["in"], out: ["out"], labels: { in: "", out: "" } };
}
function nodeHeight(key, data) {
  const p = portsOf(key, data);
  return HEAD_H + Math.max(p.in.length, p.out.length, 1) * ROW_H + PAD_B;
}
function portY(index) { return HEAD_H + index * ROW_H + ROW_H / 2; }

/**
 * Circular Thermostat Card
 * -------------------------------------------------------------
 * Carte Lovelace personnalisée reprenant l'esthétique de
 * "Better Thermostat UI" (cadran circulaire, gros affichage de
 * température, +/-) en ajoutant les boutons de sélection de mode
 * (Chauffage / Climatisation / Ventilation / Déshumidification /
 * Auto / Éteint).
 *
 * Compatible avec n'importe quelle entité `climate.*`, dont
 * l'intégration officielle Daikin Onecta.
 *
 * Config minimale :
 *   type: custom:circular-thermostat
 *   entity: climate.salon
 *
 * Options :
 *   name: "Salon"          # libellé d'en-tête (défaut: friendly_name)
 *   show_fan: true         # affiche la rangée vitesse de ventilation
 *   show_swing: true       # affiche la rangée oscillation (swing)
 *   show_preset: true      # affiche la rangée presets
 *   show_glow: true        # halo lumineux derrière le cadran (défaut: false)
 *   send_delay: 2000       # ms d'attente après la dernière tape +/- avant envoi
 * -------------------------------------------------------------
 */

const GEO = { cx: 150, cy: 150, r: 120, sw: 16, A0: 215, SPAN: 290, knob: 13 };

const MODE_ICON = {
  off: 'mdi:power',
  heat: 'mdi:fire',
  cool: 'mdi:snowflake',
  heat_cool: 'mdi:sun-snowflake-variant',
  auto: 'mdi:thermostat-auto',
  dry: 'mdi:water-percent',
  fan_only: 'mdi:fan',
};

const MODE_LABEL = {
  off: 'Éteint',
  heat: 'Chauffage',
  cool: 'Climatisation',
  heat_cool: 'Auto',
  auto: 'Auto',
  dry: 'Déshumid.',
  fan_only: 'Ventilation',
};

const ACTION_LABEL = {
  heating: 'Chauffage',
  cooling: 'Refroidissement',
  drying: 'Déshumidification',
  fan: 'Ventilation',
  idle: 'Inactif',
  off: 'Éteint',
  preheating: 'Préchauffage',
  defrosting: 'Dégivrage',
};

// [début dégradé sombre, fin/accent]
const MODE_COLORS = {
  heat: ['#7a241c', '#ff6a4d'],
  cool: ['#14506e', '#37b6ff'],
  dry: ['#1c5066', '#48b1e0'],
  fan_only: ['#155049', '#37d6c1'],
  auto: ['#37591f', '#8bd450'],
  heat_cool: ['#3d2a66', '#b07cff'],
  off: ['#2a2a2a', '#777777'],
};

const TAU = Math.PI / 180;
function polar(cx, cy, r, deg) {
  const a = (deg - 90) * TAU;
  return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
}
function describeArc(cx, cy, r, a0, a1) {
  const [x0, y0] = polar(cx, cy, r, a0);
  const [x1, y1] = polar(cx, cy, r, a1);
  const large = a1 - a0 > 180 ? 1 : 0;
  return `M ${x0.toFixed(2)} ${y0.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
}
function fmtTemp(v) {
  if (v == null || isNaN(v)) return '--';
  return Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10);
}

class CircularThermostatCard extends HTMLElement {
  static getStubConfig() {
    return { entity: 'climate.demo' };
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error('Définissez une entité, ex: entity: climate.salon');
    }
    if (!config.entity.startsWith('climate.')) {
      throw new Error('L\'entité doit être de type climate.*');
    }
    this._config = {
      show_fan: false,
      show_swing: false,
      show_preset: false,
      show_glow: false,
      show_ring: false,
      send_delay: 2000,
      ...config,
    };
    this._built = false;
    this._sig = {};
  }

  _ringVisible() {
    try {
      const v = localStorage.getItem('ct_ring_' + this._config.entity);
      if (v !== null) return v === '1';
    } catch (e) {}
    return this._config.show_ring === true;
  }

  _applyRing() {
    this._el.dial.classList.toggle('ringless', !this._ringVisible());
    this._el.more.title = this._ringVisible() ? 'Masquer le cercle de réglage' : 'Afficher le cercle de réglage';
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    this._update();
  }

  getCardSize() {
    return 6;
  }

  // -------------------------------------------------------------
  _build() {
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' });
    this.shadowRoot.innerHTML = `
      <style>${this._css()}</style>
      <ha-card>
        <div class="header">
          <span class="title"></span>
          <ha-icon class="more" icon="mdi:dots-vertical"></ha-icon>
        </div>

        <div class="warn" hidden><ha-icon icon="mdi:alert"></ha-icon><span></span></div>

        <div class="dial">
          <svg viewBox="0 0 300 300">
            <defs>
              <linearGradient id="grad" gradientUnits="userSpaceOnUse" x1="40" y1="270" x2="170" y2="40">
                <stop class="g0" offset="0%"></stop>
                <stop class="g1" offset="100%"></stop>
              </linearGradient>
              <radialGradient id="glow" cx="50%" cy="50%" r="50%">
                <stop class="glow0" offset="0%"></stop>
                <stop class="glow1" offset="100%"></stop>
              </radialGradient>
            </defs>
            <circle class="glowc" cx="150" cy="150" r="118" fill="url(#glow)"></circle>
            <path class="track" fill="none"></path>
            <path class="value" fill="none"></path>
            <circle class="knob" r="${GEO.knob}"></circle>
          </svg>
          <div class="center">
            <div class="action">--</div>
            <div class="temp">
              <span class="t-int">--</span>
              <span class="t-frac">
                <span class="t-unit">°C</span>
                <span class="t-dec">.0</span>
              </span>
            </div>
            <div class="row current"><ha-icon icon="mdi:thermometer"></ha-icon><span class="cur">--</span></div>
            <div class="row humidity" hidden><ha-icon icon="mdi:water-percent"></ha-icon><span class="hum">--</span></div>
          </div>
        </div>

        <div class="adjust">
          <button class="rnd minus" title="Diminuer"><ha-icon icon="mdi:minus"></ha-icon></button>
          <button class="rnd plus" title="Augmenter"><ha-icon icon="mdi:plus"></ha-icon></button>
        </div>

        <div class="modes"></div>
        <div class="fan extra" hidden></div>
        <div class="swing extra" hidden></div>
        <div class="swing_h extra" hidden></div>
        <div class="preset extra" hidden></div>
      </ha-card>
    `;

    const $ = (s) => this.shadowRoot.querySelector(s);
    this._el = {
      card: $('ha-card'),
      title: $('.title'),
      more: $('.more'),
      warn: $('.warn'),
      warnTxt: $('.warn span'),
      dial: $('.dial'),
      svg: $('svg'),
      track: $('.track'),
      value: $('.value'),
      knob: $('.knob'),
      glowc: $('.glowc'),
      g0: $('.g0'),
      g1: $('.g1'),
      glow0: $('.glow0'),
      glow1: $('.glow1'),
      action: $('.action'),
      tInt: $('.t-int'),
      tDec: $('.t-dec'),
      cur: $('.cur'),
      humidityRow: $('.row.humidity'),
      hum: $('.hum'),
      minus: $('.minus'),
      plus: $('.plus'),
      modes: $('.modes'),
      fan: $('.fan'),
      swing: $('.swing'),
      swingH: $('.swing_h'),
      preset: $('.preset'),
    };

    // Cadran fixe
    this._el.track.setAttribute('d', describeArc(GEO.cx, GEO.cy, GEO.r, GEO.A0, GEO.A0 + GEO.SPAN));
    this._el.track.style.strokeWidth = GEO.sw;
    this._el.value.style.strokeWidth = GEO.sw;

    // Anneau de réglage : état mémorisé par entité, bascule au clic sur le menu
    this._applyRing();
    this._el.more.addEventListener('click', () => {
      const now = this._ringVisible();
      try { localStorage.setItem('ct_ring_' + this._config.entity, now ? '0' : '1'); } catch (e) {}
      this._applyRing();
    });

    // Halo lumineux derrière le cadran (option show_glow, désactivé par défaut)
    this._el.glowc.style.display = this._config.show_glow ? '' : 'none';

    // Délai d'envoi de la consigne après un +/-
    this._delay = Math.max(0, Number(this._config.send_delay ?? 2000) || 0);

    // Évènements
    this._el.minus.addEventListener('click', () => this._bump(-1));
    this._el.plus.addEventListener('click', () => this._bump(1));
    this._el.more.addEventListener('click', () => this._moreInfo());
    this._el.action.addEventListener('click', () => this._moreInfo());

    // Délégation des rangées de boutons
    this._el.modes.addEventListener('click', (e) => this._rowClick(e, 'set_hvac_mode', 'hvac_mode'));
    this._el.fan.addEventListener('click', (e) => this._rowClick(e, 'set_fan_mode', 'fan_mode'));
    this._el.swing.addEventListener('click', (e) => this._rowClick(e, 'set_swing_mode', 'swing_mode'));
    this._el.swingH.addEventListener('click', (e) => this._rowClick(e, 'set_swing_horizontal_mode', 'swing_horizontal_mode'));
    this._el.preset.addEventListener('click', (e) => this._rowClick(e, 'set_preset_mode', 'preset_mode'));

    // Glissement sur le cadran
    this._setupDrag();

    this._built = true;
  }

  // -------------------------------------------------------------
  _update() {
    const st = this._hass.states[this._config.entity];
    const E = this._el;
    if (!st) {
      E.warn.hidden = false;
      E.warnTxt.textContent = `Entité introuvable : ${this._config.entity}`;
      return;
    }
    const a = st.attributes;
    const mode = st.state;
    const isOff = mode === 'off' || mode === 'unavailable';
    const colors = MODE_COLORS[mode] || MODE_COLORS.off;

    E.title.textContent = this._config.name || a.friendly_name || this._config.entity;

    // Avertissement (indisponible)
    if (st.state === 'unavailable') {
      E.warn.hidden = false;
      E.warnTxt.textContent = 'Appareil indisponible';
    } else {
      E.warn.hidden = true;
    }

    const min = a.min_temp ?? 7;
    const max = a.max_temp ?? 35;
    const step = a.target_temp_step ?? 0.5;
    let target = a.temperature;
    if (target == null) target = a.target_temp_low ?? a.target_temp_high ?? min;
    // Consigne locale optimiste : affichée tout de suite, l'état HA peut arriver en retard
    if (this._pending != null) {
      const confirmed = !this._dragging && !this._sendTimer && Math.abs((a.temperature ?? NaN) - this._pending) < 1e-6;
      if (confirmed) this._pending = null;
      else target = this._pending;
    }

    // Couleurs / dégradés
    E.g0.setAttribute('stop-color', colors[0]);
    E.g1.setAttribute('stop-color', colors[1]);
    E.glow0.setAttribute('stop-color', colors[1]);
    E.glow0.setAttribute('stop-opacity', isOff ? '0.05' : '0.22');
    E.glow1.setAttribute('stop-color', colors[1]);
    E.glow1.setAttribute('stop-opacity', '0');
    E.value.style.stroke = isOff ? '#555' : 'url(#grad)';
    E.knob.style.fill = isOff ? '#888' : '#fff';

    // Arc + bouton
    const frac = Math.max(0, Math.min(1, (target - min) / (max - min)));
    const valAngle = GEO.A0 + frac * GEO.SPAN;
    if (valAngle - GEO.A0 < 0.6) {
      E.value.setAttribute('d', '');
    } else {
      E.value.setAttribute('d', describeArc(GEO.cx, GEO.cy, GEO.r, GEO.A0, valAngle));
    }
    const [kx, ky] = polar(GEO.cx, GEO.cy, GEO.r, valAngle);
    E.knob.setAttribute('cx', kx.toFixed(2));
    E.knob.setAttribute('cy', ky.toFixed(2));

    // Libellé d'action
    const actionTxt = a.hvac_action ? (ACTION_LABEL[a.hvac_action] || a.hvac_action) : (MODE_LABEL[mode] || mode);
    E.action.textContent = actionTxt;
    E.action.style.color = isOff ? '#888' : colors[1];

    // Température cible
    const tStr = (Math.round(target / step) * step).toFixed(step < 1 ? 1 : 0);
    const dot = tStr.indexOf('.');
    if (dot >= 0) {
      E.tInt.textContent = tStr.slice(0, dot);
      E.tDec.textContent = tStr.slice(dot);
      E.tDec.style.display = '';
    } else {
      E.tInt.textContent = tStr;
      E.tDec.style.display = 'none';
    }
    E.tInt.style.color = isOff ? '#9a9a9a' : '#fff';

    // Température actuelle + humidité
    E.cur.textContent = a.current_temperature != null ? `${fmtTemp(a.current_temperature)} °C` : '--';
    if (a.current_humidity != null) {
      E.humidityRow.hidden = false;
      E.hum.textContent = `${Math.round(a.current_humidity)} %`;
    } else {
      E.humidityRow.hidden = true;
    }

    // Rangées de boutons
    this._renderRow(E.modes, a.hvac_modes || [], mode, 'hvac', colors[1]);
    this._renderExtra(E.fan, this._config.show_fan, a.fan_modes, a.fan_mode, 'mdi:fan', colors[1], 'fan');
    this._renderExtra(E.swing, this._config.show_swing, a.swing_modes, a.swing_mode, 'mdi:arrow-up-down', colors[1], 'swing');
    this._renderExtra(E.swingH, this._config.show_swing, a.swing_horizontal_modes, a.swing_horizontal_mode, 'mdi:arrow-left-right', colors[1], 'swingH');
    this._renderExtra(E.preset, this._config.show_preset, a.preset_modes, a.preset_mode, 'mdi:tune-variant', colors[1], 'preset');
  }

  _renderRow(container, modes, active, key, accent) {
    const sig = key + ':' + modes.join(',');
    if (this._sig[key] !== sig) {
      container.innerHTML = modes
        .map(
          (m) => `<button class="pill" data-val="${m}" title="${MODE_LABEL[m] || m}">
            <ha-icon icon="${MODE_ICON[m] || 'mdi:thermostat'}"></ha-icon>
          </button>`
        )
        .join('');
      this._sig[key] = sig;
    }
    container.querySelectorAll('.pill').forEach((b) => {
      const on = b.dataset.val === active;
      b.classList.toggle('on', on);
      b.style.setProperty('--accent', accent);
    });
  }

  _renderExtra(container, show, options, active, icon, accent, sigKey) {
    if (!show || !options || !options.length) {
      container.hidden = true;
      return;
    }
    container.hidden = false;
    const sig = options.join(',');
    if (this._sig[sigKey] !== sig) {
      container.innerHTML =
        `<ha-icon class="rowicon" icon="${icon}"></ha-icon>` +
        options
          .map((o) => `<button class="chip" data-val="${o}">${o}</button>`)
          .join('');
      this._sig[sigKey] = sig;
    }
    container.querySelectorAll('.chip').forEach((b) => {
      b.classList.toggle('on', b.dataset.val === active);
      b.style.setProperty('--accent', accent);
    });
  }

  // -------------------------------------------------------------
  _bump(dir) {
    const st = this._hass.states[this._config.entity];
    if (!st) return;
    const a = st.attributes;
    const step = a.target_temp_step ?? 0.5;
    const min = a.min_temp ?? 7;
    const max = a.max_temp ?? 35;
    const base = this._pending ?? a.temperature ?? a.target_temp_low ?? min;
    let target = Math.min(max, Math.max(min, base + dir * step));
    target = Math.round(target / step) * step;
    this._scheduleTemp(target);
  }

  // Envoi différé : la consigne n'est transmise qu'une fois, après la dernière tape
  _scheduleTemp(t) {
    this._pending = t;
    this._update();
    clearTimeout(this._sendTimer);
    this._sendTimer = setTimeout(() => {
      this._sendTimer = null;
      this._sendTemp(t);
    }, this._delay ?? 2000);
  }

  _sendTemp(t) {
    clearTimeout(this._sendTimer);
    this._sendTimer = null;
    this._hass.callService('climate', 'set_temperature', {
      entity_id: this._config.entity,
      temperature: t,
    });
    // Filet de sécurité : si l'appareil ne confirme pas, on relâche la consigne locale
    clearTimeout(this._releaseTimer);
    this._releaseTimer = setTimeout(() => {
      if (this._pending === t) {
        this._pending = null;
        this._update();
      }
    }, 10000);
  }

  disconnectedCallback() {
    clearTimeout(this._sendTimer);
    clearTimeout(this._releaseTimer);
  }

  _rowClick(e, service, paramKey) {
    const btn = e.target.closest('button[data-val]');
    if (!btn) return;
    const data = { entity_id: this._config.entity };
    data[paramKey] = btn.dataset.val;
    this._hass.callService('climate', service, data);
  }

  _moreInfo() {
    const ev = new Event('hass-more-info', { bubbles: true, composed: true });
    ev.detail = { entityId: this._config.entity };
    this.dispatchEvent(ev);
  }

  // -------------------------------------------------------------
  _setupDrag() {
    const svg = this._el.svg;
    const angleFromEvent = (e) => {
      const rect = svg.getBoundingClientRect();
      const px = ((e.clientX - rect.left) / rect.width) * 300;
      const py = ((e.clientY - rect.top) / rect.height) * 300;
      let deg = Math.atan2(py - GEO.cy, px - GEO.cx) * (180 / Math.PI) + 90;
      deg = (deg + 360) % 360;
      let rel = (deg - GEO.A0 + 360) % 360;
      if (rel > GEO.SPAN) rel = rel < GEO.SPAN + (360 - GEO.SPAN) / 2 ? GEO.SPAN : 0;
      return rel / GEO.SPAN;
    };
    const apply = (e, commit) => {
      const st = this._hass.states[this._config.entity];
      if (!st) return;
      const a = st.attributes;
      const min = a.min_temp ?? 7,
        max = a.max_temp ?? 35,
        step = a.target_temp_step ?? 0.5;
      const frac = angleFromEvent(e);
      let t = min + frac * (max - min);
      t = Math.round(t / step) * step;
      this._pending = t;
      this._update();
      if (commit) {
        this._sendTemp(t);
      }
    };
    const move = (e) => {
      e.preventDefault();
      apply(e, false);
    };
    const up = (e) => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      apply(e, true);
      this._dragging = false;
    };
    svg.addEventListener('pointerdown', (e) => {
      // ne déclenche que près de l'arc / du bouton
      this._dragging = true;
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
      apply(e, false);
    });
  }

  // -------------------------------------------------------------
  _css() {
    return `
      :host { display:block; }
      [hidden] { display: none !important; }
      ha-card {
        padding:14px 12px 16px;
        background: var(--ha-card-background, var(--card-background-color, #1c1c1e));
        border-radius: var(--ha-card-border-radius, 16px);
        box-shadow: none;
      }
      .header { display:flex; align-items:center; justify-content:space-between; padding:2px 6px 4px; }
      .title { font-size:16px; font-weight:500; color: var(--primary-text-color, #fff); }
      .more { color: var(--secondary-text-color, #aaa); cursor:pointer; --mdc-icon-size:22px; }
      .warn { display:flex; align-items:center; gap:6px; color:#ff5c5c; font-size:13px; padding:4px 6px; }
      .warn ha-icon { --mdc-icon-size:18px; }

      .dial { position:relative; width:100%; max-width:330px; margin:0 auto; }
      .dial.ringless { max-width:none; }
      .dial.ringless svg { display:none; }
      .dial.ringless .center { position:static; inset:auto; padding:6px 0 2px; }
      svg { display:block; width:100%; height:auto; touch-action:none; }
      .track { stroke: #2e2e2e; stroke-linecap:round; }
      .value { stroke-linecap:round; transition: d .15s ease; }
      .knob { stroke: rgba(0,0,0,.35); stroke-width:1.5; }

      .center {
        position:absolute; inset:0; display:flex; flex-direction:column;
        align-items:center; justify-content:center; gap:2px; pointer-events:none;
      }
      .action { font-size:17px; font-weight:600; margin-bottom:2px; cursor:pointer; pointer-events:auto; }
      .temp { display:flex; align-items:flex-start; line-height:1; }
      .t-int { font-size:60px; font-weight:300; color:#fff; letter-spacing:-2px; }
      .t-frac { display:flex; flex-direction:column; margin-top:6px; margin-left:2px; }
      .t-unit { font-size:16px; color:#fff; font-weight:400; }
      .t-dec { font-size:26px; color:#fff; font-weight:300; margin-top:auto; }
      .row { display:flex; align-items:center; gap:6px; font-size:15px; font-weight:600; margin-top:4px; }
      .row.current { color:#ff7a6b; }
      .row.current ha-icon { --mdc-icon-size:18px; }
      .row.humidity { color:#4fb0e8; }
      .row.humidity ha-icon { --mdc-icon-size:18px; }

      .adjust { display:flex; justify-content:space-around; margin:6px 28px 14px; }
      .rnd {
        width:54px; height:54px; border-radius:50%; cursor:pointer;
        background: transparent; border:1.5px solid var(--divider-color,#444);
        color: var(--primary-text-color,#fff); display:flex; align-items:center; justify-content:center;
        transition: background .15s, transform .1s;
      }
      .rnd:hover { background: rgba(255,255,255,.06); }
      .rnd:active { transform: scale(.92); }
      .rnd ha-icon { --mdc-icon-size:26px; }

      .modes { display:flex; gap:8px; padding:0 4px; }
      .pill {
        flex:1; height:46px; border:none; border-radius:12px; cursor:pointer;
        background: var(--secondary-background-color, #2a2a2c);
        color: var(--secondary-text-color, #bbb);
        display:flex; align-items:center; justify-content:center;
        transition: background .15s, color .15s;
      }
      .pill ha-icon { --mdc-icon-size:24px; }
      .pill:hover { background: rgba(255,255,255,.08); }
      .pill.on {
        background: color-mix(in srgb, var(--accent) 22%, #1c1c1e);
        color: var(--accent);
        box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent) 45%, transparent);
      }

      .extra { display:flex; align-items:center; gap:6px; padding:10px 4px 0; flex-wrap:wrap; }
      .rowicon { color: var(--secondary-text-color,#aaa); --mdc-icon-size:20px; }
      .chip {
        border:none; border-radius:14px; padding:6px 12px; cursor:pointer; font-size:13px;
        background: var(--secondary-background-color, #2a2a2c); color: var(--secondary-text-color,#bbb);
        transition: background .15s, color .15s;
      }
      .chip:hover { background: rgba(255,255,255,.08); }
      .chip.on { background: color-mix(in srgb, var(--accent) 25%, #1c1c1e); color: var(--accent); }
    `;
  }
}

customElements.define('circular-thermostat', CircularThermostatCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: 'circular-thermostat',
  name: 'Circular Thermostat Card',
  description: 'Thermostat circulaire avec boutons de modes pour toute entité climate.*',
  preview: false,
});

console.info('%c CIRCULAR-THERMOSTAT %c v1.5 ', 'background:#ff6a4d;color:#fff;border-radius:3px 0 0 3px', 'background:#333;color:#fff;border-radius:0 3px 3px 0');

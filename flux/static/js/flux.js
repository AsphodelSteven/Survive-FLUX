import { initDiagram, updateDiagram } from './diagram.js';

let ws = null;
let wsReconnectTimer = null;
let lastState = {};

const el = (id) => document.getElementById(id);

function connectWS() {
const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  // Explicitly point to the Python backend port (8000)
  ws = new WebSocket(`${proto}://localhost:8000/ws`);

  ws.onopen = () => {
    setWsStatus(true);
    clearTimeout(wsReconnectTimer);
    ws.send(JSON.stringify({ type: 'ping' }));
  };

  ws.onmessage = (e) => {
    try {
      const msg = JSON.parse(e.data);
      if (msg.type === 'snapshot') {
        lastState = msg.data;
        updateUI(msg.data);
        updateDiagram(msg.data);
      }
    } catch (_) {}
  };

  ws.onclose = () => {
    setWsStatus(false);
    wsReconnectTimer = setTimeout(connectWS, 3000);
  };

  ws.onerror = () => ws.close();
}

function setWsStatus(connected) {
  const dot = el('ws-dot');
  const label = el('ws-label');
  if (connected) {
    dot.className = 'ws-dot connected';
    label.textContent = 'LIVE';
  } else {
    dot.className = 'ws-dot';
    label.textContent = 'RECONNECTING';
  }
}

function updateUI(state) {
  const badge = el('state-badge');
  badge.textContent = state.state || 'UNKNOWN';
  badge.className = `state-${state.state || 'STABLE'}`;

  el('node-id').textContent = state.node_id || 'flux-01';
  el('timestamp').textContent = new Date().toLocaleTimeString('en-US', { hour12: false });

  const batt = state.battery_pct ?? 0;
  el('battery-val').textContent = `${batt.toFixed(1)}%`;
  el('battery-val').className = `metric-value ${batt < 15 ? 'crit' : batt < 30 ? 'warn' : 'ok'}`;
  el('battery-bar').style.width = `${batt}%`;
  el('battery-bar').className = `bar-fill ${batt < 15 ? 'bar-red' : batt < 35 ? 'bar-amber' : 'bar-green'}`;

  const hydro = state.hydro || {};
  el('rpm-val').textContent = `${(hydro.rpm ?? 0).toFixed(0)} RPM`;
  el('rpm-val').className = `metric-value ${hydro.rpm_critical ? 'crit' : ''}`;
  el('torque-val').textContent = `${(hydro.torque_nm ?? 0).toFixed(1)} Nm`;
  el('hydro-power-val').textContent = `${(hydro.power_output_w ?? 0).toFixed(0)} W`;
  el('reservoir-val').textContent = `${(hydro.reservoir_pct ?? 0).toFixed(1)}%`;
  el('reservoir-bar').style.width = `${hydro.reservoir_pct ?? 0}%`;
  el('reservoir-bar').className = `bar-fill ${(hydro.reservoir_pct ?? 0) >= 95 ? 'bar-red' : 'bar-blue'}`;

  const route = hydro.flow_route || 'pond';
  el('route-pond').className = `route-btn${route === 'pond' ? ' active' : ''}`;
  el('route-creek').className = `route-btn${route === 'creek' ? ' active' : ''}`;

  const grav = state.gravity || {};
  el('sled-val').textContent = `${(grav.sled_position_m ?? 0).toFixed(1)} m`;
  el('height-pct-val').textContent = `${(grav.height_pct ?? 0).toFixed(0)}%`;
  el('height-bar').style.width = `${grav.height_pct ?? 0}%`;
  el('height-bar').className = `bar-fill ${grav.at_apex ? 'bar-green' : 'bar-amber'}`;
  el('regen-val').textContent = `${(grav.regen_output_w ?? 0).toFixed(0)} W`;

  const pea = state.pea || {};
  el('pea-total-kwh').textContent = `${(pea.total_kwh ?? 0).toFixed(3)} kWh`;
  el('pea-rec').textContent = pea.recommendation || '—';

  const load = state.load || {};
  el('load-tier-val').textContent = `TIER ${load.active_tier ?? 3}`;
  el('load-tier-label').textContent = load.tier_label || '';

  const atm = state.atmosphere || {};
  el('atm-type').textContent = atm.forecast_type || 'CLEAR';
  el('atm-intensity').textContent = `${((atm.intensity ?? 0) * 100).toFixed(0)}%`;
  el('atm-stability').textContent = `${(atm.stability_hours ?? 0).toFixed(1)}h`;
  el('atm-type').className = `metric-value ${atm.is_flood_risk || atm.is_high_wind ? 'warn' : ''}`;

  const il = state.interlocks || {};
  setLED('led-interlocks', il.interlocks_fired ? 'on-red' : 'on-green');
  setLED('led-c2', il.c2_heartbeat_lost ? 'on-red' : 'on-green');
  setLED('led-sluice', il.sluice_open ? 'on-green' : 'on-red');
  setLED('led-brakes', il.brakes_engaged ? 'on-red' : 'on-green');
  el('heartbeat-age').textContent = `${(il.heartbeat_age_s ?? 0).toFixed(0)}s ago`;

  const cs = state.cold_start || {};
  updateCapacitor(cs);

  el('solar-val').textContent = `${(state.solar_input_w ?? 0).toFixed(0)} W`;
  el('wind-val').textContent = `${(state.wind_input_w ?? 0).toFixed(0)} W`;
  el('load-draw-val').textContent = `${(state.load_draw_w ?? 0).toFixed(0)} W`;
  const netInput = (state.solar_input_w ?? 0) + (state.wind_input_w ?? 0) + (hydro.power_output_w ?? 0);
  const surplus = netInput - (state.load_draw_w ?? 0);
  el('surplus-val').textContent = `${surplus >= 0 ? '+' : ''}${surplus.toFixed(0)} W`;
  el('surplus-val').className = `metric-value ${surplus < -200 ? 'crit' : surplus > 200 ? 'ok' : ''}`;
}

function setLED(id, cls) {
  const led = el(id);
  if (led) led.className = `led ${cls}`;
}

function updateCapacitor(cs) {
  const cells = document.querySelectorAll('.cap-cell');
  const charged = cs.capacitor_charged;
  const active = cs.active;
  cells.forEach((cell, i) => {
    if (charged) {
      cell.classList.add('charged');
    } else if (active) {
      const lit = (cs.scavenged_w || 0) > i * 83;
      cell.classList.toggle('charged', lit);
    } else {
      cell.classList.remove('charged');
    }
  });
}

async function sendOverride(action) {
  try {
    // const res = await fetch('/api/override', {
    const res = await fetch('http://localhost:8000/api/override', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    appendLog({ event_type: 'MANUAL_OVERRIDE', message: `Override sent: ${action}`, severity: 'WARN' });
  } catch (e) {
    appendLog({ event_type: 'ERROR', message: `Override failed: ${e.message}`, severity: 'CRITICAL' });
  }
}

function appendLog(event) {
  const log = el('event-log');
  const entry = document.createElement('div');
  const sev = event.severity || 'INFO';
  entry.className = `log-entry ${sev}`;
  const time = new Date().toLocaleTimeString('en-US', { hour12: false });
  entry.innerHTML = `<span class="log-time">${time}</span><span class="log-msg">[${event.event_type}] ${event.message}</span>`;
  log.insertBefore(entry, log.firstChild);
  while (log.children.length > 80) log.removeChild(log.lastChild);
}

async function loadRecentEvents() {
  try {
    // const res = await fetch('/api/events?limit=20');
    const res = await fetch('http://localhost:8000/api/events?limit=20');
    const events = await res.json();
    if (Array.isArray(events)) {
      events.reverse().forEach(appendLog);
    }
  } catch (_) {}
}

async function pollStatus() {
  try {
    // const res = await fetch('/api/status');
    const res = await fetch('http://localhost:8000/api/status');
    if (res.ok) {
      const state = await res.json();
      lastState = state;
      updateUI(state);
      updateDiagram(state);
    }
  } catch (_) {}
}

function bindOverrides() {
  const bindings = [
    ['btn-sluice-open', 'SLUICE_OPEN'],
    ['btn-sluice-close', 'SLUICE_CLOSE'],
    ['btn-brake-engage', 'BRAKE_ENGAGE'],
    ['btn-brake-release', 'BRAKE_RELEASE'],
    ['btn-ascend', 'GRAVITY_ASCEND'],
    ['btn-descend', 'GRAVITY_DESCEND'],
    ['btn-route-pond', 'ROUTE_POND'],
    ['btn-route-creek', 'ROUTE_CREEK'],
    ['btn-maintenance-on', 'MAINTENANCE_ON'],
    ['btn-maintenance-off', 'MAINTENANCE_OFF'],
    ['btn-heartbeat', 'HEARTBEAT'],
  ];
  for (const [id, action] of bindings) {
    const btn = el(id);
    if (btn) btn.addEventListener('click', () => sendOverride(action));
  }
}

window.addEventListener('DOMContentLoaded', () => {
  const canvas = el('flow-canvas');
  initDiagram(canvas);
  bindOverrides();
  connectWS();
  loadRecentEvents();
  pollStatus();
  setInterval(pollStatus, 5000);
});

const AMBER = '#FFB300';
const AMBER_DIM = '#CC8800';
const AMBER_BRIGHT = '#FFD740';
const GREEN = '#00E676';
const BLUE = '#00B0FF';
const RED = '#FF3D00';
const WATER_POND = '#1A6688';
const WATER_FLOW = '#2299BB';
const WATER_CREEK = '#118844';
const WEIGHT = '#5A4020';
const TRACK = '#2A2010';

let _state = {};
let _particles = [];
let _canvas, _ctx;
let _frameId;

function initDiagram(canvas) {
  _canvas = canvas;
  _ctx = canvas.getContext('2d');
  _loop();
}

function updateDiagram(state) {
  _state = state || {};
}

function _resize() {
  const parent = _canvas.parentElement;
  _canvas.width = parent.clientWidth;
  _canvas.height = parent.clientHeight;
}

function _loop() {
  _resize();
  _update();
  _draw();
  _frameId = requestAnimationFrame(_loop);
}

function _update() {
  const hydro = _state.hydro || {};
  const rpm = hydro.rpm || 0;
  const flowRate = Math.min(rpm / 600, 1.0);
  const route = hydro.flow_route || 'pond';

  if (rpm > 10 && Math.random() < flowRate * 0.4) {
    const W = _canvas.width;
    const H = _canvas.height;
    const turbX = W * 0.38;
    const turbY = H * 0.42;
    _particles.push({
      x: turbX,
      y: turbY,
      vx: route === 'pond' ? -0.8 : 0.8,
      vy: 0.3 + Math.random() * 0.5,
      life: 1.0,
      route,
      size: 2 + Math.random() * 2,
    });
  }

  const grav = _state.gravity || {};
  if ((grav.ascending || grav.descending) && Math.random() < 0.15) {
    const W = _canvas.width;
    const H = _canvas.height;
    _particles.push({
      x: W * 0.72 + (Math.random() - 0.5) * 8,
      y: H * (1.0 - (grav.height_pct || 0) / 100) * 0.7 + H * 0.1,
      vx: (Math.random() - 0.5) * 0.5,
      vy: grav.descending ? 0.4 : -0.4,
      life: 1.0,
      type: 'energy',
      size: 2,
    });
  }

  for (let i = _particles.length - 1; i >= 0; i--) {
    const p = _particles[i];
    p.x += p.vx;
    p.y += p.vy;
    p.life -= 0.018;
    if (p.life <= 0) _particles.splice(i, 1);
  }

  if (_particles.length > 200) _particles.splice(0, _particles.length - 200);
}

function _draw() {
  const W = _canvas.width;
  const H = _canvas.height;
  const ctx = _ctx;

  ctx.clearRect(0, 0, W, H);

  const hydro = _state.hydro || {};
  const grav = _state.gravity || {};
  const cs = _state.cold_start || {};
  const pea = _state.pea || {};
  const route = hydro.flow_route || 'pond';
  const resPct = hydro.reservoir_pct || 0;
  const heightPct = grav.height_pct || 0;
  const rpm = hydro.rpm || 0;

  const turbX = W * 0.38, turbY = H * 0.42;
  const reservoirX = W * 0.12, reservoirY = H * 0.2;
  const reservoirW = W * 0.18, reservoirH = H * 0.3;
  const pondX = W * 0.08, pondY = H * 0.72;
  const pondW = W * 0.22, pondH = H * 0.14;
  const creekX = W * 0.55, creekY = H * 0.78;
  const creekW = W * 0.3, creekH = H * 0.06;
  const trackX = W * 0.72;
  const trackTop = H * 0.08;
  const trackBot = H * 0.82;
  const trackW = 14;

  _drawGrid(ctx, W, H);
  _drawReservoir(ctx, reservoirX, reservoirY, reservoirW, reservoirH, resPct);
  _drawTurbine(ctx, turbX, turbY, rpm);
  _drawPipe(ctx, reservoirX + reservoirW, reservoirY + reservoirH * 0.7, turbX - 20, turbY, WATER_FLOW);
  _drawSluice(ctx, turbX - 10, turbY, hydro.sluice_open !== false);

  if (route === 'pond') {
    _drawPipe(ctx, turbX, turbY + 20, pondX + pondW * 0.5, pondY, WATER_POND);
  } else {
    _drawPipe(ctx, turbX + 20, turbY, creekX, creekY + creekH * 0.5, WATER_CREEK);
  }

  _drawPond(ctx, pondX, pondY, pondW, pondH, resPct);
  _drawCreek(ctx, creekX, creekY, creekW, creekH, route === 'creek');
  _drawFunicular(ctx, trackX, trackTop, trackBot, trackW, heightPct, grav);
  _drawParticles(ctx);
  _drawLabels(ctx, W, H, turbX, turbY, reservoirX, reservoirY, reservoirW, reservoirH, pondX, pondY, creekX, creekY, trackX, grav, route);
  _drawCapacitor(ctx, W * 0.5, H * 0.06, cs);
  _drawPEABar(ctx, W * 0.35, H * 0.88, W * 0.25, pea);
}

function _drawGrid(ctx, W, H) {
  ctx.strokeStyle = 'rgba(255,179,0,0.04)';
  ctx.lineWidth = 1;
  const step = 40;
  for (let x = 0; x < W; x += step) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
  for (let y = 0; y < H; y += step) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
}

function _drawReservoir(ctx, x, y, w, h, pct) {
  ctx.strokeStyle = AMBER_DIM;
  ctx.lineWidth = 1.5;
  ctx.strokeRect(x, y, w, h);

  const fillH = (h - 2) * (pct / 100);
  const fillY = y + h - 1 - fillH;

  const grad = ctx.createLinearGradient(x, fillY, x, fillY + fillH);
  grad.addColorStop(0, 'rgba(34,153,187,0.9)');
  grad.addColorStop(1, 'rgba(10,80,110,0.95)');
  ctx.fillStyle = grad;
  ctx.fillRect(x + 1, fillY, w - 2, fillH);

  if (pct >= 95) {
    ctx.fillStyle = 'rgba(255,61,0,0.3)';
    ctx.fillRect(x + 1, y + 1, w - 2, 4);
  }

  ctx.fillStyle = 'rgba(255,255,255,0.06)';
  for (let i = 0; i < 3; i++) {
    ctx.fillRect(x + 4 + i * (w / 3.5), fillY + 4, 8, 2);
  }
}

function _drawTurbine(ctx, x, y, rpm) {
  const angle = (Date.now() / 1000) * (rpm / 60) * Math.PI * 2;
  const r = 18;
  ctx.strokeStyle = AMBER;
  ctx.lineWidth = 2;
  ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();

  ctx.lineWidth = 1.5;
  for (let i = 0; i < 6; i++) {
    const a = angle + (i / 6) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(x + Math.cos(a) * 4, y + Math.sin(a) * 4);
    ctx.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r);
    ctx.stroke();
  }

  ctx.fillStyle = AMBER;
  ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2); ctx.fill();

  if (rpm > 0) {
    ctx.fillStyle = `rgba(255,179,0,${Math.min(rpm / 600, 1) * 0.2})`;
    ctx.beginPath(); ctx.arc(x, y, r + 8, 0, Math.PI * 2); ctx.fill();
  }
}

function _drawSluice(ctx, x, y, open) {
  ctx.strokeStyle = open ? GREEN : RED;
  ctx.lineWidth = 3;
  ctx.beginPath();
  if (open) {
    ctx.moveTo(x - 6, y - 12); ctx.lineTo(x - 6, y - 20);
    ctx.moveTo(x + 6, y - 12); ctx.lineTo(x + 6, y - 20);
  } else {
    ctx.moveTo(x - 8, y - 12); ctx.lineTo(x + 8, y - 12);
    ctx.moveTo(x - 8, y - 18); ctx.lineTo(x + 8, y - 18);
  }
  ctx.stroke();
}

function _drawPipe(ctx, x1, y1, x2, y2, color) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 5;
  ctx.globalAlpha = 0.7;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  ctx.bezierCurveTo(x1 + (x2 - x1) * 0.5, y1, x1 + (x2 - x1) * 0.5, y2, x2, y2);
  ctx.stroke();
  ctx.strokeStyle = 'rgba(255,255,255,0.15)';
  ctx.lineWidth = 1.5;
  ctx.stroke();
  ctx.globalAlpha = 1;
}

function _drawPond(ctx, x, y, w, h, pct) {
  ctx.strokeStyle = AMBER_DIM; ctx.lineWidth = 1.5; ctx.strokeRect(x, y, w, h);
  const pondFill = Math.min(pct * 0.8, 90);
  const fh = (h - 2) * (pondFill / 100);
  const fy = y + h - 1 - fh;
  const grad = ctx.createLinearGradient(x, fy, x, fy + fh);
  grad.addColorStop(0, 'rgba(22,102,136,0.85)');
  grad.addColorStop(1, 'rgba(6,40,60,0.95)');
  ctx.fillStyle = grad;
  ctx.fillRect(x + 1, fy, w - 2, fh);
  _drawRipple(ctx, x + w * 0.5, fy + 4, w * 0.3);
}

function _drawRipple(ctx, x, y, maxR) {
  const t = Date.now() / 1200;
  for (let i = 0; i < 2; i++) {
    const r = ((t + i * 0.5) % 1) * maxR;
    ctx.strokeStyle = `rgba(34,153,187,${0.5 - r / maxR * 0.5})`;
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
  }
}

function _drawCreek(ctx, x, y, w, h, active) {
  ctx.strokeStyle = active ? WATER_CREEK : 'rgba(17,136,68,0.25)';
  ctx.lineWidth = active ? 4 : 2;
  ctx.beginPath();
  ctx.moveTo(x, y + h * 0.5);
  for (let i = 0; i <= 10; i++) {
    const px = x + (w / 10) * i;
    const py = y + h * 0.5 + Math.sin(i * 0.9 + Date.now() / 800) * (active ? 5 : 2);
    ctx.lineTo(px, py);
  }
  ctx.stroke();
}

function _drawFunicular(ctx, trackX, trackTop, trackBot, trackW, heightPct, grav) {
  const trackH = trackBot - trackTop;
  ctx.fillStyle = TRACK;
  ctx.fillRect(trackX - trackW * 0.5, trackTop, trackW, trackH);
  ctx.strokeStyle = AMBER_DIM; ctx.lineWidth = 1;
  ctx.strokeRect(trackX - trackW * 0.5, trackTop, trackW, trackH);

  ctx.strokeStyle = 'rgba(255,179,0,0.2)'; ctx.lineWidth = 1;
  ctx.setLineDash([6, 8]);
  ctx.beginPath(); ctx.moveTo(trackX, trackTop); ctx.lineTo(trackX, trackBot); ctx.stroke();
  ctx.setLineDash([]);

  const sledY = trackTop + trackH * (1 - heightPct / 100);
  const sledW = 30, sledH = 20;
  const sledColor = grav.at_apex ? AMBER_BRIGHT : (grav.descending ? AMBER : AMBER_DIM);
  ctx.fillStyle = WEIGHT;
  ctx.fillRect(trackX - sledW * 0.5, sledY - sledH * 0.5, sledW, sledH);
  ctx.strokeStyle = sledColor;
  ctx.lineWidth = grav.at_apex ? 2 : 1;
  ctx.strokeRect(trackX - sledW * 0.5, sledY - sledH * 0.5, sledW, sledH);

  if (grav.at_apex) {
    ctx.fillStyle = `rgba(255,215,64,${0.15 + 0.1 * Math.sin(Date.now() / 400)})`;
    ctx.beginPath(); ctx.arc(trackX, sledY, 22, 0, Math.PI * 2); ctx.fill();
  }

  if (grav.brakes_engaged) {
    ctx.strokeStyle = RED; ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(trackX - sledW * 0.5 - 8, sledY - 6); ctx.lineTo(trackX - sledW * 0.5, sledY);
    ctx.moveTo(trackX + sledW * 0.5 + 8, sledY - 6); ctx.lineTo(trackX + sledW * 0.5, sledY);
    ctx.stroke();
  }
}

function _drawParticles(ctx) {
  for (const p of _particles) {
    if (p.type === 'energy') {
      ctx.fillStyle = `rgba(255,215,64,${p.life * 0.8})`;
    } else {
      const c = p.route === 'creek' ? `rgba(17,136,68,${p.life})` : `rgba(34,153,187,${p.life})`;
      ctx.fillStyle = c;
    }
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
    ctx.fill();
  }
}

function _drawCapacitor(ctx, cx, cy, cs) {
  const charged = cs.capacitor_charged || false;
  const active = cs.active || false;
  const label = active ? 'BOOTSTRAP CAP' : 'CAPACITOR';
  ctx.fillStyle = AMBER_DIM;
  ctx.font = '9px Share Tech Mono';
  ctx.textAlign = 'center';
  ctx.fillText(label, cx, cy - 4);

  const cells = 6;
  const cellW = 14, cellH = 18, gap = 3;
  const totalW = cells * (cellW + gap) - gap;
  let sx = cx - totalW * 0.5;
  for (let i = 0; i < cells; i++) {
    const lit = charged ? true : (cs.active && i < Math.floor((cs.scavenged_w || 0) / 100));
    ctx.fillStyle = lit ? AMBER : 'rgba(255,179,0,0.08)';
    ctx.strokeStyle = lit ? AMBER : 'rgba(255,179,0,0.2)';
    ctx.lineWidth = 1;
    ctx.fillRect(sx, cy + 2, cellW, cellH);
    ctx.strokeRect(sx, cy + 2, cellW, cellH);
    sx += cellW + gap;
  }
  if (active) {
    ctx.fillStyle = `rgba(255,61,0,${0.5 + 0.4 * Math.sin(Date.now() / 300)})`;
    ctx.font = '8px Share Tech Mono';
    ctx.fillText('BOOTSTRAP ACTIVE', cx, cy + cellH + 14);
  }
}

function _drawPEABar(ctx, x, y, w, pea) {
  const viable = pea.peak_shaving_viable;
  ctx.fillStyle = AMBER_DIM;
  ctx.font = '9px Share Tech Mono';
  ctx.textAlign = 'left';
  ctx.fillText('MECH RESERVE', x, y - 4);
  const totalJ = pea.total_joules || 0;
  const maxJ = 2000000;
  const fillW = Math.min(totalJ / maxJ, 1) * w;
  ctx.fillStyle = 'rgba(255,179,0,0.08)';
  ctx.strokeStyle = 'rgba(255,179,0,0.3)';
  ctx.lineWidth = 1;
  ctx.fillRect(x, y, w, 8);
  ctx.strokeRect(x, y, w, 8);
  ctx.fillStyle = viable ? AMBER : RED;
  ctx.fillRect(x, y, fillW, 8);
  ctx.fillStyle = AMBER_DIM;
  ctx.fillText(`${(totalJ / 3600000).toFixed(2)} kWh`, x + w + 6, y + 8);
}

function _drawLabels(ctx, W, H, turbX, turbY, resX, resY, resW, resH, pondX, pondY, creekX, creekY, trackX, grav, route) {
  ctx.font = '9px Share Tech Mono';
  ctx.textAlign = 'center';
  ctx.fillStyle = AMBER_DIM;
  ctx.fillText('VORTEX TURBINE', turbX, turbY + 34);
  ctx.fillText('RESERVOIR', resX + resW * 0.5, resY - 6);
  ctx.fillText('HOLDING POND', pondX + 55, pondY + 55);
  ctx.fillText('CREEK BYPASS', creekX + 60, creekY + 26);
  ctx.fillText('FUNICULAR', trackX, H * 0.86);

  ctx.fillStyle = route === 'pond' ? WATER_POND : 'rgba(34,153,187,0.2)';
  ctx.fillText('▼ POND', turbX - 30, turbY + 52);
  ctx.fillStyle = route === 'creek' ? WATER_CREEK : 'rgba(17,136,68,0.2)';
  ctx.fillText('▶ CREEK', turbX + 40, turbY + 52);

  ctx.fillStyle = grav.at_apex ? AMBER_BRIGHT : AMBER_DIM;
  ctx.fillText(grav.at_apex ? '◆ APEX' : `${(grav.height_pct || 0).toFixed(0)}%`, trackX, H * 0.88);
}

export { initDiagram, updateDiagram };

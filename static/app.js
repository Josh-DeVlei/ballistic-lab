/* ── State ────────────────────────────────────────────────────────────────── */
let chartP = null;
let chartV = null;
let allBullets   = [];
let lastSimResult = null;

/* ── Auto-simulate on any input change (debounced) ────────────────────────── */
let _autoSimTimer = null;
function scheduleAutoSim(delay = 450) {
  clearTimeout(_autoSimTimer);
  _autoSimTimer = setTimeout(runSimulation, delay);
}

/* ── Calibration state (persists via localStorage) ────────────────────────── */
let kCal        = parseFloat(localStorage.getItem('kCal') || '1.0');
let kCalBasisMv = parseFloat(localStorage.getItem('kCalBasisMv') || '0');
let kCalTempF   = parseFloat(localStorage.getItem('kCalTempF') || '70');

/* ── Client-side node analysis (mirrors Python logic) ─────────────────────── */
const NODE_T1_COEFF   = 0.034022;
const NODE_MULTIPLIERS = [1.0, 1.0968, 1.2523, 1.3499, 1.5046, 1.6031, 1.7568, 1.8562, 2.0090, 2.1093];
const NODE_TOL_MS     = 0.025;

function clientNodeAnalysis(btMs, barrelIn) {
  const t1    = NODE_T1_COEFF * barrelIn;
  const nodes = NODE_MULTIPLIERS.map(m => Math.round(t1 * m * 10000) / 10000);
  const deltas = nodes.map(n => btMs - n);
  const absD   = deltas.map(Math.abs);
  const idx    = absD.indexOf(Math.min(...absD));
  const delta  = deltas[idx];
  const status = Math.abs(delta) <= NODE_TOL_MS ? 'ON NODE'
               : Math.abs(delta) < 0.06         ? 'CLOSE'
               : 'OFF NODE';
  return { nodes_ms: nodes, nearest_node: idx + 1,
           node_delta_ms: Math.round(delta * 10000) / 10000, node_status: status };
}

/* ── Chart helpers ────────────────────────────────────────────────────────── */
const CHART_BASE = {
  responsive: true,
  maintainAspectRatio: true,
  animation: { duration: 400 },
  plugins: { legend: { display: false } },
  scales: {
    x: {
      grid:  { color: '#2a2f3d' },
      ticks: { color: '#6b7280', font: { size: 10 }, maxTicksLimit: 10 },
      title: { display: true, text: 'Bullet Position (inches)', color: '#6b7280', font: { size: 10 } }
    },
    y: {
      grid:  { color: '#2a2f3d' },
      ticks: { color: '#6b7280', font: { size: 10 } },
    }
  }
};

function buildChart(id, labels, data, color, yLabel, existing) {
  const ctx = document.getElementById(id).getContext('2d');
  if (existing) existing.destroy();
  return new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        data,
        borderColor: color,
        backgroundColor: color.replace(')', ',0.08)').replace('rgb', 'rgba'),
        borderWidth: 2,
        pointRadius: 0,
        fill: true,
        tension: 0.3,
      }]
    },
    options: {
      ...CHART_BASE,
      scales: {
        ...CHART_BASE.scales,
        y: { ...CHART_BASE.scales.y, title: { display: true, text: yLabel, color: '#6b7280', font: { size: 10 } } }
      }
    }
  });
}

/* ── Temperature sync (°F ↔ °C) ──────────────────────────────────────────── */
function onTempFChange() {
  const f = parseFloat(document.getElementById('temperature_f').value);
  if (!isNaN(f)) document.getElementById('temperature_c').value = Math.round((f - 32) * 5 / 9);
  scheduleAutoSim();
}
function onTempCChange() {
  const c = parseFloat(document.getElementById('temperature_c').value);
  if (!isNaN(c)) document.getElementById('temperature_f').value = Math.round(c * 9 / 5 + 32);
  scheduleAutoSim();
}

/* ── Jump display (live, client-side) ─────────────────────────────────────── */
function updateJumpDisplay() {
  const coal   = parseFloat(document.getElementById('coal').value);
  const maxOal = parseFloat(document.getElementById('rifle_max_oal').value);
  const chip   = document.getElementById('jump-display');
  if (!isNaN(coal) && !isNaN(maxOal) && maxOal > coal) {
    const thou = Math.round((maxOal - coal) * 1000);
    chip.textContent = thou + ' thou';
    chip.className   = 'jump-chip ' + (thou <= 20 ? 'jump-close' : thou <= 60 ? 'jump-mid' : 'jump-far');
  } else {
    chip.textContent = '—';
    chip.className   = 'jump-chip text-muted';
  }
}

/* ── Calibration ──────────────────────────────────────────────────────────── */
function lockCalibration() {
  const measuredFps = parseFloat(document.getElementById('measured_velocity').value);
  if (!lastSimResult || !measuredFps || measuredFps < 200) {
    alert('Run a simulation first, then enter your measured velocity.');
    return;
  }
  kCal        = measuredFps / lastSimResult.muzzle_velocity_fps;
  kCalBasisMv = measuredFps;
  kCalTempF   = lastSimResult.temperature_f;
  localStorage.setItem('kCal',        kCal.toFixed(5));
  localStorage.setItem('kCalBasisMv', kCalBasisMv);
  localStorage.setItem('kCalTempF',   kCalTempF);
  updateCalDisplay();
  // Re-render results with calibration applied
  if (lastSimResult) updateResults(lastSimResult);
}

function resetCalibration() {
  kCal = 1.0; kCalBasisMv = 0; kCalTempF = 70;
  localStorage.removeItem('kCal');
  localStorage.removeItem('kCalBasisMv');
  localStorage.removeItem('kCalTempF');
  updateCalDisplay();
  if (lastSimResult) updateResults(lastSimResult);
}

function updateCalDisplay() {
  const badge   = document.getElementById('cal-badge');
  const resetBtn = document.getElementById('cal-reset-btn');
  if (kCal !== 1.0 && kCalBasisMv > 0) {
    const sign = kCal >= 1 ? '+' : '';
    const pct  = sign + ((kCal - 1) * 100).toFixed(1) + '%';
    badge.textContent = `Cal ×${kCal.toFixed(3)}  (${Math.round(kCalBasisMv)} fps @ ${Math.round(kCalTempF)}°F)  ${pct}`;
    badge.className   = 'cal-badge active';
    resetBtn.style.display = '';
  } else {
    badge.textContent = 'Not calibrated — sim values are estimates';
    badge.className   = 'cal-badge';
    resetBtn.style.display = 'none';
  }
}

/* ── Cartridge change → reload bullet manufacturers ───────────────────────── */
async function onCartridgeChange() {
  const sel  = document.getElementById('cartridge');
  const bore = parseFloat(sel.options[sel.selectedIndex].dataset.bore);

  // Auto-fill COAL and case capacity with cartridge nominal values
  const nomCoal = parseFloat(sel.options[sel.selectedIndex].dataset.coal);
  if (!isNaN(nomCoal)) {
    document.getElementById('coal').value = nomCoal.toFixed(3);
    updateJumpDisplay();
  }
  const nomCap = parseFloat(sel.options[sel.selectedIndex].dataset.capacity);
  if (!isNaN(nomCap)) {
    document.getElementById('case_capacity_gr').value = nomCap.toFixed(1);
  }

  const res = await fetch(`/api/bullets?bore=${bore}`);
  allBullets = await res.json();

  const mfgs = [...new Set(allBullets.map(b => b.mfg))].sort();
  const mfgSel = document.getElementById('bullet_mfg');
  mfgSel.innerHTML = '<option value="">— Select manufacturer —</option>';
  mfgs.forEach(m => {
    const o = document.createElement('option');
    o.value = m; o.textContent = m;
    mfgSel.appendChild(o);
  });

  resetSeriesDropdown();
  resetBulletDropdown();
  hideBCRow();
  scheduleAutoSim(200);
}

function onBulletMfgChange() {
  const mfg = document.getElementById('bullet_mfg').value;
  resetSeriesDropdown();
  resetBulletDropdown();
  hideBCRow();
  if (!mfg) return;

  const series = [...new Set(allBullets.filter(b => b.mfg === mfg).map(b => b.series))].sort();
  const serSel = document.getElementById('bullet_series');
  serSel.innerHTML = '<option value="">— Select series —</option>';
  series.forEach(s => {
    const o = document.createElement('option');
    o.value = s; o.textContent = s;
    serSel.appendChild(o);
  });
}

function onBulletSeriesChange() {
  const mfg    = document.getElementById('bullet_mfg').value;
  const series = document.getElementById('bullet_series').value;
  resetBulletDropdown();
  hideBCRow();
  if (!mfg || !series) return;

  const bullets = allBullets
    .filter(b => b.mfg === mfg && b.series === series)
    .sort((a, b) => a.wt - b.wt);

  const bSel = document.getElementById('bullet_select');
  bSel.innerHTML = '<option value="">— Select bullet —</option>';
  bullets.forEach(b => {
    const o = document.createElement('option');
    o.value       = b.id;
    o.textContent = `${b.wt} gr  ·  G7 ${b.bc_g7}`;
    o.dataset.wt   = b.wt;
    o.dataset.bcG1 = b.bc_g1;
    o.dataset.bcG7 = b.bc_g7;
    o.dataset.type = b.type;
    bSel.appendChild(o);
  });
}

function onBulletSelect() {
  const bSel = document.getElementById('bullet_select');
  const opt  = bSel.options[bSel.selectedIndex];
  if (!opt || !opt.value) { hideBCRow(); return; }
  document.getElementById('bullet_weight').value = opt.dataset.wt;
  const badge = document.getElementById('bc-type-badge');
  badge.textContent = opt.dataset.type.toUpperCase();
  badge.className   = 'bc-chip type-' + opt.dataset.type;
  document.getElementById('bc-g1').textContent = opt.dataset.bcG1;
  document.getElementById('bc-g7').textContent = opt.dataset.bcG7;
  document.getElementById('bc-row').classList.remove('d-none');
  scheduleAutoSim();
}

/* ── Dropdown reset helpers ───────────────────────────────────────────────── */
function resetSeriesDropdown() {
  document.getElementById('bullet_series').innerHTML = '<option value="">— Select series —</option>';
}
function resetBulletDropdown() {
  document.getElementById('bullet_select').innerHTML = '<option value="">— Select bullet —</option>';
}
function hideBCRow() {
  document.getElementById('bc-row').classList.add('d-none');
}

/* ── Powder select ────────────────────────────────────────────────────────── */
function onPowderChange() { scheduleAutoSim(); }

/* ── Run simulation ───────────────────────────────────────────────────────── */
async function runSimulation() {
  const btn    = document.querySelector('.btn-simulate');
  const errBox = document.getElementById('error-msg');
  btn.textContent = '⏳ Computing…';
  btn.disabled    = true;
  errBox.classList.add('d-none');

  // Grab BC and bullet type from the currently selected bullet (if any)
  const bSel      = document.getElementById('bullet_select');
  const bOpt      = bSel && bSel.options[bSel.selectedIndex];
  const bcG7Val   = (bOpt && bOpt.dataset.bcG7)  ? bOpt.dataset.bcG7  : null;
  const btypeVal  = (bOpt && bOpt.dataset.type)   ? bOpt.dataset.type  : 'match';

  const payload = {
    cartridge_id:  document.getElementById('cartridge').value,
    bullet_weight: document.getElementById('bullet_weight').value,
    powder_id:     document.getElementById('powder').value,
    charge_weight: document.getElementById('charge_weight').value,
    barrel_length: document.getElementById('barrel_length').value,
    coal:             document.getElementById('coal').value             || null,
    rifle_max_oal:    document.getElementById('rifle_max_oal').value    || null,
    temperature_f:    document.getElementById('temperature_f').value    || 70,
    case_capacity_gr: document.getElementById('case_capacity_gr').value || null,
    twist_rate_in:    document.getElementById('twist_rate_in').value    || null,
    velocity_sd:      document.getElementById('velocity_sd').value      || null,
    analysis_range_m: document.getElementById('analysis_range_m').value || 100,
    bc_g7:            bcG7Val,
    bullet_type:      btypeVal,
  };

  try {
    const res  = await fetch('/api/simulate', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(payload),
    });
    const data = await res.json();
    if (data.error) {
      errBox.textContent = '⚠ ' + data.error;
      errBox.classList.remove('d-none');
      return;
    }
    updateResults(data);
  } catch (e) {
    errBox.textContent = 'Network error — is the server running?';
    errBox.classList.remove('d-none');
  } finally {
    btn.textContent = '▶  SIMULATE';
    btn.disabled    = false;
  }
}

/* ── Update results display ───────────────────────────────────────────────── */
function updateResults(d) {
  lastSimResult = d;

  // Apply calibration factor to displayed velocity
  const calMv   = Math.round(d.muzzle_velocity_fps * kCal * 10) / 10;
  const calMvMs = Math.round(d.muzzle_velocity_ms  * kCal * 10) / 10;
  const isCalibrated = kCal !== 1.0 && kCalBasisMv > 0;

  document.getElementById('stat-mv').textContent    = calMv.toLocaleString(undefined, {minimumFractionDigits:1, maximumFractionDigits:1});
  document.getElementById('stat-mv-ms').textContent = calMvMs.toLocaleString(undefined, {minimumFractionDigits:1, maximumFractionDigits:1});

  // Show raw sim value as subscript when calibrated
  const rawEl   = document.getElementById('stat-mv-raw');
  const rawMsEl = document.getElementById('stat-mv-ms-raw');
  if (isCalibrated) {
    rawEl.textContent   = 'Sim: ' + d.muzzle_velocity_fps.toFixed(1);
    rawMsEl.textContent = 'Sim: ' + d.muzzle_velocity_ms.toFixed(1);
  } else {
    rawEl.textContent   = '';
    rawMsEl.textContent = '';
  }

  // Pressure and energy scale as kCal² (W = ½mv², P ∝ W for same barrel/bullet)
  const kCal2      = kCal * kCal;
  const calMe      = Math.round(d.muzzle_energy_ftlb * kCal2);
  const calMaxPsi  = Math.round(d.max_pressure_psi   * kCal2);
  const calPct     = d.saami_max_psi > 0 ? Math.round(calMaxPsi / d.saami_max_psi * 10) / 10 : 0;
  const calSafety  = calPct > 100 ? 'danger' : calPct > 95 ? 'warning' : calPct > 85 ? 'caution' : 'safe';

  document.getElementById('stat-me').textContent    = calMe.toLocaleString();
  document.getElementById('stat-pmax').textContent  = calMaxPsi.toLocaleString();
  document.getElementById('stat-pct').textContent   = calPct;
  document.getElementById('stat-burn').textContent  = d.powder_burned_pct;
  document.getElementById('stat-fill').textContent  = d.case_fill_pct;

  // Show raw sim values as subscript when calibrated
  document.getElementById('stat-me-raw').textContent   = isCalibrated ? 'Sim: ' + d.muzzle_energy_ftlb.toLocaleString() : '';
  document.getElementById('stat-pmax-raw').textContent = isCalibrated ? 'Sim: ' + d.max_pressure_psi.toLocaleString()   : '';
  document.getElementById('stat-pct-raw').textContent  = isCalibrated ? 'Sim: ' + d.pressure_percent + '%'              : '';

  // Safety colours on pressure cards
  const presCard = document.getElementById('pres-card');
  const pctCard  = document.getElementById('pct-card');
  ['safe','caution','warning','danger'].forEach(c => {
    presCard.classList.remove(c);
    pctCard.classList.remove(c);
  });
  presCard.classList.add(calSafety);
  pctCard.classList.add(calSafety);

  // Pressure bar
  document.getElementById('pbar-wrap').style.display = 'block';
  const bar = document.getElementById('pressure-bar');
  bar.style.width = Math.min(calPct, 100) + '%';
  bar.className   = 'progress-bar ' + calSafety;
  document.getElementById('pbar-label').textContent =
    'SAAMI max: ' + d.saami_max_psi.toLocaleString() + ' PSI';

  // Secondary stats
  document.getElementById('secondary-stats').style.display = 'block';
  document.getElementById('s-bt').textContent    = d.barrel_time_ms;
  document.getElementById('s-mpa').textContent   = (d.max_pressure_mpa * kCal2).toFixed(1);
  document.getElementById('s-mp').textContent    = d.muzzle_pressure_psi.toLocaleString();
  document.getElementById('s-saami').textContent = d.saami_max_psi.toLocaleString();
  document.getElementById('s-coal').textContent  = d.loaded_coal;
  document.getElementById('s-jump').textContent  = d.jump_thou > 0 ? d.jump_thou : '—';
  document.getElementById('s-cap-nom').textContent = d.nominal_case_capacity;
  document.getElementById('s-cap').textContent     = d.adjusted_case_capacity;
  document.getElementById('s-temp').textContent  = d.temperature_f;
  document.getElementById('s-sim-mv').textContent = d.muzzle_velocity_fps.toFixed(1);

  // Charts
  chartP = buildChart('chartPressure', d.chart_position, d.chart_pressure,
    'rgb(232,93,4)', 'Pressure (PSI)', chartP);
  chartV = buildChart('chartVelocity', d.chart_position, d.chart_velocity,
    'rgb(58,134,255)', 'Velocity (fps)', chartV);

  // Precision diagnostics panel
  renderPrecisionPanel(d);

  // Node analysis — use calibrated barrel time if kCal is set
  const brl    = parseFloat(document.getElementById('barrel_length').value);
  const calBtMs = d.barrel_time_ms / kCal;   // faster real velocity = shorter barrel time
  const nodeData = isCalibrated
    ? { ...d, ...clientNodeAnalysis(calBtMs, brl), barrel_time_ms: calBtMs, _calApplied: true }
    : d;
  renderNodePanel(nodeData, brl, false, isCalibrated);

  // Reset chrono input
  document.getElementById('measured_velocity').value = '';
}

/* ── Node analysis panel ──────────────────────────────────────────────────── */
function renderNodePanel(data, barrelLengthIn, chronoAdjusted = false, calApplied = false) {
  document.getElementById('node-panel').style.display = 'block';

  const bt      = chronoAdjusted ? data.adjusted_barrel_time_ms : data.barrel_time_ms;
  const nodes   = data.nodes_ms;
  const nearest = data.nearest_node;
  const delta   = data.node_delta_ms;
  const status  = data.node_status;

  // Badge
  const badge = document.getElementById('node-status-badge');
  badge.textContent = status;
  badge.className   = 'node-badge ' +
    (status === 'ON NODE' ? 'on-node' : status === 'CLOSE' ? 'close' : 'off-node');

  // Summary
  document.getElementById('n-bt').textContent      = bt.toFixed(3);
  document.getElementById('n-nearest').textContent = `Node ${nearest} (${nodes[nearest-1].toFixed(3)} ms)`;
  document.getElementById('n-delta').textContent   = (delta >= 0 ? '+' : '') + delta.toFixed(3);
  document.getElementById('n-brl').textContent     = barrelLengthIn;

  // Calibrated / chrono row
  const chronoRow = document.getElementById('n-chrono-row');
  if (chronoAdjusted || calApplied) {
    chronoRow.style.display = '';
    const label = calApplied ? 'Calibrated barrel time' : 'Chrono-adjusted';
    chronoRow.innerHTML = `<span class="text-muted">${label}: <strong id="n-adjusted-bt" class="text-light">${bt.toFixed(3)}</strong> ms</span>`;
  } else {
    chronoRow.style.display = 'none';
  }

  // Timeline geometry
  const tMin   = nodes[0] * 0.92;
  const tMax   = nodes[nodes.length - 1] * 1.05;
  const tRange = tMax - tMin;
  const pct    = t => Math.max(0, Math.min(100, (t - tMin) / tRange * 100));

  const timeline = document.getElementById('node-timeline');
  const labels   = document.getElementById('node-labels');
  timeline.innerHTML = '';
  labels.innerHTML   = '';

  // Fill track
  const fill = document.createElement('div');
  fill.className = 'node-track-fill';
  fill.style.width = pct(bt) + '%';
  timeline.appendChild(fill);

  // Node markers
  nodes.forEach((t, i) => {
    const n      = i + 1;
    const isNear = n === nearest;
    const isClose = Math.abs(bt - t) < 0.06;

    const marker = document.createElement('div');
    marker.className = 'node-marker ' + (isNear ? 'nearest' : isClose ? 'close' : 'off');
    marker.style.left = pct(t) + '%';
    marker.title = `Node ${n}: ${t.toFixed(3)} ms`;

    const line = document.createElement('div');
    line.className = 'node-marker-line';
    marker.appendChild(line);
    timeline.appendChild(marker);

    const lbl = document.createElement('div');
    lbl.className = 'node-label' + (isNear ? ' nearest' : '');
    lbl.style.left = pct(t) + '%';
    lbl.textContent = n;
    labels.appendChild(lbl);
  });

  // Sim barrel time cursor (blue) — always show raw sim position
  const simBt = lastSimResult ? lastSimResult.barrel_time_ms : bt;
  const cursor = document.createElement('div');
  cursor.className = 'node-cursor';
  cursor.style.left = pct(simBt) + '%';
  cursor.title = `Simulated: ${simBt} ms`;
  timeline.appendChild(cursor);

  // Calibrated / chrono cursor (orange) — only if different
  if ((calApplied || chronoAdjusted) && Math.abs(bt - simBt) > 0.001) {
    const cc = document.createElement('div');
    cc.className = 'node-cursor-chrono';
    cc.style.left = pct(bt) + '%';
    cc.title = calApplied
      ? `Calibrated: ${bt.toFixed(3)} ms`
      : `Chrono-adjusted: ${bt.toFixed(3)} ms`;
    timeline.appendChild(cc);
  }
}

/* ── Precision diagnostics panel ─────────────────────────────────────────── */
function renderPrecisionPanel(d) {
  document.getElementById('precision-panel').style.display = 'block';

  // Stability factor
  const sg     = d.prec_sg;
  const badge  = document.getElementById('prec-sg-badge');
  const sgEl   = document.getElementById('prec-sg');
  if (sg !== null && sg !== undefined) {
    sgEl.textContent = sg.toFixed(2);
    const st = d.prec_sg_status;
    badge.textContent = st === 'stable' ? 'STABLE' : st === 'marginal' ? 'MARGINAL' : 'UNSTABLE';
    badge.className   = 'node-badge ' + (st === 'stable' ? 'on-node' : st === 'marginal' ? 'close' : 'off-node');
  } else {
    sgEl.textContent  = '— (enter twist rate)';
    badge.textContent = '—';
    badge.className   = 'node-badge';
  }

  // Node window
  document.getElementById('prec-node-win').textContent =
    d.prec_node_window_fps !== undefined ? '±' + d.prec_node_window_fps : '—';

  // ES vertical spread
  const esRow = document.getElementById('prec-es-row');
  if (d.prec_es_vertical_mm !== null && d.prec_es_vertical_mm !== undefined) {
    document.getElementById('prec-es-mm').textContent  = d.prec_es_vertical_mm.toFixed(2);
    document.getElementById('prec-es-moa').textContent = d.prec_es_vertical_moa.toFixed(2);
    document.getElementById('prec-range-lbl').textContent = d.prec_range_m + ' m';
    esRow.style.display = '';
  } else {
    esRow.style.display = 'none';
  }
}

/* ── Chronograph auto-apply ───────────────────────────────────────────────── */
let _chronoTimer = null;
function onMeasuredVelocityInput() {
  clearTimeout(_chronoTimer);
  const v = parseFloat(document.getElementById('measured_velocity').value);
  if (!lastSimResult || !v || v < 200) return;
  _chronoTimer = setTimeout(applyChronoVelocity, 600);
}

async function applyChronoVelocity() {
  const measuredFps = parseFloat(document.getElementById('measured_velocity').value);
  if (!lastSimResult || !measuredFps || measuredFps <= 0) return;

  const errBox = document.getElementById('error-msg');
  errBox.classList.add('d-none');

  try {
    const res = await fetch('/api/nodes', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        barrel_length:      document.getElementById('barrel_length').value,
        sim_barrel_time_ms: lastSimResult.barrel_time_ms,
        sim_mv_fps:         lastSimResult.muzzle_velocity_fps,
        measured_mv_fps:    measuredFps,
      })
    });
    const data = await res.json();
    if (data.error) { errBox.textContent = data.error; errBox.classList.remove('d-none'); return; }

    const merged = { ...lastSimResult, ...data };
    renderNodePanel(merged, parseFloat(document.getElementById('barrel_length').value), true, false);
  } catch (e) {
    errBox.textContent = 'Node update failed.';
    errBox.classList.remove('d-none');
  }
}

/* ── Saved loads ─────────────────────────────────────────────────────────── */
const SAVES_KEY = 'blSavedLoads';

function getSaves() {
  try { return JSON.parse(localStorage.getItem(SAVES_KEY) || '[]'); } catch { return []; }
}
function putSaves(arr) { localStorage.setItem(SAVES_KEY, JSON.stringify(arr)); }

function renderSavedList() {
  const saves = getSaves();
  const sel   = document.getElementById('saved-loads-select');
  const current = sel.value;
  sel.innerHTML = '<option value="">— Select saved load —</option>';
  saves.forEach(s => {
    const o = document.createElement('option');
    o.value = s.id; o.textContent = s.name;
    sel.appendChild(o);
  });
  if (current) sel.value = current;
  document.getElementById('btn-delete-load').style.display = sel.value ? '' : 'none';
}

function onLoadSelect() {
  const id = document.getElementById('saved-loads-select').value;
  document.getElementById('btn-delete-load').style.display = id ? '' : 'none';
  if (id) loadSaved(id);
}

async function loadSaved(id) {
  const entry = getSaves().find(s => s.id === id);
  if (!entry) return;
  const inp = entry.inputs;

  // Cartridge (async — reloads bullet list)
  document.getElementById('cartridge').value = inp.cartridge_id;
  await onCartridgeChange();

  // Bullet dropdowns
  if (inp.bullet_mfg) {
    document.getElementById('bullet_mfg').value = inp.bullet_mfg;
    onBulletMfgChange();
  }
  if (inp.bullet_series) {
    document.getElementById('bullet_series').value = inp.bullet_series;
    onBulletSeriesChange();
  }
  if (inp.bullet_id) {
    document.getElementById('bullet_select').value = inp.bullet_id;
    onBulletSelect();
  }

  // All numeric / select inputs
  const set = (elId, val) => {
    if (val !== null && val !== undefined && val !== '')
      document.getElementById(elId).value = val;
  };
  set('bullet_weight',    inp.bullet_weight);
  set('powder',           inp.powder_id);
  set('charge_weight',    inp.charge_weight);
  set('barrel_length',    inp.barrel_length);
  set('twist_rate_in',    inp.twist_rate_in);
  set('coal',             inp.coal);
  set('rifle_max_oal',    inp.rifle_max_oal);
  set('case_capacity_gr', inp.case_capacity_gr);
  set('temperature_f',    inp.temperature_f);
  set('velocity_sd',      inp.velocity_sd);
  set('analysis_range_m', inp.analysis_range_m);

  onTempFChange();
  updateJumpDisplay();

  // Restore calibration
  if (inp.kCal && inp.kCal !== 1.0 && inp.kCalBasisMv > 0) {
    kCal = inp.kCal; kCalBasisMv = inp.kCalBasisMv; kCalTempF = inp.kCalTempF || 70;
    localStorage.setItem('kCal',        kCal.toFixed(5));
    localStorage.setItem('kCalBasisMv', kCalBasisMv);
    localStorage.setItem('kCalTempF',   kCalTempF);
    updateCalDisplay();
  }

  runSimulation();
}

function saveCurrentLoad() {
  const cartSel  = document.getElementById('cartridge');
  const cartName = cartSel.options[cartSel.selectedIndex]?.text || '';
  const charge   = document.getElementById('charge_weight').value;
  const barrel   = document.getElementById('barrel_length').value;
  const autoName = `${cartName} · ${charge}gr · ${barrel}"`;

  const name = prompt('Save load as:', autoName);
  if (!name || !name.trim()) return;

  const bSel = document.getElementById('bullet_select');
  const bOpt = bSel?.options[bSel.selectedIndex];

  const entry = {
    id:      Date.now().toString(36) + Math.random().toString(36).slice(2, 5),
    name:    name.trim(),
    savedAt: new Date().toISOString(),
    inputs: {
      cartridge_id:     document.getElementById('cartridge').value,
      bullet_mfg:       document.getElementById('bullet_mfg').value,
      bullet_series:    document.getElementById('bullet_series').value,
      bullet_id:        document.getElementById('bullet_select').value,
      bullet_type:      bOpt?.dataset.type   || 'match',
      bc_g7:            bOpt?.dataset.bcG7   ? parseFloat(bOpt.dataset.bcG7) : null,
      bullet_weight:    document.getElementById('bullet_weight').value,
      powder_id:        document.getElementById('powder').value,
      charge_weight:    document.getElementById('charge_weight').value,
      barrel_length:    document.getElementById('barrel_length').value,
      twist_rate_in:    document.getElementById('twist_rate_in').value    || null,
      coal:             document.getElementById('coal').value,
      rifle_max_oal:    document.getElementById('rifle_max_oal').value    || null,
      case_capacity_gr: document.getElementById('case_capacity_gr').value,
      temperature_f:    document.getElementById('temperature_f').value,
      velocity_sd:      document.getElementById('velocity_sd').value      || null,
      analysis_range_m: document.getElementById('analysis_range_m').value || 100,
      kCal,
      kCalBasisMv,
      kCalTempF,
    },
    results: lastSimResult,
  };

  const saves = getSaves();
  saves.push(entry);
  putSaves(saves);
  renderSavedList();
  document.getElementById('saved-loads-select').value = entry.id;
  document.getElementById('btn-delete-load').style.display = '';
}

function deleteCurrentLoad() {
  const id   = document.getElementById('saved-loads-select').value;
  const name = document.getElementById('saved-loads-select').options[
    document.getElementById('saved-loads-select').selectedIndex]?.text || 'this load';
  if (!id || !confirm(`Delete "${name}"?`)) return;
  putSaves(getSaves().filter(s => s.id !== id));
  renderSavedList();
}

/* ── Load Development — Charge Weight Sweep ───────────────────────────────── */
let chartSweepMV  = null;
let chartSweepPsi = null;
let chartSweepBT  = null;
let chartRealMV   = null;

/* Shared chart options for sweep/real-data charts */
function sweepChartOpts(yLabel) {
  return {
    responsive: true,
    maintainAspectRatio: true,
    animation: { duration: 300 },
    plugins: { legend: { display: false } },
    scales: {
      x: {
        grid:  { color: '#2a2f3d' },
        ticks: { color: '#6b7280', font: { size: 10 }, maxTicksLimit: 12 },
        title: { display: true, text: 'Charge (gr)', color: '#6b7280', font: { size: 10 } }
      },
      y: {
        grid:  { color: '#2a2f3d' },
        ticks: { color: '#6b7280', font: { size: 10 } },
        title: { display: true, text: yLabel, color: '#6b7280', font: { size: 10 } }
      }
    }
  };
}

/* Client-side OCW plateau detection (mirrors Python detect_ocw) */
function detectOcwJs(results, mvThreshold = 25.0, minSpanGr = 0.35) {
  if (results.length < 3) return [];
  const mvs     = results.map(r => r.mv_fps);
  const charges = results.map(r => r.charge);
  const zones   = [];
  let i = 0;
  while (i < results.length - 1) {
    let j = i + 1;
    while (j < results.length) {
      const win = mvs.slice(i, j + 1);
      if (Math.max(...win) - Math.min(...win) < mvThreshold) j++;
      else break;
    }
    j--;
    if (j > i && (charges[j] - charges[i]) >= minSpanGr) {
      const slice = mvs.slice(i, j + 1);
      zones.push({
        start_charge: charges[i],
        end_charge:   charges[j],
        mv_avg:       Math.round(slice.reduce((a, b) => a + b, 0) / slice.length),
      });
      i = j + 1;
    } else {
      i++;
    }
  }
  return zones;
}

/* Parse flexible charge/velocity text input */
function parseRealData(text) {
  const points = [];
  for (const line of text.trim().split(/\n/)) {
    const nums = line.match(/[\d.]+/g);
    if (!nums || nums.length < 2) continue;
    const a = parseFloat(nums[0]), b = parseFloat(nums[1]);
    if (isNaN(a) || isNaN(b)) continue;
    const charge = a < b ? a : b;
    const vel    = a < b ? b : a;
    if (charge >= 1 && charge <= 250 && vel >= 200 && vel <= 6000)
      points.push({ charge, mv_fps: vel });
  }
  return points.sort((a, b) => a.charge - b.charge);
}

async function plotRealData() {
  const points = parseRealData(document.getElementById('real-data-input').value);
  if (points.length < 2) {
    alert('Enter at least 2 charge/velocity pairs (one per line, e.g. "53.0  2892").');
    return;
  }

  const labels = points.map(p => p.charge.toFixed(2));
  const mvs    = points.map(p => p.mv_fps);
  const ocw    = detectOcwJs(points);

  // ── MV chart (amber line + green OCW zones) ──
  const mvDatasets = [{
    data: mvs, borderColor: 'rgb(245,158,11)',
    backgroundColor: 'rgba(245,158,11,0.08)',
    borderWidth: 2, pointRadius: 4, fill: true, tension: 0.2,
  }];
  ocw.forEach(z => {
    const iS    = points.findIndex(p => p.charge >= z.start_charge);
    const iEraw = points.findIndex(p => p.charge >  z.end_charge) - 1;
    const iE    = iEraw < 0 ? points.length - 1 : iEraw;
    mvDatasets.push({
      data: points.map((_, i) => (i >= iS && i <= iE) ? points[i].mv_fps : null),
      borderColor: 'rgba(34,197,94,0.9)', backgroundColor: 'rgba(34,197,94,0.18)',
      borderWidth: 3, pointRadius: 0, fill: true, tension: 0.2, spanGaps: false,
    });
  });

  document.getElementById('real-data-result').style.display = 'block';
  if (chartRealMV) chartRealMV.destroy();
  chartRealMV = new Chart(
    document.getElementById('chartRealMV').getContext('2d'),
    { type: 'line', data: { labels, datasets: mvDatasets }, options: sweepChartOpts('fps') }
  );

  // ── Delta table ──
  let tbl = '<table style="width:100%;border-collapse:collapse;font-size:0.73rem">'
          + '<tr><th style="color:var(--muted);padding:2px 6px;text-align:left">Charge</th>'
          + '<th style="color:var(--muted);padding:2px 6px;text-align:right">fps</th>'
          + '<th style="color:var(--muted);padding:2px 6px;text-align:right">Δ</th></tr>';
  points.forEach((p, i) => {
    const delta  = i > 0 ? p.mv_fps - points[i - 1].mv_fps : null;
    const dColor = delta === null ? 'var(--muted)'
                 : delta < 15    ? 'var(--safe)'
                 : delta > 30    ? 'var(--caution)'
                 : 'var(--text)';
    const dText  = delta === null ? '—' : (delta >= 0 ? '+' : '') + delta;
    tbl += `<tr>
      <td style="color:var(--text);padding:2px 6px">${p.charge.toFixed(1)} gr</td>
      <td style="color:var(--text);padding:2px 6px;text-align:right">${p.mv_fps}</td>
      <td style="color:${dColor};padding:2px 6px;text-align:right;font-weight:700">${dText}</td>
    </tr>`;
  });
  tbl += '</table>';
  document.getElementById('real-data-table').innerHTML = tbl;

  // ── OCW text ──
  const ocwDiv = document.getElementById('real-ocw-result');
  ocwDiv.innerHTML = ocw.length > 0
    ? '🎯 <strong style="color:var(--safe)">Measured OCW plateau(s):</strong> '
        + ocw.map(z => `<span style="color:var(--text)">${z.start_charge}–${z.end_charge} gr (~${z.mv_avg} fps)</span>`).join(' &nbsp;·&nbsp; ')
    : '<span style="color:var(--muted)">No clear OCW plateau in measured data.</span>';

  // ── Auto-fetch matching simulation sweep for real node analysis ──
  const barrel    = parseFloat(document.getElementById('barrel_length').value) || 24;
  const gaps      = points.slice(1).map((p, i) => Math.round((p.charge - points[i].charge) * 100) / 100);
  const chargeStep = Math.max(0.1, Math.min(1.0, gaps.length ? Math.min(...gaps) : 0.5));

  const bSel = document.getElementById('bullet_select');
  const bOpt = bSel && bSel.options[bSel.selectedIndex];

  const statusEl = document.getElementById('ladder-status');
  statusEl.textContent = '⏳ Simulating…';

  try {
    const res = await fetch('/api/sweep', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        cartridge_id:     document.getElementById('cartridge').value,
        bullet_weight:    document.getElementById('bullet_weight').value,
        powder_id:        document.getElementById('powder').value,
        barrel_length:    barrel,
        coal:             document.getElementById('coal').value             || null,
        rifle_max_oal:    document.getElementById('rifle_max_oal').value    || null,
        temperature_f:    document.getElementById('temperature_f').value    || 70,
        case_capacity_gr: document.getElementById('case_capacity_gr').value || null,
        bullet_type:      (bOpt && bOpt.dataset.type) ? bOpt.dataset.type : 'match',
        charge_start:     points[0].charge,
        charge_end:       points[points.length - 1].charge,
        charge_step:      chargeStep,
      }),
    });
    const sweepData = await res.json();
    if (sweepData.error || !sweepData.results.length) throw new Error(sweepData.error);

    lastSweepData = sweepData;
    // Update ladder range inputs to match
    document.getElementById('sweep-start').value = points[0].charge.toFixed(1);
    document.getElementById('sweep-end').value   = points[points.length - 1].charge.toFixed(1);

    // Back-calculate real barrel time for each point
    const realBTPoints = [];
    points.forEach(rp => {
      const simPt = sweepData.results.reduce((best, sp) =>
        Math.abs(sp.charge - rp.charge) < Math.abs(best.charge - rp.charge) ? sp : best
      );
      if (Math.abs(simPt.charge - rp.charge) > chargeStep * 1.1) return;
      const realBt = Math.round(simPt.bt_ms * (simPt.mv_fps / rp.mv_fps) * 10000) / 10000;
      realBTPoints.push({
        charge: rp.charge, real_fps: rp.mv_fps,
        sim_fps: simPt.mv_fps, sim_bt: simPt.bt_ms, real_bt: realBt,
        ...clientNodeAnalysis(realBt, barrel),
      });
    });

    statusEl.textContent = sweepData.results.length + ' sim points matched';

    // Render full sweep charts, then overlay real BT on the barrel-time chart
    renderSweepCharts(sweepData);
    if (realBTPoints.length > 0) {
      rebuildBTWithRealData(sweepData, realBTPoints);
      renderRealNodeTimeline(realBTPoints, sweepData.nodes_ms);
      renderRealNodeTable(realBTPoints, ocwDiv);
    }
  } catch (e) {
    statusEl.textContent = '';
    ocwDiv.innerHTML += '<br><span style="color:var(--muted);font-size:0.72rem">Could not fetch sim data for node analysis.</span>';
  }
}

/* Rebuild the BT sweep chart adding the real-bt line alongside the sim line */
function rebuildBTWithRealData(sweepData, realBTPoints) {
  const { results, nodes_ms } = sweepData;
  const simLabels = results.map(r => r.charge.toFixed(2));
  const simBTs    = results.map(r => r.bt_ms);

  const datasets = [
    {
      data: simBTs, borderColor: 'rgba(34,197,94,0.5)',
      backgroundColor: 'rgba(34,197,94,0.04)',
      borderWidth: 1.5, pointRadius: 2, fill: true, tension: 0.3,
    },
    {
      data: simLabels.map(lbl => {
        const rp = realBTPoints.find(p => p.charge.toFixed(2) === lbl);
        return rp ? rp.real_bt : null;
      }),
      borderColor: 'rgb(245,158,11)', backgroundColor: 'rgba(245,158,11,0.08)',
      borderWidth: 2, pointRadius: 4, fill: false, tension: 0.2, spanGaps: false,
    },
  ];

  if (nodes_ms) {
    const btMin = Math.min(...simBTs);
    const btMax = Math.max(...simBTs);
    nodes_ms.forEach(n => {
      if (n >= btMin * 0.88 && n <= btMax * 1.12) {
        datasets.push({
          data: simLabels.map(() => n), borderColor: 'rgba(58,134,255,0.55)',
          backgroundColor: 'transparent',
          borderWidth: 1, borderDash: [3, 3], pointRadius: 0, fill: false, tension: 0,
        });
      }
    });
  }

  if (chartSweepBT) chartSweepBT.destroy();
  chartSweepBT = new Chart(
    document.getElementById('chartSweepBT').getContext('2d'),
    { type: 'line', data: { labels: simLabels, datasets }, options: sweepChartOpts('ms') }
  );
}

/* Real barrel-time node timeline (visual bar matching the existing node panel) */
function renderRealNodeTimeline(realBTPoints, nodes_ms) {
  const wrap = document.getElementById('real-node-timeline-wrap');
  if (!wrap) return;
  wrap.style.display = 'block';

  const timeline     = document.getElementById('real-node-timeline');
  const numLabels    = document.getElementById('real-node-num-labels');
  const chargeLabels = document.getElementById('real-node-charge-labels');
  timeline.innerHTML = numLabels.innerHTML = chargeLabels.innerHTML = '';

  const tMin   = nodes_ms[0] * 0.92;
  const tMax   = nodes_ms[nodes_ms.length - 1] * 1.05;
  const tRange = tMax - tMin;
  const pct    = t => Math.max(0, Math.min(100, (t - tMin) / tRange * 100));

  // Node position markers + number labels above
  nodes_ms.forEach((n, i) => {
    const marker = document.createElement('div');
    marker.className  = 'node-marker off';
    marker.style.left = pct(n) + '%';
    marker.title      = `Node ${i + 1}: ${n.toFixed(3)} ms`;
    const line = document.createElement('div');
    line.className = 'node-marker-line';
    marker.appendChild(line);
    timeline.appendChild(marker);

    const nlbl = document.createElement('div');
    nlbl.className    = 'node-label';
    nlbl.style.left   = pct(n) + '%';
    nlbl.textContent  = i + 1;
    numLabels.appendChild(nlbl);
  });

  // One cursor per charge weight, coloured by node proximity
  realBTPoints.forEach(p => {
    const isOn    = p.node_status === 'ON NODE';
    const isClose = p.node_status === 'CLOSE';
    const color   = isOn ? 'var(--safe)' : isClose ? 'var(--caution)' : 'rgba(239,68,68,0.7)';
    const glow    = isOn ? `box-shadow:0 0 6px var(--safe);` : '';

    const cursor = document.createElement('div');
    cursor.style.cssText = `position:absolute;top:-4px;bottom:-4px;`
      + `width:${isOn ? 3 : 2}px;background:${color};border-radius:2px;`
      + `transform:translateX(-50%);z-index:6;${glow}`;
    cursor.style.left = pct(p.real_bt) + '%';
    cursor.title = `${p.charge.toFixed(1)} gr  |  ${p.real_bt.toFixed(3)} ms  |  ${p.node_status}`;
    timeline.appendChild(cursor);

    const clbl = document.createElement('div');
    clbl.style.cssText = `position:absolute;font-size:0.6rem;color:${color};`
      + `transform:translateX(-50%);white-space:nowrap;`
      + `font-weight:${isOn ? '700' : '400'};top:2px;`;
    clbl.style.left   = pct(p.real_bt) + '%';
    clbl.textContent  = p.charge.toFixed(1);
    chargeLabels.appendChild(clbl);
  });
}

/* Apply a real measured load directly to the main node analysis panel */
function applyRealLoad(charge, realBt, realFps, rowEl) {
  // Highlight the selected row
  document.querySelectorAll('.real-bt-row').forEach(r => r.style.outline = 'none');
  if (rowEl) rowEl.style.outline = '1px solid var(--accent2)';

  // Fill inputs
  document.getElementById('charge_weight').value     = charge.toFixed(1);
  document.getElementById('measured_velocity').value = Math.round(realFps);

  // Build node data from real barrel time and push to main panel
  const barrel   = parseFloat(document.getElementById('barrel_length').value) || 24;
  const nodeData = clientNodeAnalysis(realBt, barrel);

  document.getElementById('node-panel').style.display = 'block';

  // Construct a minimal data object for renderNodePanel
  // barrel_time_ms = realBt so the orange "calibrated" cursor shows at the right place
  const fakeData = {
    barrel_time_ms:          realBt,
    nodes_ms:                nodeData.nodes_ms,
    nearest_node:            nodeData.nearest_node,
    node_delta_ms:           nodeData.node_delta_ms,
    node_status:             nodeData.node_status,
    adjusted_barrel_time_ms: realBt,
  };

  // Pass calApplied=true so the panel shows "Measured barrel time" label
  renderNodePanel(fakeData, barrel, false, true);

  // Override the chrono row label to say "Measured"
  const chronoRow = document.getElementById('n-chrono-row');
  if (chronoRow) {
    chronoRow.style.display = '';
    chronoRow.innerHTML = `<span style="color:var(--text)">Measured barrel time:`
      + ` <strong style="color:var(--accent2)">${realBt.toFixed(3)}</strong> ms`
      + ` &nbsp;·&nbsp; ${charge.toFixed(1)} gr @ ${Math.round(realFps)} fps</span>`;
  }
}

/* Node analysis table for each real data point */
function renderRealNodeTable(realBTPoints, ocwDiv) {
  let html = '<div style="margin-top:10px">'
    + '<div style="font-size:0.72rem;font-weight:700;letter-spacing:1px;color:var(--muted);'
    + 'text-transform:uppercase;margin-bottom:4px">Real Barrel Time → Node Analysis'
    + ' <span style="font-weight:400;letter-spacing:0;text-transform:none;color:var(--muted)">'
    + '— click a row to apply it to the main node panel</span></div>'
    + '<table style="width:100%;border-collapse:collapse;font-size:0.73rem">'
    + '<tr>'
    + '<th style="color:var(--muted);padding:2px 6px;text-align:left">Charge</th>'
    + '<th style="color:var(--muted);padding:2px 6px;text-align:right">Real fps</th>'
    + '<th style="color:var(--muted);padding:2px 6px;text-align:right">Real BT</th>'
    + '<th style="color:var(--muted);padding:2px 6px;text-align:left">Node</th>'
    + '<th style="color:var(--muted);padding:2px 6px;text-align:right">Δ ms</th>'
    + '</tr>';

  realBTPoints.forEach((p, idx) => {
    const isOn    = p.node_status === 'ON NODE';
    const isClose = p.node_status === 'CLOSE';
    const col     = isOn ? 'var(--safe)' : isClose ? 'var(--caution)' : 'var(--text)';
    const bg      = isOn ? 'rgba(34,197,94,0.12)' : isClose ? 'rgba(245,158,11,0.10)' : 'transparent';
    const delta   = (p.node_delta_ms >= 0 ? '+' : '') + p.node_delta_ms.toFixed(3);
    html += `<tr class="real-bt-row" style="background:${bg};cursor:pointer"
               onclick="applyRealLoad(${p.charge},${p.real_bt},${p.real_fps},this)"
               title="Click to apply this load to the main node analysis">
      <td style="color:${col};padding:3px 6px;font-weight:${isOn?'700':'400'}">${p.charge.toFixed(1)} gr</td>
      <td style="color:var(--text);padding:3px 6px;text-align:right">${p.real_fps}</td>
      <td style="color:${col};padding:3px 6px;text-align:right;font-weight:${isOn?'700':'400'}">${p.real_bt.toFixed(3)} ms</td>
      <td style="color:${col};padding:3px 6px">${isOn ? '✓ ' : ''}Node ${p.nearest_node}</td>
      <td style="color:${col};padding:3px 6px;text-align:right">${delta}</td>
    </tr>`;
  });

  html += '</table>'
    + '<div style="margin-top:4px;font-size:0.7rem;color:var(--muted)">'
    + 'Real BT = Sim BT × (Sim fps ÷ Real fps).  '
    + 'Green = on node (±0.025 ms) · Yellow = close (±0.060 ms)</div>'
    + '</div>';

  ocwDiv.innerHTML += html;
}

function autoFillSweepRange() {
  const cw = parseFloat(document.getElementById('charge_weight').value) || 42.0;
  document.getElementById('sweep-start').value = Math.max(1, +(cw - 4.0).toFixed(1));
  document.getElementById('sweep-end').value   = +(cw + 2.0).toFixed(1);
}

let lastSweepData = null;

async function runLadder() {
  const statusEl = document.getElementById('ladder-status');
  statusEl.textContent = '⏳ Computing…';

  const bSel    = document.getElementById('bullet_select');
  const bOpt    = bSel && bSel.options[bSel.selectedIndex];
  const btypeVal = (bOpt && bOpt.dataset.type) ? bOpt.dataset.type : 'match';

  const payload = {
    cartridge_id:     document.getElementById('cartridge').value,
    bullet_weight:    document.getElementById('bullet_weight').value,
    powder_id:        document.getElementById('powder').value,
    barrel_length:    document.getElementById('barrel_length').value,
    coal:             document.getElementById('coal').value             || null,
    rifle_max_oal:    document.getElementById('rifle_max_oal').value    || null,
    temperature_f:    document.getElementById('temperature_f').value    || 70,
    case_capacity_gr: document.getElementById('case_capacity_gr').value || null,
    bullet_type:      btypeVal,
    charge_start:     parseFloat(document.getElementById('sweep-start').value),
    charge_end:       parseFloat(document.getElementById('sweep-end').value),
    charge_step:      parseFloat(document.getElementById('sweep-step').value),
  };

  try {
    const res  = await fetch('/api/sweep', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(payload),
    });
    const data = await res.json();
    if (data.error) { statusEl.textContent = '⚠ ' + data.error; return; }
    statusEl.textContent = data.results.length + ' points';
    renderSweepCharts(data);
  } catch (e) {
    statusEl.textContent = 'Network error';
  }
}

function renderSweepCharts(data) {
  const { results, ocw_zones, saami_max_psi, nodes_ms } = data;
  const labels  = results.map(r => r.charge.toFixed(2));
  const mvs     = results.map(r => r.mv_fps);
  const psis    = results.map(r => r.max_psi);
  const bts     = results.map(r => r.bt_ms);

  lastSweepData = data;
  document.getElementById('ladder-charts').style.display = 'block';

  const sweepOpts = sweepChartOpts;

  // ── 1. MV chart — main line + OCW zone overlay ──
  const mvDatasets = [{
    data: mvs, borderColor: 'rgb(58,134,255)',
    backgroundColor: 'rgba(58,134,255,0.08)',
    borderWidth: 2, pointRadius: 3, fill: true, tension: 0.3,
  }];
  ocw_zones.forEach(z => {
    const iStart = results.findIndex(r => r.charge >= z.start_charge);
    const iEnd   = results.findIndex(r => r.charge >  z.end_charge) - 1;
    const end    = iEnd < 0 ? results.length - 1 : iEnd;
    mvDatasets.push({
      data: results.map((r, i) => (i >= iStart && i <= end) ? r.mv_fps : null),
      borderColor: 'rgba(34,197,94,0.9)', backgroundColor: 'rgba(34,197,94,0.18)',
      borderWidth: 3, pointRadius: 0, fill: true, tension: 0.3, spanGaps: false,
    });
  });

  if (chartSweepMV) chartSweepMV.destroy();
  chartSweepMV = new Chart(document.getElementById('chartSweepMV').getContext('2d'), {
    type: 'line', data: { labels, datasets: mvDatasets }, options: sweepOpts('fps'),
  });

  // ── 2. Pressure chart — line + threshold dashes + SAAMI line ──
  const psiDatasets = [{
    data: psis, borderColor: 'rgb(232,93,4)',
    backgroundColor: 'rgba(232,93,4,0.08)',
    borderWidth: 2, pointRadius: 3, fill: true, tension: 0.3,
  }];
  const thresholds = [
    { psi: 65000, color: 'rgba(245,158,11,0.75)' },
    { psi: 68000, color: 'rgba(249,115,22,0.75)' },
    { psi: 72000, color: 'rgba(239,68,68,0.75)'  },
  ];
  thresholds.forEach(t => {
    psiDatasets.push({
      data: labels.map(() => t.psi), borderColor: t.color, backgroundColor: 'transparent',
      borderWidth: 1.5, borderDash: [4, 4], pointRadius: 0, fill: false, tension: 0,
    });
  });
  if (saami_max_psi) {
    psiDatasets.push({
      data: labels.map(() => saami_max_psi), borderColor: 'rgba(239,68,68,0.9)',
      backgroundColor: 'transparent',
      borderWidth: 2, borderDash: [8, 4], pointRadius: 0, fill: false, tension: 0,
    });
  }

  if (chartSweepPsi) chartSweepPsi.destroy();
  chartSweepPsi = new Chart(document.getElementById('chartSweepPsi').getContext('2d'), {
    type: 'line', data: { labels, datasets: psiDatasets }, options: sweepOpts('PSI'),
  });

  // ── 3. Barrel time chart — line + node dashes ──
  const btDatasets = [{
    data: bts, borderColor: 'rgb(34,197,94)',
    backgroundColor: 'rgba(34,197,94,0.08)',
    borderWidth: 2, pointRadius: 3, fill: true, tension: 0.3,
  }];
  if (nodes_ms) {
    const btMin = Math.min(...bts);
    const btMax = Math.max(...bts);
    nodes_ms.forEach((n, i) => {
      if (n >= btMin * 0.90 && n <= btMax * 1.10) {
        btDatasets.push({
          data: labels.map(() => n), borderColor: 'rgba(58,134,255,0.55)',
          backgroundColor: 'transparent',
          borderWidth: 1, borderDash: [3, 3], pointRadius: 0, fill: false, tension: 0,
        });
      }
    });
  }

  if (chartSweepBT) chartSweepBT.destroy();
  chartSweepBT = new Chart(document.getElementById('chartSweepBT').getContext('2d'), {
    type: 'line', data: { labels, datasets: btDatasets }, options: sweepOpts('ms'),
  });

  // ── OCW summary text ──
  const ocwDiv = document.getElementById('ladder-ocw');
  if (ocw_zones.length > 0) {
    ocwDiv.innerHTML = '🎯 <strong style="color:var(--safe)">OCW plateau(s) detected:</strong> ' +
      ocw_zones.map(z =>
        `<span style="color:var(--text)">${z.start_charge}–${z.end_charge} gr  (~${z.mv_avg} fps)</span>`
      ).join(' &nbsp;·&nbsp; ');
  } else {
    ocwDiv.innerHTML = '<span style="color:var(--muted)">No clear OCW plateau in this range — try a wider sweep or finer step.</span>';
  }
}

/* ── Init ────────────────────────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  renderSavedList();
  onCartridgeChange();
  updateJumpDisplay();
  updateCalDisplay();
  autoFillSweepRange();

  // Inputs that trigger auto-simulation on change
  const autoSimInputs = [
    'charge_weight', 'bullet_weight', 'barrel_length',
    'coal', 'rifle_max_oal', 'case_capacity_gr',
    'twist_rate_in', 'velocity_sd',
  ];
  autoSimInputs.forEach(id => {
    document.getElementById(id).addEventListener('input', () => scheduleAutoSim());
  });

  document.getElementById('powder').addEventListener('change', onPowderChange);
  document.getElementById('analysis_range_m').addEventListener('change', () => scheduleAutoSim());

  // Temperature: sync °F ↔ °C then auto-sim
  document.getElementById('temperature_f').addEventListener('input', onTempFChange);
  document.getElementById('temperature_c').addEventListener('input', onTempCChange);
  onTempFChange();
});

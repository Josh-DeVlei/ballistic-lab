/* ── State ────────────────────────────────────────────────────────────────── */
let chartP = null;
let chartV = null;
let allBullets   = [];
let lastSimResult = null;

/* ── Auth & server sync ──────────────────────────────────────────────────── */
let currentUser = null;   // null = not logged in; { email } = logged in
let _authMode   = 'login';
let _syncTimer  = null;

function _updateAuthUI() {
  const loginBtn  = document.getElementById('auth-login-btn');
  const logoutBtn = document.getElementById('auth-logout-btn');
  const emailLbl  = document.getElementById('auth-email-lbl');
  if (currentUser) {
    loginBtn?.classList.add('d-none');
    logoutBtn?.classList.remove('d-none');
    if (emailLbl) { emailLbl.textContent = currentUser.email; emailLbl.classList.remove('d-none'); }
  } else {
    loginBtn?.classList.remove('d-none');
    logoutBtn?.classList.add('d-none');
    emailLbl?.classList.add('d-none');
  }
}

function _setSyncLabel(msg) {
  const el = document.getElementById('auth-sync-lbl');
  if (el) el.textContent = msg;
}

async function checkAuth() {
  try {
    const r = await fetch('/api/auth/me');
    const d = await r.json();
    if (d.logged_in) {
      currentUser = { email: d.email };
      _updateAuthUI();
      await pullFromServer();
    }
  } catch (_) {}
}

async function pullFromServer() {
  try {
    const r = await fetch('/api/user/data');
    if (!r.ok) return;
    const d = await r.json();
    // Named saves — apply immediately
    if (d.saves && d.saves.length > 0) {
      localStorage.setItem(SAVES_KEY, JSON.stringify(d.saves));
      renderSavedList();
    }
    // Node cal rows — apply immediately
    if (d.node_cal_rows && d.node_cal_rows.length > 0) {
      nodeCalRows = d.node_cal_rows;
      nodeCalSave();
      nodeCalRender();
    }
    // Last state — persist to localStorage so next load restores all inputs too
    if (d.last_state && Object.keys(d.last_state).length > 0) {
      const merged = { ...d.last_state, nodeCalRows: d.node_cal_rows || nodeCalRows };
      localStorage.setItem(LAST_STATE_KEY, JSON.stringify(merged));
    }
    _setSyncLabel('✓ synced');
  } catch (_) {}
}

function syncToServer() {
  if (!currentUser) return;
  clearTimeout(_syncTimer);
  _syncTimer = setTimeout(async () => {
    _setSyncLabel('syncing…');
    try {
      const raw = localStorage.getItem(LAST_STATE_KEY);
      await fetch('/api/user/data', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          saves:         getSaves(),
          last_state:    raw ? JSON.parse(raw) : {},
          node_cal_rows: [...nodeCalRows],
        }),
      });
      _setSyncLabel('✓ saved');
    } catch (_) {
      _setSyncLabel('⚠ offline');
    }
  }, 800);   // debounce — coalesce rapid saves into one request
}

function authTab(mode) {
  _authMode = mode;
  const login = mode === 'login';
  document.getElementById('auth-tab-login').className =
    `btn btn-sm ${login ? 'btn-warning' : 'btn-outline-warning'}`;
  document.getElementById('auth-tab-reg').className =
    `btn btn-sm ${login ? 'btn-outline-warning' : 'btn-warning'}`;
  document.getElementById('auth-pw2-in').classList.toggle('d-none', login);
  document.getElementById('auth-pw2-lbl').classList.toggle('d-none', login);
  document.getElementById('auth-submit-btn').textContent = login ? 'Sign In' : 'Create Account';
  document.getElementById('auth-error').classList.add('d-none');
  document.getElementById('auth-desc-login').classList.toggle('d-none', !login);
  document.getElementById('auth-desc-reg').classList.toggle('d-none', login);
}

async function authSubmit() {
  const email = (document.getElementById('auth-email-in')?.value || '').trim();
  const pw    =  document.getElementById('auth-pw-in')?.value  || '';
  const pw2   =  document.getElementById('auth-pw2-in')?.value || '';
  const errEl =  document.getElementById('auth-error');
  errEl.classList.add('d-none');

  if (_authMode === 'register' && pw !== pw2) {
    errEl.textContent = 'Passwords do not match.';
    errEl.classList.remove('d-none');
    return;
  }

  const url = _authMode === 'login' ? '/api/auth/login' : '/api/auth/register';
  try {
    const r = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password: pw }),
    });
    const d = await r.json();
    if (!r.ok) {
      errEl.textContent = d.error || 'Error';
      errEl.classList.remove('d-none');
      return;
    }
    currentUser = { email: d.email };
    _updateAuthUI();
    bootstrap.Modal.getInstance(document.getElementById('authModal'))?.hide();
    // On register: push local data up first, then confirm
    // On login: pull server data down (server wins)
    if (_authMode === 'register') {
      await syncToServer();  // upload whatever is in localStorage
    } else {
      await pullFromServer(); // download saved data from server
    }
  } catch (e) {
    errEl.textContent = 'Network error — check connection.';
    errEl.classList.remove('d-none');
  }
}

async function doLogout() {
  try { await fetch('/api/auth/logout', { method: 'POST' }); } catch (_) {}
  currentUser = null;
  _updateAuthUI();
  _setSyncLabel('');
}

/* ── Auto-simulate on any input change (debounced) ────────────────────────── */
let _autoSimTimer = null;
function scheduleAutoSim(delay = 450) {
  clearTimeout(_autoSimTimer);
  _autoSimTimer = setTimeout(runSimulation, delay);
}

/* ── Temperature helper ───────────────────────────────────────────────────── */
function getTempF() {
  const el = document.getElementById('temperature_c');
  const c  = el ? parseFloat(el.value) : 20;
  return isNaN(c) ? 70 : c * 9 / 5 + 32;
}

function getDA() {
  const el = document.getElementById('da-display');
  if (!el) return 0;
  return parseFloat(el.textContent) || 0;
}

function _calcAndSetDA() {
  // Updates the DA display label only — does NOT trigger a simulation.
  const elev_m  = parseFloat(document.getElementById('elevation_m')?.value)    || 0;
  const temp_c  = parseFloat(document.getElementById('temperature_c')?.value)  || 20;
  const elev_ft = elev_m * 3.28084;
  const isa_c   = 15 - 1.98 * (elev_ft / 1000);
  const da_ft   = Math.round(elev_ft + 120 * (temp_c - isa_c));
  const el = document.getElementById('da-display');
  if (el) el.textContent = da_ft.toLocaleString() + ' ft';
}

function updateDensityAltitude() {
  _calcAndSetDA();
  runSimulation();
}

/* ── Calibration state (persists via localStorage) ────────────────────────── */
let kCal        = parseFloat(localStorage.getItem('kCal') || '1.0');
let kCalBasisMv = parseFloat(localStorage.getItem('kCalBasisMv') || '0');
let kCalTempF   = parseFloat(localStorage.getItem('kCalTempF') || '70');

/* ── Ladder test (env calibration) ──────────────────────────────────────── */
let ladderRows = JSON.parse(localStorage.getItem('ladderRows') || '[]');
let envCal = JSON.parse(localStorage.getItem('envCal') || 'null');

function ladderSave() {
  localStorage.setItem('ladderRows', JSON.stringify(ladderRows));
}

function ladderRender() {
  const tbody = document.getElementById('ladder-tbody');
  if (!tbody) return;
  tbody.innerHTML = '';
  ladderRows.forEach((r, i) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><input type="number" value="${r.temp_c}" step="1"
          style="width:52px;background:var(--bg3);border:1px solid var(--border);color:var(--text);border-radius:4px;padding:2px 4px"
          onchange="ladderRows[${i}].temp_c=parseFloat(this.value)||0; ladderSave()"></td>
      <td><input type="number" value="${r.da_ft}" step="100"
          style="width:60px;background:var(--bg3);border:1px solid var(--border);color:var(--text);border-radius:4px;padding:2px 4px"
          onchange="ladderRows[${i}].da_ft=parseFloat(this.value)||0; ladderSave()"></td>
      <td><input type="number" value="${r.fps}" step="1"
          style="width:60px;background:var(--bg3);border:1px solid var(--border);color:var(--text);border-radius:4px;padding:2px 4px"
          onchange="ladderRows[${i}].fps=parseFloat(this.value)||0; ladderSave()"></td>
      <td><button class="btn btn-sm btn-delete-load" onclick="ladderRemoveRow(${i})">&#x2715;</button></td>`;
    tbody.appendChild(tr);
  });
}

function ladderAddRow() {
  const temp_c = parseFloat(document.getElementById('temperature_c')?.value) || 20;
  const da_ft  = getDA();
  ladderRows.push({ temp_c, da_ft, fps: 0 });
  ladderSave();
  ladderRender();
}

function ladderRemoveRow(i) {
  ladderRows.splice(i, 1);
  ladderSave();
  ladderRender();
}

/* ── Node calibration table ───────────────────────────────────────────────── */
let nodeCalRows = JSON.parse(localStorage.getItem('nodeCalRows') || '[]');

function nodeCalSave() {
  localStorage.setItem('nodeCalRows', JSON.stringify(nodeCalRows));
  // Also flush to the full last-state key so server restarts never lose this
  try {
    const raw = localStorage.getItem(LAST_STATE_KEY);
    if (raw) {
      const s = JSON.parse(raw);
      s.nodeCalRows = [...nodeCalRows];
      localStorage.setItem(LAST_STATE_KEY, JSON.stringify(s));
    }
  } catch (_) {}
}

const _nodeInput = (val, step, w, i, field) =>
  `<input type="number" value="${val ?? ''}" step="${step}" placeholder="—"
    style="width:${w}px;background:var(--bg3);border:1px solid var(--border);color:var(--text);border-radius:4px;padding:2px 4px"
    onchange="nodeCalRows[${i}]['${field}']=this.value===''?null:parseFloat(this.value); nodeCalSave()">`;

function nodeCalRender() {
  const tbody = document.getElementById('node-cal-tbody');
  if (!tbody) return;
  tbody.innerHTML = '';
  nodeCalRows.forEach((r, i) => {
    const tr = document.createElement('tr');
    tr.innerHTML =
      `<td>${_nodeInput(r.charge, 0.1,  62, i, 'charge')}</td>` +
      `<td>${_nodeInput(r.fps,    1,    68, i, 'fps')}</td>` +
      `<td>${_nodeInput(r.group,  0.5,  60, i, 'group')}</td>` +
      `<td>${_nodeInput(r.coal,   0.001,68, i, 'coal')}</td>` +
      `<td><button class="btn btn-sm btn-delete-load" onclick="nodeCalRemoveRow(${i})">&#x2715;</button></td>`;
    tbody.appendChild(tr);
  });
}

function nodeCalAddRow() {
  const coal = parseFloat(document.getElementById('coal')?.value) || null;
  nodeCalRows.push({ charge: null, fps: null, group: null, coal });
  nodeCalSave();
  nodeCalRender();
}

function nodeCalRemoveRow(i) {
  nodeCalRows.splice(i, 1);
  nodeCalSave();
  nodeCalRender();
}

async function runEnvCalibration() {
  if (ladderRows.length < 2) {
    alert('Need at least 2 data points for calibration.');
    return;
  }
  const valid = ladderRows.filter(r => r.fps > 0);
  if (valid.length < 2) {
    alert('Need at least 2 rows with FPS > 0.');
    return;
  }
  const res  = await fetch('/api/env_calibrate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ data: valid }),
  });
  const data = await res.json();
  if (data.error) { alert(data.error); return; }
  envCal = data;
  localStorage.setItem('envCal', JSON.stringify(envCal));
  showEnvCal();
}

function showEnvCal() {
  if (!envCal) return;
  const box  = document.getElementById('env-cal-result');
  const det  = document.getElementById('env-cal-detail');
  if (!box || !det) return;
  const sign = v => v >= 0 ? '+' : '';
  det.innerHTML = `
    <div>Ref: <strong>${envCal.mv_ref_fps} fps</strong> @ ${envCal.t_ref_c}\xb0C / ${Math.round(envCal.da_ref_ft).toLocaleString()} ft DA</div>
    <div>Temp sensitivity: <strong style="color:var(--accent)">${sign(envCal.alpha_fps_per_c)}${envCal.alpha_fps_per_c} fps/\xb0C</strong></div>
    <div>DA sensitivity: <strong style="color:var(--accent)">${sign(envCal.beta_fps_per_1000ft)}${envCal.beta_fps_per_1000ft} fps/1000ft DA</strong></div>
    <div>Fit quality (R\xb2): <strong>${envCal.r_squared}</strong>  (${envCal.n_points} pts)</div>`;
  box.classList.remove('d-none');
}

function clearEnvCal() {
  envCal = null;
  localStorage.removeItem('envCal');
  const box = document.getElementById('env-cal-result');
  if (box) box.classList.add('d-none');
}

/* ── Client-side node analysis (mirrors Python logic) ─────────────────────── */
const NODE_T1_COEFF   = 0.034022;
const NODE_MULTIPLIERS = [1.0, 1.0968, 1.2523, 1.3499, 1.5046, 1.6031, 1.7568, 1.8562, 2.0090, 2.1093];
const NODE_TOL_MS     = 0.025;

function clientNodeAnalysis(btMs, barrelIn) {
  const calFactor = (getNodeCal()?.factor) || 1.0;
  const t1    = NODE_T1_COEFF * barrelIn * calFactor;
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
      min:   0,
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

function lockNodeFromGroup() {
  if (!lastSimResult) { alert('Run a simulation first, then enter your measured group size.'); return; }
  const groupMm = parseFloat(document.getElementById('measured_group_mm').value);
  if (!groupMm || groupMm < 1) { alert('Enter a valid group size in mm.'); return; }

  const barrelIn  = parseFloat(document.getElementById('barrel_length').value) || 24;
  const charge    = parseFloat(document.getElementById('charge_weight').value)  || null;

  // Use kCal-adjusted barrel time if velocity is already calibrated
  const { bt: simBt } = adjustedBarrelTime(lastSimResult.barrel_time_ms, lastSimResult.muzzle_velocity_fps);

  // Find nearest default node
  const nodeTimes = NODE_MULTIPLIERS.map(m => NODE_T1_COEFF * m * barrelIn);
  const deltas    = nodeTimes.map(n => Math.abs(simBt - n));
  const nearIdx   = deltas.indexOf(Math.min(...deltas));

  // Back-calculate T₁ so this barrel time lands exactly on that node
  const t1Cal     = simBt / (NODE_MULTIPLIERS[nearIdx] * barrelIn);
  const calFactor = t1Cal / NODE_T1_COEFF;

  setNodeCal({
    factor:          calFactor,
    barrel_in:       barrelIn,
    t1_default:      NODE_T1_COEFF,
    t1_calibrated:   t1Cal,
    plateau_count:   1,
    source:          'group',
    identified_node: nearIdx + 1,
    node_charge:     charge,
    node_group_mm:   groupMm,
  });

  renderNodeCalBadge();
  updateNodeGroupBadge();
  scheduleAutoSim(0);
}

function updateNodeGroupBadge() {
  const badge    = document.getElementById('node-group-badge');
  const resetBtn = document.getElementById('node-group-reset-btn');
  if (!badge) return;
  const cal = getNodeCal();
  if (cal) {
    const pct = ((cal.factor - 1) * 100).toFixed(2);
    const dir = cal.factor >= 1 ? '+' : '';
    const src = cal.source === 'combined' ? 'combined'
              : cal.source === 'group'    ? `${cal.node_group_mm} mm`
              : 'speed';
    badge.textContent = `Node cal ×${cal.factor.toFixed(3)}  (${src})  ${dir}${pct}%`;
    badge.className   = 'cal-badge active';
    if (resetBtn) resetBtn.style.display = '';
  } else {
    badge.textContent = 'Node not calibrated';
    badge.className   = 'cal-badge';
    if (resetBtn) resetBtn.style.display = 'none';
  }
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
    const kCalTempC = Math.round((kCalTempF - 32) * 5 / 9);
  badge.textContent = `Cal ×${kCal.toFixed(3)}  (${Math.round(kCalBasisMv)} fps @ ${kCalTempC}°C)  ${pct}`;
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
    o.dataset.wt       = b.wt;
    o.dataset.bcG1     = b.bc_g1;
    o.dataset.bcG7     = b.bc_g7;
    o.dataset.type     = b.type;
    o.dataset.ogive    = b.ogive        || 'tangent';
    o.dataset.jumpSens = b.jump_sensitivity || 'medium';
    bSel.appendChild(o);
  });
}

let lastBulletOgive    = 'tangent';
let lastBulletJumpSens = 'medium';

function onBulletSelect() {
  const bSel = document.getElementById('bullet_select');
  const opt  = bSel.options[bSel.selectedIndex];
  if (!opt || !opt.value) { hideBCRow(); return; }
  document.getElementById('bullet_weight').value = opt.dataset.wt;

  lastBulletOgive    = opt.dataset.ogive    || 'tangent';
  lastBulletJumpSens = opt.dataset.jumpSens || 'medium';

  const badge = document.getElementById('bc-type-badge');
  badge.textContent = opt.dataset.type.toUpperCase();
  badge.className   = 'bc-chip type-' + opt.dataset.type;
  document.getElementById('bc-g1').textContent = opt.dataset.bcG1;
  document.getElementById('bc-g7').textContent = opt.dataset.bcG7;

  // Ogive badge
  const ogiveBadge = document.getElementById('bc-ogive-badge');
  if (ogiveBadge) {
    const labels = { tangent: 'TANGENT', secant: 'SECANT', hybrid: 'HYBRID' };
    const cls    = { tangent: 'ogive-tangent', secant: 'ogive-secant', hybrid: 'ogive-hybrid' };
    ogiveBadge.textContent = labels[lastBulletOgive] || lastBulletOgive.toUpperCase();
    ogiveBadge.className   = 'bc-chip ' + (cls[lastBulletOgive] || '');
  }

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
    coal:                document.getElementById('coal').value             || null,
    rifle_max_oal:       document.getElementById('rifle_max_oal').value    || null,
    temperature_f:       getTempF(),
    density_altitude_ft: getDA(),
    case_capacity_gr:    document.getElementById('case_capacity_gr').value || null,
    twist_rate_in:       document.getElementById('twist_rate_in').value    || null,
    velocity_sd:         document.getElementById('velocity_sd').value      || null,
    analysis_range_m:    document.getElementById('analysis_range_m').value || 100,
    bc_g7:               bcG7Val,
    bullet_type:         btypeVal,
    node_cal_factor:     (getNodeCal()?.factor) || 1.0,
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
    autosaveLast();   // persist current inputs so they survive page reload
  } catch (e) {
    console.error('[simulate] fetch error:', e);
    errBox.textContent = 'Network error: ' + e.message;
    errBox.classList.remove('d-none');
  } finally {
    btn.textContent = '▶  SIMULATE';
    btn.disabled    = false;
  }
}

/* ── Per-charge barrel time adjustment ───────────────────────────────────── */
// Returns { bt, source } where source is 'ladder', 'kcal', or 'sim'
function adjustedBarrelTime(simBt, simFps) {
  const cal = getNodeCal();
  const chargeGr = parseFloat(document.getElementById('charge_weight').value);

  // Priority 1: per-charge real velocity from stored ladder
  if (cal?.ladder && !isNaN(chargeGr)) {
    const closest = cal.ladder.reduce((best, pt) =>
      Math.abs(pt.charge - chargeGr) < Math.abs(best.charge - chargeGr) ? pt : best
    );
    if (Math.abs(closest.charge - chargeGr) <= 0.3) {
      return { bt: simBt * (simFps / closest.real_fps), source: 'ladder' };
    }
  }

  // Priority 2: global kCal
  if (kCal !== 1.0 && kCalBasisMv > 0) {
    return { bt: simBt / kCal, source: 'kcal' };
  }

  return { bt: simBt, source: 'sim' };
}

/* ── Update results display ───────────────────────────────────────────────── */
function updateResults(d) {
  lastSimResult = d;

  // Env-calibrated MV overlay
  if (envCal) {
    const t_c = parseFloat(document.getElementById('temperature_c')?.value) || 20;
    const da  = getDA();
    const dT  = t_c - envCal.t_ref_c;
    const dDA = da  - envCal.da_ref_ft;
    const mv_env = envCal.mv_ref_fps + envCal.alpha_fps_per_c * dT + (envCal.beta_fps_per_1000ft / 1000) * dDA;
    const envEl = document.getElementById('env-mv-display');
    if (envEl) envEl.textContent = `Env-cal: ${Math.round(mv_env)} fps`;
  } else {
    const envEl = document.getElementById('env-mv-display');
    if (envEl) envEl.textContent = '';
  }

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
  document.getElementById('s-sim-mv').textContent = d.muzzle_velocity_fps.toFixed(1);

  // Charts
  chartP = buildChart('chartPressure', d.chart_position, d.chart_pressure,
    'rgb(232,93,4)', 'Pressure (PSI)', chartP);
  chartV = buildChart('chartVelocity', d.chart_position, d.chart_velocity,
    'rgb(58,134,255)', 'Velocity (fps)', chartV);

  // Precision diagnostics panel
  renderPrecisionPanel(d);

  // Node analysis — use per-charge real velocity (ladder) > kCal > raw sim
  const brl = parseFloat(document.getElementById('barrel_length').value);
  const { bt: calBtMs, source: btSource } = adjustedBarrelTime(d.barrel_time_ms, d.muzzle_velocity_fps);
  const btAdjusted = btSource !== 'sim';
  const nodeData = btAdjusted
    ? { ...d, ...clientNodeAnalysis(calBtMs, brl), barrel_time_ms: calBtMs, _calApplied: true }
    : d;
  renderNodePanel(nodeData, brl, false, btAdjusted);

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

  // T₁ calibration badge
  const nodeCal = getNodeCal();

  const t1El = document.getElementById('n-t1-display');
  if (t1El) {
    if (nodeCal) {
      const pct = ((nodeCal.factor - 1) * 100).toFixed(1);
      const dir = nodeCal.factor >= 1 ? '+' : '';
      t1El.innerHTML = `<strong style="color:var(--accent2)">${nodeCal.t1_calibrated?.toFixed(6)}</strong> ms/in`
        + ` <span style="color:var(--muted)">(${dir}${pct}% vs default ${nodeCal.t1_default?.toFixed(6)})</span>`;
    } else {
      t1El.innerHTML = `<span style="color:var(--muted)">${(0.034022).toFixed(6)} ms/in (default)</span>`;
    }
  }
  const calBadge = document.getElementById('node-cal-active-badge');
  if (calBadge) {
    if (nodeCal) {
      const pct = ((nodeCal.factor - 1) * 100).toFixed(1);
      const dir = nodeCal.factor >= 1 ? '+' : '';
      calBadge.style.display = '';
      calBadge.title = `T₁ = ${nodeCal.t1_calibrated?.toFixed(6)} ms/in  (${dir}${pct}% from default)`;
    } else {
      calBadge.style.display = 'none';
    }
  }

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

  // ── Predicted vertical group size ──────────────────────────────────────
  // ES vertical (from velocity SD) × node proximity factor.
  // ON NODE: bullet exits at consistent muzzle angle → tighter vertical.
  // OFF NODE: charge variation drives muzzle through different angles at exit.
  const groupRow  = document.getElementById('prec-group-row');
  const esVmm     = lastSimResult?.prec_es_vertical_mm;
  const rangeM    = lastSimResult?.prec_range_m;
  if (esVmm && rangeM && esVmm > 0) {
    const absDelta = Math.abs(delta);  // node_delta_ms (already in scope)
    let nodeFactor, nodeLabel;
    if (absDelta <= 0.025) {
      nodeFactor = 0.75;
      nodeLabel  = '· ×0.75 on node';
    } else if (absDelta <= 0.060) {
      nodeFactor = 0.75 + (absDelta - 0.025) / 0.035 * 0.35;  // 0.75 → 1.10
      nodeLabel  = `· ×${nodeFactor.toFixed(2)} close to node`;
    } else {
      nodeFactor = Math.min(1.10 + (absDelta - 0.060) / 0.10 * 0.50, 1.60);  // 1.10 → 1.60
      nodeLabel  = `· ×${nodeFactor.toFixed(2)} off node`;
    }
    const groupMm  = esVmm * nodeFactor;
    const groupMoa = groupMm / (rangeM * 0.29089);
    document.getElementById('prec-group-mm').textContent    = groupMm.toFixed(1);
    document.getElementById('prec-group-moa').textContent   = groupMoa.toFixed(2);
    document.getElementById('prec-group-range').textContent = rangeM + ' m';
    document.getElementById('prec-node-factor').textContent = nodeLabel;
    groupRow.style.display = '';
  } else {
    groupRow.style.display = 'none';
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

  // Jump to lands — thresholds vary by bullet ogive type
  const jumpRow = document.getElementById('prec-jump-row');
  if (d.jump_thou !== null && d.jump_thou !== undefined && d.jump_thou > 0) {
    const thou = d.jump_thou;
    const mm   = (thou * 0.0254).toFixed(2);
    document.getElementById('prec-jump-thou').textContent = thou.toFixed(1);
    document.getElementById('prec-jump-mm').textContent   = mm;

    // Ogive-specific thresholds (thou)
    const thresholds = {
      //          [touching, close,  moderate]
      hybrid:     [40,       80,     120],   // very forgiving — tolerates large jumps
      tangent:    [20,       40,     65],    // moderate sensitivity
      secant:     lastBulletJumpSens === 'high'
                    ? [12, 25, 40]           // VLD — very sensitive, needs to be near lands
                    : [18, 35, 55],          // standard secant hunting/match
    };
    const t = thresholds[lastBulletOgive] || thresholds.tangent;

    let badgeText, badgeClass, note;
    if (thou <= 0) {
      badgeText = 'JAMMED';    badgeClass = 'off-node';
      note = '· into the lands — pressure spike risk on extraction';
    } else if (thou <= t[0]) {
      badgeText = 'IDEAL';     badgeClass = 'on-node';
      note = `· ${lastBulletOgive} ogive sweet spot — consistent engraving`;
    } else if (thou <= t[1]) {
      badgeText = 'GOOD';      badgeClass = 'on-node';
      note = `· acceptable for ${lastBulletOgive} ogive — test seating depth`;
    } else if (thou <= t[2]) {
      badgeText = 'MODERATE';  badgeClass = 'close';
      note = lastBulletOgive === 'hybrid'
        ? '· hybrid ogive handles this well — minor accuracy penalty'
        : `· ${lastBulletOgive} ogive may show group degradation here`;
    } else {
      badgeText = 'LONG JUMP'; badgeClass = 'off-node';
      note = lastBulletJumpSens === 'low'
        ? `· large jump but ${lastBulletOgive} ogive is forgiving — still worth testing`
        : '· bullet can tip/yaw before engaging rifling — groups likely open up';
    }

    document.getElementById('prec-jump-badge').textContent = badgeText;
    document.getElementById('prec-jump-badge').className   = 'node-badge ' + badgeClass;
    document.getElementById('prec-jump-note').textContent  = note;
    jumpRow.style.display = '';
  } else {
    jumpRow.style.display = 'none';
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
        node_cal_factor:    (getNodeCal()?.factor) || 1.0,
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
const SAVES_KEY      = 'blSavedLoads';
const LAST_STATE_KEY = 'blLastState';   // autosaved after every simulation

function autosaveLast() {
  const state = {
    cartridge_id:     document.getElementById('cartridge').value,
    bullet_mfg:       document.getElementById('bullet_mfg')?.value      || '',
    bullet_series:    document.getElementById('bullet_series')?.value   || '',
    bullet_id:        document.getElementById('bullet_select')?.value   || '',
    bullet_weight:    document.getElementById('bullet_weight').value,
    powder_id:        document.getElementById('powder').value,
    charge_weight:    document.getElementById('charge_weight').value,
    barrel_length:    document.getElementById('barrel_length').value,
    twist_rate_in:    document.getElementById('twist_rate_in').value    || null,
    coal:             document.getElementById('coal').value,
    rifle_max_oal:    document.getElementById('rifle_max_oal').value    || null,
    case_capacity_gr: document.getElementById('case_capacity_gr').value || null,
    velocity_sd:      document.getElementById('velocity_sd').value      || null,
    analysis_range_m: document.getElementById('analysis_range_m').value || 100,
    temperature_c:    document.getElementById('temperature_c')?.value   || '20',
    elevation_m:      document.getElementById('elevation_m')?.value     || '0',
    nodeCal:          getNodeCal(),
    nodeCalRows:      [...nodeCalRows],
    kCal:             kCal,
    kCalBasisMv:      kCalBasisMv,
    kCalTempF:        kCalTempF,
  };
  localStorage.setItem(LAST_STATE_KEY, JSON.stringify(state));
  syncToServer();   // no-op when not logged in; debounced so rapid saves coalesce
}

async function restoreLastState() {
  const raw = localStorage.getItem(LAST_STATE_KEY);
  if (!raw) { onCartridgeChange(); return; }
  let s;
  try { s = JSON.parse(raw); } catch { onCartridgeChange(); return; }

  // Temperature / elevation first (no async, just update the display label)
  const tempEl = document.getElementById('temperature_c');
  const elevEl = document.getElementById('elevation_m');
  if (tempEl && s.temperature_c) tempEl.value = s.temperature_c;
  if (elevEl && s.elevation_m)   elevEl.value = s.elevation_m;
  _calcAndSetDA();

  // Cartridge (triggers async bullet-list fetch)
  const cartEl = document.getElementById('cartridge');
  if (s.cartridge_id && cartEl) cartEl.value = s.cartridge_id;
  await onCartridgeChange();

  // Bullet cascade (synchronous once lists are populated)
  if (s.bullet_mfg) {
    document.getElementById('bullet_mfg').value = s.bullet_mfg;
    onBulletMfgChange();
  }
  if (s.bullet_series) {
    document.getElementById('bullet_series').value = s.bullet_series;
    onBulletSeriesChange();
  }
  if (s.bullet_id) {
    document.getElementById('bullet_select').value = s.bullet_id;
    onBulletSelect();
  }

  // Remaining inputs
  const set = (id, val) => {
    if (val !== null && val !== undefined && val !== '') {
      const el = document.getElementById(id);
      if (el) el.value = val;
    }
  };
  set('bullet_weight',    s.bullet_weight);
  set('powder',           s.powder_id);
  set('charge_weight',    s.charge_weight);
  set('barrel_length',    s.barrel_length);
  set('twist_rate_in',    s.twist_rate_in);
  set('coal',             s.coal);
  set('rifle_max_oal',    s.rifle_max_oal);
  set('case_capacity_gr', s.case_capacity_gr);
  set('velocity_sd',      s.velocity_sd);
  set('analysis_range_m', s.analysis_range_m);

  // Restore node calibration
  if (s.nodeCal) {
    setNodeCal(s.nodeCal);
  }
  if (s.nodeCalRows && s.nodeCalRows.length > 0) {
    nodeCalRows = s.nodeCalRows;
    nodeCalSave();
    nodeCalRender();
  }

  // Restore velocity calibration
  if (s.kCal && s.kCal !== 1.0 && s.kCalBasisMv > 0) {
    kCal = s.kCal; kCalBasisMv = s.kCalBasisMv; kCalTempF = s.kCalTempF || 70;
    localStorage.setItem('kCal',        kCal.toFixed(5));
    localStorage.setItem('kCalBasisMv', kCalBasisMv);
    localStorage.setItem('kCalTempF',   kCalTempF);
  }

  updateJumpDisplay();
  updateCalDisplay();
  renderNodeCalBadge();
  updateNodeGroupBadge();
  runSimulation();
}

function getSaves() {
  try { return JSON.parse(localStorage.getItem(SAVES_KEY) || '[]'); } catch { return []; }
}
function putSaves(arr) {
  localStorage.setItem(SAVES_KEY, JSON.stringify(arr));
  syncToServer();
}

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
  set('velocity_sd',       inp.velocity_sd);
  set('analysis_range_m',  inp.analysis_range_m);
  set('measured_group_mm', inp.measured_group_mm);

  updateJumpDisplay();

  // Restore velocity calibration
  if (inp.kCal && inp.kCal !== 1.0 && inp.kCalBasisMv > 0) {
    kCal = inp.kCal; kCalBasisMv = inp.kCalBasisMv; kCalTempF = inp.kCalTempF || 70;
    localStorage.setItem('kCal',        kCal.toFixed(5));
    localStorage.setItem('kCalBasisMv', kCalBasisMv);
    localStorage.setItem('kCalTempF',   kCalTempF);
    updateCalDisplay();
  } else {
    kCal = 1.0; kCalBasisMv = 0; kCalTempF = 70;
    localStorage.removeItem('kCal');
    localStorage.removeItem('kCalBasisMv');
    localStorage.removeItem('kCalTempF');
    updateCalDisplay();
  }

  // Restore node calibration
  if (inp.nodeCal) {
    setNodeCal(inp.nodeCal);
  } else {
    clearNodeCal();
  }
  renderNodeCalBadge();
  updateNodeGroupBadge();
  if (inp.nodeCalRows) {
    nodeCalRows = inp.nodeCalRows;
  } else if (inp.nodeCalInput) {
    // backward compat: parse old text format into rows
    nodeCalRows = parseCombinedInput(inp.nodeCalInput).map(p => ({
      charge: p.charge, fps: p.fps || null, group: p.group_mm || null, coal: p.coal || null,
    }));
  } else {
    nodeCalRows = [];
  }
  nodeCalSave();
  nodeCalRender();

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
      velocity_sd:       document.getElementById('velocity_sd').value       || null,
      analysis_range_m:  document.getElementById('analysis_range_m').value  || 100,
      measured_group_mm: document.getElementById('measured_group_mm').value  || null,
      kCal,
      kCalBasisMv,
      kCalTempF,
      nodeCal:     getNodeCal(),
      nodeCalRows: [...nodeCalRows],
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


/* ── Node calibration ────────────────────────────────────────────────────── */
function getNodeCal()      { try { return JSON.parse(localStorage.getItem('blNodeCal') || 'null'); } catch { return null; } }
function setNodeCal(c)     { localStorage.setItem('blNodeCal', JSON.stringify(c)); }
function clearNodeCal()    { localStorage.removeItem('blNodeCal'); }

function parseCombinedInput(text) {
  const pts = [];
  for (const line of text.trim().split(/\n/)) {
    const nums = line.match(/[\d.]+/g);
    if (!nums || nums.length < 2) continue;
    const vals = nums.map(parseFloat).filter(v => !isNaN(v));
    if (vals.length < 2) continue;
    const charge = vals[0];
    if (charge < 1 || charge > 250) continue;
    if (vals.length >= 4) {
      // 4 columns: charge  fps  group_mm  coal
      const fps      = vals[1];
      const group_mm = vals[2];
      const coal     = vals[3];
      if (fps >= 200 && fps <= 6000)
        pts.push({ charge, fps, group_mm, coal });
    } else if (vals.length >= 3) {
      // 3 columns: charge  fps  group_mm
      const fps      = vals[1];
      const group_mm = vals[2];
      if (fps >= 200 && fps <= 6000)
        pts.push({ charge, fps, group_mm });
    } else {
      // 2 columns: charge  fps  (speed-only, backward compat)
      const fps = Math.max(vals[0], vals[1]);
      if (fps >= 200 && fps <= 6000)
        pts.push({ charge, fps });
    }
  }
  return pts.sort((a, b) => a.charge - b.charge);
}

async function runCombinedCalibration() {
  const statusEl = document.getElementById('node-cal-status');
  const pts = nodeCalRows
    .filter(r => r.charge > 0 && (r.fps > 0 || r.group > 0))
    .map(r => ({
      charge:   r.charge,
      fps:      r.fps    > 0 ? r.fps    : undefined,
      group_mm: r.group  > 0 ? r.group  : undefined,
      coal:     r.coal        ? r.coal   : undefined,
    }));
  if (pts.length < 3) {
    statusEl.textContent = '⚠ Need at least 3 rows with Charge + FPS or Group.';
    return;
  }
  const hasGroups = pts.some(p => p.group_mm !== undefined);
  statusEl.textContent = '⏳ Running simulation for ' + pts.length + ' points…';

  const payload = {
    cartridge_id:        document.getElementById('cartridge').value,
    bullet_weight:       document.getElementById('bullet_weight').value,
    powder_id:           document.getElementById('powder').value,
    barrel_length:       document.getElementById('barrel_length').value,
    coal:                document.getElementById('coal').value             || null,
    rifle_max_oal:       document.getElementById('rifle_max_oal').value    || null,
    temperature_f:       getTempF(),
    density_altitude_ft: getDA(),
    case_capacity_gr:    document.getElementById('case_capacity_gr').value || null,
    ladder_data:         pts,
  };

  try {
    const res  = await fetch('/api/calibrate_combined', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (data.error) { statusEl.textContent = '⚠ ' + data.error; return; }

    const barrelIn = parseFloat(document.getElementById('barrel_length').value) || 24;
    setNodeCal({
      factor:        data.cal_factor,
      barrel_in:     barrelIn,
      t1_default:    data.default_t1,
      t1_calibrated: data.t1_calibrated,
      plateau_count: data.fit_count,
      source:        data.has_groups ? 'combined' : 'speed',
      coal_warning:  data.coal_warning || null,
      ladder:        data.sim_results.map(r => ({
        charge:   r.charge,
        sim_fps:  r.sim_fps,
        real_fps: r.real_fps,
      })),
    });

    statusEl.textContent = '';
    renderNodeCalBadge();
    updateNodeGroupBadge();
    scheduleAutoSim(0);
  } catch (e) {
    statusEl.textContent = 'Network error: ' + e.message;
  }
}

function renderNodeCalBadge() {
  const cal = getNodeCal();
  const el  = document.getElementById('node-cal-result');
  if (!el) return;
  if (!cal) { el.style.display = 'none'; return; }

  const pct    = ((cal.factor - 1) * 100).toFixed(2);
  const dir    = cal.factor >= 1 ? '+' : '';
  const color  = Math.abs(cal.factor - 1) < 0.01 ? 'var(--safe)' : 'var(--caution)';

  const sourceNote = cal.source === 'group'
    ? `Single-point group lock · Node ${cal.identified_node} at ${cal.node_charge}gr (${cal.node_group_mm.toFixed(1)} mm) · default ${cal.t1_default.toFixed(6)} ms/in`
    : cal.source === 'combined'
    ? `Fitted from ${cal.plateau_count} point(s) · velocity + group combined · default ${cal.t1_default.toFixed(6)} ms/in`
    : `Fitted from ${cal.plateau_count} plateau point(s) · velocity only · default ${cal.t1_default.toFixed(6)} ms/in`;

  const warnHtml = cal.coal_warning
    ? `<div style="margin-top:5px;padding:4px 7px;border-radius:4px;background:rgba(234,179,8,0.12);border:1px solid rgba(234,179,8,0.35);font-size:0.67rem;color:#eab308">
        ⚠ ${cal.coal_warning}
       </div>`
    : '';

  el.style.display = 'block';
  el.innerHTML = `
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <span style="font-size:0.7rem;font-weight:700;color:var(--safe);letter-spacing:0.5px">✓ CALIBRATED</span>
      <span style="font-size:0.75rem;color:var(--text)">T₁ = <strong style="color:var(--accent2)">${cal.t1_calibrated.toFixed(6)}</strong> ms/in</span>
      <span style="font-size:0.72rem;color:${color}">${dir}${pct}% from default</span>
      <button class="btn-cal-reset" onclick="resetNodeCal()" style="margin-left:auto">Reset</button>
    </div>
    <div style="font-size:0.67rem;color:var(--muted);margin-top:3px">
      ${sourceNote}
    </div>
    ${warnHtml}`;
}

function resetNodeCal() {
  clearNodeCal();
  const el = document.getElementById('node-cal-result');
  if (el) el.style.display = 'none';
  const st = document.getElementById('node-cal-status');
  if (st) st.textContent = 'Calibration cleared — using default nodes.';
  updateNodeGroupBadge();
  scheduleAutoSim(0);
}

function parseGroupInput(text) {
  return text.split('\n')
    .map(l => l.trim()).filter(Boolean)
    .map(l => { const p = l.split(/[\s,\t]+/); return { charge: parseFloat(p[0]), group_mm: parseFloat(p[1]) }; })
    .filter(p => !isNaN(p.charge) && !isNaN(p.group_mm));
}

async function calibrateFromGroups() {
  const text = (document.getElementById('group-cal-input').value || '').trim();
  if (!text) return;
  const pts = parseGroupInput(text);
  const statusEl = document.getElementById('group-cal-status');
  if (pts.length < 3) {
    statusEl.textContent = '⚠ Need at least 3 charge/group-size pairs.';
    return;
  }
  statusEl.textContent = '⏳ Running simulation for ' + pts.length + ' points…';

  const payload = {
    cartridge_id:        document.getElementById('cartridge').value,
    bullet_weight:       document.getElementById('bullet_weight').value,
    powder_id:           document.getElementById('powder').value,
    barrel_length:       document.getElementById('barrel_length').value,
    coal:                document.getElementById('coal').value             || null,
    rifle_max_oal:       document.getElementById('rifle_max_oal').value    || null,
    temperature_f:       getTempF(),
    density_altitude_ft: getDA(),
    case_capacity_gr:    document.getElementById('case_capacity_gr').value || null,
    group_data:          pts,
  };

  try {
    const res  = await fetch('/api/calibrate_group_size', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (data.error) { statusEl.textContent = '⚠ ' + data.error; return; }

    const barrelIn = parseFloat(document.getElementById('barrel_length').value) || 24;
    setNodeCal({
      factor:          data.cal_factor,
      barrel_in:       barrelIn,
      t1_default:      data.default_t1,
      t1_calibrated:   data.t1_calibrated,
      plateau_count:   1,
      source:          'group',
      identified_node: data.identified_node,
      node_charge:     data.node_charge,
      node_group_mm:   data.node_group_mm,
    });

    statusEl.textContent = '';
    renderNodeCalBadge();
    scheduleAutoSim(0);
  } catch (e) {
    statusEl.textContent = 'Network error: ' + e.message;
  }
}

/* ── Init ────────────────────────────────────────────────────────────────── */
document.addEventListener('DOMContentLoaded', () => {
  renderSavedList();
  restoreLastState();   // restores all inputs from last session, falls back to onCartridgeChange()
  checkAuth();          // check login session → pull server data if logged in
  updateJumpDisplay();
  updateCalDisplay();
  renderNodeCalBadge();
  updateNodeGroupBadge();
  ladderRender();
  nodeCalRender();
  showEnvCal();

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

  // Save state whenever the tab is hidden or the page is about to unload
  // This guarantees data survives even if the user never runs a simulation
  window.addEventListener('beforeunload', autosaveLast);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') autosaveLast();
  });
});

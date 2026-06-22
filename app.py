from flask import Flask, render_template, request, jsonify, session
from werkzeug.security import generate_password_hash, check_password_hash
import math
import os
import sys
import sqlite3
import json
from datetime import timedelta

# When bundled by PyInstaller, data files live under sys._MEIPASS
_ROOT = sys._MEIPASS if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__,
            template_folder=os.path.join(_ROOT, 'templates'),
            static_folder=os.path.join(_ROOT, 'static'))
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-change-in-production')
app.config.update(
    SESSION_COOKIE_HTTPONLY  = True,
    SESSION_COOKIE_SAMESITE  = 'Lax',
    SESSION_COOKIE_SECURE    = bool(os.environ.get('RAILWAY_ENVIRONMENT')),
    PERMANENT_SESSION_LIFETIME = timedelta(days=30),
)

# ── Database ─────────────────────────────────────────────────────────────────
# Railway: mount a Volume at /data and set DB_PATH=/data/ballistic_lab.db
# Local:   DB sits next to app.py
_DB_PATH = os.environ.get('DB_PATH') or os.path.join(
    '/data' if os.path.isdir('/data') else _ROOT,
    'ballistic_lab.db'
)

def _db():
    c = sqlite3.connect(_DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c

def _init_db():
    with _db() as c:
        c.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                email         TEXT    UNIQUE NOT NULL,
                password_hash TEXT    NOT NULL,
                created_at    TEXT    DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS user_data (
                user_id       INTEGER PRIMARY KEY REFERENCES users(id),
                saves         TEXT    DEFAULT '[]',
                last_state    TEXT    DEFAULT '{}',
                node_cal_rows TEXT    DEFAULT '[]',
                updated_at    TEXT    DEFAULT (datetime('now'))
            );
        ''')

_init_db()

# ── Physical constants ──────────────────────────────────────────────────────
GAMMA          = 1.28
GRAIN_TO_KG    = 6.47989e-5
INCH_TO_M      = 0.0254
PSI_TO_PA      = 6894.76
GR_WATER_TO_M3 = 6.47989e-8
ETA            = 0.78

# ── Bullet database ─────────────────────────────────────────────────────────
# bc_g1 / bc_g7: ballistic coefficients (informational; for future ext. ballistics)
# type: match | hunting | varmint
BULLETS = [
    # ════════════════════════════════════════════════════════════════
    # HORNADY
    # ════════════════════════════════════════════════════════════════
    # ELD-M (Match)
    {"id":"h_eldm_52_224",   "mfg":"Hornady","series":"ELD-M",       "cal":0.224,"wt":52,   "bc_g1":0.293,"bc_g7":0.148,"type":"match"},
    {"id":"h_eldm_75_224",   "mfg":"Hornady","series":"ELD-M",       "cal":0.224,"wt":75,   "bc_g1":0.430,"bc_g7":0.216,"type":"match"},
    {"id":"h_eldm_80_224",   "mfg":"Hornady","series":"ELD-M",       "cal":0.224,"wt":80,   "bc_g1":0.467,"bc_g7":0.236,"type":"match"},
    {"id":"h_eldm_90_224",   "mfg":"Hornady","series":"ELD-M",       "cal":0.224,"wt":90,   "bc_g1":0.520,"bc_g7":0.263,"type":"match"},
    {"id":"h_eldm_103_243",  "mfg":"Hornady","series":"ELD-M",       "cal":0.243,"wt":103,  "bc_g1":0.536,"bc_g7":0.270,"type":"match"},
    {"id":"h_eldm_108_243",  "mfg":"Hornady","series":"ELD-M",       "cal":0.243,"wt":108,  "bc_g1":0.536,"bc_g7":0.270,"type":"match"},
    {"id":"h_eldm_130_264",  "mfg":"Hornady","series":"ELD-M",       "cal":0.264,"wt":130,  "bc_g1":0.536,"bc_g7":0.270,"type":"match"},
    {"id":"h_eldm_140_264",  "mfg":"Hornady","series":"ELD-M",       "cal":0.264,"wt":140,  "bc_g1":0.646,"bc_g7":0.326,"type":"match"},
    {"id":"h_eldm_147_264",  "mfg":"Hornady","series":"ELD-M",       "cal":0.264,"wt":147,  "bc_g1":0.697,"bc_g7":0.351,"type":"match"},
    {"id":"h_eldm_162_284",  "mfg":"Hornady","series":"ELD-M",       "cal":0.284,"wt":162,  "bc_g1":0.631,"bc_g7":0.317,"type":"match"},
    {"id":"h_eldm_175_284",  "mfg":"Hornady","series":"ELD-M",       "cal":0.284,"wt":175,  "bc_g1":0.689,"bc_g7":0.347,"type":"match"},
    {"id":"h_eldm_178_308",  "mfg":"Hornady","series":"ELD-M",       "cal":0.308,"wt":178,  "bc_g1":0.552,"bc_g7":0.274,"type":"match"},
    {"id":"h_eldm_208_308",  "mfg":"Hornady","series":"ELD-M",       "cal":0.308,"wt":208,  "bc_g1":0.670,"bc_g7":0.338,"type":"match"},
    {"id":"h_eldm_285_338",  "mfg":"Hornady","series":"ELD-M",       "cal":0.338,"wt":285,  "bc_g1":0.791,"bc_g7":0.399,"type":"match"},
    {"id":"h_eldm_300_338",  "mfg":"Hornady","series":"ELD-M",       "cal":0.338,"wt":300,  "bc_g1":0.818,"bc_g7":0.413,"type":"match"},
    # ELD-X (Hunting)
    {"id":"h_eldx_90_224",   "mfg":"Hornady","series":"ELD-X",       "cal":0.224,"wt":90,   "bc_g1":0.511,"bc_g7":0.258,"type":"hunting"},
    {"id":"h_eldx_103_243",  "mfg":"Hornady","series":"ELD-X",       "cal":0.243,"wt":103,  "bc_g1":0.512,"bc_g7":0.258,"type":"hunting"},
    {"id":"h_eldx_127_264",  "mfg":"Hornady","series":"ELD-X",       "cal":0.264,"wt":127,  "bc_g1":0.468,"bc_g7":0.237,"type":"hunting"},
    {"id":"h_eldx_143_264",  "mfg":"Hornady","series":"ELD-X",       "cal":0.264,"wt":143,  "bc_g1":0.623,"bc_g7":0.315,"type":"hunting"},
    {"id":"h_eldx_150_284",  "mfg":"Hornady","series":"ELD-X",       "cal":0.284,"wt":150,  "bc_g1":0.574,"bc_g7":0.289,"type":"hunting"},
    {"id":"h_eldx_162_284",  "mfg":"Hornady","series":"ELD-X",       "cal":0.284,"wt":162,  "bc_g1":0.631,"bc_g7":0.318,"type":"hunting"},
    {"id":"h_eldx_175_284",  "mfg":"Hornady","series":"ELD-X",       "cal":0.284,"wt":175,  "bc_g1":0.689,"bc_g7":0.347,"type":"hunting"},
    {"id":"h_eldx_178_308",  "mfg":"Hornady","series":"ELD-X",       "cal":0.308,"wt":178,  "bc_g1":0.552,"bc_g7":0.274,"type":"hunting"},
    {"id":"h_eldx_200_308",  "mfg":"Hornady","series":"ELD-X",       "cal":0.308,"wt":200,  "bc_g1":0.597,"bc_g7":0.301,"type":"hunting"},
    {"id":"h_eldx_212_308",  "mfg":"Hornady","series":"ELD-X",       "cal":0.308,"wt":212,  "bc_g1":0.673,"bc_g7":0.340,"type":"hunting"},
    {"id":"h_eldx_220_308",  "mfg":"Hornady","series":"ELD-X",       "cal":0.308,"wt":220,  "bc_g1":0.717,"bc_g7":0.361,"type":"hunting"},
    {"id":"h_eldx_270_338",  "mfg":"Hornady","series":"ELD-X",       "cal":0.338,"wt":270,  "bc_g1":0.720,"bc_g7":0.363,"type":"hunting"},
    # SST (Super Shock Tip)
    {"id":"h_sst_55_224",    "mfg":"Hornady","series":"SST",         "cal":0.224,"wt":55,   "bc_g1":0.267,"bc_g7":0.135,"type":"hunting"},
    {"id":"h_sst_75_224",    "mfg":"Hornady","series":"SST",         "cal":0.224,"wt":75,   "bc_g1":0.430,"bc_g7":0.217,"type":"hunting"},
    {"id":"h_sst_87_243",    "mfg":"Hornady","series":"SST",         "cal":0.243,"wt":87,   "bc_g1":0.430,"bc_g7":0.218,"type":"hunting"},
    {"id":"h_sst_100_243",   "mfg":"Hornady","series":"SST",         "cal":0.243,"wt":100,  "bc_g1":0.460,"bc_g7":0.232,"type":"hunting"},
    {"id":"h_sst_129_264",   "mfg":"Hornady","series":"SST",         "cal":0.264,"wt":129,  "bc_g1":0.485,"bc_g7":0.244,"type":"hunting"},
    {"id":"h_sst_140_264",   "mfg":"Hornady","series":"SST",         "cal":0.264,"wt":140,  "bc_g1":0.520,"bc_g7":0.263,"type":"hunting"},
    {"id":"h_sst_130_277",   "mfg":"Hornady","series":"SST",         "cal":0.277,"wt":130,  "bc_g1":0.465,"bc_g7":0.234,"type":"hunting"},
    {"id":"h_sst_140_277",   "mfg":"Hornady","series":"SST",         "cal":0.277,"wt":140,  "bc_g1":0.508,"bc_g7":0.256,"type":"hunting"},
    {"id":"h_sst_139_284",   "mfg":"Hornady","series":"SST",         "cal":0.284,"wt":139,  "bc_g1":0.486,"bc_g7":0.245,"type":"hunting"},
    {"id":"h_sst_154_284",   "mfg":"Hornady","series":"SST",         "cal":0.284,"wt":154,  "bc_g1":0.530,"bc_g7":0.267,"type":"hunting"},
    {"id":"h_sst_162_284",   "mfg":"Hornady","series":"SST",         "cal":0.284,"wt":162,  "bc_g1":0.550,"bc_g7":0.277,"type":"hunting"},
    {"id":"h_sst_150_308",   "mfg":"Hornady","series":"SST",         "cal":0.308,"wt":150,  "bc_g1":0.415,"bc_g7":0.210,"type":"hunting"},
    {"id":"h_sst_165_308",   "mfg":"Hornady","series":"SST",         "cal":0.308,"wt":165,  "bc_g1":0.447,"bc_g7":0.226,"type":"hunting"},
    {"id":"h_sst_180_308",   "mfg":"Hornady","series":"SST",         "cal":0.308,"wt":180,  "bc_g1":0.507,"bc_g7":0.256,"type":"hunting"},
    # V-MAX (Varmint — full lineup across all calibres)
    # .17 cal (0.172")
    {"id":"h_vmax_15_172",   "mfg":"Hornady","series":"V-MAX",       "cal":0.172,"wt":15.5, "bc_g1":0.130,"bc_g7":0.066,"type":"varmint"},
    {"id":"h_vmax_20_172",   "mfg":"Hornady","series":"V-MAX",       "cal":0.172,"wt":20,   "bc_g1":0.185,"bc_g7":0.093,"type":"varmint"},
    # .20 cal (0.204")
    {"id":"h_vmax_32_204",   "mfg":"Hornady","series":"V-MAX",       "cal":0.204,"wt":32,   "bc_g1":0.210,"bc_g7":0.106,"type":"varmint"},
    {"id":"h_vmax_40_204",   "mfg":"Hornady","series":"V-MAX",       "cal":0.204,"wt":40,   "bc_g1":0.275,"bc_g7":0.139,"type":"varmint"},
    # .22 cal (0.224")
    {"id":"h_vmax_35_224",   "mfg":"Hornady","series":"V-MAX",       "cal":0.224,"wt":35,   "bc_g1":0.150,"bc_g7":0.076,"type":"varmint"},
    {"id":"h_vmax_40_224",   "mfg":"Hornady","series":"V-MAX",       "cal":0.224,"wt":40,   "bc_g1":0.200,"bc_g7":0.101,"type":"varmint"},
    {"id":"h_vmax_45_224",   "mfg":"Hornady","series":"V-MAX",       "cal":0.224,"wt":45,   "bc_g1":0.215,"bc_g7":0.108,"type":"varmint"},
    {"id":"h_vmax_50_224",   "mfg":"Hornady","series":"V-MAX",       "cal":0.224,"wt":50,   "bc_g1":0.242,"bc_g7":0.122,"type":"varmint"},
    {"id":"h_vmax_53_224",   "mfg":"Hornady","series":"V-MAX",       "cal":0.224,"wt":53,   "bc_g1":0.290,"bc_g7":0.146,"type":"varmint"},
    {"id":"h_vmax_55_224",   "mfg":"Hornady","series":"V-MAX",       "cal":0.224,"wt":55,   "bc_g1":0.255,"bc_g7":0.129,"type":"varmint"},
    {"id":"h_vmax_60_224",   "mfg":"Hornady","series":"V-MAX",       "cal":0.224,"wt":60,   "bc_g1":0.300,"bc_g7":0.151,"type":"varmint"},
    # .24 cal / 6mm (0.243")
    {"id":"h_vmax_55_243",   "mfg":"Hornady","series":"V-MAX",       "cal":0.243,"wt":55,   "bc_g1":0.276,"bc_g7":0.139,"type":"varmint"},
    {"id":"h_vmax_58_243",   "mfg":"Hornady","series":"V-MAX",       "cal":0.243,"wt":58,   "bc_g1":0.285,"bc_g7":0.144,"type":"varmint"},
    {"id":"h_vmax_60_243",   "mfg":"Hornady","series":"V-MAX",       "cal":0.243,"wt":60,   "bc_g1":0.305,"bc_g7":0.154,"type":"varmint"},
    {"id":"h_vmax_75_243",   "mfg":"Hornady","series":"V-MAX",       "cal":0.243,"wt":75,   "bc_g1":0.340,"bc_g7":0.171,"type":"varmint"},
    {"id":"h_vmax_87_243",   "mfg":"Hornady","series":"V-MAX",       "cal":0.243,"wt":87,   "bc_g1":0.400,"bc_g7":0.202,"type":"varmint"},
    # .25 cal (0.257")
    {"id":"h_vmax_75_257",   "mfg":"Hornady","series":"V-MAX",       "cal":0.257,"wt":75,   "bc_g1":0.310,"bc_g7":0.156,"type":"varmint"},
    {"id":"h_vmax_87_257",   "mfg":"Hornady","series":"V-MAX",       "cal":0.257,"wt":87,   "bc_g1":0.370,"bc_g7":0.187,"type":"varmint"},
    # .26 cal / 6.5mm (0.264")
    {"id":"h_vmax_95_264",   "mfg":"Hornady","series":"V-MAX",       "cal":0.264,"wt":95,   "bc_g1":0.390,"bc_g7":0.197,"type":"varmint"},
    # BTHP Match
    {"id":"h_bthp_52_224",   "mfg":"Hornady","series":"BTHP Match",  "cal":0.224,"wt":52,   "bc_g1":0.236,"bc_g7":0.119,"type":"match"},
    {"id":"h_bthp_68_224",   "mfg":"Hornady","series":"BTHP Match",  "cal":0.224,"wt":68,   "bc_g1":0.380,"bc_g7":0.192,"type":"match"},
    {"id":"h_bthp_75_224",   "mfg":"Hornady","series":"BTHP Match",  "cal":0.224,"wt":75,   "bc_g1":0.375,"bc_g7":0.189,"type":"match"},
    {"id":"h_bthp_168_308",  "mfg":"Hornady","series":"BTHP Match",  "cal":0.308,"wt":168,  "bc_g1":0.450,"bc_g7":0.227,"type":"match"},
    # GMX (Solid copper)
    {"id":"h_gmx_120_264",   "mfg":"Hornady","series":"GMX",         "cal":0.264,"wt":120,  "bc_g1":0.440,"bc_g7":0.222,"type":"hunting"},
    {"id":"h_gmx_139_284",   "mfg":"Hornady","series":"GMX",         "cal":0.284,"wt":139,  "bc_g1":0.490,"bc_g7":0.247,"type":"hunting"},
    {"id":"h_gmx_150_308",   "mfg":"Hornady","series":"GMX",         "cal":0.308,"wt":150,  "bc_g1":0.430,"bc_g7":0.217,"type":"hunting"},
    {"id":"h_gmx_165_308",   "mfg":"Hornady","series":"GMX",         "cal":0.308,"wt":165,  "bc_g1":0.461,"bc_g7":0.233,"type":"hunting"},
    {"id":"h_gmx_180_308",   "mfg":"Hornady","series":"GMX",         "cal":0.308,"wt":180,  "bc_g1":0.488,"bc_g7":0.246,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # NOSLER
    # ════════════════════════════════════════════════════════════════
    # AccuBond
    {"id":"n_ab_90_243",     "mfg":"Nosler", "series":"AccuBond",    "cal":0.243,"wt":90,   "bc_g1":0.365,"bc_g7":0.184,"type":"hunting"},
    {"id":"n_ab_100_243",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.243,"wt":100,  "bc_g1":0.384,"bc_g7":0.194,"type":"hunting"},
    {"id":"n_ab_130_264",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.264,"wt":130,  "bc_g1":0.488,"bc_g7":0.246,"type":"hunting"},
    {"id":"n_ab_140_264",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.264,"wt":140,  "bc_g1":0.509,"bc_g7":0.257,"type":"hunting"},
    {"id":"n_ab_130_277",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.277,"wt":130,  "bc_g1":0.460,"bc_g7":0.232,"type":"hunting"},
    {"id":"n_ab_150_277",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.277,"wt":150,  "bc_g1":0.496,"bc_g7":0.250,"type":"hunting"},
    {"id":"n_ab_140_284",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.284,"wt":140,  "bc_g1":0.485,"bc_g7":0.244,"type":"hunting"},
    {"id":"n_ab_150_284",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.284,"wt":150,  "bc_g1":0.493,"bc_g7":0.248,"type":"hunting"},
    {"id":"n_ab_160_284",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.284,"wt":160,  "bc_g1":0.531,"bc_g7":0.268,"type":"hunting"},
    {"id":"n_ab_175_284",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.284,"wt":175,  "bc_g1":0.595,"bc_g7":0.300,"type":"hunting"},
    {"id":"n_ab_165_308",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.308,"wt":165,  "bc_g1":0.453,"bc_g7":0.228,"type":"hunting"},
    {"id":"n_ab_180_308",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.308,"wt":180,  "bc_g1":0.507,"bc_g7":0.255,"type":"hunting"},
    {"id":"n_ab_200_308",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.308,"wt":200,  "bc_g1":0.588,"bc_g7":0.297,"type":"hunting"},
    {"id":"n_ab_210_308",    "mfg":"Nosler", "series":"AccuBond",    "cal":0.308,"wt":210,  "bc_g1":0.620,"bc_g7":0.313,"type":"hunting"},
    # AccuBond Long Range
    {"id":"n_ablr_142_264",  "mfg":"Nosler", "series":"AccuBond LR", "cal":0.264,"wt":142,  "bc_g1":0.719,"bc_g7":0.362,"type":"hunting"},
    {"id":"n_ablr_168_284",  "mfg":"Nosler", "series":"AccuBond LR", "cal":0.284,"wt":168,  "bc_g1":0.620,"bc_g7":0.312,"type":"hunting"},
    {"id":"n_ablr_175_284",  "mfg":"Nosler", "series":"AccuBond LR", "cal":0.284,"wt":175,  "bc_g1":0.650,"bc_g7":0.328,"type":"hunting"},
    {"id":"n_ablr_210_308",  "mfg":"Nosler", "series":"AccuBond LR", "cal":0.308,"wt":210,  "bc_g1":0.730,"bc_g7":0.368,"type":"hunting"},
    {"id":"n_ablr_230_308",  "mfg":"Nosler", "series":"AccuBond LR", "cal":0.308,"wt":230,  "bc_g1":0.789,"bc_g7":0.398,"type":"hunting"},
    # Partition
    {"id":"n_pt_95_243",     "mfg":"Nosler", "series":"Partition",   "cal":0.243,"wt":95,   "bc_g1":0.365,"bc_g7":0.184,"type":"hunting"},
    {"id":"n_pt_140_264",    "mfg":"Nosler", "series":"Partition",   "cal":0.264,"wt":140,  "bc_g1":0.490,"bc_g7":0.247,"type":"hunting"},
    {"id":"n_pt_130_277",    "mfg":"Nosler", "series":"Partition",   "cal":0.277,"wt":130,  "bc_g1":0.416,"bc_g7":0.210,"type":"hunting"},
    {"id":"n_pt_150_277",    "mfg":"Nosler", "series":"Partition",   "cal":0.277,"wt":150,  "bc_g1":0.465,"bc_g7":0.234,"type":"hunting"},
    {"id":"n_pt_140_284",    "mfg":"Nosler", "series":"Partition",   "cal":0.284,"wt":140,  "bc_g1":0.434,"bc_g7":0.219,"type":"hunting"},
    {"id":"n_pt_160_284",    "mfg":"Nosler", "series":"Partition",   "cal":0.284,"wt":160,  "bc_g1":0.475,"bc_g7":0.239,"type":"hunting"},
    {"id":"n_pt_175_284",    "mfg":"Nosler", "series":"Partition",   "cal":0.284,"wt":175,  "bc_g1":0.519,"bc_g7":0.261,"type":"hunting"},
    {"id":"n_pt_150_308",    "mfg":"Nosler", "series":"Partition",   "cal":0.308,"wt":150,  "bc_g1":0.387,"bc_g7":0.195,"type":"hunting"},
    {"id":"n_pt_165_308",    "mfg":"Nosler", "series":"Partition",   "cal":0.308,"wt":165,  "bc_g1":0.410,"bc_g7":0.207,"type":"hunting"},
    {"id":"n_pt_180_308",    "mfg":"Nosler", "series":"Partition",   "cal":0.308,"wt":180,  "bc_g1":0.474,"bc_g7":0.239,"type":"hunting"},
    {"id":"n_pt_200_308",    "mfg":"Nosler", "series":"Partition",   "cal":0.308,"wt":200,  "bc_g1":0.481,"bc_g7":0.243,"type":"hunting"},
    # Ballistic Tip
    {"id":"n_bt_50_224",     "mfg":"Nosler", "series":"Ballistic Tip","cal":0.224,"wt":50,   "bc_g1":0.238,"bc_g7":0.120,"type":"hunting"},
    {"id":"n_bt_55_224",     "mfg":"Nosler", "series":"Ballistic Tip","cal":0.224,"wt":55,   "bc_g1":0.267,"bc_g7":0.135,"type":"hunting"},
    {"id":"n_bt_95_243",     "mfg":"Nosler", "series":"Ballistic Tip","cal":0.243,"wt":95,   "bc_g1":0.379,"bc_g7":0.191,"type":"hunting"},
    {"id":"n_bt_120_264",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.264,"wt":120,  "bc_g1":0.458,"bc_g7":0.231,"type":"hunting"},
    {"id":"n_bt_130_264",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.264,"wt":130,  "bc_g1":0.488,"bc_g7":0.246,"type":"hunting"},
    {"id":"n_bt_130_277",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.277,"wt":130,  "bc_g1":0.431,"bc_g7":0.217,"type":"hunting"},
    {"id":"n_bt_140_277",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.277,"wt":140,  "bc_g1":0.456,"bc_g7":0.230,"type":"hunting"},
    {"id":"n_bt_140_284",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.284,"wt":140,  "bc_g1":0.485,"bc_g7":0.244,"type":"hunting"},
    {"id":"n_bt_150_284",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.284,"wt":150,  "bc_g1":0.493,"bc_g7":0.248,"type":"hunting"},
    {"id":"n_bt_160_284",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.284,"wt":160,  "bc_g1":0.531,"bc_g7":0.268,"type":"hunting"},
    {"id":"n_bt_150_308",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.308,"wt":150,  "bc_g1":0.376,"bc_g7":0.190,"type":"hunting"},
    {"id":"n_bt_165_308",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.308,"wt":165,  "bc_g1":0.475,"bc_g7":0.239,"type":"hunting"},
    {"id":"n_bt_180_308",    "mfg":"Nosler", "series":"Ballistic Tip","cal":0.308,"wt":180,  "bc_g1":0.507,"bc_g7":0.256,"type":"hunting"},
    # RDF (Reduced Drag Factor - Match)
    {"id":"n_rdf_77_224",    "mfg":"Nosler", "series":"RDF",         "cal":0.224,"wt":77,   "bc_g1":0.420,"bc_g7":0.212,"type":"match"},
    {"id":"n_rdf_105_243",   "mfg":"Nosler", "series":"RDF",         "cal":0.243,"wt":105,  "bc_g1":0.540,"bc_g7":0.272,"type":"match"},
    {"id":"n_rdf_130_264",   "mfg":"Nosler", "series":"RDF",         "cal":0.264,"wt":130,  "bc_g1":0.619,"bc_g7":0.312,"type":"match"},
    {"id":"n_rdf_140_264",   "mfg":"Nosler", "series":"RDF",         "cal":0.264,"wt":140,  "bc_g1":0.720,"bc_g7":0.363,"type":"match"},
    {"id":"n_rdf_168_284",   "mfg":"Nosler", "series":"RDF",         "cal":0.284,"wt":168,  "bc_g1":0.659,"bc_g7":0.332,"type":"match"},
    {"id":"n_rdf_175_308",   "mfg":"Nosler", "series":"RDF",         "cal":0.308,"wt":175,  "bc_g1":0.539,"bc_g7":0.272,"type":"match"},
    {"id":"n_rdf_185_308",   "mfg":"Nosler", "series":"RDF",         "cal":0.308,"wt":185,  "bc_g1":0.622,"bc_g7":0.314,"type":"match"},
    {"id":"n_rdf_230_308",   "mfg":"Nosler", "series":"RDF",         "cal":0.308,"wt":230,  "bc_g1":0.790,"bc_g7":0.399,"type":"match"},
    # Custom Competition
    {"id":"n_cc_52_224",     "mfg":"Nosler", "series":"Custom Comp.", "cal":0.224,"wt":52,   "bc_g1":0.220,"bc_g7":0.111,"type":"match"},
    {"id":"n_cc_69_224",     "mfg":"Nosler", "series":"Custom Comp.", "cal":0.224,"wt":69,   "bc_g1":0.370,"bc_g7":0.187,"type":"match"},
    {"id":"n_cc_105_243",    "mfg":"Nosler", "series":"Custom Comp.", "cal":0.243,"wt":105,  "bc_g1":0.530,"bc_g7":0.267,"type":"match"},
    {"id":"n_cc_140_264",    "mfg":"Nosler", "series":"Custom Comp.", "cal":0.264,"wt":140,  "bc_g1":0.612,"bc_g7":0.309,"type":"match"},
    {"id":"n_cc_168_308",    "mfg":"Nosler", "series":"Custom Comp.", "cal":0.308,"wt":168,  "bc_g1":0.450,"bc_g7":0.227,"type":"match"},
    {"id":"n_cc_175_308",    "mfg":"Nosler", "series":"Custom Comp.", "cal":0.308,"wt":175,  "bc_g1":0.505,"bc_g7":0.255,"type":"match"},

    # ════════════════════════════════════════════════════════════════
    # SIERRA
    # ════════════════════════════════════════════════════════════════
    # MatchKing (HPBT)
    {"id":"s_mk_52_224",     "mfg":"Sierra", "series":"MatchKing",   "cal":0.224,"wt":52,   "bc_g1":0.228,"bc_g7":0.115,"type":"match"},
    {"id":"s_mk_53_224",     "mfg":"Sierra", "series":"MatchKing",   "cal":0.224,"wt":53,   "bc_g1":0.230,"bc_g7":0.116,"type":"match"},
    {"id":"s_mk_69_224",     "mfg":"Sierra", "series":"MatchKing",   "cal":0.224,"wt":69,   "bc_g1":0.301,"bc_g7":0.152,"type":"match"},
    {"id":"s_mk_77_224",     "mfg":"Sierra", "series":"MatchKing",   "cal":0.224,"wt":77,   "bc_g1":0.372,"bc_g7":0.188,"type":"match"},
    {"id":"s_mk_80_224",     "mfg":"Sierra", "series":"MatchKing",   "cal":0.224,"wt":80,   "bc_g1":0.420,"bc_g7":0.212,"type":"match"},
    {"id":"s_mk_107_243",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.243,"wt":107,  "bc_g1":0.527,"bc_g7":0.266,"type":"match"},
    {"id":"s_mk_123_264",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.264,"wt":123,  "bc_g1":0.510,"bc_g7":0.257,"type":"match"},
    {"id":"s_mk_142_264",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.264,"wt":142,  "bc_g1":0.595,"bc_g7":0.300,"type":"match"},
    {"id":"s_mk_135_277",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.277,"wt":135,  "bc_g1":0.465,"bc_g7":0.234,"type":"match"},
    {"id":"s_mk_168_284",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.284,"wt":168,  "bc_g1":0.620,"bc_g7":0.313,"type":"match"},
    {"id":"s_mk_175_284",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.284,"wt":175,  "bc_g1":0.650,"bc_g7":0.328,"type":"match"},
    {"id":"s_mk_155_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":155,  "bc_g1":0.440,"bc_g7":0.222,"type":"match"},
    {"id":"s_mk_168_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":168,  "bc_g1":0.462,"bc_g7":0.233,"type":"match"},
    {"id":"s_mk_175_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":175,  "bc_g1":0.505,"bc_g7":0.255,"type":"match"},
    {"id":"s_mk_183_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":183,  "bc_g1":0.554,"bc_g7":0.279,"type":"match"},
    {"id":"s_mk_185_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":185,  "bc_g1":0.547,"bc_g7":0.276,"type":"match"},
    {"id":"s_mk_190_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":190,  "bc_g1":0.533,"bc_g7":0.269,"type":"match"},
    {"id":"s_mk_200_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":200,  "bc_g1":0.597,"bc_g7":0.301,"type":"match"},
    {"id":"s_mk_220_308",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.308,"wt":220,  "bc_g1":0.629,"bc_g7":0.317,"type":"match"},
    {"id":"s_mk_300_338",    "mfg":"Sierra", "series":"MatchKing",   "cal":0.338,"wt":300,  "bc_g1":0.768,"bc_g7":0.387,"type":"match"},
    # Tipped MatchKing (TMK)
    {"id":"s_tmk_69_224",    "mfg":"Sierra", "series":"Tipped MK",   "cal":0.224,"wt":69,   "bc_g1":0.390,"bc_g7":0.197,"type":"match"},
    {"id":"s_tmk_77_224",    "mfg":"Sierra", "series":"Tipped MK",   "cal":0.224,"wt":77,   "bc_g1":0.420,"bc_g7":0.212,"type":"match"},
    {"id":"s_tmk_130_264",   "mfg":"Sierra", "series":"Tipped MK",   "cal":0.264,"wt":130,  "bc_g1":0.562,"bc_g7":0.283,"type":"match"},
    {"id":"s_tmk_140_264",   "mfg":"Sierra", "series":"Tipped MK",   "cal":0.264,"wt":140,  "bc_g1":0.610,"bc_g7":0.308,"type":"match"},
    {"id":"s_tmk_183_284",   "mfg":"Sierra", "series":"Tipped MK",   "cal":0.284,"wt":183,  "bc_g1":0.700,"bc_g7":0.353,"type":"match"},
    {"id":"s_tmk_168_308",   "mfg":"Sierra", "series":"Tipped MK",   "cal":0.308,"wt":168,  "bc_g1":0.530,"bc_g7":0.267,"type":"match"},
    {"id":"s_tmk_175_308",   "mfg":"Sierra", "series":"Tipped MK",   "cal":0.308,"wt":175,  "bc_g1":0.560,"bc_g7":0.282,"type":"match"},
    {"id":"s_tmk_185_308",   "mfg":"Sierra", "series":"Tipped MK",   "cal":0.308,"wt":185,  "bc_g1":0.620,"bc_g7":0.313,"type":"match"},
    {"id":"s_tmk_200_308",   "mfg":"Sierra", "series":"Tipped MK",   "cal":0.308,"wt":200,  "bc_g1":0.650,"bc_g7":0.328,"type":"match"},
    # GameKing (hunting HPBT/SBT)
    {"id":"s_gk_85_243",     "mfg":"Sierra", "series":"GameKing",    "cal":0.243,"wt":85,   "bc_g1":0.378,"bc_g7":0.191,"type":"hunting"},
    {"id":"s_gk_100_243",    "mfg":"Sierra", "series":"GameKing",    "cal":0.243,"wt":100,  "bc_g1":0.430,"bc_g7":0.217,"type":"hunting"},
    {"id":"s_gk_120_264",    "mfg":"Sierra", "series":"GameKing",    "cal":0.264,"wt":120,  "bc_g1":0.458,"bc_g7":0.231,"type":"hunting"},
    {"id":"s_gk_140_264",    "mfg":"Sierra", "series":"GameKing",    "cal":0.264,"wt":140,  "bc_g1":0.540,"bc_g7":0.272,"type":"hunting"},
    {"id":"s_gk_130_277",    "mfg":"Sierra", "series":"GameKing",    "cal":0.277,"wt":130,  "bc_g1":0.422,"bc_g7":0.213,"type":"hunting"},
    {"id":"s_gk_140_277",    "mfg":"Sierra", "series":"GameKing",    "cal":0.277,"wt":140,  "bc_g1":0.456,"bc_g7":0.230,"type":"hunting"},
    {"id":"s_gk_150_284",    "mfg":"Sierra", "series":"GameKing",    "cal":0.284,"wt":150,  "bc_g1":0.460,"bc_g7":0.232,"type":"hunting"},
    {"id":"s_gk_160_284",    "mfg":"Sierra", "series":"GameKing",    "cal":0.284,"wt":160,  "bc_g1":0.519,"bc_g7":0.262,"type":"hunting"},
    {"id":"s_gk_168_284",    "mfg":"Sierra", "series":"GameKing",    "cal":0.284,"wt":168,  "bc_g1":0.540,"bc_g7":0.272,"type":"hunting"},
    {"id":"s_gk_175_284",    "mfg":"Sierra", "series":"GameKing",    "cal":0.284,"wt":175,  "bc_g1":0.565,"bc_g7":0.285,"type":"hunting"},
    {"id":"s_gk_150_308",    "mfg":"Sierra", "series":"GameKing",    "cal":0.308,"wt":150,  "bc_g1":0.390,"bc_g7":0.197,"type":"hunting"},
    {"id":"s_gk_165_308",    "mfg":"Sierra", "series":"GameKing",    "cal":0.308,"wt":165,  "bc_g1":0.447,"bc_g7":0.225,"type":"hunting"},
    {"id":"s_gk_180_308",    "mfg":"Sierra", "series":"GameKing",    "cal":0.308,"wt":180,  "bc_g1":0.501,"bc_g7":0.253,"type":"hunting"},
    {"id":"s_gk_200_308",    "mfg":"Sierra", "series":"GameKing",    "cal":0.308,"wt":200,  "bc_g1":0.557,"bc_g7":0.281,"type":"hunting"},
    {"id":"s_gk_220_308",    "mfg":"Sierra", "series":"GameKing",    "cal":0.308,"wt":220,  "bc_g1":0.589,"bc_g7":0.297,"type":"hunting"},
    # BlitzKing (varmint)
    {"id":"s_bk_40_224",     "mfg":"Sierra", "series":"BlitzKing",   "cal":0.224,"wt":40,   "bc_g1":0.196,"bc_g7":0.099,"type":"varmint"},
    {"id":"s_bk_50_224",     "mfg":"Sierra", "series":"BlitzKing",   "cal":0.224,"wt":50,   "bc_g1":0.238,"bc_g7":0.120,"type":"varmint"},
    {"id":"s_bk_55_224",     "mfg":"Sierra", "series":"BlitzKing",   "cal":0.224,"wt":55,   "bc_g1":0.271,"bc_g7":0.137,"type":"varmint"},
    {"id":"s_bk_55_243",     "mfg":"Sierra", "series":"BlitzKing",   "cal":0.243,"wt":55,   "bc_g1":0.276,"bc_g7":0.139,"type":"varmint"},
    {"id":"s_bk_60_243",     "mfg":"Sierra", "series":"BlitzKing",   "cal":0.243,"wt":60,   "bc_g1":0.290,"bc_g7":0.146,"type":"varmint"},

    # ════════════════════════════════════════════════════════════════
    # BERGER
    # ════════════════════════════════════════════════════════════════
    # Hybrid Target
    {"id":"b_ht_80_224",     "mfg":"Berger", "series":"Hybrid Target","cal":0.224,"wt":80,   "bc_g1":0.414,"bc_g7":0.209,"type":"match"},
    {"id":"b_ht_105_243",    "mfg":"Berger", "series":"Hybrid Target","cal":0.243,"wt":105,  "bc_g1":0.530,"bc_g7":0.267,"type":"match"},
    {"id":"b_ht_109_243",    "mfg":"Berger", "series":"Hybrid Target","cal":0.243,"wt":109,  "bc_g1":0.550,"bc_g7":0.277,"type":"match"},
    {"id":"b_ht_130_264",    "mfg":"Berger", "series":"Hybrid Target","cal":0.264,"wt":130,  "bc_g1":0.574,"bc_g7":0.289,"type":"match"},
    {"id":"b_ht_140_264",    "mfg":"Berger", "series":"Hybrid Target","cal":0.264,"wt":140,  "bc_g1":0.617,"bc_g7":0.311,"type":"match"},
    {"id":"b_ht_153_264",    "mfg":"Berger", "series":"Hybrid Target","cal":0.264,"wt":153,  "bc_g1":0.704,"bc_g7":0.355,"type":"match"},
    {"id":"b_ht_168_284",    "mfg":"Berger", "series":"Hybrid Target","cal":0.284,"wt":168,  "bc_g1":0.640,"bc_g7":0.323,"type":"match"},
    {"id":"b_ht_180_284",    "mfg":"Berger", "series":"Hybrid Target","cal":0.284,"wt":180,  "bc_g1":0.684,"bc_g7":0.345,"type":"match"},
    {"id":"b_ht_195_284",    "mfg":"Berger", "series":"Hybrid Target","cal":0.284,"wt":195,  "bc_g1":0.740,"bc_g7":0.373,"type":"match"},
    {"id":"b_ht_185_308",    "mfg":"Berger", "series":"Hybrid Target","cal":0.308,"wt":185,  "bc_g1":0.569,"bc_g7":0.287,"type":"match"},
    {"id":"b_ht_200_308",    "mfg":"Berger", "series":"Hybrid Target","cal":0.308,"wt":200,  "bc_g1":0.618,"bc_g7":0.312,"type":"match"},
    {"id":"b_ht_205_308",    "mfg":"Berger", "series":"Hybrid Target","cal":0.308,"wt":205,  "bc_g1":0.640,"bc_g7":0.323,"type":"match"},
    {"id":"b_ht_215_308",    "mfg":"Berger", "series":"Hybrid Target","cal":0.308,"wt":215,  "bc_g1":0.730,"bc_g7":0.368,"type":"match"},
    {"id":"b_ht_230_308",    "mfg":"Berger", "series":"Hybrid Target","cal":0.308,"wt":230,  "bc_g1":0.743,"bc_g7":0.375,"type":"match"},
    {"id":"b_ht_300_338",    "mfg":"Berger", "series":"Hybrid Target","cal":0.338,"wt":300,  "bc_g1":0.818,"bc_g7":0.413,"type":"match"},
    # VLD Hunting
    {"id":"b_vldh_95_243",   "mfg":"Berger", "series":"VLD Hunting",  "cal":0.243,"wt":95,   "bc_g1":0.480,"bc_g7":0.242,"type":"hunting"},
    {"id":"b_vldh_130_264",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.264,"wt":130,  "bc_g1":0.566,"bc_g7":0.285,"type":"hunting"},
    {"id":"b_vldh_140_264",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.264,"wt":140,  "bc_g1":0.612,"bc_g7":0.309,"type":"hunting"},
    {"id":"b_vldh_130_277",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.277,"wt":130,  "bc_g1":0.482,"bc_g7":0.243,"type":"hunting"},
    {"id":"b_vldh_140_277",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.277,"wt":140,  "bc_g1":0.531,"bc_g7":0.268,"type":"hunting"},
    {"id":"b_vldh_140_284",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.284,"wt":140,  "bc_g1":0.510,"bc_g7":0.257,"type":"hunting"},
    {"id":"b_vldh_150_284",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.284,"wt":150,  "bc_g1":0.530,"bc_g7":0.267,"type":"hunting"},
    {"id":"b_vldh_168_284",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.284,"wt":168,  "bc_g1":0.617,"bc_g7":0.311,"type":"hunting"},
    {"id":"b_vldh_175_284",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.284,"wt":175,  "bc_g1":0.617,"bc_g7":0.311,"type":"hunting"},
    {"id":"b_vldh_180_284",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.284,"wt":180,  "bc_g1":0.659,"bc_g7":0.332,"type":"hunting"},
    {"id":"b_vldh_168_308",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.308,"wt":168,  "bc_g1":0.480,"bc_g7":0.242,"type":"hunting"},
    {"id":"b_vldh_175_308",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.308,"wt":175,  "bc_g1":0.504,"bc_g7":0.254,"type":"hunting"},
    {"id":"b_vldh_185_308",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.308,"wt":185,  "bc_g1":0.552,"bc_g7":0.278,"type":"hunting"},
    {"id":"b_vldh_210_308",  "mfg":"Berger", "series":"VLD Hunting",  "cal":0.308,"wt":210,  "bc_g1":0.640,"bc_g7":0.323,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # BARNES
    # ════════════════════════════════════════════════════════════════
    # TTSX (Tipped Triple Shock X — lead-free hunting)
    {"id":"br_ttsx_55_224",  "mfg":"Barnes", "series":"TTSX",        "cal":0.224,"wt":55,   "bc_g1":0.267,"bc_g7":0.135,"type":"hunting"},
    {"id":"br_ttsx_80_243",  "mfg":"Barnes", "series":"TTSX",        "cal":0.243,"wt":80,   "bc_g1":0.355,"bc_g7":0.179,"type":"hunting"},
    {"id":"br_ttsx_85_243",  "mfg":"Barnes", "series":"TTSX",        "cal":0.243,"wt":85,   "bc_g1":0.368,"bc_g7":0.186,"type":"hunting"},
    {"id":"br_ttsx_120_264", "mfg":"Barnes", "series":"TTSX",        "cal":0.264,"wt":120,  "bc_g1":0.440,"bc_g7":0.222,"type":"hunting"},
    {"id":"br_ttsx_127_264", "mfg":"Barnes", "series":"TTSX",        "cal":0.264,"wt":127,  "bc_g1":0.468,"bc_g7":0.236,"type":"hunting"},
    {"id":"br_ttsx_130_277", "mfg":"Barnes", "series":"TTSX",        "cal":0.277,"wt":130,  "bc_g1":0.416,"bc_g7":0.210,"type":"hunting"},
    {"id":"br_ttsx_140_277", "mfg":"Barnes", "series":"TTSX",        "cal":0.277,"wt":140,  "bc_g1":0.462,"bc_g7":0.233,"type":"hunting"},
    {"id":"br_ttsx_120_284", "mfg":"Barnes", "series":"TTSX",        "cal":0.284,"wt":120,  "bc_g1":0.409,"bc_g7":0.206,"type":"hunting"},
    {"id":"br_ttsx_140_284", "mfg":"Barnes", "series":"TTSX",        "cal":0.284,"wt":140,  "bc_g1":0.467,"bc_g7":0.235,"type":"hunting"},
    {"id":"br_ttsx_150_284", "mfg":"Barnes", "series":"TTSX",        "cal":0.284,"wt":150,  "bc_g1":0.498,"bc_g7":0.251,"type":"hunting"},
    {"id":"br_ttsx_160_284", "mfg":"Barnes", "series":"TTSX",        "cal":0.284,"wt":160,  "bc_g1":0.531,"bc_g7":0.268,"type":"hunting"},
    {"id":"br_ttsx_130_308", "mfg":"Barnes", "series":"TTSX",        "cal":0.308,"wt":130,  "bc_g1":0.340,"bc_g7":0.172,"type":"hunting"},
    {"id":"br_ttsx_150_308", "mfg":"Barnes", "series":"TTSX",        "cal":0.308,"wt":150,  "bc_g1":0.398,"bc_g7":0.201,"type":"hunting"},
    {"id":"br_ttsx_165_308", "mfg":"Barnes", "series":"TTSX",        "cal":0.308,"wt":165,  "bc_g1":0.436,"bc_g7":0.220,"type":"hunting"},
    {"id":"br_ttsx_168_308", "mfg":"Barnes", "series":"TTSX",        "cal":0.308,"wt":168,  "bc_g1":0.452,"bc_g7":0.228,"type":"hunting"},
    {"id":"br_ttsx_180_308", "mfg":"Barnes", "series":"TTSX",        "cal":0.308,"wt":180,  "bc_g1":0.486,"bc_g7":0.245,"type":"hunting"},
    {"id":"br_ttsx_210_338", "mfg":"Barnes", "series":"TTSX",        "cal":0.338,"wt":210,  "bc_g1":0.557,"bc_g7":0.281,"type":"hunting"},
    {"id":"br_ttsx_225_338", "mfg":"Barnes", "series":"TTSX",        "cal":0.338,"wt":225,  "bc_g1":0.597,"bc_g7":0.301,"type":"hunting"},
    {"id":"br_ttsx_250_338", "mfg":"Barnes", "series":"TTSX",        "cal":0.338,"wt":250,  "bc_g1":0.654,"bc_g7":0.330,"type":"hunting"},
    # LRX (Long-Range X)
    {"id":"br_lrx_127_264",  "mfg":"Barnes", "series":"LRX",         "cal":0.264,"wt":127,  "bc_g1":0.468,"bc_g7":0.236,"type":"hunting"},
    {"id":"br_lrx_145_284",  "mfg":"Barnes", "series":"LRX",         "cal":0.284,"wt":145,  "bc_g1":0.528,"bc_g7":0.266,"type":"hunting"},
    {"id":"br_lrx_168_284",  "mfg":"Barnes", "series":"LRX",         "cal":0.284,"wt":168,  "bc_g1":0.617,"bc_g7":0.311,"type":"hunting"},
    {"id":"br_lrx_175_308",  "mfg":"Barnes", "series":"LRX",         "cal":0.308,"wt":175,  "bc_g1":0.560,"bc_g7":0.282,"type":"hunting"},
    {"id":"br_lrx_190_308",  "mfg":"Barnes", "series":"LRX",         "cal":0.308,"wt":190,  "bc_g1":0.601,"bc_g7":0.303,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # SPEER
    # ════════════════════════════════════════════════════════════════
    # Hot-Cor (classic hunting spitzer)
    {"id":"sp_hc_52_224",    "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.224,"wt":52,   "bc_g1":0.220,"bc_g7":0.111,"type":"match"},
    {"id":"sp_hc_85_243",    "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.243,"wt":85,   "bc_g1":0.349,"bc_g7":0.176,"type":"hunting"},
    {"id":"sp_hc_100_243",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.243,"wt":100,  "bc_g1":0.384,"bc_g7":0.194,"type":"hunting"},
    {"id":"sp_hc_120_264",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.264,"wt":120,  "bc_g1":0.426,"bc_g7":0.215,"type":"hunting"},
    {"id":"sp_hc_130_264",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.264,"wt":130,  "bc_g1":0.469,"bc_g7":0.236,"type":"hunting"},
    {"id":"sp_hc_130_277",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.277,"wt":130,  "bc_g1":0.416,"bc_g7":0.210,"type":"hunting"},
    {"id":"sp_hc_150_277",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.277,"wt":150,  "bc_g1":0.453,"bc_g7":0.228,"type":"hunting"},
    {"id":"sp_hc_145_284",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.284,"wt":145,  "bc_g1":0.456,"bc_g7":0.230,"type":"hunting"},
    {"id":"sp_hc_160_284",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.284,"wt":160,  "bc_g1":0.492,"bc_g7":0.248,"type":"hunting"},
    {"id":"sp_hc_175_284",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.284,"wt":175,  "bc_g1":0.519,"bc_g7":0.262,"type":"hunting"},
    {"id":"sp_hc_150_308",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.308,"wt":150,  "bc_g1":0.376,"bc_g7":0.190,"type":"hunting"},
    {"id":"sp_hc_165_308",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.308,"wt":165,  "bc_g1":0.431,"bc_g7":0.217,"type":"hunting"},
    {"id":"sp_hc_180_308",   "mfg":"Speer",  "series":"Hot-Cor",     "cal":0.308,"wt":180,  "bc_g1":0.474,"bc_g7":0.239,"type":"hunting"},
    # Grand Slam
    {"id":"sp_gs_160_284",   "mfg":"Speer",  "series":"Grand Slam",  "cal":0.284,"wt":160,  "bc_g1":0.492,"bc_g7":0.248,"type":"hunting"},
    {"id":"sp_gs_175_284",   "mfg":"Speer",  "series":"Grand Slam",  "cal":0.284,"wt":175,  "bc_g1":0.519,"bc_g7":0.261,"type":"hunting"},
    {"id":"sp_gs_165_308",   "mfg":"Speer",  "series":"Grand Slam",  "cal":0.308,"wt":165,  "bc_g1":0.437,"bc_g7":0.220,"type":"hunting"},
    {"id":"sp_gs_180_308",   "mfg":"Speer",  "series":"Grand Slam",  "cal":0.308,"wt":180,  "bc_g1":0.474,"bc_g7":0.239,"type":"hunting"},
    {"id":"sp_gs_200_308",   "mfg":"Speer",  "series":"Grand Slam",  "cal":0.308,"wt":200,  "bc_g1":0.546,"bc_g7":0.275,"type":"hunting"},
    # Gold Dot (rifle)
    {"id":"sp_gd_150_308",   "mfg":"Speer",  "series":"Gold Dot",    "cal":0.308,"wt":150,  "bc_g1":0.390,"bc_g7":0.197,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # HORNADY — ADDITIONAL SERIES
    # (InterLock, InterBond, DGX Bonded, DGS — widely stocked in SA)
    # ════════════════════════════════════════════════════════════════
    # InterLock SP/BTSP (classic affordable hunting bullet — #1 seller in SA)
    {"id":"h_il_100_243",  "mfg":"Hornady","series":"InterLock",    "cal":0.243,"wt":100,  "bc_g1":0.351,"bc_g7":0.177,"type":"hunting"},
    {"id":"h_il_129_264",  "mfg":"Hornady","series":"InterLock",    "cal":0.264,"wt":129,  "bc_g1":0.460,"bc_g7":0.232,"type":"hunting"},
    {"id":"h_il_140_264",  "mfg":"Hornady","series":"InterLock",    "cal":0.264,"wt":140,  "bc_g1":0.490,"bc_g7":0.247,"type":"hunting"},
    {"id":"h_il_130_277",  "mfg":"Hornady","series":"InterLock",    "cal":0.277,"wt":130,  "bc_g1":0.365,"bc_g7":0.184,"type":"hunting"},
    {"id":"h_il_150_277",  "mfg":"Hornady","series":"InterLock",    "cal":0.277,"wt":150,  "bc_g1":0.476,"bc_g7":0.240,"type":"hunting"},
    {"id":"h_il_150_308",  "mfg":"Hornady","series":"InterLock",    "cal":0.308,"wt":150,  "bc_g1":0.338,"bc_g7":0.171,"type":"hunting"},
    {"id":"h_il_165_308",  "mfg":"Hornady","series":"InterLock",    "cal":0.308,"wt":165,  "bc_g1":0.410,"bc_g7":0.207,"type":"hunting"},
    {"id":"h_il_180_308",  "mfg":"Hornady","series":"InterLock",    "cal":0.308,"wt":180,  "bc_g1":0.452,"bc_g7":0.228,"type":"hunting"},
    {"id":"h_il_220_308",  "mfg":"Hornady","series":"InterLock",    "cal":0.308,"wt":220,  "bc_g1":0.234,"bc_g7":0.118,"type":"hunting"},
    {"id":"h_il_225_338",  "mfg":"Hornady","series":"InterLock",    "cal":0.338,"wt":225,  "bc_g1":0.558,"bc_g7":0.281,"type":"hunting"},
    {"id":"h_il_270_375",  "mfg":"Hornady","series":"InterLock",    "cal":0.375,"wt":270,  "bc_g1":0.249,"bc_g7":0.126,"type":"hunting"},
    {"id":"h_il_300_375",  "mfg":"Hornady","series":"InterLock",    "cal":0.375,"wt":300,  "bc_g1":0.304,"bc_g7":0.153,"type":"hunting"},
    {"id":"h_il_286_366",  "mfg":"Hornady","series":"InterLock",    "cal":0.366,"wt":286,  "bc_g1":0.390,"bc_g7":0.197,"type":"hunting"},
    # InterBond (bonded core — deep penetration on plains game)
    {"id":"h_ib_140_264",  "mfg":"Hornady","series":"InterBond",    "cal":0.264,"wt":140,  "bc_g1":0.550,"bc_g7":0.277,"type":"hunting"},
    {"id":"h_ib_130_277",  "mfg":"Hornady","series":"InterBond",    "cal":0.277,"wt":130,  "bc_g1":0.388,"bc_g7":0.196,"type":"hunting"},
    {"id":"h_ib_150_277",  "mfg":"Hornady","series":"InterBond",    "cal":0.277,"wt":150,  "bc_g1":0.478,"bc_g7":0.241,"type":"hunting"},
    {"id":"h_ib_165_308",  "mfg":"Hornady","series":"InterBond",    "cal":0.308,"wt":165,  "bc_g1":0.447,"bc_g7":0.226,"type":"hunting"},
    {"id":"h_ib_180_308",  "mfg":"Hornady","series":"InterBond",    "cal":0.308,"wt":180,  "bc_g1":0.480,"bc_g7":0.242,"type":"hunting"},
    # DGX Bonded (Dangerous Game eXpanding — Africa first-shot bullet)
    {"id":"h_dgx_270_375", "mfg":"Hornady","series":"DGX Bonded",   "cal":0.375,"wt":270,  "bc_g1":0.248,"bc_g7":0.125,"type":"hunting"},
    {"id":"h_dgx_300_375", "mfg":"Hornady","series":"DGX Bonded",   "cal":0.375,"wt":300,  "bc_g1":0.285,"bc_g7":0.144,"type":"hunting"},
    {"id":"h_dgx_400_416", "mfg":"Hornady","series":"DGX Bonded",   "cal":0.416,"wt":400,  "bc_g1":0.290,"bc_g7":0.146,"type":"hunting"},
    {"id":"h_dgx_500_458", "mfg":"Hornady","series":"DGX Bonded",   "cal":0.458,"wt":500,  "bc_g1":0.330,"bc_g7":0.166,"type":"hunting"},
    # DGS (Dangerous Game Solid — FMJ follow-up shot on dangerous game)
    {"id":"h_dgs_300_375", "mfg":"Hornady","series":"DGS",          "cal":0.375,"wt":300,  "bc_g1":0.275,"bc_g7":0.139,"type":"hunting"},
    {"id":"h_dgs_400_416", "mfg":"Hornady","series":"DGS",          "cal":0.416,"wt":400,  "bc_g1":0.280,"bc_g7":0.141,"type":"hunting"},
    {"id":"h_dgs_500_458", "mfg":"Hornady","series":"DGS",          "cal":0.458,"wt":500,  "bc_g1":0.310,"bc_g7":0.156,"type":"hunting"},
    # FMJ (practice / target)
    {"id":"h_fmj_55_224",  "mfg":"Hornady","series":"FMJ",          "cal":0.224,"wt":55,   "bc_g1":0.235,"bc_g7":0.118,"type":"match"},
    {"id":"h_fmj_150_308", "mfg":"Hornady","series":"FMJ",          "cal":0.308,"wt":150,  "bc_g1":0.338,"bc_g7":0.171,"type":"match"},
    {"id":"h_fmj_174_308", "mfg":"Hornady","series":"FMJ",          "cal":0.308,"wt":174,  "bc_g1":0.484,"bc_g7":0.244,"type":"match"},

    # ════════════════════════════════════════════════════════════════
    # SIERRA — ProHunter SP + GameKing .338/.375
    # (ProHunter is the affordable go-to hunting bullet in SA)
    # ════════════════════════════════════════════════════════════════
    # ProHunter (soft-point — widely available, good terminal performance)
    {"id":"s_ph_70_243",   "mfg":"Sierra", "series":"ProHunter",    "cal":0.243,"wt":70,   "bc_g1":0.276,"bc_g7":0.139,"type":"hunting"},
    {"id":"s_ph_85_243",   "mfg":"Sierra", "series":"ProHunter",    "cal":0.243,"wt":85,   "bc_g1":0.338,"bc_g7":0.171,"type":"hunting"},
    {"id":"s_ph_100_243",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.243,"wt":100,  "bc_g1":0.400,"bc_g7":0.202,"type":"hunting"},
    {"id":"s_ph_120_264",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.264,"wt":120,  "bc_g1":0.421,"bc_g7":0.212,"type":"hunting"},
    {"id":"s_ph_140_264",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.264,"wt":140,  "bc_g1":0.509,"bc_g7":0.257,"type":"hunting"},
    {"id":"s_ph_130_277",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.277,"wt":130,  "bc_g1":0.393,"bc_g7":0.198,"type":"hunting"},
    {"id":"s_ph_150_277",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.277,"wt":150,  "bc_g1":0.450,"bc_g7":0.227,"type":"hunting"},
    {"id":"s_ph_150_308",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.308,"wt":150,  "bc_g1":0.360,"bc_g7":0.182,"type":"hunting"},
    {"id":"s_ph_165_308",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.308,"wt":165,  "bc_g1":0.405,"bc_g7":0.204,"type":"hunting"},
    {"id":"s_ph_180_308",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.308,"wt":180,  "bc_g1":0.452,"bc_g7":0.228,"type":"hunting"},
    {"id":"s_ph_200_308",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.308,"wt":200,  "bc_g1":0.485,"bc_g7":0.245,"type":"hunting"},
    {"id":"s_ph_300_375",  "mfg":"Sierra", "series":"ProHunter",    "cal":0.375,"wt":300,  "bc_g1":0.394,"bc_g7":0.199,"type":"hunting"},
    # GameKing — .338 caliber (missing from main block)
    {"id":"s_gk_215_338",  "mfg":"Sierra", "series":"GameKing",     "cal":0.338,"wt":215,  "bc_g1":0.476,"bc_g7":0.240,"type":"hunting"},
    {"id":"s_gk_225_338",  "mfg":"Sierra", "series":"GameKing",     "cal":0.338,"wt":225,  "bc_g1":0.519,"bc_g7":0.262,"type":"hunting"},
    {"id":"s_gk_250_338",  "mfg":"Sierra", "series":"GameKing",     "cal":0.338,"wt":250,  "bc_g1":0.567,"bc_g7":0.286,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # BARNES — TSX (original lead-free solid copper; no polymer tip)
    # Widely used in SA where lead-free bullets are preferred near
    # water sources; proven track record on buffalo and plains game
    # ════════════════════════════════════════════════════════════════
    {"id":"br_tsx_165_308", "mfg":"Barnes","series":"TSX",          "cal":0.308,"wt":165,  "bc_g1":0.397,"bc_g7":0.200,"type":"hunting"},
    {"id":"br_tsx_180_308", "mfg":"Barnes","series":"TSX",          "cal":0.308,"wt":180,  "bc_g1":0.430,"bc_g7":0.217,"type":"hunting"},
    {"id":"br_tsx_270_375", "mfg":"Barnes","series":"TSX",          "cal":0.375,"wt":270,  "bc_g1":0.345,"bc_g7":0.174,"type":"hunting"},
    {"id":"br_tsx_300_375", "mfg":"Barnes","series":"TSX",          "cal":0.375,"wt":300,  "bc_g1":0.398,"bc_g7":0.201,"type":"hunting"},
    {"id":"br_tsx_400_416", "mfg":"Barnes","series":"TSX",          "cal":0.416,"wt":400,  "bc_g1":0.340,"bc_g7":0.171,"type":"hunting"},
    {"id":"br_tsx_500_458", "mfg":"Barnes","series":"TSX",          "cal":0.458,"wt":500,  "bc_g1":0.390,"bc_g7":0.197,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # WOODLEIGH (Australian — the go-to dangerous-game bullet in
    # southern Africa; used on buffalo, lion, leopard, elephant)
    # ════════════════════════════════════════════════════════════════
    # Weldcore Protected Point (PP) — controlled expanding
    {"id":"wl_pp_250_366",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.366,"wt":250,  "bc_g1":0.338,"bc_g7":0.170,"type":"hunting"},
    {"id":"wl_pp_286_366",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.366,"wt":286,  "bc_g1":0.362,"bc_g7":0.183,"type":"hunting"},
    {"id":"wl_pp_235_375",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.375,"wt":235,  "bc_g1":0.280,"bc_g7":0.141,"type":"hunting"},
    {"id":"wl_pp_270_375",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.375,"wt":270,  "bc_g1":0.312,"bc_g7":0.157,"type":"hunting"},
    {"id":"wl_pp_300_375",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.375,"wt":300,  "bc_g1":0.350,"bc_g7":0.176,"type":"hunting"},
    {"id":"wl_pp_400_416",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.416,"wt":400,  "bc_g1":0.295,"bc_g7":0.149,"type":"hunting"},
    {"id":"wl_pp_400_458",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.458,"wt":400,  "bc_g1":0.228,"bc_g7":0.115,"type":"hunting"},
    {"id":"wl_pp_500_458",  "mfg":"Woodleigh","series":"Weldcore PP",  "cal":0.458,"wt":500,  "bc_g1":0.295,"bc_g7":0.149,"type":"hunting"},
    # Hydro Solid (FMJ-type — follow-up shots on dangerous game)
    {"id":"wl_hs_286_366",  "mfg":"Woodleigh","series":"Hydro Solid",  "cal":0.366,"wt":286,  "bc_g1":0.325,"bc_g7":0.164,"type":"hunting"},
    {"id":"wl_hs_300_375",  "mfg":"Woodleigh","series":"Hydro Solid",  "cal":0.375,"wt":300,  "bc_g1":0.260,"bc_g7":0.131,"type":"hunting"},
    {"id":"wl_hs_400_416",  "mfg":"Woodleigh","series":"Hydro Solid",  "cal":0.416,"wt":400,  "bc_g1":0.280,"bc_g7":0.141,"type":"hunting"},
    {"id":"wl_hs_500_458",  "mfg":"Woodleigh","series":"Hydro Solid",  "cal":0.458,"wt":500,  "bc_g1":0.270,"bc_g7":0.136,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # SWIFT SCIROCCO II (bonded polymer-tip; exceptional long-range
    # terminal performance — popular choice for SA plains game)
    # ════════════════════════════════════════════════════════════════
    {"id":"sw_sc_90_243",   "mfg":"Swift",  "series":"Scirocco II",  "cal":0.243,"wt":90,   "bc_g1":0.385,"bc_g7":0.194,"type":"hunting"},
    {"id":"sw_sc_130_264",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.264,"wt":130,  "bc_g1":0.571,"bc_g7":0.288,"type":"hunting"},
    {"id":"sw_sc_130_277",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.277,"wt":130,  "bc_g1":0.475,"bc_g7":0.239,"type":"hunting"},
    {"id":"sw_sc_150_277",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.277,"wt":150,  "bc_g1":0.520,"bc_g7":0.262,"type":"hunting"},
    {"id":"sw_sc_150_284",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.284,"wt":150,  "bc_g1":0.543,"bc_g7":0.274,"type":"hunting"},
    {"id":"sw_sc_175_284",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.284,"wt":175,  "bc_g1":0.629,"bc_g7":0.317,"type":"hunting"},
    {"id":"sw_sc_150_308",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.308,"wt":150,  "bc_g1":0.435,"bc_g7":0.219,"type":"hunting"},
    {"id":"sw_sc_165_308",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.308,"wt":165,  "bc_g1":0.471,"bc_g7":0.237,"type":"hunting"},
    {"id":"sw_sc_180_308",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.308,"wt":180,  "bc_g1":0.520,"bc_g7":0.262,"type":"hunting"},
    {"id":"sw_sc_250_338",  "mfg":"Swift",  "series":"Scirocco II",  "cal":0.338,"wt":250,  "bc_g1":0.660,"bc_g7":0.333,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # NORMA — Oryx (bonded SP) + Bondstrike (LR hunting)
    # Norma Oryx is widely available in SA and extremely popular for
    # kudu, gemsbok, wildebeest; Bondstrike for long-range plains game
    # ════════════════════════════════════════════════════════════════
    # Oryx (bonded soft-point — reliable expansion on game at all ranges)
    {"id":"nr_oryx_100_243","mfg":"Norma", "series":"Oryx",          "cal":0.243,"wt":100,  "bc_g1":0.356,"bc_g7":0.179,"type":"hunting"},
    {"id":"nr_oryx_129_264","mfg":"Norma", "series":"Oryx",          "cal":0.264,"wt":129,  "bc_g1":0.436,"bc_g7":0.220,"type":"hunting"},
    {"id":"nr_oryx_143_264","mfg":"Norma", "series":"Oryx",          "cal":0.264,"wt":143,  "bc_g1":0.472,"bc_g7":0.238,"type":"hunting"},
    {"id":"nr_oryx_130_277","mfg":"Norma", "series":"Oryx",          "cal":0.277,"wt":130,  "bc_g1":0.412,"bc_g7":0.208,"type":"hunting"},
    {"id":"nr_oryx_140_284","mfg":"Norma", "series":"Oryx",          "cal":0.284,"wt":140,  "bc_g1":0.432,"bc_g7":0.218,"type":"hunting"},
    {"id":"nr_oryx_156_284","mfg":"Norma", "series":"Oryx",          "cal":0.284,"wt":156,  "bc_g1":0.448,"bc_g7":0.226,"type":"hunting"},
    {"id":"nr_oryx_170_284","mfg":"Norma", "series":"Oryx",          "cal":0.284,"wt":170,  "bc_g1":0.490,"bc_g7":0.247,"type":"hunting"},
    {"id":"nr_oryx_165_308","mfg":"Norma", "series":"Oryx",          "cal":0.308,"wt":165,  "bc_g1":0.434,"bc_g7":0.219,"type":"hunting"},
    {"id":"nr_oryx_180_308","mfg":"Norma", "series":"Oryx",          "cal":0.308,"wt":180,  "bc_g1":0.472,"bc_g7":0.238,"type":"hunting"},
    {"id":"nr_oryx_200_308","mfg":"Norma", "series":"Oryx",          "cal":0.308,"wt":200,  "bc_g1":0.524,"bc_g7":0.264,"type":"hunting"},
    {"id":"nr_oryx_250_338","mfg":"Norma", "series":"Oryx",          "cal":0.338,"wt":250,  "bc_g1":0.595,"bc_g7":0.300,"type":"hunting"},
    {"id":"nr_oryx_300_375","mfg":"Norma", "series":"Oryx",          "cal":0.375,"wt":300,  "bc_g1":0.385,"bc_g7":0.194,"type":"hunting"},
    # Bondstrike (long-range polymer-tip bonded — Doppler-verified BCs)
    {"id":"nr_bs_143_264",  "mfg":"Norma", "series":"Bondstrike",    "cal":0.264,"wt":143,  "bc_g1":0.697,"bc_g7":0.351,"type":"hunting"},
    {"id":"nr_bs_170_284",  "mfg":"Norma", "series":"Bondstrike",    "cal":0.284,"wt":170,  "bc_g1":0.718,"bc_g7":0.362,"type":"hunting"},
    {"id":"nr_bs_180_308",  "mfg":"Norma", "series":"Bondstrike",    "cal":0.308,"wt":180,  "bc_g1":0.658,"bc_g7":0.332,"type":"hunting"},
    {"id":"nr_bs_300_338",  "mfg":"Norma", "series":"Bondstrike",    "cal":0.338,"wt":300,  "bc_g1":0.819,"bc_g7":0.413,"type":"hunting"},

    # ════════════════════════════════════════════════════════════════
    # PEREGRINE (South African manufacturer — lead-free monolithic)
    # PlainsMaster (VRG-4): polymer-tip expanding for plains game
    # BushMaster (VRG-3): solid penetrator for dangerous game
    # BCs estimated from published velocity/drop tables
    # ════════════════════════════════════════════════════════════════
    # PlainsMaster — all-purpose hunting, polymer tip, deep penetration
    {"id":"pg_pm_107_264",  "mfg":"Peregrine","series":"PlainsMaster","cal":0.264,"wt":107, "bc_g1":0.490,"bc_g7":0.247,"type":"hunting"},
    {"id":"pg_pm_140_284",  "mfg":"Peregrine","series":"PlainsMaster","cal":0.284,"wt":140, "bc_g1":0.530,"bc_g7":0.267,"type":"hunting"},
    {"id":"pg_pm_150_308",  "mfg":"Peregrine","series":"PlainsMaster","cal":0.308,"wt":150, "bc_g1":0.540,"bc_g7":0.272,"type":"hunting"},
    {"id":"pg_pm_168_308",  "mfg":"Peregrine","series":"PlainsMaster","cal":0.308,"wt":168, "bc_g1":0.595,"bc_g7":0.300,"type":"hunting"},
    {"id":"pg_pm_270_366",  "mfg":"Peregrine","series":"PlainsMaster","cal":0.366,"wt":270, "bc_g1":0.490,"bc_g7":0.247,"type":"hunting"},
    {"id":"pg_pm_300_375",  "mfg":"Peregrine","series":"PlainsMaster","cal":0.375,"wt":300, "bc_g1":0.420,"bc_g7":0.212,"type":"hunting"},
    # BushMaster — solid copper dangerous-game penetrator
    {"id":"pg_bm_180_308",  "mfg":"Peregrine","series":"BushMaster",  "cal":0.308,"wt":180, "bc_g1":0.420,"bc_g7":0.212,"type":"hunting"},
    {"id":"pg_bm_286_366",  "mfg":"Peregrine","series":"BushMaster",  "cal":0.366,"wt":286, "bc_g1":0.400,"bc_g7":0.202,"type":"hunting"},
    {"id":"pg_bm_300_375",  "mfg":"Peregrine","series":"BushMaster",  "cal":0.375,"wt":300, "bc_g1":0.370,"bc_g7":0.187,"type":"hunting"},
    {"id":"pg_bm_400_416",  "mfg":"Peregrine","series":"BushMaster",  "cal":0.416,"wt":400, "bc_g1":0.340,"bc_g7":0.171,"type":"hunting"},
]

# ── Ogive map ───────────────────────────────────────────────────────────────
# ogive_type       : "tangent" | "secant" | "hybrid"
# jump_sensitivity : "low" | "medium" | "high"
#
# Tangent  — smooth ogive tangent to bearing surface. Moderately sensitive.
#            Typical sweet spot: 20–40 thou.
# Secant   — steeper ogive intersecting bore axis. More aerodynamic but picky.
#            Medium (standard hunting/match): 15–30 thou.
#            High (VLD/pure secant): 10–20 thou — needs to be very close to lands.
# Hybrid   — tangent near base, secant toward tip. Deliberately insensitive.
#            Tolerates 30–80 thou with minimal accuracy change.
#
OGIVE_MAP = {
    # ── Hornady ──────────────────────────────────────────────────────────────
    "ELD-M":        ("secant",  "medium"),  # AMP secant, forgiving for a secant
    "ELD-X":        ("secant",  "medium"),  # same profile, hunting version
    "SST":          ("secant",  "medium"),  # polymer-tip secant
    "V-MAX":        ("secant",  "medium"),  # polymer-tip varmint secant
    "BTHP Match":   ("tangent", "medium"),  # classic hollow-point boat-tail tangent
    "GMX":          ("tangent", "medium"),  # monolithic copper, tangent nose
    "InterLock":    ("tangent", "medium"),  # traditional cup-and-core SP/BTSP
    "InterBond":    ("secant",  "medium"),  # bonded, secant ogive
    "DGX Bonded":   ("tangent", "low"),     # large-bore dangerous game, rounded nose
    "DGS":          ("tangent", "low"),     # solid FMJ, round/flat nose — insensitive
    "FMJ":          ("tangent", "medium"),  # standard FMJ boat-tail
    # ── Sierra ───────────────────────────────────────────────────────────────
    "MatchKing":    ("tangent", "medium"),  # classic HPBT tangent — slightly forgiving
    "Tipped MK":    ("secant",  "medium"),  # tipped version adds secant section
    "GameKing":     ("tangent", "medium"),  # hunting HPBT/SBT tangent
    "BlitzKing":    ("secant",  "medium"),  # polymer-tip varmint secant
    "ProHunter":    ("tangent", "medium"),  # classic SP tangent
    # ── Berger ───────────────────────────────────────────────────────────────
    "Hybrid Target":("hybrid",  "low"),     # explicitly engineered for jump tolerance
    "VLD Hunting":  ("secant",  "high"),    # pure VLD secant — very sensitive to jump
    # ── Nosler ───────────────────────────────────────────────────────────────
    "AccuBond":     ("tangent", "medium"),  # polymer-tip bonded tangent
    "AccuBond LR":  ("secant",  "medium"),  # longer, more secant profile for LR
    "Partition":    ("tangent", "medium"),  # classic dual-core tangent
    "Ballistic Tip":("tangent", "low"),     # specifically designed factory-chamber friendly
    "RDF":          ("hybrid",  "low"),     # compound ogive, very low sensitivity
    "Custom Comp.": ("tangent", "medium"),  # HPBT match tangent
    # ── Barnes ───────────────────────────────────────────────────────────────
    "TSX":          ("tangent", "medium"),  # solid copper, tangent nose
    "TTSX":         ("tangent", "medium"),  # tipped TSX, tangent base
    "LRX":          ("secant",  "medium"),  # long-range X with more secant profile
    # ── Speer ────────────────────────────────────────────────────────────────
    "Hot-Cor":      ("tangent", "medium"),  # classic bonded-core SP tangent
    "Grand Slam":   ("tangent", "medium"),  # bonded SP tangent
    "Gold Dot":     ("tangent", "medium"),  # bonded hollow-point tangent
    # ── Woodleigh ────────────────────────────────────────────────────────────
    "Weldcore PP":  ("tangent", "low"),     # protected point, traditional tangent
    "Hydro Solid":  ("tangent", "low"),     # solid penetrator, round/flat nose
    # ── Swift ────────────────────────────────────────────────────────────────
    "Scirocco II":  ("secant",  "medium"),  # bonded polymer-tip secant
    # ── Norma ────────────────────────────────────────────────────────────────
    "Oryx":         ("tangent", "medium"),  # bonded SP, traditional tangent
    "Bondstrike":   ("secant",  "medium"),  # LR polymer-tip, secant
    # ── Peregrine ────────────────────────────────────────────────────────────
    "PlainsMaster": ("secant",  "medium"),  # VRG-4 polymer-tip, secant
    "BushMaster":   ("tangent", "low"),     # VRG-3 solid penetrator, tangent
}

# ── Powder database ─────────────────────────────────────────────────────────
POWDERS = [
    # temp_coeff: burn-rate multiplier per °F above/below 70°F reference
    # Hodgdon Extreme series ≈ 0.0005 (very stable)
    # Vihtavuori N-series   ≈ 0.0008 (low-moderate)
    # IMR / Alliant RL       ≈ 0.0013 (moderate)
    # Ball / non-Extreme     ≈ 0.0018 (higher sensitivity)
    # Somchem (extruded)     ≈ 0.0015 (heat-sensitive per manufacturer notes)
    # Somchem (ball)         ≈ 0.0018
    # RL26 is specifically temp-insensitive ≈ 0.0005
    # bulk_density: g/cm³ — used for case fill % calculation
    # Sources: Lee Precision VMD measurements, Vihtavuori/Somchem published specs
    # Ball powders: ~0.99–1.06 g/cm³; extruded/stick: ~0.82–0.93 g/cm³
    # Very fast rifle
    {"id":"n130",       "name":"N130",         "mfg":"Vihtavuori", "burn_rate_index":76, "energy":3.72, "pressure_exp":0.82, "temp_coeff":0.0008, "bulk_density":0.820},  # extruded short tube; very fluffy
    {"id":"h4198",      "name":"H4198",        "mfg":"Hodgdon",    "burn_rate_index":72, "energy":3.75, "pressure_exp":0.82, "temp_coeff":0.0015, "bulk_density":0.887},
    {"id":"imr4198",    "name":"IMR 4198",     "mfg":"IMR",        "burn_rate_index":70, "energy":3.74, "pressure_exp":0.82, "temp_coeff":0.0013, "bulk_density":0.885},
    {"id":"s321",       "name":"S321",         "mfg":"Somchem",    "burn_rate_index":71, "energy":3.75, "pressure_exp":0.82, "temp_coeff":0.0018, "bulk_density":0.990},  # ball; ≈ AA2230/H4198
    {"id":"s265",       "name":"S265",         "mfg":"Somchem",    "burn_rate_index":70, "energy":3.74, "pressure_exp":0.82, "temp_coeff":0.0015, "bulk_density":0.885},  # extruded; ≈ H4198/H4227
    {"id":"rl7",        "name":"Reloder 7",    "mfg":"Alliant",    "burn_rate_index":68, "energy":3.73, "pressure_exp":0.81, "temp_coeff":0.0013, "bulk_density":0.885},
    {"id":"n133",       "name":"N133",         "mfg":"Vihtavuori", "burn_rate_index":71, "energy":3.73, "pressure_exp":0.82, "temp_coeff":0.0008, "bulk_density":0.841},  # Lee VMD 0.0770
    # Fast rifle
    {"id":"h322",       "name":"H322",         "mfg":"Hodgdon",    "burn_rate_index":65, "energy":3.75, "pressure_exp":0.80, "temp_coeff":0.0005, "bulk_density":0.887},
    {"id":"imr3031",    "name":"IMR 3031",     "mfg":"IMR",        "burn_rate_index":63, "energy":3.76, "pressure_exp":0.80, "temp_coeff":0.0013, "bulk_density":0.891},
    {"id":"s335",       "name":"S335",         "mfg":"Somchem",    "burn_rate_index":63, "energy":3.76, "pressure_exp":0.80, "temp_coeff":0.0015, "bulk_density":0.891},  # extruded; ≈ IMR 3031
    {"id":"rl10x",      "name":"Reloder 10X",  "mfg":"Alliant",    "burn_rate_index":64, "energy":3.75, "pressure_exp":0.80, "temp_coeff":0.0013, "bulk_density":0.887},
    {"id":"n135",       "name":"N135",         "mfg":"Vihtavuori", "burn_rate_index":66, "energy":3.75, "pressure_exp":0.80, "temp_coeff":0.0008, "bulk_density":0.878},
    {"id":"blc2",       "name":"BL-C(2)",      "mfg":"Hodgdon",    "burn_rate_index":62, "energy":3.77, "pressure_exp":0.80, "temp_coeff":0.0018, "bulk_density":1.050},  # ball
    {"id":"cfe223",     "name":"CFE 223",      "mfg":"Hodgdon",    "burn_rate_index":61, "energy":3.78, "pressure_exp":0.79, "temp_coeff":0.0005, "bulk_density":1.020},  # ball
    # Medium-fast rifle
    {"id":"imr4895",    "name":"IMR 4895",     "mfg":"IMR",        "burn_rate_index":57, "energy":3.79, "pressure_exp":0.79, "temp_coeff":0.0013, "bulk_density":0.890},
    {"id":"h4895",      "name":"H4895",        "mfg":"Hodgdon",    "burn_rate_index":56, "energy":3.79, "pressure_exp":0.79, "temp_coeff":0.0005, "bulk_density":0.893},
    {"id":"s341",       "name":"S341",         "mfg":"Somchem",    "burn_rate_index":57, "energy":3.79, "pressure_exp":0.79, "temp_coeff":0.0018, "bulk_density":0.990},  # ball; Somchem spec 990 g/dm³
    {"id":"varget",     "name":"Varget",       "mfg":"Hodgdon",    "burn_rate_index":54, "energy":3.80, "pressure_exp":0.79, "temp_coeff":0.0005, "bulk_density":0.886},  # Lee VMD 0.0731
    {"id":"rl15",       "name":"Reloder 15",   "mfg":"Alliant",    "burn_rate_index":53, "energy":3.80, "pressure_exp":0.78, "temp_coeff":0.0013, "bulk_density":0.880},
    {"id":"imr4064",    "name":"IMR 4064",     "mfg":"IMR",        "burn_rate_index":55, "energy":3.80, "pressure_exp":0.79, "temp_coeff":0.0013, "bulk_density":0.888},
    {"id":"n140",       "name":"N140",         "mfg":"Vihtavuori", "burn_rate_index":54, "energy":3.80, "pressure_exp":0.79, "temp_coeff":0.0008, "bulk_density":0.884},  # Lee VMD 0.0733
    {"id":"superform",  "name":"Superformance","mfg":"Hodgdon",    "burn_rate_index":52, "energy":3.85, "pressure_exp":0.78, "temp_coeff":0.0005, "bulk_density":1.020},  # ball blend
    {"id":"ramshot_big","name":"Big Game",     "mfg":"Ramshot",    "burn_rate_index":53, "energy":3.80, "pressure_exp":0.79, "temp_coeff":0.0015, "bulk_density":1.040},  # ball
    # Medium rifle
    {"id":"imr4320",    "name":"IMR 4320",     "mfg":"IMR",        "burn_rate_index":50, "energy":3.81, "pressure_exp":0.78, "temp_coeff":0.0013, "bulk_density":0.875},
    {"id":"s355",       "name":"S355",         "mfg":"Somchem",    "burn_rate_index":50, "energy":3.81, "pressure_exp":0.78, "temp_coeff":0.0015, "bulk_density":0.885},  # extruded; between S341 and S365
    {"id":"h380",       "name":"H380",         "mfg":"Hodgdon",    "burn_rate_index":49, "energy":3.81, "pressure_exp":0.78, "temp_coeff":0.0018, "bulk_density":1.020},  # ball
    {"id":"n150",       "name":"N150",         "mfg":"Vihtavuori", "burn_rate_index":48, "energy":3.82, "pressure_exp":0.78, "temp_coeff":0.0008, "bulk_density":0.869},  # Lee VMD 0.0746
    {"id":"rl17",       "name":"Reloder 17",   "mfg":"Alliant",    "burn_rate_index":47, "energy":3.83, "pressure_exp":0.77, "temp_coeff":0.0013, "bulk_density":0.875},
    {"id":"s361",       "name":"S361",         "mfg":"Somchem",    "burn_rate_index":45, "energy":3.83, "pressure_exp":0.77, "temp_coeff":0.0018, "bulk_density":0.990},  # ball; similar class to S341
    {"id":"imr4166",    "name":"IMR 4166",     "mfg":"IMR",        "burn_rate_index":46, "energy":3.82, "pressure_exp":0.77, "temp_coeff":0.0013, "bulk_density":0.900},  # Enduron short-cut; packs tighter
    {"id":"norma202",   "name":"Norma 202",    "mfg":"Norma",      "burn_rate_index":48, "energy":3.81, "pressure_exp":0.78, "temp_coeff":0.0015, "bulk_density":0.882},
    # Medium-slow rifle
    {"id":"imr4350",    "name":"IMR 4350",     "mfg":"IMR",        "burn_rate_index":42, "energy":3.83, "pressure_exp":0.77, "temp_coeff":0.0013, "bulk_density":0.858},  # long kernels, less dense than H4350
    {"id":"h4350",      "name":"H4350",        "mfg":"Hodgdon",    "burn_rate_index":41, "energy":3.83, "pressure_exp":0.77, "temp_coeff":0.0005, "bulk_density":0.894},  # Lee VMD 0.0725
    {"id":"s365",       "name":"S365",         "mfg":"Somchem",    "burn_rate_index":41, "energy":3.83, "pressure_exp":0.77, "temp_coeff":0.0015, "bulk_density":0.915},  # Somchem spec 915 g/dm³
    {"id":"rl19",       "name":"Reloder 19",   "mfg":"Alliant",    "burn_rate_index":40, "energy":3.84, "pressure_exp":0.77, "temp_coeff":0.0013, "bulk_density":0.872},
    {"id":"imr4451",    "name":"IMR 4451",     "mfg":"IMR",        "burn_rate_index":39, "energy":3.83, "pressure_exp":0.77, "temp_coeff":0.0013, "bulk_density":0.895},  # Enduron short-cut
    {"id":"n160",       "name":"N160",         "mfg":"Vihtavuori", "burn_rate_index":38, "energy":3.84, "pressure_exp":0.76, "temp_coeff":0.0008, "bulk_density":0.883},  # Lee VMD 0.0734
    {"id":"n560",       "name":"N560",         "mfg":"Vihtavuori", "burn_rate_index":37, "energy":3.85, "pressure_exp":0.76, "temp_coeff":0.0008, "bulk_density":0.875},
    {"id":"norma203b",  "name":"Norma 203B",   "mfg":"Norma",      "burn_rate_index":40, "energy":3.83, "pressure_exp":0.77, "temp_coeff":0.0015, "bulk_density":0.875},
    {"id":"ramshot_hun","name":"Hunter",       "mfg":"Ramshot",    "burn_rate_index":42, "energy":3.82, "pressure_exp":0.77, "temp_coeff":0.0015, "bulk_density":1.040},  # ball
    # Slow rifle
    {"id":"imr4831",    "name":"IMR 4831",     "mfg":"IMR",        "burn_rate_index":35, "energy":3.85, "pressure_exp":0.76, "temp_coeff":0.0013, "bulk_density":0.880},
    {"id":"h4831",      "name":"H4831",        "mfg":"Hodgdon",    "burn_rate_index":34, "energy":3.85, "pressure_exp":0.76, "temp_coeff":0.0005, "bulk_density":0.894},  # Lee VMD 0.0725
    {"id":"h4831sc",    "name":"H4831SC",      "mfg":"Hodgdon",    "burn_rate_index":34, "energy":3.85, "pressure_exp":0.76, "temp_coeff":0.0005, "bulk_density":0.920},  # shorter cut, packs ~3% denser than H4831
    {"id":"s385",       "name":"S385",         "mfg":"Somchem",    "burn_rate_index":34, "energy":3.85, "pressure_exp":0.76, "temp_coeff":0.0015, "bulk_density":0.930},  # Somchem spec 930 g/dm³
    {"id":"rl23",       "name":"Reloder 23",   "mfg":"Alliant",    "burn_rate_index":33, "energy":3.86, "pressure_exp":0.76, "temp_coeff":0.0013, "bulk_density":0.875},
    {"id":"n165",       "name":"N165",         "mfg":"Vihtavuori", "burn_rate_index":32, "energy":3.85, "pressure_exp":0.76, "temp_coeff":0.0008, "bulk_density":0.878},
    {"id":"norma_mrp",  "name":"MRP",          "mfg":"Norma",      "burn_rate_index":34, "energy":3.84, "pressure_exp":0.76, "temp_coeff":0.0015, "bulk_density":0.876},
    {"id":"imr7977",    "name":"IMR 7977",     "mfg":"IMR",        "burn_rate_index":28, "energy":3.88, "pressure_exp":0.75, "temp_coeff":0.0013, "bulk_density":0.875},
    # Very slow rifle (magnum)
    {"id":"h1000",      "name":"H1000",        "mfg":"Hodgdon",    "burn_rate_index":25, "energy":3.88, "pressure_exp":0.75, "temp_coeff":0.0005, "bulk_density":0.909},  # Lee VMD 0.0713
    {"id":"retumbo",    "name":"Retumbo",      "mfg":"Hodgdon",    "burn_rate_index":22, "energy":3.89, "pressure_exp":0.75, "temp_coeff":0.0005, "bulk_density":0.899},  # Lee VMD 0.0721
    {"id":"rl25",       "name":"Reloder 25",   "mfg":"Alliant",    "burn_rate_index":23, "energy":3.88, "pressure_exp":0.75, "temp_coeff":0.0013, "bulk_density":0.872},
    {"id":"rl26",       "name":"Reloder 26",   "mfg":"Alliant",    "burn_rate_index":21, "energy":3.89, "pressure_exp":0.74, "temp_coeff":0.0005, "bulk_density":0.863},
    {"id":"rl33",       "name":"Reloder 33",   "mfg":"Alliant",    "burn_rate_index":18, "energy":3.90, "pressure_exp":0.74, "temp_coeff":0.0013, "bulk_density":0.858},
    {"id":"n170",       "name":"N170",         "mfg":"Vihtavuori", "burn_rate_index":24, "energy":3.88, "pressure_exp":0.75, "temp_coeff":0.0008, "bulk_density":0.870},
    {"id":"n565",       "name":"N565",         "mfg":"Vihtavuori", "burn_rate_index":22, "energy":4.00, "pressure_exp":0.75, "temp_coeff":0.0005, "bulk_density":0.960},  # Vihtavuori spec 960 g/L
    {"id":"n570",       "name":"N570",         "mfg":"Vihtavuori", "burn_rate_index":20, "energy":3.89, "pressure_exp":0.74, "temp_coeff":0.0008, "bulk_density":0.875},
    {"id":"n555",       "name":"N555",         "mfg":"Vihtavuori", "burn_rate_index":36, "energy":3.85, "pressure_exp":0.76, "temp_coeff":0.0008, "bulk_density":0.875},
    {"id":"norma_mrp2", "name":"MRP2",         "mfg":"Norma",      "burn_rate_index":21, "energy":3.88, "pressure_exp":0.74, "temp_coeff":0.0015, "bulk_density":0.870},
    {"id":"ramshot_mag","name":"Magnum",       "mfg":"Ramshot",    "burn_rate_index":22, "energy":3.88, "pressure_exp":0.75, "temp_coeff":0.0015, "bulk_density":1.020},  # ball
    {"id":"ramshot_lrt","name":"LRT",          "mfg":"Ramshot",    "burn_rate_index":19, "energy":3.89, "pressure_exp":0.74, "temp_coeff":0.0015, "bulk_density":1.000},  # ball
    {"id":"h50bmg",     "name":"H50BMG",       "mfg":"Hodgdon",    "burn_rate_index":15, "energy":3.90, "pressure_exp":0.74, "temp_coeff":0.0005, "bulk_density":0.882},
]

# ── Cartridge database ───────────────────────────────────────────────────────
CARTRIDGES = [
    {"id":"17hornet",  "name":".17 Hornet",            "bore_diameter":0.172, "case_capacity":11.5,  "max_pressure":50000, "nominal_coal":1.723, "typical_bullets":[15,20,25]},
    {"id":"17fireball","name":".17 Remington Fireball", "bore_diameter":0.172, "case_capacity":13.5,  "max_pressure":62000, "nominal_coal":1.830, "typical_bullets":[20,25]},
    {"id":"17rem",     "name":".17 Remington",         "bore_diameter":0.172, "case_capacity":24.0,  "max_pressure":52000, "nominal_coal":2.150, "typical_bullets":[20,25]},
    {"id":"204ruger",  "name":".204 Ruger",            "bore_diameter":0.204, "case_capacity":31.0,  "max_pressure":62000, "nominal_coal":2.260, "typical_bullets":[32,40,45]},
    {"id":"22hornet",  "name":".22 Hornet",            "bore_diameter":0.224, "case_capacity":12.0,  "max_pressure":43000, "nominal_coal":1.723, "typical_bullets":[35,40,45,55]},
    {"id":"222rem",    "name":".222 Remington",        "bore_diameter":0.224, "case_capacity":22.3,  "max_pressure":52000, "nominal_coal":2.130, "typical_bullets":[40,50,52,55]},
    {"id":"223rem",    "name":".223 Remington",        "bore_diameter":0.224, "case_capacity":28.8,  "max_pressure":55000, "nominal_coal":2.260, "typical_bullets":[40,50,55,62,69,77]},
    {"id":"22250",     "name":".22-250 Remington",     "bore_diameter":0.224, "case_capacity":43.0,  "max_pressure":65000, "nominal_coal":2.350, "typical_bullets":[40,50,52,55,60]},
    {"id":"224valk",   "name":".224 Valkyrie",         "bore_diameter":0.224, "case_capacity":34.5,  "max_pressure":60191, "nominal_coal":2.260, "typical_bullets":[60,75,80,90]},
    {"id":"243win",    "name":".243 Winchester",       "bore_diameter":0.243, "case_capacity":53.7,  "max_pressure":60000, "nominal_coal":2.710, "typical_bullets":[55,70,80,87,95,100,105]},
    {"id":"6mmarc",    "name":"6mm ARC",               "bore_diameter":0.243, "case_capacity":35.0,  "max_pressure":52000, "nominal_coal":2.260, "typical_bullets":[103,105,108]},
    {"id":"6mmcreed",  "name":"6mm Creedmoor",         "bore_diameter":0.243, "case_capacity":52.5,  "max_pressure":62000, "nominal_coal":2.740, "typical_bullets":[87,95,103,105,108]},
    {"id":"240wby",    "name":".240 Weatherby Mag",    "bore_diameter":0.243, "case_capacity":65.0,  "max_pressure":55000, "nominal_coal":3.100, "typical_bullets":[85,95,100]},
    {"id":"260rem",    "name":".260 Remington",        "bore_diameter":0.264, "case_capacity":52.5,  "max_pressure":60000, "nominal_coal":2.800, "typical_bullets":[100,120,130,140,142]},
    {"id":"65creed",   "name":"6.5 Creedmoor",         "bore_diameter":0.264, "case_capacity":52.5,  "max_pressure":62000, "nominal_coal":2.825, "typical_bullets":[120,129,130,140,142,143,147]},
    {"id":"6x47lap",   "name":"6.5x47 Lapua",          "bore_diameter":0.264, "case_capacity":46.2,  "max_pressure":63091, "nominal_coal":2.910, "typical_bullets":[123,130,136,139,142]},
    {"id":"65x55",     "name":"6.5x55 Swedish",        "bore_diameter":0.264, "case_capacity":56.0,  "max_pressure":55000, "nominal_coal":3.150, "typical_bullets":[120,130,139,140,156]},
    {"id":"65prc",     "name":"6.5 PRC",               "bore_diameter":0.264, "case_capacity":65.0,  "max_pressure":65000, "nominal_coal":2.955, "typical_bullets":[130,140,142,143,147,153]},
    {"id":"264winmag", "name":".264 Winchester Mag",   "bore_diameter":0.264, "case_capacity":82.0,  "max_pressure":64000, "nominal_coal":3.340, "typical_bullets":[100,120,130,140]},
    {"id":"65300wby",  "name":"6.5-300 Weatherby Mag", "bore_diameter":0.264, "case_capacity":100.0, "max_pressure":65000, "nominal_coal":3.700, "typical_bullets":[127,130,140,142,156]},
    {"id":"7mm08",     "name":"7mm-08 Remington",      "bore_diameter":0.284, "case_capacity":53.5,  "max_pressure":61000, "nominal_coal":2.800, "typical_bullets":[120,139,140,150,154,162,168]},
    {"id":"280rem",    "name":".280 Remington",        "bore_diameter":0.284, "case_capacity":67.0,  "max_pressure":60000, "nominal_coal":3.330, "typical_bullets":[140,150,154,160,162,168,175]},
    {"id":"280ai",     "name":".280 Ackley Improved",  "bore_diameter":0.284, "case_capacity":72.0,  "max_pressure":65000, "nominal_coal":3.330, "typical_bullets":[140,150,160,162,168,175]},
    {"id":"7mmremmag", "name":"7mm Remington Magnum",  "bore_diameter":0.284, "case_capacity":84.0,  "max_pressure":61000, "nominal_coal":3.290, "typical_bullets":[140,150,154,160,162,168,175]},
    {"id":"7mmwsm",    "name":"7mm WSM",               "bore_diameter":0.284, "case_capacity":82.0,  "max_pressure":65000, "nominal_coal":2.860, "typical_bullets":[140,150,160,162,168,175]},
    {"id":"7mmprc",    "name":"7mm PRC",               "bore_diameter":0.284, "case_capacity":84.0,  "max_pressure":65000, "nominal_coal":3.340, "typical_bullets":[160,162,168,175,180]},
    {"id":"28nosler",  "name":".28 Nosler",            "bore_diameter":0.284, "case_capacity":100.0, "max_pressure":65000, "nominal_coal":3.340, "typical_bullets":[160,168,175,180]},
    {"id":"7mmstw",    "name":"7mm STW",               "bore_diameter":0.284, "case_capacity":96.0,  "max_pressure":65000, "nominal_coal":3.600, "typical_bullets":[140,150,160,162,168,175]},
    {"id":"2506",      "name":".25-06 Remington",      "bore_diameter":0.257, "case_capacity":65.5,  "max_pressure":63000, "nominal_coal":3.250, "typical_bullets":[75,85,90,100,117,120]},
    {"id":"270win",    "name":".270 Winchester",       "bore_diameter":0.277, "case_capacity":67.0,  "max_pressure":65000, "nominal_coal":3.340, "typical_bullets":[100,110,130,140,150,160]},
    {"id":"270wsm",    "name":".270 WSM",              "bore_diameter":0.277, "case_capacity":84.0,  "max_pressure":65000, "nominal_coal":2.860, "typical_bullets":[130,140,150,160]},
    {"id":"300blk",    "name":".300 Blackout",         "bore_diameter":0.308, "case_capacity":26.5,  "max_pressure":55000, "nominal_coal":2.260, "typical_bullets":[110,125,147,208,220]},
    {"id":"308win",    "name":".308 Winchester",       "bore_diameter":0.308, "case_capacity":56.0,  "max_pressure":62000, "nominal_coal":2.800, "typical_bullets":[110,125,150,155,165,168,175,180]},
    {"id":"3006",      "name":".30-06 Springfield",    "bore_diameter":0.308, "case_capacity":68.0,  "max_pressure":60200, "nominal_coal":3.340, "typical_bullets":[110,125,150,155,165,168,175,180,220]},
    {"id":"300wsm",    "name":".300 WSM",              "bore_diameter":0.308, "case_capacity":81.0,  "max_pressure":65000, "nominal_coal":2.860, "typical_bullets":[150,165,168,175,180,200,210]},
    {"id":"300winmag", "name":".300 Winchester Magnum","bore_diameter":0.308, "case_capacity":91.0,  "max_pressure":64000, "nominal_coal":3.340, "typical_bullets":[150,165,168,175,180,200,210,220]},
    {"id":"300prc",    "name":".300 PRC",              "bore_diameter":0.308, "case_capacity":95.0,  "max_pressure":65000, "nominal_coal":3.700, "typical_bullets":[212,215,225,230]},
    {"id":"30nosler",  "name":".30 Nosler",            "bore_diameter":0.308, "case_capacity":104.0, "max_pressure":65000, "nominal_coal":3.340, "typical_bullets":[168,175,180,200,210,215]},
    {"id":"300wby",    "name":".300 Weatherby Mag",    "bore_diameter":0.308, "case_capacity":99.0,  "max_pressure":62366, "nominal_coal":3.562, "typical_bullets":[150,165,180,200,220]},
    {"id":"300hh",     "name":".300 H&H Magnum",       "bore_diameter":0.308, "case_capacity":85.9,  "max_pressure":62000, "nominal_coal":3.600, "typical_bullets":[150,165,180,200,220]},
    {"id":"762x39",    "name":"7.62x39mm",             "bore_diameter":0.310, "case_capacity":35.6,  "max_pressure":45000, "nominal_coal":2.200, "typical_bullets":[122,123,125,150]},
    {"id":"338win",    "name":".338 Winchester Magnum","bore_diameter":0.338, "case_capacity":95.0,  "max_pressure":64000, "nominal_coal":3.340, "typical_bullets":[200,210,225,250,275]},
    {"id":"338lapua",  "name":".338 Lapua Magnum",     "bore_diameter":0.338, "case_capacity":114.0, "max_pressure":60916, "nominal_coal":3.681, "typical_bullets":[250,265,275,285,300]},
    {"id":"33nosler",  "name":".33 Nosler",            "bore_diameter":0.338, "case_capacity":112.0, "max_pressure":65000, "nominal_coal":3.340, "typical_bullets":[225,250,265,275,285,300]},
    {"id":"375hh",     "name":".375 H&H Magnum",       "bore_diameter":0.375, "case_capacity":95.0,  "max_pressure":62366, "nominal_coal":3.600, "typical_bullets":[235,250,270,300]},
    {"id":"416rigby",  "name":".416 Rigby",            "bore_diameter":0.416, "case_capacity":120.0, "max_pressure":47137, "nominal_coal":4.050, "typical_bullets":[400,410]},
    {"id":"4570",      "name":".45-70 Government",     "bore_diameter":0.458, "case_capacity":68.0,  "max_pressure":28000, "nominal_coal":2.550, "typical_bullets":[300,350,405,500]},
    {"id":"450bush",   "name":".450 Bushmaster",       "bore_diameter":0.452, "case_capacity":55.0,  "max_pressure":38500, "nominal_coal":2.260, "typical_bullets":[250,260,300]},
    {"id":"458socom",  "name":".458 SOCOM",            "bore_diameter":0.458, "case_capacity":56.0,  "max_pressure":35000, "nominal_coal":2.260, "typical_bullets":[250,300,350,405]},
    {"id":"68spc",     "name":"6.8 SPC",               "bore_diameter":0.277, "case_capacity":34.8,  "max_pressure":55000, "nominal_coal":2.260, "typical_bullets":[85,90,110,115,120]},
    {"id":"350legend", "name":".350 Legend",           "bore_diameter":0.357, "case_capacity":36.5,  "max_pressure":55000, "nominal_coal":2.260, "typical_bullets":[147,160,170,180]},
    # ── African / South African calibres ────────────────────────────
    {"id":"93x62",    "name":"9.3x62mm",               "bore_diameter":0.366, "case_capacity":75.0,  "max_pressure":56565, "nominal_coal":3.290, "typical_bullets":[232,250,270,286,300]},
    {"id":"458winmag","name":".458 Winchester Magnum",  "bore_diameter":0.458, "case_capacity":94.5,  "max_pressure":62366, "nominal_coal":3.340, "typical_bullets":[400,465,500]},
]

# ── Node analysis ────────────────────────────────────────────────────────────
# Derived from calibration data (Excel "barrel time.xlsx").
# T₁ (ms) = NODE_T1_COEFF × barrel_length_inches
# Subsequent nodes: T_n = T₁ × NODE_MULTIPLIERS[n-1]
NODE_T1_COEFF   = 0.034022   # ms per inch
NODE_MULTIPLIERS = [
    1.0000, 1.0968, 1.2523, 1.3499, 1.5046,
    1.6031, 1.7568, 1.8562, 2.0090, 2.1093,
]
NODE_TOLERANCE_MS = 0.025   # ±ms to be considered "on" a node

def calculate_nodes(barrel_length_in, cal_factor=1.0):
    """Return list of 10 node barrel-time values in ms."""
    t1 = NODE_T1_COEFF * barrel_length_in * cal_factor
    return [round(t1 * m, 4) for m in NODE_MULTIPLIERS]

def node_analysis(barrel_time_ms, barrel_length_in, cal_factor=1.0):
    """Find nearest node and return structured result."""
    nodes = calculate_nodes(barrel_length_in, cal_factor)
    deltas = [barrel_time_ms - n for n in nodes]
    abs_d  = [abs(d) for d in deltas]
    idx    = abs_d.index(min(abs_d))
    delta  = deltas[idx]
    on     = abs(delta) <= NODE_TOLERANCE_MS
    return {
        "nodes_ms":       nodes,
        "nearest_node":   idx + 1,
        "node_delta_ms":  round(delta, 4),
        "on_node":        on,
        "node_status":    "ON NODE" if on else ("CLOSE" if abs(delta) < 0.06 else "OFF NODE"),
    }

# ── Precision analysis helpers ───────────────────────────────────────────────

# G7 drag coefficient vs Mach (Bryan Litz / JBM standard table)
_G7_CD = [
    (0.00,0.1198),(0.50,0.1194),(0.70,0.1200),(0.90,0.1218),
    (0.95,0.1330),(0.975,0.1534),(1.00,0.1929),(1.025,0.2149),
    (1.05,0.2149),(1.10,0.2144),(1.20,0.2119),(1.40,0.2021),
    (1.60,0.1904),(1.80,0.1783),(2.00,0.1667),(2.20,0.1561),
    (2.40,0.1463),(2.60,0.1370),(2.80,0.1282),(3.00,0.1200),
]
_VSOUND = 340.3  # m/s at 15 °C

def _g7_cd(mach):
    for i in range(len(_G7_CD) - 1):
        m0, c0 = _G7_CD[i]; m1, c1 = _G7_CD[i+1]
        if m0 <= mach <= m1:
            return c0 + (mach - m0) / (m1 - m0) * (c1 - c0)
    return _G7_CD[-1][1]

def _fly(bc_g7, mv_fps, range_m):
    """Point-mass G7 trajectory. Returns drop_mm at range_m."""
    bc_si = bc_g7 * 703.07     # kg/m²  (1 lb/in² = 703.07 kg/m²)
    vx = mv_fps * 0.3048       # m/s
    vy = 0.0
    x  = y = 0.0
    rho, g, dt = 1.225, 9.80665, 0.0003
    while x < range_m:
        V  = math.sqrt(vx*vx + vy*vy)
        cd = _g7_cd(V / _VSOUND)
        a  = rho * V * V * cd / (2.0 * bc_si)
        vx += -a * (vx / V) * dt
        vy += (-g - a * (vy / V)) * dt
        x  += vx * dt
        y  += vy * dt
    return y * 1000.0  # mm (negative = drop)

def calc_sg(weight_gr, diameter_in, twist_in, mv_fps, bullet_type='match'):
    """Miller (2005) gyroscopic stability factor.
    Bullet length estimated from type + sectional density when not measured."""
    sd     = weight_gr / (7000.0 * diameter_in ** 2)
    base   = {'match': 2.5, 'hunting': 2.0, 'varmint': 1.7}.get(bullet_type, 2.2)
    l_cal  = base + 5.5 * sd                          # calibers; empirical estimate
    T_cal  = twist_in / diameter_in                   # twist in calibers per turn
    sg_std = (30.0 * weight_gr) / (T_cal**2 * diameter_in**3 * l_cal * (1.0 + l_cal**2))
    return round(sg_std * (mv_fps / 2800.0) ** (1.0/3.0), 2)

def calc_es_vertical(bc_g7, mv_fps, es_fps, range_m):
    """Vertical spread in mm due to muzzle velocity extreme spread (ES)."""
    if bc_g7 <= 0 or es_fps <= 0 or range_m <= 0:
        return 0.0
    y1 = _fly(bc_g7, mv_fps, range_m)
    y2 = _fly(bc_g7, mv_fps + es_fps, range_m)
    return round(abs(y2 - y1), 2)

def calc_node_window(barrel_time_ms, mv_fps):
    """±fps that keep barrel time within ±0.025 ms of a node.
    Uses bt ∝ 1/√MV approximation: d(bt)/d(fps) ≈ -½ × bt/MV."""
    if mv_fps <= 0:
        return 0.0
    sens = 0.5 * barrel_time_ms / mv_fps   # ms per fps
    return round(0.025 / sens, 0)           # fps for ±0.025 ms tolerance

# ── Simulation engine ────────────────────────────────────────────────────────

def simulate(cartridge_id, bullet_weight_gr, powder_id, charge_weight_gr, barrel_length_in,
             loaded_coal=None, rifle_max_oal=None, temperature_f=70.0, density_altitude_ft=0.0,
             case_capacity_gr=None,
             twist_rate_in=None, bc_g7=None, velocity_sd=None, analysis_range_m=100,
             bullet_type='match', node_cal_factor=1.0):
    cart = next((c for c in CARTRIDGES if c["id"] == cartridge_id), None)
    pwd  = next((p for p in POWDERS   if p["id"] == powder_id),    None)
    if not cart or not pwd:
        return {"error": "Invalid cartridge or powder ID"}
    if not (30  <= bullet_weight_gr  <= 800): return {"error": "Bullet weight must be 30–800 gr"}
    if not (1   <= charge_weight_gr  <= 250): return {"error": "Charge weight must be 1–250 gr"}
    if not (6   <= barrel_length_in  <= 40):  return {"error": "Barrel length must be 6–40 inches"}

    nominal_coal = cart.get("nominal_coal", 3.000)
    if loaded_coal is None:
        loaded_coal = nominal_coal

    m_b = bullet_weight_gr * GRAIN_TO_KG
    m_p = charge_weight_gr * GRAIN_TO_KG
    L   = barrel_length_in * INCH_TO_M
    d   = cart["bore_diameter"] * INCH_TO_M
    A   = math.pi * (d / 2) ** 2

    # Use measured case capacity if provided, otherwise fall back to nominal database value
    base_capacity = case_capacity_gr if case_capacity_gr is not None else cart["case_capacity"]

    # Seating depth: deeper seat (smaller COAL) displaces more case volume → less capacity → higher pressure
    bore_area_in2 = math.pi * (cart["bore_diameter"] / 2) ** 2
    delta_coal_in = nominal_coal - loaded_coal          # positive = seated deeper
    delta_cap_gr  = delta_coal_in * bore_area_in2 * 252.891  # gr H₂O
    adj_capacity  = max(base_capacity - delta_cap_gr, base_capacity * 0.5)

    # Jump to lands: informational — how far bullet travels before engaging rifling.
    # The freebore is AHEAD of the bullet; initial gas space is case-only. Including freebore
    # in V0 would exactly cancel the seating-depth volume change (same bore-area × length math).
    jump_in = max((rifle_max_oal - loaded_coal) if rifle_max_oal is not None else 0.0, 0.0)

    V_case = adj_capacity * GR_WATER_TO_M3
    V_pwd  = m_p / 1600.0
    V0     = max(V_case - V_pwd, V_case * 0.25)

    Q     = pwd["energy"] * 1e6
    n_exp = pwd["pressure_exp"]
    # Temperature shifts burn rate: hotter = faster ignition/burn
    temp_coeff = pwd.get("temp_coeff", 0.0012)
    temp_factor = 1.0 + temp_coeff * (temperature_f - 70.0)

    # Density altitude correction — lower ambient air density at the muzzle
    # means less back-pressure resistance, so propellant gases expand slightly
    # more efficiently.  Effect is small (~1.5 fps/1000 ft DA) but measurable.
    # rho_ratio: air density relative to sea-level standard (ISA model)
    rho_ratio    = max((1.0 - 6.87535e-6 * density_altitude_ft) ** 4.25588, 0.3)
    da_factor    = 1.0 + 0.018 * (1.0 - rho_ratio)

    alpha = 3.5 * (pwd["burn_rate_index"] ** 0.6) * temp_factor * da_factor
    P_ref = 1e6
    MAX_P = 200000 * PSI_TO_PA

    # Bullet engraving/start pressure: bullet is stationary until gas exceeds this threshold.
    # This locked phase compresses gas in a fixed volume (V0), making peak pressure and
    # final velocity strongly sensitive to case volume — and therefore seating depth.
    P_start_pa     = 12000 * PSI_TO_PA
    bullet_started = False

    x, v, z = 1e-4, 0.0, 0.08
    dt = 2e-7
    pos_in, vel_fps, pres_psi = [], [], []
    max_P_sim = 0.0
    t = 0.0

    for step in range(150000):
        V     = V0 + A * x if bullet_started else V0
        gas_e = z * m_p * Q * ETA - 0.5 * m_b * v * v
        P     = min((GAMMA - 1) * gas_e / V, MAX_P) if gas_e > 0 else 0.0
        if P > max_P_sim:
            max_P_sim = P

        if not bullet_started and P >= P_start_pa:
            bullet_started = True

        dz_dt = alpha * (P / P_ref) ** n_exp * (1 - z) ** (2/3) if z < 0.9999 else 0.0
        a     = P * A * 0.997 / m_b if (P > 0 and bullet_started) else 0.0

        if bullet_started and step % 200 == 0:
            pos_in.append(round(x / INCH_TO_M, 3))
            vel_fps.append(round(v / 0.3048, 1))
            pres_psi.append(round(P / PSI_TO_PA, 0))

        v  = v + a * dt
        x  = x + v * dt if bullet_started else x
        z  = min(z + dz_dt * dt, 1.0)
        t += dt
        if x >= L:
            break

    V_muz  = V0 + A * x
    gas_muz= z * m_p * Q * ETA - 0.5 * m_b * v * v
    P_muz  = max((GAMMA - 1) * gas_muz / V_muz, 0) if gas_muz > 0 else 0

    mv_fps   = v / 0.3048
    me_ftlb  = (0.5 * m_b * v * v) / 1.35582
    max_psi  = max_P_sim / PSI_TO_PA
    saami    = cart["max_pressure"]
    pct      = round(max_psi / saami * 100, 1) if saami else 0
    safety   = "danger" if pct > 100 else "warning" if pct > 95 else "caution" if pct > 85 else "safe"

    return {
        "muzzle_velocity_fps":      round(mv_fps, 1),
        "muzzle_velocity_ms":       round(v, 1),
        "max_pressure_psi":         round(max_psi, 0),
        "max_pressure_mpa":         round(max_P_sim / 1e6, 1),
        "muzzle_pressure_psi":      round(P_muz / PSI_TO_PA, 0),
        "saami_max_psi":            saami,
        "pressure_percent":         pct,
        "muzzle_energy_ftlb":       round(me_ftlb, 0),
        "powder_burned_pct":        round(z * 100, 1),
        "case_fill_pct":            round(charge_weight_gr / (pwd.get("bulk_density", 0.92) * adj_capacity) * 100, 1),
        "barrel_time_ms":           round(t * 1000, 3),
        "safety":                   safety,
        "chart_position":           pos_in,
        "chart_velocity":           vel_fps,
        "chart_pressure":           pres_psi,
        "loaded_coal":              round(loaded_coal, 3),
        "nominal_coal":             round(nominal_coal, 3),
        "jump_thou":                round(jump_in * 1000, 1),
        "nominal_case_capacity":    round(cart["case_capacity"], 1),
        "adjusted_case_capacity":   round(adj_capacity, 1),
        "temperature_f":            round(temperature_f, 1),
        "density_altitude_ft":      round(density_altitude_ft, 0),
        "temp_sensitivity":         pwd.get("temp_coeff", 0.0012),
        **node_analysis(round(t * 1000, 3), barrel_length_in, node_cal_factor),
        **_precision_metrics(mv_fps, round(t * 1000, 3), cart["bore_diameter"],
                             bullet_weight_gr, twist_rate_in, bc_g7,
                             velocity_sd, analysis_range_m, bullet_type),
        "disclaimer": "SIMULATION ESTIMATE ONLY — always cross-reference published load data and work up incrementally."
    }


def _precision_metrics(mv_fps, bt_ms, bore_dia_in, wt_gr,
                       twist_in, bc_g7, vel_sd, range_m, btype):
    """Compute optional precision diagnostics; all fields present even when inputs missing."""
    out = {
        "prec_sg":             None,
        "prec_sg_status":      None,
        "prec_node_window_fps": round(calc_node_window(bt_ms, mv_fps)),
        "prec_es_vertical_mm": None,
        "prec_es_vertical_moa": None,
        "prec_range_m":        range_m,
    }
    if twist_in and twist_in > 0:
        sg = calc_sg(wt_gr, bore_dia_in, twist_in, mv_fps, btype)
        out["prec_sg"] = sg
        out["prec_sg_status"] = "stable" if sg >= 1.5 else "marginal" if sg >= 1.0 else "unstable"
    if bc_g7 and bc_g7 > 0 and vel_sd and vel_sd > 0 and range_m > 0:
        es = vel_sd * 2.0          # approximate ES from SD (rough: ES ≈ 2×SD for small samples)
        vm = round(calc_es_vertical(bc_g7, mv_fps, es, range_m), 2)
        moa = round(vm / (range_m / 100.0 * 29.089), 2)   # 1 MOA = 29.089 mm at 100 m
        out["prec_es_vertical_mm"]  = vm
        out["prec_es_vertical_moa"] = moa
    return out

# ── OCW detection ────────────────────────────────────────────────────────────

def detect_ocw(results, mv_threshold=25.0, min_span_gr=0.35):
    """Find charge weight ranges where MV variation < mv_threshold fps (OCW plateaus)."""
    if len(results) < 3:
        return []
    mvs     = [r["mv_fps"] for r in results]
    charges = [r["charge"] for r in results]
    n, zones = len(mvs), []
    i = 0
    while i < n - 1:
        j = i + 1
        while j < n and (max(mvs[i:j+1]) - min(mvs[i:j+1])) < mv_threshold:
            j += 1
        j -= 1
        if j > i and (charges[j] - charges[i]) >= min_span_gr:
            zones.append({
                "start_charge": charges[i],
                "end_charge":   charges[j],
                "mv_avg":       round(sum(mvs[i:j+1]) / (j - i + 1), 0),
            })
            i = j + 1
        else:
            i += 1
    return zones

# ── Routes ───────────────────────────────────────────────────────────────────

@app.route("/sw.js")
def service_worker():
    from flask import send_from_directory
    return send_from_directory(app.static_folder, 'sw.js',
                               mimetype='application/javascript')

@app.route("/manifest.json")
def manifest():
    from flask import send_from_directory
    return send_from_directory(app.static_folder, 'manifest.json',
                               mimetype='application/manifest+json')

@app.route("/")
def index():
    carts = sorted(CARTRIDGES, key=lambda c: c["name"])
    pwdrs = sorted(POWDERS,    key=lambda p: (p["mfg"], p["name"]))
    # Build bullet manufacturers list for the template
    mfgs  = sorted(set(b["mfg"] for b in BULLETS))
    return render_template("index.html", cartridges=carts, powders=pwdrs, bullet_mfgs=mfgs)

@app.route("/api/simulate", methods=["POST"])
def api_simulate():
    d = request.get_json(force=True)
    try:
        loaded_coal         = float(d["coal"])              if d.get("coal")              else None
        rifle_max_oal       = float(d["rifle_max_oal"])     if d.get("rifle_max_oal")     else None
        temperature_f       = float(d["temperature_f"])     if d.get("temperature_f")     else 70.0
        density_altitude_ft = float(d["density_altitude_ft"]) if d.get("density_altitude_ft") else 0.0
        case_capacity_gr    = float(d["case_capacity_gr"])  if d.get("case_capacity_gr")  else None
        twist_rate_in       = float(d["twist_rate_in"])     if d.get("twist_rate_in")     else None
        bc_g7               = float(d["bc_g7"])             if d.get("bc_g7")             else None
        velocity_sd         = float(d["velocity_sd"])       if d.get("velocity_sd")       else None
        analysis_range_m    = float(d["analysis_range_m"])  if d.get("analysis_range_m")  else 100.0
        bullet_type         = d.get("bullet_type", "match")
        node_cal_factor     = float(d["node_cal_factor"])   if d.get("node_cal_factor")   else 1.0
        result = simulate(
            cartridge_id        = d["cartridge_id"],
            bullet_weight_gr    = float(d["bullet_weight"]),
            powder_id           = d["powder_id"],
            charge_weight_gr    = float(d["charge_weight"]),
            barrel_length_in    = float(d["barrel_length"]),
            loaded_coal         = loaded_coal,
            rifle_max_oal       = rifle_max_oal,
            temperature_f       = temperature_f,
            density_altitude_ft = density_altitude_ft,
            case_capacity_gr    = case_capacity_gr,
            twist_rate_in       = twist_rate_in,
            bc_g7               = bc_g7,
            velocity_sd         = velocity_sd,
            analysis_range_m    = analysis_range_m,
            bullet_type         = bullet_type,
            node_cal_factor     = node_cal_factor,
        )
    except (KeyError, ValueError) as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(result)

@app.route("/api/nodes", methods=["POST"])
def api_nodes():
    """Recalculate node analysis using a measured (chronograph) velocity."""
    d = request.get_json(force=True)
    try:
        barrel_length_in   = float(d["barrel_length"])
        sim_bt_ms          = float(d["sim_barrel_time_ms"])
        sim_mv_fps         = float(d["sim_mv_fps"])
        measured_mv_fps    = float(d["measured_mv_fps"])
        if measured_mv_fps <= 0:
            return jsonify({"error": "Measured velocity must be > 0"}), 400
        # Scale simulated barrel time by velocity ratio (faster bullet = shorter barrel time)
        node_cal_factor  = float(d["node_cal_factor"]) if d.get("node_cal_factor") else 1.0
        adjusted_bt_ms = sim_bt_ms * (sim_mv_fps / measured_mv_fps)
        result = node_analysis(adjusted_bt_ms, barrel_length_in, node_cal_factor)
        result["adjusted_barrel_time_ms"] = round(adjusted_bt_ms, 3)
        return jsonify(result)
    except (KeyError, ValueError) as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/calibrate_nodes", methods=["POST"])
def api_calibrate_nodes():
    """Back-calculate real barrel times from a chrono speed ladder and fit T1."""
    d = request.get_json(force=True)
    try:
        barrel_in   = float(d["barrel_length"])
        chrono      = d["chrono_data"]          # [{charge, fps}, …]
        if len(chrono) < 3:
            return jsonify({"error": "Need at least 3 charge/velocity pairs"}), 400

        chrono = sorted(chrono, key=lambda x: float(x["charge"]))

        # Simulate each chrono point to get barrel time
        loaded_coal      = float(d["coal"])              if d.get("coal")              else None
        rifle_max_oal    = float(d["rifle_max_oal"])     if d.get("rifle_max_oal")     else None
        temperature_f    = float(d["temperature_f"])     if d.get("temperature_f")     else 70.0
        case_capacity_gr = float(d["case_capacity_gr"])  if d.get("case_capacity_gr")  else None

        pts = []
        for pt in chrono:
            r = simulate(
                cartridge_id     = d["cartridge_id"],
                bullet_weight_gr = float(d["bullet_weight"]),
                powder_id        = d["powder_id"],
                charge_weight_gr = float(pt["charge"]),
                barrel_length_in = barrel_in,
                loaded_coal      = loaded_coal,
                rifle_max_oal    = rifle_max_oal,
                temperature_f    = temperature_f,
                case_capacity_gr = case_capacity_gr,
            )
            if "error" in r:
                continue
            real_fps = float(pt["fps"])
            sim_fps  = r["muzzle_velocity_fps"]
            sim_bt   = r["barrel_time_ms"]
            # BT scales inversely with velocity
            real_bt  = sim_bt * (sim_fps / real_fps)
            pts.append({
                "charge":  float(pt["charge"]),
                "real_fps": real_fps,
                "sim_fps":  sim_fps,
                "sim_bt":   sim_bt,
                "real_bt":  round(real_bt, 4),
            })

        if len(pts) < 3:
            return jsonify({"error": "Simulation failed for most points"}), 400

        # Velocity sensitivity (fps per grain) — plateau = low sensitivity
        for i, p in enumerate(pts):
            if i == 0:
                p["sens"] = None
            else:
                dc = pts[i]["charge"] - pts[i-1]["charge"]
                p["sens"] = abs(pts[i]["real_fps"] - pts[i-1]["real_fps"]) / dc if dc > 0 else None

        sens_vals = [p["sens"] for p in pts if p["sens"] is not None]
        median_s  = sorted(sens_vals)[len(sens_vals) // 2]
        plateau_thr = median_s * 0.65   # bottom 35% of sensitivity = plateau

        default_nodes = calculate_nodes(barrel_in)

        # For each point, find nearest default node and check if it's a plateau
        t1_fits = []
        for p in pts:
            deltas    = [abs(p["real_bt"] - n) for n in default_nodes]
            near_idx  = deltas.index(min(deltas))
            dist      = deltas[near_idx]
            is_plateau = p["sens"] is not None and p["sens"] < plateau_thr
            p["nearest_node"] = near_idx + 1
            p["dist_ms"]      = round(dist, 4)
            p["is_plateau"]   = is_plateau

            if is_plateau and dist < 0.080:
                t1_est = p["real_bt"] / (NODE_MULTIPLIERS[near_idx] * barrel_in)
                t1_fits.append({
                    "charge": p["charge"],
                    "node":   near_idx + 1,
                    "t1":     t1_est,
                    "weight": 1.0 / (dist + 0.001),
                })

        # Fallback: use all points near a node if no plateaus found
        if not t1_fits:
            for p in pts:
                if p["dist_ms"] < 0.055:
                    t1_est = p["real_bt"] / (NODE_MULTIPLIERS[p["nearest_node"] - 1] * barrel_in)
                    t1_fits.append({
                        "charge": p["charge"],
                        "node":   p["nearest_node"],
                        "t1":     t1_est,
                        "weight": 1.0 / (p["dist_ms"] + 0.001),
                    })

        if not t1_fits:
            return jsonify({
                "error": "No data points close enough to theoretical nodes — "
                         "try adding more charges covering the flat velocity regions",
                "sim_results": pts,
            }), 400

        total_w      = sum(e["weight"] for e in t1_fits)
        t1_cal       = sum(e["t1"] * e["weight"] for e in t1_fits) / total_w
        cal_factor   = t1_cal / NODE_T1_COEFF
        cal_nodes    = [round(t1_cal * m, 4) for m in NODE_MULTIPLIERS]

        return jsonify({
            "sim_results":      pts,
            "default_t1":       round(NODE_T1_COEFF, 6),
            "t1_calibrated":    round(t1_cal, 6),
            "cal_factor":       round(cal_factor, 5),
            "calibrated_nodes": cal_nodes,
            "t1_fits":          t1_fits,
            "plateau_count":    len(t1_fits),
        })
    except (KeyError, ValueError) as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/calibrate_group_size", methods=["POST"])
def api_calibrate_group_size():
    """Back-calculate T1 from a group-size ladder — tightest group identifies the nearest node."""
    d = request.get_json(force=True)
    try:
        barrel_in   = float(d["barrel_length"])
        group_data  = d["group_data"]          # [{charge, group_mm}, …]
        if len(group_data) < 3:
            return jsonify({"error": "Need at least 3 charge/group-size pairs"}), 400

        group_data = sorted(group_data, key=lambda x: float(x["charge"]))

        loaded_coal      = float(d["coal"])              if d.get("coal")              else None
        rifle_max_oal    = float(d["rifle_max_oal"])     if d.get("rifle_max_oal")     else None
        temperature_f    = float(d["temperature_f"])     if d.get("temperature_f")     else 70.0
        case_capacity_gr = float(d["case_capacity_gr"])  if d.get("case_capacity_gr")  else None

        pts = []
        for pt in group_data:
            r = simulate(
                cartridge_id     = d["cartridge_id"],
                bullet_weight_gr = float(d["bullet_weight"]),
                powder_id        = d["powder_id"],
                charge_weight_gr = float(pt["charge"]),
                barrel_length_in = barrel_in,
                loaded_coal      = loaded_coal,
                rifle_max_oal    = rifle_max_oal,
                temperature_f    = temperature_f,
                case_capacity_gr = case_capacity_gr,
            )
            if "error" in r:
                continue
            pts.append({
                "charge":   float(pt["charge"]),
                "group_mm": float(pt["group_mm"]),
                "sim_bt":   round(r["barrel_time_ms"], 4),
                "sim_fps":  round(r["muzzle_velocity_fps"], 1),
            })

        if len(pts) < 3:
            return jsonify({"error": "Simulation failed for most points"}), 400

        # Tightest group = node candidate
        best = min(pts, key=lambda p: p["group_mm"])

        default_nodes = calculate_nodes(barrel_in)

        # Find nearest default node to the best-charge barrel time
        deltas   = [abs(best["sim_bt"] - n) for n in default_nodes]
        near_idx = deltas.index(min(deltas))

        # Back-calculate T1 so that node near_idx lands exactly on best sim_bt
        t1_cal     = best["sim_bt"] / (NODE_MULTIPLIERS[near_idx] * barrel_in)
        cal_factor = t1_cal / NODE_T1_COEFF
        cal_nodes  = [round(t1_cal * m, 4) for m in NODE_MULTIPLIERS]

        # Annotate each point with node proximity at calibrated T1
        for p in pts:
            cal_node_times = [t1_cal * m * barrel_in for m in NODE_MULTIPLIERS]
            cd = [abs(p["sim_bt"] - n) for n in cal_node_times]
            p["nearest_cal_node"] = cd.index(min(cd)) + 1
            p["dist_ms"]          = round(min(cd), 4)

        return jsonify({
            "sim_results":      pts,
            "default_t1":       round(NODE_T1_COEFF, 6),
            "t1_calibrated":    round(t1_cal, 6),
            "cal_factor":       round(cal_factor, 5),
            "calibrated_nodes": cal_nodes,
            "identified_node":  near_idx + 1,
            "node_charge":      best["charge"],
            "node_group_mm":    best["group_mm"],
            "node_sim_bt":      best["sim_bt"],
        })
    except (KeyError, ValueError) as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/calibrate_combined", methods=["POST"])
def api_calibrate_combined():
    """Fit T1 from a combined velocity + group-size ladder.

    Each row can carry fps (velocity correction), group_mm (node confidence), or both.
    Weighting: velocity-plateau factor × inverse group size × inverse node distance.
    Falls back gracefully if only one data type is present.
    """
    d = request.get_json(force=True)
    try:
        barrel_in   = float(d["barrel_length"])
        ladder      = d["ladder_data"]          # [{charge, fps?, group_mm?}, …]
        if len(ladder) < 3:
            return jsonify({"error": "Need at least 3 ladder points"}), 400

        ladder = sorted(ladder, key=lambda x: float(x["charge"]))

        loaded_coal      = float(d["coal"])              if d.get("coal")              else None
        rifle_max_oal    = float(d["rifle_max_oal"])     if d.get("rifle_max_oal")     else None
        temperature_f    = float(d["temperature_f"])     if d.get("temperature_f")     else 70.0
        case_capacity_gr = float(d["case_capacity_gr"])  if d.get("case_capacity_gr")  else None

        pts = []
        for pt in ladder:
            row_coal = float(pt["coal"]) if pt.get("coal") else loaded_coal
            r = simulate(
                cartridge_id     = d["cartridge_id"],
                bullet_weight_gr = float(d["bullet_weight"]),
                powder_id        = d["powder_id"],
                charge_weight_gr = float(pt["charge"]),
                barrel_length_in = barrel_in,
                loaded_coal      = row_coal,
                rifle_max_oal    = rifle_max_oal,
                temperature_f    = temperature_f,
                case_capacity_gr = case_capacity_gr,
            )
            if "error" in r:
                continue
            sim_fps = r["muzzle_velocity_fps"]
            sim_bt  = r["barrel_time_ms"]
            fps     = float(pt["fps"])      if pt.get("fps")      else None
            group   = float(pt["group_mm"]) if pt.get("group_mm") else None

            # Velocity-correct barrel time where fps is available
            real_bt = sim_bt * (sim_fps / fps) if fps else sim_bt

            pts.append({
                "charge":   float(pt["charge"]),
                "sim_fps":  round(sim_fps, 1),
                "real_fps": round(fps, 1) if fps else None,
                "sim_bt":   round(sim_bt, 4),
                "real_bt":  round(real_bt, 4),
                "group_mm": round(group, 1) if group else None,
            })

        if len(pts) < 3:
            return jsonify({"error": "Simulation failed for most points"}), 400

        has_fps    = any(p["real_fps"] for p in pts)
        has_groups = any(p["group_mm"] for p in pts)

        # Warn if COAL varies significantly across rows — tight groups may reflect
        # seating depth sweet spot rather than a barrel vibration node.
        coal_vals = [float(pt["coal"]) for pt in ladder if pt.get("coal")]
        coal_warning = None
        if len(coal_vals) >= 2:
            spread_thou = round((max(coal_vals) - min(coal_vals)) * 1000)
            if spread_thou > 15:
                coal_warning = (
                    f"COAL varies {spread_thou} thou across rows — tight groups may reflect "
                    f"seating depth sensitivity, not a barrel node. For a clean node signal, "
                    f"shoot your charge ladder at a fixed COAL."
                )

        # ── Velocity sensitivity (fps / grain) ──────────────────────────────
        if has_fps:
            for i, p in enumerate(pts):
                prev_fps = pts[i-1]["real_fps"] if i > 0 else None
                if i == 0 or not p["real_fps"] or not prev_fps:
                    p["sens"] = None
                else:
                    dc = pts[i]["charge"] - pts[i-1]["charge"]
                    p["sens"] = abs(p["real_fps"] - prev_fps) / dc if dc > 0 else None
            sv = [p["sens"] for p in pts if p["sens"] is not None]
            median_s    = sorted(sv)[len(sv) // 2] if sv else 1.0
            plateau_thr = median_s * 0.65
        else:
            for p in pts: p["sens"] = None
            plateau_thr = None

        default_nodes = calculate_nodes(barrel_in)

        # ── Build weighted T1 candidates ────────────────────────────────────
        t1_fits = []
        for p in pts:
            deltas   = [abs(p["real_bt"] - n) for n in default_nodes]
            near_idx = deltas.index(min(deltas))
            dist     = deltas[near_idx]
            p["nearest_node"] = near_idx + 1
            p["dist_ms"]      = round(dist, 4)

            # Velocity plateau weight
            if plateau_thr is not None and p["sens"] is not None:
                p["is_plateau"] = p["sens"] < plateau_thr
                vel_w = 1.0 if p["is_plateau"] else 0.1
            else:
                p["is_plateau"] = None
                vel_w = 1.0                              # no fps → neutral

            # Group size weight  (tighter group → more confident on node)
            if p["group_mm"] and p["group_mm"] > 0:
                grp_w = 1.0 / p["group_mm"]
            else:
                grp_w = 1.0                              # no group → neutral

            if dist < 0.080:
                t1_est  = p["real_bt"] / (NODE_MULTIPLIERS[near_idx] * barrel_in)
                comb_w  = vel_w * grp_w / (dist + 0.001)
                t1_fits.append({
                    "charge":       p["charge"],
                    "node":         near_idx + 1,
                    "t1":           t1_est,
                    "weight":       comb_w,
                    "vel_weight":   round(vel_w, 3),
                    "group_weight": round(grp_w, 4),
                    "dist_ms":      round(dist, 4),
                })

        # Fallback: closest point to any node
        if not t1_fits:
            best     = min(pts, key=lambda p: p["dist_ms"])
            near_idx = best["nearest_node"] - 1
            t1_fits.append({
                "charge": best["charge"], "node": near_idx + 1,
                "t1": best["real_bt"] / (NODE_MULTIPLIERS[near_idx] * barrel_in),
                "weight": 1.0, "vel_weight": 1.0, "group_weight": 1.0,
                "dist_ms": best["dist_ms"],
            })

        total_w    = sum(e["weight"] for e in t1_fits)
        t1_cal     = sum(e["t1"] * e["weight"] for e in t1_fits) / total_w
        cal_factor = t1_cal / NODE_T1_COEFF
        cal_nodes  = [round(t1_cal * m, 4) for m in NODE_MULTIPLIERS]

        return jsonify({
            "sim_results":      pts,
            "default_t1":       round(NODE_T1_COEFF, 6),
            "t1_calibrated":    round(t1_cal, 6),
            "cal_factor":       round(cal_factor, 5),
            "calibrated_nodes": cal_nodes,
            "t1_fits":          t1_fits,
            "fit_count":        len(t1_fits),
            "has_fps":          has_fps,
            "has_groups":       has_groups,
            "coal_warning":     coal_warning,
        })
    except (KeyError, ValueError) as e:
        return jsonify({"error": str(e)}), 400

def _enrich_bullet(b):
    """Add ogive_type and jump_sensitivity from OGIVE_MAP lookup."""
    ogive, jump_sens = OGIVE_MAP.get(b["series"], ("tangent", "medium"))
    return {**b, "ogive": ogive, "jump_sensitivity": jump_sens}

@app.route("/api/bullets")
def api_bullets():
    """Return bullets matching a bore diameter (±0.005 in) and optional mfg filter."""
    bore  = request.args.get("bore", type=float)
    mfg   = request.args.get("mfg", "")
    if bore is None:
        return jsonify([_enrich_bullet(b) for b in BULLETS])
    tol   = 0.006
    hits  = [b for b in BULLETS if abs(b["cal"] - bore) <= tol]
    if mfg:
        hits = [b for b in hits if b["mfg"] == mfg]
    return jsonify([_enrich_bullet(b) for b in hits])

@app.route("/api/bullet_mfgs")
def api_bullet_mfgs():
    """Return manufacturers that have bullets matching a bore diameter."""
    bore = request.args.get("bore", type=float)
    tol  = 0.006
    if bore is None:
        mfgs = sorted(set(b["mfg"] for b in BULLETS))
    else:
        mfgs = sorted(set(b["mfg"] for b in BULLETS if abs(b["cal"] - bore) <= tol))
    return jsonify(mfgs)

@app.route("/api/cartridge/<cartridge_id>")
def api_cartridge(cartridge_id):
    cart = next((c for c in CARTRIDGES if c["id"] == cartridge_id), None)
    return jsonify(cart) if cart else (jsonify({"error": "not found"}), 404)

@app.route("/api/sweep", methods=["POST"])
def api_sweep():
    """Run simulate() across a charge weight range and return compact results for ladder chart."""
    d = request.get_json(force=True)
    try:
        charge_start = float(d["charge_start"])
        charge_end   = float(d["charge_end"])
        charge_step  = max(0.1, min(2.0, float(d.get("charge_step", 0.2))))
        if charge_end <= charge_start:
            return jsonify({"error": "charge_end must be > charge_start"}), 400
        n_steps = round((charge_end - charge_start) / charge_step) + 1
        if n_steps > 65:
            return jsonify({"error": f"Too many steps ({n_steps}). Reduce range or increase step size."}), 400

        loaded_coal         = float(d["coal"])              if d.get("coal")              else None
        rifle_max_oal       = float(d["rifle_max_oal"])     if d.get("rifle_max_oal")     else None
        temperature_f       = float(d["temperature_f"])     if d.get("temperature_f")     else 70.0
        density_altitude_ft = float(d["density_altitude_ft"]) if d.get("density_altitude_ft") else 0.0
        case_capacity_gr    = float(d["case_capacity_gr"])  if d.get("case_capacity_gr")  else None

        barrel_in = float(d["barrel_length"])
        charges   = [round(charge_start + i * charge_step, 3) for i in range(n_steps)]

        results, saami_max, nodes_ms = [], None, None
        for cw in charges:
            r = simulate(
                cartridge_id        = d["cartridge_id"],
                bullet_weight_gr    = float(d["bullet_weight"]),
                powder_id           = d["powder_id"],
                charge_weight_gr    = cw,
                barrel_length_in    = barrel_in,
                loaded_coal         = loaded_coal,
                rifle_max_oal       = rifle_max_oal,
                temperature_f       = temperature_f,
                density_altitude_ft = density_altitude_ft,
                case_capacity_gr    = case_capacity_gr,
            )
            if "error" in r:
                continue
            if saami_max is None:
                saami_max = r["saami_max_psi"]
                nodes_ms  = r["nodes_ms"]
            results.append({
                "charge":      cw,
                "mv_fps":      r["muzzle_velocity_fps"],
                "max_psi":     r["max_pressure_psi"],
                "bt_ms":       r["barrel_time_ms"],
                "fill_pct":    r["case_fill_pct"],
                "pct_saami":   r["pressure_percent"],
                "burned_pct":  r["powder_burned_pct"],
            })

        return jsonify({
            "results":      results,
            "ocw_zones":    detect_ocw(results),
            "saami_max_psi": saami_max,
            "nodes_ms":     nodes_ms,
        })
    except (KeyError, ValueError) as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/env_calibrate", methods=["POST"])
def api_env_calibrate():
    """
    Fit a linear model from ladder-test data: MV = MV_ref + alpha*(T-T_ref) + beta*(DA-DA_ref)
    Input: { "data": [{"temp_c": float, "da_ft": float, "fps": float}, ...] }
    Returns coefficients and fit quality.
    """
    body = request.get_json(force=True)
    pts  = body.get("data", [])
    if len(pts) < 2:
        return jsonify({"error": "Need at least 2 data points"}), 400

    temps = [float(p["temp_c"]) for p in pts]
    das   = [float(p["da_ft"])  for p in pts]
    fpss  = [float(p["fps"])    for p in pts]

    t_ref  = sum(temps) / len(temps)
    da_ref = sum(das)   / len(das)
    mv_ref = sum(fpss)  / len(fpss)

    n = len(pts)
    dT  = [t - t_ref  for t in temps]
    dDA = [d - da_ref for d in das]
    dMV = [f - mv_ref for f in fpss]

    # Ordinary least squares via normal equations (no numpy needed)
    a11 = sum(x*x for x in dT)
    a12 = sum(x*y for x,y in zip(dT, dDA))
    a22 = sum(y*y for y in dDA)
    b1  = sum(dT[i]*dMV[i]  for i in range(n))
    b2  = sum(dDA[i]*dMV[i] for i in range(n))
    det = a11*a22 - a12*a12
    if abs(det) < 1e-10:
        alpha = b1 / a11 if a11 > 1e-10 else 0.0
        beta  = b2 / a22 if a22 > 1e-10 else 0.0
    else:
        alpha = (a22*b1 - a12*b2) / det
        beta  = (a11*b2 - a12*b1) / det

    # R² goodness of fit
    ss_res = sum((fpss[i] - (mv_ref + alpha*(temps[i]-t_ref) + beta*(das[i]-da_ref)))**2 for i in range(n))
    ss_tot = sum((f - mv_ref)**2 for f in fpss)
    r2 = 1.0 - ss_res/ss_tot if ss_tot > 1e-10 else 1.0

    return jsonify({
        "alpha_fps_per_c":      round(alpha, 3),
        "beta_fps_per_1000ft":  round(beta * 1000, 3),
        "t_ref_c":              round(t_ref, 1),
        "da_ref_ft":            round(da_ref, 0),
        "mv_ref_fps":           round(mv_ref, 1),
        "r_squared":            round(r2, 4),
        "n_points":             n,
    })


# ── Auth routes ──────────────────────────────────────────────────────────────

@app.route("/api/auth/register", methods=["POST"])
def api_auth_register():
    body     = request.get_json(force=True)
    email    = (body.get('email') or '').strip().lower()
    password = body.get('password') or ''
    if not email or '@' not in email or len(password) < 6:
        return jsonify({"error": "Valid email and password (min 6 chars) required"}), 400
    try:
        db = _db()
        db.execute("INSERT INTO users (email, password_hash) VALUES (?,?)",
                   (email, generate_password_hash(password)))
        db.commit()
        uid = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()['id']
        db.execute("INSERT OR IGNORE INTO user_data (user_id) VALUES (?)", (uid,))
        db.commit()
        db.close()
    except sqlite3.IntegrityError:
        return jsonify({"error": "Email already registered"}), 409
    session.permanent = True
    session['uid']   = uid
    session['email'] = email
    return jsonify({"ok": True, "email": email})


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    body     = request.get_json(force=True)
    email    = (body.get('email') or '').strip().lower()
    password = body.get('password') or ''
    db  = _db()
    row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    db.close()
    if not row or not check_password_hash(row['password_hash'], password):
        return jsonify({"error": "Invalid email or password"}), 401
    session.permanent = True
    session['uid']   = row['id']
    session['email'] = email
    return jsonify({"ok": True, "email": email})


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/auth/me")
def api_auth_me():
    uid = session.get('uid')
    if not uid:
        return jsonify({"logged_in": False})
    return jsonify({"logged_in": True, "email": session.get('email', '')})


# ── User data sync routes ─────────────────────────────────────────────────────

@app.route("/api/user/data", methods=["GET"])
def api_user_data_get():
    uid = session.get('uid')
    if not uid:
        return jsonify({"error": "Not logged in"}), 401
    db  = _db()
    row = db.execute("SELECT * FROM user_data WHERE user_id=?", (uid,)).fetchone()
    db.close()
    if not row:
        return jsonify({"saves": [], "last_state": {}, "node_cal_rows": []})
    return jsonify({
        "saves":         json.loads(row['saves']         or '[]'),
        "last_state":    json.loads(row['last_state']    or '{}'),
        "node_cal_rows": json.loads(row['node_cal_rows'] or '[]'),
    })


@app.route("/api/user/data", methods=["POST"])
def api_user_data_post():
    uid = session.get('uid')
    if not uid:
        return jsonify({"error": "Not logged in"}), 401
    body = request.get_json(force=True)
    saves         = json.dumps(body.get('saves',         []))
    last_state    = json.dumps(body.get('last_state',    {}))
    node_cal_rows = json.dumps(body.get('node_cal_rows', []))
    db = _db()
    row = db.execute("SELECT 1 FROM user_data WHERE user_id=?", (uid,)).fetchone()
    if row:
        db.execute(
            "UPDATE user_data SET saves=?,last_state=?,node_cal_rows=?,updated_at=datetime('now') WHERE user_id=?",
            (saves, last_state, node_cal_rows, uid))
    else:
        db.execute(
            "INSERT INTO user_data (user_id,saves,last_state,node_cal_rows) VALUES (?,?,?,?)",
            (uid, saves, last_state, node_cal_rows))
    db.commit()
    db.close()
    return jsonify({"ok": True})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host="0.0.0.0", port=port)

import os
import io
import csv
import sqlite3
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_from_directory, Response
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "car_log.db")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "heic"}

# Default consumable seeding data — Yongin Circuit + 1-min Gymkhana baseline
CONSUMABLES_DEFAULTS = [
    {"item_name": "엔진 오일", "spec": "5W-30 합성유 (메탈로센 5W-30 GT / 지크 레이싱)",
     "lifespan_months_short": 6,  "lifespan_km_short": 6000,
     "lifespan_months_long": 12,  "lifespan_km_long": 12000,
     "lifespan_circuit": 35, "lifespan_gymkhana": 80},
    {"item_name": "브레이크액", "spec": "모듈 RBF 600 / Racing DOT-4",
     "lifespan_months_short": 12, "lifespan_km_short": 30000,
     "lifespan_months_long": 24,  "lifespan_km_long": 30000,
     "lifespan_circuit": 40, "lifespan_gymkhana": 120},
    {"item_name": "수동 미션 오일", "spec": "레드라인 MT-85 (75W-85) MTF",
     "lifespan_months_short": 36, "lifespan_km_short": 40000,
     "lifespan_months_long": 36,  "lifespan_km_long": 60000,
     "lifespan_circuit": 65, "lifespan_gymkhana": 200},
    {"item_name": "디퍼런셜 오일", "spec": "모듈 기어 300 75W-90 LSD (0.6L)",
     "lifespan_months_short": 36, "lifespan_km_short": 40000,
     "lifespan_months_long": 36,  "lifespan_km_long": 50000,
     "lifespan_circuit": 40, "lifespan_gymkhana": 90},
    {"item_name": "점화 플러그", "spec": "NGK 루테늄 HX / R2558E-8",
     "lifespan_months_short": 0,  "lifespan_km_short": 50000,
     "lifespan_months_long": 0,   "lifespan_km_long": 60000,
     "lifespan_circuit": 130, "lifespan_gymkhana": 280},
    {"item_name": "구동 벨트 세트", "spec": "마즈다 오리지널 순정품",
     "lifespan_months_short": 60, "lifespan_km_short": 90000,
     "lifespan_months_long": 60,  "lifespan_km_long": 90000,
     "lifespan_circuit": 0, "lifespan_gymkhana": 0},
    {"item_name": "엔진 냉각수", "spec": "Mazda Genuine FL22 (장기 주기)",
     "lifespan_months_short": 36, "lifespan_km_short": 60000,
     "lifespan_months_long": 48,  "lifespan_km_long": 60000,
     "lifespan_circuit": 0, "lifespan_gymkhana": 0},
    {"item_name": "서모스탯", "spec": "마즈다 오리지널 순정품",
     "lifespan_months_short": 60, "lifespan_km_short": 90000,
     "lifespan_months_long": 60,  "lifespan_km_long": 90000,
     "lifespan_circuit": 0, "lifespan_gymkhana": 0},
    {"item_name": "에어컨 필터", "spec": "포터2 사이즈 (149x143x15, 6개월 주기)",
     "lifespan_months_short": 6,  "lifespan_km_short": 0,
     "lifespan_months_long": 6,   "lifespan_km_long": 0,
     "lifespan_circuit": 0, "lifespan_gymkhana": 0},
    {"item_name": "엔진 마운트", "spec": "마즈다 오리지널 순정품",
     "lifespan_months_short": 72, "lifespan_km_short": 100000,
     "lifespan_months_long": 72,  "lifespan_km_long": 100000,
     "lifespan_circuit": 0, "lifespan_gymkhana": 0},
    {"item_name": "와이퍼", "spec": "—",
     "lifespan_months_short": 0,  "lifespan_km_short": 0,
     "lifespan_months_long": 0,   "lifespan_km_long": 0,
     "lifespan_circuit": 0, "lifespan_gymkhana": 0},
]


# ─────────────────────────────────────────────
#  DB helpers
# ─────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    conn = get_db()
    c = conn.cursor()

    # ── Existing tables ──
    c.execute("""CREATE TABLE IF NOT EXISTS fueling (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL, odometer INTEGER NOT NULL, fuel_volume REAL NOT NULL,
        cost INTEGER DEFAULT 0, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS maintenance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL, odometer INTEGER, item TEXT NOT NULL,
        notes TEXT, cost INTEGER DEFAULT 0, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS track_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL, odometer INTEGER, session_type TEXT NOT NULL,
        count INTEGER NOT NULL DEFAULT 1, cost INTEGER DEFAULT 0, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS drive_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL, odometer INTEGER, distance INTEGER, memo TEXT,
        photo_path TEXT, cost INTEGER DEFAULT 0, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS insurance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        renewal_date TEXT NOT NULL, expiration_date TEXT NOT NULL,
        cost INTEGER DEFAULT 0, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS odometer_updates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL, odometer INTEGER NOT NULL, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS consumables (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_name TEXT UNIQUE NOT NULL, last_replaced_date TEXT,
        last_replaced_odometer INTEGER DEFAULT 0,
        last_replaced_circuit_sessions INTEGER DEFAULT 0,
        last_replaced_gymkhana_runs INTEGER DEFAULT 0)""")
    c.execute("""CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT UNIQUE NOT NULL, value TEXT NOT NULL)""")

    # ── New tables ──
    c.execute("""CREATE TABLE IF NOT EXISTS vehicle_tax (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL, cost INTEGER DEFAULT 0, notes TEXT, created_at TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS consumables_config (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_name TEXT UNIQUE NOT NULL, spec TEXT DEFAULT '',
        lifespan_months_short REAL DEFAULT 0, lifespan_km_short REAL DEFAULT 0,
        lifespan_months_long  REAL DEFAULT 0, lifespan_km_long  REAL DEFAULT 0,
        lifespan_circuit REAL DEFAULT 0, lifespan_gymkhana REAL DEFAULT 0,
        is_custom INTEGER DEFAULT 0)""")
    c.execute("""CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS route_archive (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        category TEXT DEFAULT '',
        location_text TEXT DEFAULT '',
        route_link TEXT DEFAULT '',
        memo TEXT DEFAULT '',
        photo_path TEXT DEFAULT '',
        created_at TEXT)""")

    # Seed consumables_config with defaults (INSERT OR IGNORE — won't overwrite user edits)
    for item in CONSUMABLES_DEFAULTS:
        c.execute("""INSERT OR IGNORE INTO consumables_config
            (item_name,spec,lifespan_months_short,lifespan_km_short,
             lifespan_months_long,lifespan_km_long,lifespan_circuit,lifespan_gymkhana,is_custom)
            VALUES(?,?,?,?,?,?,?,?,0)""",
            (item["item_name"], item["spec"],
             item["lifespan_months_short"], item["lifespan_km_short"],
             item["lifespan_months_long"],  item["lifespan_km_long"],
             item["lifespan_circuit"], item["lifespan_gymkhana"]))

    # Ensure consumables table mirrors consumables_config
    c.execute("SELECT item_name FROM consumables_config")
    for row in c.fetchall():
        c.execute("INSERT OR IGNORE INTO consumables (item_name) VALUES (?)", (row[0],))

    c.execute("INSERT OR IGNORE INTO settings (key,value) VALUES ('driving_env','short')")
    # Seed app_settings defaults
    for k, v in [("app_title", "MX-5 ND"), ("accent_color", "#e85d04"),
                 ("alert_threshold", "80"), ("vehicle_release_date", ""),
                 ("initial_odometer", ""),
                 ("sidebar_order", '["home","consumables","monthly","logs","routes"]'),
                 ("profile_photo_landscape", ""), ("profile_photo_portrait", ""),
                 ("dark_mode", "auto"),
                 ("tune_interior", "")]:
        c.execute("INSERT OR IGNORE INTO app_settings(key,value) VALUES(?,?)", (k, v))
    # Add sort_order column to consumables_config if not yet present (idempotent migration)
    try:
        c.execute("ALTER TABLE consumables_config ADD COLUMN sort_order INTEGER DEFAULT 0")
    except Exception:
        pass
    # Add purchase_url column (idempotent migration)
    try:
        c.execute("ALTER TABLE consumables_config ADD COLUMN purchase_url TEXT DEFAULT ''")
    except Exception:
        pass
    # Add detailed_memo column (idempotent migration)
    try:
        c.execute("ALTER TABLE consumables_config ADD COLUMN detailed_memo TEXT DEFAULT ''")
    except Exception:
        pass
    # Add odometer column to insurance table (idempotent migration)
    try:
        c.execute("ALTER TABLE insurance ADD COLUMN odometer INTEGER DEFAULT NULL")
    except Exception:
        pass
    # Task 2: Add track setup columns to track_sessions (idempotent migrations)
    for col_def in [
        "circuit_name TEXT DEFAULT ''",
        "lap_time TEXT DEFAULT ''",
        "tire_pressure TEXT DEFAULT ''",
        "suspension_damping TEXT DEFAULT ''",
        "weather TEXT DEFAULT ''",
        "air_temp TEXT DEFAULT ''",
    ]:
        try:
            c.execute(f"ALTER TABLE track_sessions ADD COLUMN {col_def}")
        except Exception:
            pass
    # Wheel Alignment columns for maintenance table (idempotent migrations)
    for col_def in [
        "align_f_camber TEXT DEFAULT ''",
        "align_f_toe    TEXT DEFAULT ''",
        "align_f_caster TEXT DEFAULT ''",
        "align_r_camber TEXT DEFAULT ''",
        "align_r_toe    TEXT DEFAULT ''",
    ]:
        try:
            c.execute(f"ALTER TABLE maintenance ADD COLUMN {col_def}")
        except Exception:
            pass
    conn.commit()
    conn.close()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_current_odometer(conn):
    c = conn.cursor()
    max_odo = 0
    for table, col in [("fueling","odometer"),("maintenance","odometer"),
                        ("track_sessions","odometer"),("drive_logs","odometer"),
                        ("odometer_updates","odometer")]:
        c.execute(f"SELECT MAX({col}) FROM {table}")
        row = c.fetchone()
        if row and row[0]:
            max_odo = max(max_odo, row[0])
    return max_odo


def get_driving_env(conn):
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key='driving_env'")
    row = c.fetchone()
    return row["value"] if row else "short"


def get_vehicle_release_date(conn):
    """Return the user-configured vehicle release date (YYYY-MM-DD), or None."""
    c = conn.cursor()
    c.execute("SELECT value FROM app_settings WHERE key='vehicle_release_date'")
    row = c.fetchone()
    return row["value"] if row and row["value"] else None


def get_total_circuit_laps(conn):
    c = conn.cursor()
    c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='서킷 세션'")
    return c.fetchone()[0]


def get_total_gymkhana_runs(conn):
    c = conn.cursor()
    c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='짐카나 런'")
    return c.fetchone()[0]


def get_last_replacement_info(item_name, conn):
    """
    Dynamically determine the most recent replacement event for an item.
    Checks BOTH the maintenance log (live) AND the manual consumables reset record,
    and returns whichever is more recent.
    Returns: (last_date, last_odo, last_circuit_laps, last_gymkhana_runs)
    """
    c = conn.cursor()

    # Latest maintenance log entry for this item
    c.execute(
        "SELECT date, odometer FROM maintenance WHERE item=? ORDER BY date DESC, id DESC LIMIT 1",
        (item_name,))
    maint = c.fetchone()

    # Manual "교체 완료" reset stored in consumables table
    c.execute(
        "SELECT last_replaced_date, last_replaced_odometer, "
        "last_replaced_circuit_sessions, last_replaced_gymkhana_runs "
        "FROM consumables WHERE item_name=?", (item_name,))
    con = c.fetchone()

    maint_date = maint["date"] if maint and maint["date"] else None
    con_date   = con["last_replaced_date"] if con and con["last_replaced_date"] else None

    if maint_date and (con_date is None or maint_date >= con_date):
        # Maintenance record is more recent (or only source)
        last_date = maint_date
        last_odo  = maint["odometer"] or 0
        c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='서킷 세션' AND date<=?", (last_date,))
        last_circuit_laps = c.fetchone()[0]
        c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='짐카나 런' AND date<=?", (last_date,))
        last_gymkhana = c.fetchone()[0]
    elif con_date:
        last_date         = con_date
        last_odo          = con["last_replaced_odometer"] or 0
        last_circuit_laps = con["last_replaced_circuit_sessions"] or 0
        last_gymkhana     = con["last_replaced_gymkhana_runs"] or 0
    else:
        return None, 0, 0, 0

    return last_date, last_odo, last_circuit_laps, last_gymkhana


def calculate_wear(item_name, driving_env, conn):
    """
    Returns (wear_percentage_or_None, is_visual_inspection).
    Dynamic unit rates are derived from the user-configurable lifespan thresholds.
    Formula: MAX(TimeWear, DistWear) + TrackWear
    """
    c = conn.cursor()
    c.execute("SELECT * FROM consumables_config WHERE item_name=?", (item_name,))
    cfg = c.fetchone()
    if not cfg:
        return None, False

    lm = (cfg["lifespan_months_short"] if driving_env == "short" else cfg["lifespan_months_long"]) or 0
    lk = (cfg["lifespan_km_short"]     if driving_env == "short" else cfg["lifespan_km_long"])     or 0
    lc = cfg["lifespan_circuit"]   or 0
    lg = cfg["lifespan_gymkhana"]  or 0

    # No lifespan defined → visual inspection mode
    if not any(v > 0 for v in [lm, lk, lc, lg]):
        return None, True

    last_date, last_odo, last_circuit_laps, last_gymkhana = get_last_replacement_info(item_name, conn)

    if last_date is None:
        # No replacement history — Option B: use vehicle release date for time-based wear;
        # always use 0km as base so distance wear = current absolute total mileage.
        release_date = get_vehicle_release_date(conn)
        if release_date:
            last_date = release_date
        else:
            # Fall back to earliest log entry in DB for time calculation
            c.execute("""SELECT MIN(d) FROM (
                SELECT MIN(date) AS d FROM fueling      WHERE date IS NOT NULL AND date!=''
                UNION ALL
                SELECT MIN(date) AS d FROM odometer_updates WHERE date IS NOT NULL AND date!=''
            )""")
            rd = c.fetchone()
            if rd and rd[0]:
                last_date = rd[0]
            else:
                return None, False  # No data at all
        # KEY FIX: 0km base → dist = current_odometer (absolute total mileage from factory)
        last_odo          = 0
        last_circuit_laps = 0
        last_gymkhana     = 0

    try:
        last_dt = datetime.strptime(last_date, "%Y-%m-%d")
    except Exception:
        return None, False

    days      = max(0.0, (datetime.now() - last_dt).total_seconds() / 86400.0)
    dist      = max(0.0, float(get_current_odometer(conn)) - float(last_odo))
    circ_laps = max(0, get_total_circuit_laps(conn) - last_circuit_laps)
    gym       = max(0, get_total_gymkhana_runs(conn) - last_gymkhana)

    # Dynamic unit rates
    um = 100.0 / lm         if lm > 0 else 0.0
    uk = 100.0 / (lk/1000)  if lk > 0 else 0.0
    uc = 100.0 / lc          if lc > 0 else 0.0
    ug = 100.0 / lg          if lg > 0 else 0.0

    tw  = (days / 30.4)    * um
    dw  = (dist / 1000.0)  * uk
    trw = circ_laps * uc + gym * ug

    return round(max(tw, dw) + trw, 1), False


def get_total_cost(conn):
    c = conn.cursor()
    total = 0
    for t in ["fueling","maintenance","track_sessions","drive_logs","insurance","vehicle_tax"]:
        try:
            c.execute(f"SELECT COALESCE(SUM(cost),0) FROM {t}")
            total += c.fetchone()[0]
        except Exception:
            pass
    return total


def get_fuel_economy(conn):
    c = conn.cursor()
    c.execute("SELECT odometer, fuel_volume FROM fueling ORDER BY odometer ASC")
    rows = c.fetchall()
    if len(rows) < 2:
        return None
    driven = rows[-1]["odometer"] - rows[0]["odometer"]
    fuel   = sum(r["fuel_volume"] for r in rows[1:])
    if fuel <= 0 or driven <= 0:
        return None
    return round(driven / fuel, 2)


# ─────────────────────────────────────────────
#  Routes
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/static/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/api/settings", methods=["GET","POST"])
def settings():
    conn = get_db()
    try:
        if request.method == "GET":
            return jsonify({"driving_env": get_driving_env(conn)})
        data = request.get_json()
        env  = data.get("driving_env","short")
        if env not in ("short","long"):
            return jsonify({"error":"잘못된 값"}), 400
        conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('driving_env',?)", (env,))
        conn.commit()
        return jsonify({"driving_env": env, "message":"저장 완료"})
    finally:
        conn.close()


@app.route("/api/home")
def home_data():
    conn = get_db()
    try:
        driving_env  = get_driving_env(conn)
        current_odo  = get_current_odometer(conn)
        fuel_economy = get_fuel_economy(conn)
        total_cost   = get_total_cost(conn)
        c = conn.cursor()

        # First-run check
        is_first_run = True
        for tbl in ["fueling","maintenance","track_sessions","drive_logs","insurance","odometer_updates"]:
            c.execute(f"SELECT 1 FROM {tbl} LIMIT 1")
            if c.fetchone():
                is_first_run = False; break

        # Insurance warning
        insurance_warning = None
        c.execute("SELECT expiration_date FROM insurance ORDER BY expiration_date DESC LIMIT 1")
        ins = c.fetchone()
        if ins and ins["expiration_date"]:
            try:
                if (datetime.strptime(ins["expiration_date"],"%Y-%m-%d") - datetime.now()).days <= 30:
                    insurance_warning = ins["expiration_date"]
            except Exception:
                pass

        # Alert threshold from app_settings (default 80)
        c.execute("SELECT value FROM app_settings WHERE key='alert_threshold'")
        row = c.fetchone()
        alert_threshold = float(row["value"]) if row else 80.0

        # ── Mileage metrics ──
        # 1) Distance since acquisition — strictly from user-set initial_odometer (no fallback)
        c.execute("SELECT value FROM app_settings WHERE key='initial_odometer'")
        ini_row = c.fetchone()
        ini_odo_str = ini_row["value"] if ini_row else ""
        initial_odo = None
        if ini_odo_str and ini_odo_str.strip():
            try:
                initial_odo = int(ini_odo_str)
            except ValueError:
                initial_odo = None

        driven_since_acquisition = (current_odo - initial_odo) if (initial_odo is not None and current_odo > initial_odo) else None

        # 2) Distance since insurance renewal (driven_since_insurance)
        driven_since_insurance = None
        c.execute("SELECT renewal_date, odometer FROM insurance ORDER BY renewal_date DESC, id DESC LIMIT 1")
        ins_rec = c.fetchone()
        if ins_rec and ins_rec["renewal_date"]:
            renewal_date = ins_rec["renewal_date"]
            if ins_rec["odometer"] is not None:
                # Priority A: use the odometer stored on the insurance record
                try:
                    odo_at_insurance = int(ins_rec["odometer"])
                except (ValueError, TypeError):
                    odo_at_insurance = None
            else:
                # Priority B: find the MAX odometer across all tables where date <= renewal_date
                odo_at_insurance = None
                for tbl, col, dcol in [
                    ("fueling", "odometer", "date"),
                    ("maintenance", "odometer", "date"),
                    ("track_sessions", "odometer", "date"),
                    ("drive_logs", "odometer", "date"),
                    ("odometer_updates", "odometer", "date"),
                ]:
                    c.execute(f"SELECT MAX({col}) FROM {tbl} WHERE {col} IS NOT NULL AND {dcol} <= ?", (renewal_date,))
                    r = c.fetchone()
                    if r and r[0] is not None:
                        odo_at_insurance = r[0] if odo_at_insurance is None else max(odo_at_insurance, r[0])
            if odo_at_insurance is not None and current_odo > odo_at_insurance:
                driven_since_insurance = current_odo - odo_at_insurance

        # Recent 6 fill-up section fuel economy (구간 연비, Bug #1)
        now = datetime.now()
        c.execute("SELECT date, odometer, fuel_volume FROM fueling ORDER BY odometer ASC, id ASC")
        frows = c.fetchall()
        fuel_trend = []
        for i in range(1, len(frows)):
            d_km = frows[i]["odometer"] - frows[i-1]["odometer"]
            fuel  = frows[i]["fuel_volume"]
            if fuel > 0 and d_km > 0:
                fuel_trend.append({"label": frows[i]["date"], "economy": round(d_km / fuel, 2)})
        fuel_trend = fuel_trend[-6:]        # Keep last 6 fill-up sections
        fuel_trend_filtered = fuel_trend    # All entries are valid (pre-filtered above)

        # Monthly expenditure — last 6 calendar months (Bug #2: robust modular arithmetic)
        monthly_expenditure = []
        for i in range(5, -1, -1):
            raw_m    = now.month - i
            year_num = now.year + (raw_m - 1) // 12   # Python // floors toward -inf → correct rollover
            month_num = (raw_m - 1) % 12 + 1           # Python % always non-negative → correct wrap
            ms = f"{year_num}-{month_num:02d}"
            cost = 0
            for tbl, dcol in [("fueling","date"),("maintenance","date"),("track_sessions","date"),
                               ("drive_logs","date"),("insurance","renewal_date"),("vehicle_tax","date")]:
                try:
                    c.execute(f"SELECT COALESCE(SUM(cost),0) FROM {tbl} WHERE {dcol} LIKE ?", (ms+"%",))
                    cost += c.fetchone()[0]
                except Exception:
                    pass
            monthly_expenditure.append({"month": ms, "cost": cost})

        # Wear warnings — include all items >= alert_threshold
        warnings = []
        c.execute("SELECT item_name FROM consumables_config ORDER BY id")
        for row in c.fetchall():
            wear, visual = calculate_wear(row["item_name"], driving_env, conn)
            if wear is not None and wear >= alert_threshold:
                warnings.append({
                    "item": row["item_name"],
                    "wear": wear,
                    "critical": wear >= 100,
                    "warning": 90 <= wear < 100,
                    "safe": alert_threshold <= wear < 90,
                })
        warnings.sort(key=lambda x: x["wear"], reverse=True)

        # Recent logs — Bug #3: per-table ORDER BY date DESC, id DESC for deterministic ordering
        recent = []
        recent_queries = [
            "SELECT id,date,'주유' AS type,CAST(fuel_volume AS TEXT)||'L 주유' AS desc_text,cost,created_at FROM fueling ORDER BY date DESC,id DESC LIMIT 10",
            "SELECT id,date,'정비' AS type,item AS desc_text,cost,created_at FROM maintenance ORDER BY date DESC,id DESC LIMIT 10",
            "SELECT id,date,'트랙' AS type,CASE WHEN session_type='서킷 세션' THEN session_type||' '||CAST(count AS TEXT)||' Laps' ELSE session_type||' '||CAST(count AS TEXT)||'회' END AS desc_text,cost,created_at FROM track_sessions ORDER BY date DESC,id DESC LIMIT 10",
            "SELECT id,date,'주행' AS type,COALESCE(memo,CAST(distance AS TEXT)||'km 주행') AS desc_text,cost,created_at FROM drive_logs ORDER BY date DESC,id DESC LIMIT 10",
            "SELECT id,renewal_date AS date,'보험' AS type,'자동차 보험 갱신' AS desc_text,cost,created_at FROM insurance ORDER BY renewal_date DESC,id DESC LIMIT 10",
            "SELECT id,date,'자동차세' AS type,COALESCE(notes,'자동차세') AS desc_text,cost,created_at FROM vehicle_tax ORDER BY date DESC,id DESC LIMIT 10",
            "SELECT id,date,'주행거리갱신' AS type,CAST(odometer AS TEXT)||'km 갱신' AS desc_text,0 AS cost,created_at FROM odometer_updates ORDER BY date DESC,id DESC LIMIT 10",
        ]
        for sql in recent_queries:
            c.execute(sql)
            for r in c.fetchall():
                recent.append({"date":r["date"],"type":r["type"],"desc":r["desc_text"],
                               "cost":r["cost"],"created_at":r["created_at"] or "","row_id":r["id"]})
        # Primary sort: date DESC; secondary: created_at DESC (non-empty > empty); tertiary: id DESC
        recent.sort(key=lambda x:(x["date"], x["created_at"] or "0", x["row_id"]), reverse=True)
        recent = recent[:5]

        # Task 3: TCO — cost per km since acquisition
        if driven_since_acquisition and driven_since_acquisition > 0:
            cost_per_km = round(total_cost / driven_since_acquisition)
        else:
            cost_per_km = None

        return jsonify({
            "current_odometer": current_odo, "fuel_economy": fuel_economy,
            "total_cost": total_cost, "driving_env": driving_env,
            "warnings": warnings, "recent_logs": recent,
            "is_first_run": is_first_run, "insurance_warning": insurance_warning,
            "fuel_trend": fuel_trend_filtered, "monthly_expenditure": monthly_expenditure,
            "alert_threshold": alert_threshold,
            "driven_since_acquisition": driven_since_acquisition,
            "driven_since_insurance": driven_since_insurance,
            "cost_per_km": cost_per_km,
        })
    finally:
        conn.close()


@app.route("/api/consumables")
def consumables_status():
    conn = get_db()
    try:
        driving_env = get_driving_env(conn)
        c = conn.cursor()
        c.execute("SELECT * FROM consumables_config ORDER BY sort_order ASC, id ASC")
        result = []
        for cfg in c.fetchall():
            name = cfg["item_name"]
            wear, visual = calculate_wear(name, driving_env, conn)
            last_date, last_odo, _, _ = get_last_replacement_info(name, conn)
            result.append({
                "name": name,
                "spec": cfg["spec"],
                "wear": wear,
                "visual_inspection": visual,
                "last_replaced": {"date": last_date, "odometer": last_odo} if last_date else None,
                "lifespan_months_short": cfg["lifespan_months_short"],
                "lifespan_km_short":     cfg["lifespan_km_short"],
                "lifespan_months_long":  cfg["lifespan_months_long"],
                "lifespan_km_long":      cfg["lifespan_km_long"],
                "lifespan_circuit":      cfg["lifespan_circuit"],
                "lifespan_gymkhana":     cfg["lifespan_gymkhana"],
                "is_custom":             cfg["is_custom"],
                "purchase_url":          cfg["purchase_url"] or "",
                "detailed_memo":         cfg["detailed_memo"] or "",
            })
        return jsonify({"driving_env": driving_env, "consumables": result})
    finally:
        conn.close()


@app.route("/api/consumables/add", methods=["POST"])
def add_consumable():
    data = request.get_json()
    name = (data.get("item_name") or "").strip()
    if not name:
        return jsonify({"error":"소모품 이름은 필수입니다."}), 400
    conn = get_db()
    try:
        conn.execute("""INSERT INTO consumables_config
            (item_name,spec,lifespan_months_short,lifespan_km_short,
             lifespan_months_long,lifespan_km_long,lifespan_circuit,lifespan_gymkhana,is_custom,
             purchase_url,detailed_memo)
            VALUES(?,?,?,?,?,?,?,?,1,?,?)""",
            (name, data.get("spec",""),
             float(data.get("lifespan_months_short") or 0), float(data.get("lifespan_km_short") or 0),
             float(data.get("lifespan_months_long")  or 0), float(data.get("lifespan_km_long")  or 0),
             float(data.get("lifespan_circuit")      or 0), float(data.get("lifespan_gymkhana") or 0),
             data.get("purchase_url", ""), data.get("detailed_memo", "")))
        conn.execute("INSERT OR IGNORE INTO consumables (item_name) VALUES (?)", (name,))
        conn.commit()
        return jsonify({"message": f"{name} 소모품이 추가되었습니다."})
    except sqlite3.IntegrityError:
        return jsonify({"error":"이미 존재하는 소모품 이름입니다."}), 400
    finally:
        conn.close()


@app.route("/api/consumables/edit", methods=["POST"])
def edit_consumable():
    data = request.get_json()
    name = (data.get("item_name") or "").strip()
    if not name:
        return jsonify({"error":"소모품 이름은 필수입니다."}), 400
    conn = get_db()
    try:
        conn.execute("""UPDATE consumables_config SET
            spec=?,lifespan_months_short=?,lifespan_km_short=?,
            lifespan_months_long=?,lifespan_km_long=?,
            lifespan_circuit=?,lifespan_gymkhana=?,
            purchase_url=?,detailed_memo=?
            WHERE item_name=?""",
            (data.get("spec",""),
             float(data.get("lifespan_months_short") or 0), float(data.get("lifespan_km_short") or 0),
             float(data.get("lifespan_months_long")  or 0), float(data.get("lifespan_km_long")  or 0),
             float(data.get("lifespan_circuit")      or 0), float(data.get("lifespan_gymkhana") or 0),
             data.get("purchase_url", ""), data.get("detailed_memo", ""),
             name))
        conn.commit()
        return jsonify({"message": f"{name} 정보가 수정되었습니다."})
    finally:
        conn.close()


@app.route("/api/consumables/delete", methods=["POST"])
def delete_consumable():
    data = request.get_json()
    name = (data.get("item_name") or "").strip()
    if not name:
        return jsonify({"error": "소모품 이름은 필수입니다."}), 400
    conn = get_db()
    try:
        c = conn.cursor()
        c.execute("SELECT 1 FROM consumables_config WHERE item_name=?", (name,))
        if not c.fetchone():
            return jsonify({"error": "존재하지 않는 소모품입니다."}), 404
        # Cascading delete: maintenance logs first, then consumable records
        conn.execute("DELETE FROM maintenance WHERE item=?", (name,))
        conn.execute("DELETE FROM consumables WHERE item_name=?", (name,))
        conn.execute("DELETE FROM consumables_config WHERE item_name=?", (name,))
        conn.commit()
        return jsonify({"message": f"{name} 소모품 및 관련 정비 기록이 삭제되었습니다."})
    finally:
        conn.close()


@app.route("/api/consumables/reset", methods=["POST"])
def reset_consumable():
    data = request.get_json()
    name = data.get("item_name")
    conn = get_db()
    try:
        c = conn.cursor()
        c.execute("SELECT 1 FROM consumables_config WHERE item_name=?", (name,))
        if not c.fetchone():
            return jsonify({"error":"잘못된 소모품 이름"}), 400
        today          = datetime.now().strftime("%Y-%m-%d")
        cur_odo        = get_current_odometer(conn)
        tot_circuit    = get_total_circuit_laps(conn)
        tot_gym        = get_total_gymkhana_runs(conn)
        conn.execute(
            "UPDATE consumables SET last_replaced_date=?,last_replaced_odometer=?,"
            "last_replaced_circuit_sessions=?,last_replaced_gymkhana_runs=? WHERE item_name=?",
            (today, cur_odo, tot_circuit, tot_gym, name))
        conn.commit()
        return jsonify({"message":f"{name} 교체 완료 처리되었습니다.","date":today,"odometer":cur_odo})
    finally:
        conn.close()


# ── Log endpoints ──

@app.route("/api/log/fuel", methods=["POST"])
def log_fuel():
    data = request.get_json()
    if not data.get("date") or not data.get("odometer") or not data.get("fuel_volume"):
        return jsonify({"error":"날짜, 주행거리, 주유량은 필수입니다."}), 400
    conn = get_db()
    try:
        conn.execute("INSERT INTO fueling(date,odometer,fuel_volume,cost,created_at) VALUES(?,?,?,?,?)",
                     (data["date"], int(data["odometer"]), float(data["fuel_volume"]),
                      int(data.get("cost",0) or 0), datetime.now().isoformat()))
        conn.commit()
        return jsonify({"message":"주유 기록이 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/log/maintenance", methods=["POST"])
def log_maintenance():
    data = request.get_json()
    if not data.get("date") or not data.get("item"):
        return jsonify({"error":"날짜와 소모품 항목은 필수입니다."}), 400
    conn = get_db()
    try:
        odo = int(data["odometer"]) if data.get("odometer") else None
        # If item is "기타", use custom_item text as the actual item name
        item_name = data["item"]
        if item_name == "기타":
            custom = (data.get("custom_item") or "").strip()
            if not custom:
                return jsonify({"error": "기타 선택 시 직접 입력란을 채워주세요."}), 400
            item_name = custom
        conn.execute(
            "INSERT INTO maintenance(date,odometer,item,notes,cost,"
            "align_f_camber,align_f_toe,align_f_caster,align_r_camber,align_r_toe,"
            "created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (data["date"], odo, item_name, data.get("notes", ""),
             int(data.get("cost", 0) or 0),
             data.get("align_f_camber", "") or "",
             data.get("align_f_toe",    "") or "",
             data.get("align_f_caster", "") or "",
             data.get("align_r_camber", "") or "",
             data.get("align_r_toe",    "") or "",
             datetime.now().isoformat()))
        conn.commit()
        # NOTE: consumables table is NOT updated here anymore.
        # calculate_wear() reads the maintenance log dynamically — this fixes the deletion bug.
        return jsonify({"message":"정비 기록이 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/log/track", methods=["POST"])
def log_track():
    data = request.get_json()
    if not data.get("date") or not data.get("session_type") or not data.get("count"):
        return jsonify({"error":"날짜, 세션 유형, 횟수는 필수입니다."}), 400
    conn = get_db()
    try:
        odo = int(data["odometer"]) if data.get("odometer") else None
        conn.execute(
            "INSERT INTO track_sessions(date,odometer,session_type,count,cost,"
            "circuit_name,lap_time,tire_pressure,suspension_damping,weather,air_temp,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (data["date"], odo, data["session_type"], int(data["count"]),
             int(data.get("cost",0) or 0),
             data.get("circuit_name","") or "",
             data.get("lap_time","") or "",
             data.get("tire_pressure","") or "",
             data.get("suspension_damping","") or "",
             data.get("weather","") or "",
             data.get("air_temp","") or "",
             datetime.now().isoformat()))
        conn.commit()
        return jsonify({"message":"트랙 주행 기록이 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/track/best_laps")
def track_best_laps():
    """Return the best (lexicographically smallest) lap time per circuit for 서킷 세션.
    Also returns weather and air_temp from the session that achieved the best lap.
    """
    conn = get_db()
    try:
        c = conn.cursor()
        # Subquery: find the best lap per circuit, then join back to get weather/air_temp
        c.execute("""
            SELECT t.circuit_name, t.lap_time AS best_lap, t.weather, t.air_temp
            FROM track_sessions t
            INNER JOIN (
                SELECT circuit_name, MIN(lap_time) AS min_lap
                FROM track_sessions
                WHERE session_type = '서킷 세션'
                  AND circuit_name != ''
                  AND lap_time != ''
                GROUP BY circuit_name
            ) best ON t.circuit_name = best.circuit_name AND t.lap_time = best.min_lap
            WHERE t.session_type = '서킷 세션'
              AND t.circuit_name != ''
              AND t.lap_time != ''
            GROUP BY t.circuit_name
            ORDER BY t.circuit_name
        """)
        results = [
            {
                "circuit": r["circuit_name"],
                "best_lap": r["best_lap"],
                "weather": r["weather"] or "",
                "air_temp": r["air_temp"] or "",
            }
            for r in c.fetchall()
        ]
        return jsonify({"best_laps": results})
    finally:
        conn.close()


@app.route("/api/log/drive", methods=["POST"])
def log_drive():
    conn = get_db()
    try:
        odo   = int(request.form.get("odometer")) if request.form.get("odometer") else None
        dist  = int(request.form.get("distance")) if request.form.get("distance") else None
        photo = None
        if "photo" in request.files:
            f = request.files["photo"]
            if f and f.filename and allowed_file(f.filename):
                fn = secure_filename(f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{f.filename}")
                f.save(os.path.join(app.config["UPLOAD_FOLDER"], fn))
                photo = f"/static/uploads/{fn}"
        conn.execute("INSERT INTO drive_logs(date,odometer,distance,memo,photo_path,cost,created_at) VALUES(?,?,?,?,?,?,?)",
                     (request.form.get("date"), odo, dist, request.form.get("memo",""),
                      photo, int(request.form.get("cost",0) or 0), datetime.now().isoformat()))
        conn.commit()
        return jsonify({"message":"주행 기록이 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/log/insurance", methods=["POST"])
def log_insurance():
    data = request.get_json()
    if not data.get("renewal_date") or not data.get("expiration_date"):
        return jsonify({"error":"갱신일과 만료일은 필수입니다."}), 400
    conn = get_db()
    try:
        odo = int(data["odometer"]) if data.get("odometer") else None
        conn.execute("INSERT INTO insurance(renewal_date,expiration_date,cost,odometer,created_at) VALUES(?,?,?,?,?)",
                     (data["renewal_date"], data["expiration_date"],
                      int(data.get("cost",0) or 0), odo, datetime.now().isoformat()))
        conn.commit()
        return jsonify({"message":"보험 기록이 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/log/odometer", methods=["POST"])
def log_odometer():
    data = request.get_json()
    if not data.get("date") or not data.get("odometer"):
        return jsonify({"error":"날짜와 주행거리는 필수입니다."}), 400
    conn = get_db()
    try:
        conn.execute("INSERT INTO odometer_updates(date,odometer,created_at) VALUES(?,?,?)",
                     (data["date"], int(data["odometer"]), datetime.now().isoformat()))
        conn.commit()
        return jsonify({"message":"주행거리가 갱신되었습니다.", "odometer": int(data["odometer"])})
    finally:
        conn.close()


@app.route("/api/log/vehicle_tax", methods=["POST"])
def log_vehicle_tax():
    data = request.get_json()
    if not data.get("date") or not data.get("cost"):
        return jsonify({"error":"날짜와 세액은 필수입니다."}), 400
    conn = get_db()
    try:
        conn.execute("INSERT INTO vehicle_tax(date,cost,notes,created_at) VALUES(?,?,?,?)",
                     (data["date"], int(data.get("cost",0) or 0),
                      data.get("notes",""), datetime.now().isoformat()))
        conn.commit()
        return jsonify({"message":"자동차세 기록이 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/logs/all")
def all_logs():
    conn = get_db()
    try:
        c = conn.cursor()
        logs = []
        c.execute("SELECT * FROM fueling ORDER BY date DESC,id DESC")
        for r in c.fetchall():
            logs.append({"table":"fueling","id":r["id"],"date":r["date"],"type":"주유",
                          "odometer":r["odometer"],"desc":f"{r['fuel_volume']}L 주유","cost":r["cost"]})
        c.execute("SELECT * FROM maintenance ORDER BY date DESC,id DESC")
        for r in c.fetchall():
            # desc = item name only; notes returned separately for collapsible memo
            rkeys = r.keys()
            logs.append({"table":"maintenance","id":r["id"],"date":r["date"],"type":"정비",
                          "odometer":r["odometer"],"desc":r["item"],
                          "notes": r["notes"] or "",
                          "cost":r["cost"],"item":r["item"],
                          "align_f_camber": r["align_f_camber"] if "align_f_camber" in rkeys else "",
                          "align_f_toe":    r["align_f_toe"]    if "align_f_toe"    in rkeys else "",
                          "align_f_caster": r["align_f_caster"] if "align_f_caster" in rkeys else "",
                          "align_r_camber": r["align_r_camber"] if "align_r_camber" in rkeys else "",
                          "align_r_toe":    r["align_r_toe"]    if "align_r_toe"    in rkeys else "",
                          })
        c.execute("SELECT * FROM track_sessions ORDER BY date DESC,id DESC")
        for r in c.fetchall():
            if r["session_type"] == "서킷 세션":
                track_desc = f"{r['session_type']} {r['count']} Laps"
            else:
                track_desc = f"{r['session_type']} {r['count']}회"
            logs.append({"table":"track_sessions","id":r["id"],"date":r["date"],"type":"트랙",
                          "odometer":r["odometer"],"desc":track_desc,"cost":r["cost"]})
        c.execute("SELECT * FROM drive_logs ORDER BY date DESC,id DESC")
        for r in c.fetchall():
            logs.append({"table":"drive_logs","id":r["id"],"date":r["date"],"type":"주행",
                          "odometer":r["odometer"],"desc":r["memo"] or f"{r['distance'] or ''}km 주행",
                          "cost":r["cost"],"photo_path":r["photo_path"]})
        c.execute("SELECT * FROM insurance ORDER BY renewal_date DESC,id DESC")
        for r in c.fetchall():
            ins_odo = r["odometer"] if "odometer" in r.keys() else None
            logs.append({"table":"insurance","id":r["id"],"date":r["renewal_date"],"type":"보험",
                          "odometer":ins_odo,"desc":f"보험 갱신 (만료: {r['expiration_date']})","cost":r["cost"],
                          "renewal_date":r["renewal_date"],"expiration_date":r["expiration_date"]})
        c.execute("SELECT * FROM vehicle_tax ORDER BY date DESC,id DESC")
        for r in c.fetchall():
            logs.append({"table":"vehicle_tax","id":r["id"],"date":r["date"],"type":"자동차세",
                          "odometer":None,"desc":r["notes"] or "자동차세","cost":r["cost"]})
        c.execute("SELECT * FROM odometer_updates ORDER BY date DESC,id DESC")
        for r in c.fetchall():
            logs.append({"table":"odometer_updates","id":r["id"],"date":r["date"],"type":"주행거리",
                          "odometer":r["odometer"],"desc":f"{r['odometer']:,}km 갱신","cost":0})
        logs.sort(key=lambda x:(x["date"],x.get("id",0)), reverse=True)
        return jsonify({"logs": logs})
    finally:
        conn.close()


@app.route("/api/logs/delete", methods=["POST"])
def delete_log():
    data   = request.get_json()
    table  = data.get("table")
    log_id = data.get("id")
    allowed = ["fueling","maintenance","track_sessions","drive_logs","insurance","odometer_updates","vehicle_tax"]
    if table not in allowed:
        return jsonify({"error":"잘못된 테이블"}), 400
    conn = get_db()
    try:
        conn.execute(f"DELETE FROM {table} WHERE id=?", (log_id,))
        conn.commit()
        # Consumable wear is recalculated dynamically on next request — no static state to update.
        return jsonify({"message":"삭제되었습니다."})
    finally:
        conn.close()


@app.route("/api/logs/edit", methods=["POST"])
def edit_log():
    data   = request.get_json()
    table  = data.get("table")
    log_id = data.get("id")
    fields = data.get("fields", {})
    allowed = ["fueling","maintenance","track_sessions","drive_logs","insurance","odometer_updates","vehicle_tax"]
    allowed_cols = {
        "fueling":          {"date","odometer","fuel_volume","cost"},
        "maintenance":      {"date","odometer","item","notes","cost",
                             "align_f_camber","align_f_toe","align_f_caster",
                             "align_r_camber","align_r_toe"},
        "track_sessions":   {"date","odometer","session_type","count","cost",
                             "circuit_name","lap_time","tire_pressure","suspension_damping",
                             "weather","air_temp"},
        "drive_logs":       {"date","odometer","distance","memo","cost"},
        "insurance":        {"renewal_date","expiration_date","cost","odometer"},
        "odometer_updates": {"date","odometer"},
        "vehicle_tax":      {"date","cost","notes"},
    }
    if table not in allowed:
        return jsonify({"error":"잘못된 테이블"}), 400
    safe = {k:v for k,v in fields.items() if k in allowed_cols[table]}
    if not safe:
        return jsonify({"error":"수정 가능한 필드가 없습니다."}), 400
    clause = ", ".join(f"{col}=?" for col in safe)
    conn = get_db()
    try:
        conn.execute(f"UPDATE {table} SET {clause} WHERE id=?", list(safe.values())+[log_id])
        conn.commit()
        return jsonify({"message":"수정되었습니다."})
    finally:
        conn.close()


@app.route("/api/monthly_stats")
def monthly_stats():
    month = request.args.get("month","")
    conn  = get_db()
    try:
        c = conn.cursor()

        # Collect all months with any data
        month_set = set()
        for tbl, dcol in [("fueling","date"),("maintenance","date"),("track_sessions","date"),
                           ("drive_logs","date"),("insurance","renewal_date"),
                           ("vehicle_tax","date"),("odometer_updates","date")]:
            try:
                c.execute(f"SELECT DISTINCT substr({dcol},1,7) FROM {tbl} WHERE {dcol} IS NOT NULL AND {dcol}!=''")
                for r in c.fetchall():
                    if r[0]: month_set.add(r[0])
            except Exception:
                pass
        available_months = sorted(month_set, reverse=True)

        if not month:
            if available_months:
                month = available_months[0]
            else:
                return jsonify({"available_months":[], "current_month": "", "stats":None})

        pat = month + "%"

        # Monthly distance: MAX(odo) - MIN(odo) for all odometer-bearing logs in that month
        max_odo = 0; min_odo = None
        for tbl, col in [("fueling","odometer"),("maintenance","odometer"),
                          ("track_sessions","odometer"),("drive_logs","odometer"),
                          ("odometer_updates","odometer")]:
            try:
                c.execute(f"SELECT MAX({col}),MIN({col}) FROM {tbl} WHERE date LIKE ? AND {col} IS NOT NULL", (pat,))
                r = c.fetchone()
                if r and r[0] is not None:
                    max_odo = max(max_odo, r[0])
                    min_odo = r[1] if min_odo is None else min(min_odo, r[1])
            except Exception:
                pass
        monthly_distance = (max_odo - min_odo) if (min_odo is not None and max_odo > min_odo) else 0

        # Monthly fuel economy
        c.execute("SELECT odometer,fuel_volume FROM fueling WHERE date LIKE ? ORDER BY odometer ASC", (pat,))
        frows = c.fetchall()
        monthly_economy = None
        if len(frows) >= 2:
            d_km = frows[-1]["odometer"] - frows[0]["odometer"]
            fuel  = sum(r["fuel_volume"] for r in frows[1:])
            if fuel > 0 and d_km > 0:
                monthly_economy = round(d_km / fuel, 2)

        # Cost breakdown
        def qsum(tbl, dcol):
            c.execute(f"SELECT COALESCE(SUM(cost),0) FROM {tbl} WHERE {dcol} LIKE ?", (pat,))
            return c.fetchone()[0]

        fuel_cost  = qsum("fueling",       "date")
        maint_cost = qsum("maintenance",    "date")
        track_cost = qsum("track_sessions", "date")
        drive_cost = qsum("drive_logs",     "date")
        ins_cost   = qsum("insurance",      "renewal_date")
        tax_cost   = qsum("vehicle_tax",    "date")
        total_cost = fuel_cost + maint_cost + track_cost + drive_cost + ins_cost + tax_cost

        # Monthly logs — chronological list of all records in this month
        monthly_logs = []
        c.execute("SELECT id,date,odometer,fuel_volume,cost FROM fueling WHERE date LIKE ? ORDER BY date ASC,id ASC", (pat,))
        for r in c.fetchall():
            monthly_logs.append({"type":"주유","date":r["date"],"odometer":r["odometer"],
                                  "desc":f"{r['fuel_volume']}L 주유","cost":r["cost"]})
        c.execute("SELECT id,date,odometer,item,notes,cost FROM maintenance WHERE date LIKE ? ORDER BY date ASC,id ASC", (pat,))
        for r in c.fetchall():
            monthly_logs.append({"type":"정비","date":r["date"],"odometer":r["odometer"],
                                  "desc":r["item"],"notes":r["notes"] or "","cost":r["cost"]})
        c.execute("SELECT id,date,odometer,session_type,count,cost FROM track_sessions WHERE date LIKE ? ORDER BY date ASC,id ASC", (pat,))
        for r in c.fetchall():
            if r["session_type"] == "서킷 세션":
                track_desc = f"{r['session_type']} {r['count']} Laps"
            else:
                track_desc = f"{r['session_type']} {r['count']}회"
            monthly_logs.append({"type":"트랙","date":r["date"],"odometer":r["odometer"],
                                  "desc":track_desc,"cost":r["cost"]})
        c.execute("SELECT id,date,odometer,memo,distance,cost FROM drive_logs WHERE date LIKE ? ORDER BY date ASC,id ASC", (pat,))
        for r in c.fetchall():
            monthly_logs.append({"type":"주행","date":r["date"],"odometer":r["odometer"],
                                  "desc":r["memo"] or f"{r['distance'] or ''}km 주행","cost":r["cost"]})
        c.execute("SELECT id,renewal_date,expiration_date,cost FROM insurance WHERE renewal_date LIKE ? ORDER BY renewal_date ASC,id ASC", (pat,))
        for r in c.fetchall():
            monthly_logs.append({"type":"보험","date":r["renewal_date"],"odometer":None,
                                  "desc":f"보험 갱신 (만료: {r['expiration_date']})","cost":r["cost"]})
        c.execute("SELECT id,date,cost,notes FROM vehicle_tax WHERE date LIKE ? ORDER BY date ASC,id ASC", (pat,))
        for r in c.fetchall():
            monthly_logs.append({"type":"자동차세","date":r["date"],"odometer":None,
                                  "desc":r["notes"] or "자동차세","cost":r["cost"]})
        monthly_logs.sort(key=lambda x: x["date"])

        return jsonify({
            "available_months": available_months,
            "current_month": month,
            "stats": {
                "monthly_distance":  monthly_distance,
                "monthly_economy":   monthly_economy,
                "monthly_fuel_cost": fuel_cost,
                "monthly_maint_cost": maint_cost,
                "monthly_total_cost": total_cost,
            },
            "monthly_logs": monthly_logs,
        })
    finally:
        conn.close()


@app.route("/api/app_settings", methods=["GET", "POST"])
def app_settings_api():
    conn = get_db()
    try:
        if request.method == "GET":
            c = conn.cursor()
            c.execute("SELECT key, value FROM app_settings")
            result = {r["key"]: r["value"] for r in c.fetchall()}
            return jsonify({
                "app_title":                result.get("app_title",             "MX-5 ND"),
                "accent_color":             result.get("accent_color",          "#e85d04"),
                "alert_threshold":          result.get("alert_threshold",       "80"),
                "vehicle_release_date":     result.get("vehicle_release_date",  ""),
                "initial_odometer":         result.get("initial_odometer",      ""),
                "sidebar_order":            result.get("sidebar_order",
                                                '["home","consumables","monthly","logs","routes"]'),
                # Legacy single-photo key (kept for backward compat)
                "profile_photo_path":       result.get("profile_photo_path",    ""),
                # Dual-layout photo keys (new)
                "profile_photo_landscape":  result.get("profile_photo_landscape",
                                                result.get("profile_photo_path", "")),
                "profile_photo_portrait":   result.get("profile_photo_portrait",  ""),
                "tune_powertrain":          result.get("tune_powertrain",         ""),
                "tune_suspension_chassis":  result.get("tune_suspension_chassis", ""),
                "tune_exterior_wheels":     result.get("tune_exterior_wheels",    ""),
                "tune_interior":            result.get("tune_interior",           ""),
                "dark_mode":               result.get("dark_mode",               "auto"),
            })
        data = request.get_json()
        editable = [
            "app_title", "accent_color", "alert_threshold", "vehicle_release_date",
            "initial_odometer", "sidebar_order",
            "profile_photo_path", "profile_photo_landscape", "profile_photo_portrait",
            "tune_powertrain", "tune_suspension_chassis", "tune_exterior_wheels",
            "tune_interior",
            "dark_mode",
        ]
        for key in editable:
            if key in data:
                conn.execute("INSERT OR REPLACE INTO app_settings(key,value) VALUES(?,?)",
                             (key, str(data[key])))
        conn.commit()
        return jsonify({"message": "앱 설정이 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/app_settings/upload_profile_photo", methods=["POST"])
def upload_profile_photo():
    """Upload a profile photo for the Car Card.
    Optional query param: slot=landscape (default) or slot=portrait.
    Returns the file path and the slot key it was saved under.
    """
    slot = request.args.get("slot", "landscape")  # 'landscape' or 'portrait'
    if slot not in ("landscape", "portrait"):
        slot = "landscape"
    settings_key = f"profile_photo_{slot}"

    if "photo" not in request.files:
        return jsonify({"error": "파일이 없습니다."}), 400
    f = request.files["photo"]
    if not f or not f.filename or not allowed_file(f.filename):
        return jsonify({"error": "지원하지 않는 파일 형식입니다."}), 400
    fn = secure_filename(f"profile_{slot}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{f.filename}")
    f.save(os.path.join(app.config["UPLOAD_FOLDER"], fn))
    path = f"/static/uploads/{fn}"
    conn = get_db()
    try:
        # Save under the slot key AND keep legacy key in sync for landscape
        conn.execute("INSERT OR REPLACE INTO app_settings(key,value) VALUES(?,?)", (settings_key, path))
        if slot == "landscape":
            conn.execute("INSERT OR REPLACE INTO app_settings(key,value) VALUES(?,?)", ("profile_photo_path", path))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"message": f"프로필 사진({slot})이 저장되었습니다.", "path": path, "slot": slot, "key": settings_key})


@app.route("/api/consumables/history", methods=["POST"])
def consumable_history():
    """
    Returns the full replacement history for a consumable item, with wear % at each event.
    Combines formal maintenance log entries + any manual reset record.
    """
    data = request.get_json()
    item_name = (data.get("item_name") or "").strip()
    if not item_name:
        return jsonify({"error": "item_name required"}), 400
    conn = get_db()
    try:
        c = conn.cursor()
        driving_env = get_driving_env(conn)

        c.execute("SELECT * FROM consumables_config WHERE item_name=?", (item_name,))
        cfg = c.fetchone()
        if not cfg:
            return jsonify({"error": "소모품을 찾을 수 없습니다."}), 404

        lm = (cfg["lifespan_months_short"] if driving_env == "short" else cfg["lifespan_months_long"]) or 0
        lk = (cfg["lifespan_km_short"]     if driving_env == "short" else cfg["lifespan_km_long"])     or 0
        lc = cfg["lifespan_circuit"]  or 0
        lg = cfg["lifespan_gymkhana"] or 0
        has_lifespan = any(v > 0 for v in [lm, lk, lc, lg])

        # All formal maintenance events for this item
        c.execute("SELECT id, date, odometer FROM maintenance WHERE item=? ORDER BY date ASC, id ASC",
                  (item_name,))
        events = [{"date": r["date"], "odometer": r["odometer"] or 0, "kind": "정비"}
                  for r in c.fetchall()]

        # Manual reset record (only the most recent one is stored)
        c.execute("SELECT last_replaced_date, last_replaced_odometer FROM consumables WHERE item_name=?",
                  (item_name,))
        con = c.fetchone()
        if con and con["last_replaced_date"]:
            maint_dates = {e["date"] for e in events}
            if con["last_replaced_date"] not in maint_dates:
                events.append({"date": con["last_replaced_date"],
                               "odometer": con["last_replaced_odometer"] or 0,
                               "kind": "수동 리셋"})
                events.sort(key=lambda x: x["date"])

        # Determine base point (before any replacement)
        release_date = get_vehicle_release_date(conn)
        if not release_date:
            c.execute("""SELECT MIN(d) FROM (
                SELECT MIN(date) AS d FROM fueling      WHERE date IS NOT NULL AND date!=''
                UNION ALL
                SELECT MIN(date) AS d FROM odometer_updates WHERE date IS NOT NULL AND date!=''
            )""")
            rd = c.fetchone()
            release_date = rd[0] if rd and rd[0] else None

        history = []
        prev_date = release_date
        prev_odo  = 0

        for ev in events:
            wear_pct = None
            if has_lifespan and prev_date:
                try:
                    prev_dt = datetime.strptime(prev_date,  "%Y-%m-%d")
                    curr_dt = datetime.strptime(ev["date"], "%Y-%m-%d")
                    days = max(0.0, (curr_dt - prev_dt).total_seconds() / 86400.0)
                    dist = max(0.0, float(ev["odometer"]) - float(prev_odo))

                    c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='서킷 세션' AND date<=?", (ev["date"],))
                    circ_now  = c.fetchone()[0]
                    c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='서킷 세션' AND date<=?", (prev_date,))
                    circ_prev = c.fetchone()[0]
                    circ = max(0, circ_now - circ_prev)

                    c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='짐카나 런' AND date<=?", (ev["date"],))
                    gym_now  = c.fetchone()[0]
                    c.execute("SELECT COALESCE(SUM(count),0) FROM track_sessions WHERE session_type='짐카나 런' AND date<=?", (prev_date,))
                    gym_prev = c.fetchone()[0]
                    gym = max(0, gym_now - gym_prev)

                    um  = 100.0 / lm           if lm > 0 else 0.0
                    uk  = 100.0 / (lk / 1000) if lk > 0 else 0.0
                    uc  = 100.0 / lc           if lc > 0 else 0.0
                    ug  = 100.0 / lg           if lg > 0 else 0.0

                    tw  = (days / 30.4)   * um
                    dw  = (dist / 1000.0) * uk
                    trw = circ * uc + gym * ug
                    wear_pct = round(max(tw, dw) + trw, 1)
                except Exception:
                    pass

            history.append({
                "date":                ev["date"],
                "odometer":            ev["odometer"],
                "wear_at_replacement": wear_pct,
                "kind":                ev["kind"],
            })
            prev_date = ev["date"]
            prev_odo  = ev["odometer"]

        return jsonify({"item_name": item_name, "history": history})
    finally:
        conn.close()


@app.route("/api/consumables/reorder", methods=["POST"])
def reorder_consumables():
    """Saves a custom sort order for consumable cards."""
    data       = request.get_json()
    order_list = data.get("order", [])
    conn = get_db()
    try:
        for item in order_list:
            conn.execute(
                "UPDATE consumables_config SET sort_order=? WHERE item_name=?",
                (int(item.get("sort_order", 0)), item.get("item_name", "")))
        conn.commit()
        return jsonify({"message": "순서가 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/export")
def export_data():
    conn = get_db()
    try:
        c = conn.cursor()
        out = io.StringIO()
        w   = csv.writer(out)
        tables = [
            ("fueling",          ["id","date","odometer","fuel_volume","cost","created_at"]),
            ("maintenance",      ["id","date","odometer","item","notes","cost","created_at"]),
            ("track_sessions",   ["id","date","odometer","session_type","count","cost","created_at"]),
            ("drive_logs",       ["id","date","odometer","distance","memo","photo_path","cost","created_at"]),
            ("insurance",        ["id","renewal_date","expiration_date","cost","created_at"]),
            ("vehicle_tax",      ["id","date","cost","notes","created_at"]),
            ("odometer_updates", ["id","date","odometer","created_at"]),
        ]
        for tbl, cols in tables:
            w.writerow([f"=== {tbl} ==="])
            w.writerow(cols)
            try:
                c.execute(f"SELECT {','.join(cols)} FROM {tbl} ORDER BY id")
                for r in c.fetchall():
                    w.writerow([r[col] for col in cols])
            except Exception:
                pass
            w.writerow([])
        out.seek(0)
        fname = f"mx5_carlog_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            "\ufeff" + out.getvalue(),  # BOM for Excel compatibility
            mimetype="text/csv; charset=utf-8-sig",
            headers={"Content-Disposition": f"attachment; filename={fname}"}
        )
    finally:
        conn.close()


@app.route("/api/import", methods=["POST"])
def import_data():
    """
    Accepts a CSV file (same format as /api/export) and restores rows into the DB.
    Rows are inserted with INSERT OR IGNORE so existing rows are never overwritten;
    id column from the CSV is ignored to avoid PK collisions.
    """
    if "file" not in request.files:
        return jsonify({"error": "파일이 없습니다."}), 400
    f = request.files["file"]
    if not f or not f.filename.lower().endswith(".csv"):
        return jsonify({"error": "CSV 파일만 가져올 수 있습니다."}), 400

    # Table meta: columns WITHOUT 'id' (we drop the imported id and let SQLite assign)
    TABLE_COLS = {
        "fueling":          ["date","odometer","fuel_volume","cost","created_at"],
        "maintenance":      ["date","odometer","item","notes","cost","created_at"],
        "track_sessions":   ["date","odometer","session_type","count","cost","created_at"],
        "drive_logs":       ["date","odometer","distance","memo","photo_path","cost","created_at"],
        "insurance":        ["renewal_date","expiration_date","cost","created_at"],
        "vehicle_tax":      ["date","cost","notes","created_at"],
        "odometer_updates": ["date","odometer","created_at"],
    }

    try:
        raw = f.read().decode("utf-8-sig")  # strip BOM if present
        reader = csv.reader(raw.splitlines())
        rows = list(reader)
    except Exception as e:
        return jsonify({"error": f"파일 읽기 오류: {e}"}), 400

    conn = get_db()
    try:
        c = conn.cursor()
        current_table = None
        header = []          # full header from CSV (includes 'id')
        inserted = 0
        skipped = 0

        for row in rows:
            if not row:
                current_table = None
                header = []
                continue

            # Section header row: ["=== tablename ==="]
            if len(row) == 1 and row[0].startswith("===") and row[0].endswith("==="):
                tbl = row[0].strip("= ").strip()
                current_table = tbl if tbl in TABLE_COLS else None
                header = []
                continue

            if current_table is None:
                continue

            # Column header row
            if not header:
                header = row
                continue

            # Data row
            if len(row) != len(header):
                skipped += 1
                continue

            record = dict(zip(header, row))
            wanted_cols = TABLE_COLS[current_table]
            # Build values list in the order of wanted_cols (skip missing)
            vals = []
            for col in wanted_cols:
                v = record.get(col, None)
                # Coerce empty string to None for optional numeric fields
                if v == "":
                    v = None
                vals.append(v)

            ph = ",".join(["?"] * len(wanted_cols))
            col_list = ",".join(wanted_cols)
            try:
                c.execute(
                    f"INSERT OR IGNORE INTO {current_table} ({col_list}) VALUES ({ph})",
                    vals
                )
                inserted += c.rowcount
            except Exception:
                skipped += 1

        conn.commit()
        return jsonify({"message": f"가져오기 완료: {inserted}건 추가, {skipped}건 건너뜀"})
    except Exception as e:
        return jsonify({"error": f"가져오기 오류: {e}"}), 500
    finally:
        conn.close()


@app.route("/api/reset_all", methods=["POST"])
def reset_all():
    conn = get_db()
    try:
        c = conn.cursor()
        tbls = ["fueling","maintenance","track_sessions","drive_logs","insurance",
                "odometer_updates","consumables","settings","consumables_config","vehicle_tax"]
        for t in tbls:
            try:
                c.execute(f"DELETE FROM {t}")
                c.execute("DELETE FROM sqlite_sequence WHERE name=?", (t,))
            except Exception:
                pass
        # Do NOT clear app_settings on full reset — preserves user's title/color/threshold prefs
        conn.commit()
    finally:
        conn.close()
    init_db()
    return jsonify({"message":"모든 데이터가 초기화되었습니다."})


# ─────────────────────────────────────────────
#  Route Archive endpoints
# ─────────────────────────────────────────────

@app.route("/api/routes", methods=["GET"])
def get_routes():
    conn = get_db()
    try:
        c = conn.cursor()
        c.execute("SELECT * FROM route_archive ORDER BY created_at DESC, id DESC")
        routes = []
        for r in c.fetchall():
            routes.append({
                "id":            r["id"],
                "title":         r["title"],
                "category":      r["category"]      or "",
                "location_text": r["location_text"] or "",
                "route_link":    r["route_link"]    or "",
                "memo":          r["memo"]          or "",
                "photo_path":    r["photo_path"]    or "",
                "created_at":    r["created_at"]    or "",
            })
        return jsonify({"routes": routes})
    finally:
        conn.close()


@app.route("/api/routes", methods=["POST"])
def add_route():
    conn = get_db()
    try:
        title = (request.form.get("title") or "").strip()
        if not title:
            return jsonify({"error": "장소명은 필수입니다."}), 400
        category      = request.form.get("category",      "")
        location_text = request.form.get("location_text", "")
        route_link    = request.form.get("route_link",    "")
        memo          = request.form.get("memo",          "")
        photo = None
        if "photo" in request.files:
            f = request.files["photo"]
            if f and f.filename and allowed_file(f.filename):
                fn = secure_filename(
                    f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_route_{f.filename}")
                f.save(os.path.join(app.config["UPLOAD_FOLDER"], fn))
                photo = f"/static/uploads/{fn}"
        conn.execute(
            "INSERT INTO route_archive"
            "(title,category,location_text,route_link,memo,photo_path,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (title, category, location_text, route_link, memo,
             photo or "", datetime.now().isoformat()))
        conn.commit()
        return jsonify({"message": f"'{title}' 루트가 저장되었습니다."})
    finally:
        conn.close()


@app.route("/api/routes/delete", methods=["POST"])
def delete_route():
    data = request.get_json()
    route_id = data.get("id")
    if not route_id:
        return jsonify({"error": "id가 필요합니다."}), 400
    conn = get_db()
    try:
        c = conn.cursor()
        c.execute("SELECT photo_path FROM route_archive WHERE id=?", (route_id,))
        row = c.fetchone()
        if row and row["photo_path"]:
            try:
                photo_file = os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    os.path.basename(row["photo_path"]))
                if os.path.exists(photo_file):
                    os.remove(photo_file)
            except Exception:
                pass
        conn.execute("DELETE FROM route_archive WHERE id=?", (route_id,))
        conn.commit()
        return jsonify({"message": "루트가 삭제되었습니다."})
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print("=" * 55)
    print("  MX-5 차계부 서버 시작")
    print("  브라우저: http://127.0.0.1:5000")
    print("=" * 55)
    app.run(debug=False, host="127.0.0.1", port=5000)
"""SN Voice Hisab - Database layer
Online (mobile) : Supabase Postgres  -> secrets me DATABASE_URL ho to
Offline (laptop): SQLite hisab.db    -> DATABASE_URL na ho to
Saari tables "hisab_" naam se shuru hoti hain, isliye purane Supabase project me bhi bina takraav chalegi.
"""
import hashlib
import os
import sqlite3
import threading

MODES = ["Cash", "UPI", "Bank Transfer", "Cheque", "Card", "Other"]

DEFAULT_EXPENSE_HEADS = [
    "Petrol/Diesel", "Kiraya (Rent)", "Salary/Majduri", "Bijli Bill", "Mobile/Internet",
    "Chai-Nashta", "Office Kharcha", "Ghar Kharcha", "Transport/Bhada", "Repair/Maintenance",
    "Kharidi (Purchase)", "Loan/EMI", "Bank Charges", "Tax/GST", "Misc Kharcha",
]
DEFAULT_INCOME_HEADS = [
    "Bikri (Sale)", "Service/Fees", "Commission", "Udhaar Wapas", "Loan Liya", "Byaj (Interest)", "Misc Aamdani",
]

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hisab.db")


CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def load_local_config():
    import json
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_local_config(**kw):
    import json
    cfg = load_local_config()
    cfg.update({k: (v or "").strip() for k, v in kw.items()})
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def secret_source(name):
    """Kahan se mila: 'secrets', 'app' ya ''"""
    if os.environ.get(name):
        return "secrets"
    try:
        import streamlit as st
        if st.secrets.get(name):
            return "secrets"
    except Exception:
        pass
    return "app" if load_local_config().get(name) else ""


def _secret(name):
    v = os.environ.get(name, "")
    if v:
        return v
    try:
        import streamlit as st
        v = str(st.secrets.get(name, "") or "")
        if v:
            return v
    except Exception:
        pass
    return str(load_local_config().get(name, "") or "")


DATABASE_URL = IS_PG = BACKEND = None


def configure():
    """Secrets / config.json padh kar database chunna (app me URL badalne par dobara chalayein)"""
    global DATABASE_URL, IS_PG, BACKEND, _pg
    DATABASE_URL = _secret("DATABASE_URL")
    IS_PG = bool(DATABASE_URL)
    BACKEND = "Supabase (online)" if IS_PG else "SQLite (laptop)"
    _pg = None


def test_pg(url):
    """Supabase link sahi hai ya nahi -> (True/False, message)"""
    try:
        import psycopg2
        kw = {} if ("sslmode" in url or "localhost" in url) else {"sslmode": "require"}
        c = psycopg2.connect(url.strip(), connect_timeout=15, **kw)
        c.close()
        return True, "Supabase se connection ho gaya ✅"
    except Exception as ex:
        return False, f"Connection nahi hua: {str(ex).strip()[:250]}"

_lock = threading.Lock()
_pg = None
configure()


def _pg_conn():
    global _pg
    import psycopg2
    if _pg is None or _pg.closed:
        kw = {} if ("sslmode" in DATABASE_URL or "localhost" in DATABASE_URL) else {"sslmode": "require"}
        _pg = psycopg2.connect(DATABASE_URL, connect_timeout=15, **kw)
        _pg.autocommit = True
    return _pg


def run(sql, params=(), fetch=None):
    """fetch=None -> execute only, 'one' -> dict/None, 'all' -> list[dict]"""
    global _pg
    with _lock:
        if IS_PG:
            import psycopg2
            import psycopg2.extras
            sql_pg = sql.replace("?", "%s")
            for attempt in range(2):
                try:
                    conn = _pg_conn()
                    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                        cur.execute(sql_pg, tuple(params))
                        if fetch == "one":
                            r = cur.fetchone()
                            return dict(r) if r else None
                        if fetch == "all":
                            return [dict(r) for r in cur.fetchall()]
                        return None
                except (psycopg2.OperationalError, psycopg2.InterfaceError):
                    _pg = None
                    if attempt == 1:
                        raise
        else:
            c = sqlite3.connect(DB_PATH)
            c.row_factory = sqlite3.Row
            try:
                cur = c.execute(sql, tuple(params))
                if fetch == "one":
                    r = cur.fetchone()
                    return dict(r) if r else None
                if fetch == "all":
                    return [dict(r) for r in cur.fetchall()]
                c.commit()
                return None
            finally:
                c.close()


def query_df(sql, params=()):
    import pandas as pd
    rows = run(sql, params, "all")
    return pd.DataFrame(rows)


def _hash(p: str) -> str:
    return hashlib.sha256(("snhisab::" + p).encode()).hexdigest()


def init_db():
    idcol = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    num = "DOUBLE PRECISION" if IS_PG else "REAL"
    ddl = [
        f"""CREATE TABLE IF NOT EXISTS hisab_entries(
            id {idcol}, edate TEXT NOT NULL, etime TEXT DEFAULT '',
            etype TEXT NOT NULL CHECK(etype IN ('IN','OUT')), party TEXT DEFAULT '', head TEXT DEFAULT '',
            amount {num} NOT NULL, mode TEXT NOT NULL, reference TEXT DEFAULT '', note TEXT DEFAULT '',
            source TEXT DEFAULT 'manual', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
        "CREATE INDEX IF NOT EXISTS ix_hisab_entries_date ON hisab_entries(edate)",
        "CREATE INDEX IF NOT EXISTS ix_hisab_entries_party ON hisab_entries(party)",
        f"CREATE TABLE IF NOT EXISTS hisab_parties(name TEXT PRIMARY KEY, phone TEXT DEFAULT '', opening {num} DEFAULT 0, notes TEXT DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS hisab_heads(name TEXT PRIMARY KEY, htype TEXT DEFAULT 'EXPENSE')",
        f"CREATE TABLE IF NOT EXISTS hisab_opening(mode TEXT PRIMARY KEY, amount {num} DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS hisab_settings(key TEXT PRIMARY KEY, value TEXT)",
    ]
    for s in ddl:
        run(s)
    if run("SELECT COUNT(*) AS n FROM hisab_heads", fetch="one")["n"] == 0:
        for h in DEFAULT_EXPENSE_HEADS:
            ensure_head(h, "EXPENSE")
        for h in DEFAULT_INCOME_HEADS:
            ensure_head(h, "INCOME")
    for m in MODES:
        run("INSERT INTO hisab_opening(mode,amount) VALUES(?,0) ON CONFLICT(mode) DO NOTHING", (m,))
    defaults = {
        "company": "SN Softech Solutions",
        "password_hash": _hash("1234"),
        "gemini_key": "",
        "gemini_model": "gemini-3.5-flash",
    }
    for k, v in defaults.items():
        run("INSERT INTO hisab_settings(key,value) VALUES(?,?) ON CONFLICT(key) DO NOTHING", (k, v))
    run("UPDATE hisab_settings SET value='gemini-3.5-flash' WHERE key='gemini_model' AND value IN ('', 'gemini-2.5-flash')")


# ---------------- settings ----------------
def get_setting(key, default=""):
    r = run("SELECT value FROM hisab_settings WHERE key=?", (key,), "one")
    return r["value"] if r and r["value"] is not None else default


def set_setting(key, value):
    run("INSERT INTO hisab_settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)))


def gemini_key():
    """Secrets me GEMINI_API_KEY ho to wahi, warna Settings wali"""
    return _secret("GEMINI_API_KEY") or get_setting("gemini_key")


def check_password(p):
    return _hash(p) == get_setting("password_hash")


def change_password(new_p):
    set_setting("password_hash", _hash(new_p))


# ---------------- masters ----------------
def list_parties():
    return run("SELECT * FROM hisab_parties ORDER BY LOWER(name)", fetch="all")


def party_names():
    return [p["name"] for p in list_parties()]


def upsert_party(name, phone="", opening=0.0, notes=""):
    name = (name or "").strip()
    if name:
        run("""INSERT INTO hisab_parties(name,phone,opening,notes) VALUES(?,?,?,?)
               ON CONFLICT(name) DO UPDATE SET phone=excluded.phone, opening=excluded.opening, notes=excluded.notes""",
            (name, phone or "", float(opening or 0), notes or ""))


def ensure_party(name):
    name = (name or "").strip()
    if name:
        run("INSERT INTO hisab_parties(name) VALUES(?) ON CONFLICT(name) DO NOTHING", (name,))


def delete_party(name):
    run("DELETE FROM hisab_parties WHERE name=?", (name,))


def list_heads(htype=None):
    if htype:
        return run("SELECT * FROM hisab_heads WHERE htype=? ORDER BY LOWER(name)", (htype,), "all")
    return run("SELECT * FROM hisab_heads ORDER BY htype, LOWER(name)", fetch="all")


def head_names(htype=None):
    return [h["name"] for h in list_heads(htype)]


def ensure_head(name, htype):
    name = (name or "").strip()
    if name:
        run("INSERT INTO hisab_heads(name,htype) VALUES(?,?) ON CONFLICT(name) DO NOTHING", (name, htype))


def delete_head(name):
    run("DELETE FROM hisab_heads WHERE name=?", (name,))


def get_opening_balances():
    return {r["mode"]: float(r["amount"] or 0) for r in run("SELECT * FROM hisab_opening", fetch="all")}


def set_opening_balance(mode, amount):
    run("INSERT INTO hisab_opening(mode,amount) VALUES(?,?) ON CONFLICT(mode) DO UPDATE SET amount=excluded.amount",
        (mode, float(amount or 0)))


# ---------------- entries ----------------
def add_entry(edate, etype, amount, mode, party="", head="", reference="", note="", source="manual", etime=""):
    etype = "IN" if str(etype).upper().startswith("IN") else "OUT"
    party = (party or "").strip()
    head = (head or "").strip()
    ensure_party(party)
    ensure_head(head, "INCOME" if etype == "IN" else "EXPENSE")
    run("""INSERT INTO hisab_entries(edate,etime,etype,party,head,amount,mode,reference,note,source)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (str(edate), etime or "", etype, party, head, float(amount), mode, reference or "", note or "", source))


def update_entry(eid, **fields):
    allowed = ["edate", "etime", "etype", "party", "head", "amount", "mode", "reference", "note"]
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    if "party" in fields:
        ensure_party(fields["party"])
    if "head" in fields:
        ensure_head(fields["head"], "INCOME" if fields.get("etype") == "IN" else "EXPENSE")
    sets = ", ".join(f"{k}=?" for k in fields)
    vals = [str(v) if k == "edate" else v for k, v in fields.items()]
    run(f"UPDATE hisab_entries SET {sets} WHERE id=?", (*vals, int(eid)))


def delete_entry(eid):
    run("DELETE FROM hisab_entries WHERE id=?", (int(eid),))

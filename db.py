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


# ======================================================================
#  Backend chunna:
#   1) SUPABASE_URL + SUPABASE_KEY  -> Supabase REST API (Voice LR jaisa, DB password nahi chahiye)
#   2) DATABASE_URL                 -> Supabase Postgres direct
#   3) kuch nahi                    -> SQLite hisab.db (laptop)
# ======================================================================
MODE = DATABASE_URL = SB_URL = SB_KEY = BACKEND = None
PREFIX = "hisab"   # har customer ki alag tables: TABLE_PREFIX secret se (jaise "gyanprakash")


def _t(table):
    """hisab_entries -> <prefix>_entries"""
    return PREFIX + table[len("hisab"):] if table.startswith("hisab_") else table
IS_PG = False


def configure():
    global MODE, DATABASE_URL, SB_URL, SB_KEY, BACKEND, IS_PG, _pg, PREFIX
    import re as _re
    PREFIX = _re.sub(r"[^a-z0-9_]", "", (_secret("TABLE_PREFIX") or "hisab").strip().lower()) or "hisab"
    SB_URL = _secret("SUPABASE_URL").rstrip("/")
    SB_KEY = _secret("SUPABASE_KEY")
    DATABASE_URL = _secret("DATABASE_URL")
    if SB_URL and SB_KEY:
        MODE, BACKEND = "rest", "Supabase (online)"
    elif DATABASE_URL:
        MODE, BACKEND = "pg", "Supabase (online)"
    else:
        MODE, BACKEND = "sqlite", "SQLite (laptop)"
    IS_PG = MODE != "sqlite"   # online hai ya nahi
    _pg = None


def test_pg(url):
    try:
        import psycopg2
        kw = {} if ("sslmode" in url or "localhost" in url) else {"sslmode": "require"}
        c = psycopg2.connect(url.strip(), connect_timeout=15, **kw)
        c.close()
        return True, "Supabase se connection ho gaya ✅"
    except Exception as ex:
        return False, f"Connection nahi hua: {str(ex).strip()[:250]}"


def test_rest(url, key):
    import requests
    try:
        r = requests.get(f"{url.rstrip('/')}/rest/v1/{_t('hisab_settings')}", params={"select": "key", "limit": 1},
                         headers=_rest_headers(key), timeout=15)
        if r.ok:
            return True, "Supabase se connection ho gaya ✅"
        return False, f"Supabase ne mana kiya ({r.status_code}): {r.text[:250]}"
    except Exception as ex:
        return False, f"Connection nahi hua: {ex}"


_lock = threading.Lock()
_pg = None
configure()


# ---------------- SQL backends (SQLite / Postgres) ----------------
def _pg_conn():
    global _pg
    import psycopg2
    if _pg is None or _pg.closed:
        kw = {} if ("sslmode" in DATABASE_URL or "localhost" in DATABASE_URL) else {"sslmode": "require"}
        _pg = psycopg2.connect(DATABASE_URL, connect_timeout=15, **kw)
        _pg.autocommit = True
    return _pg


def run(sql, params=(), fetch=None):
    """SQL chalana (sirf sqlite / pg mode). fetch: None | 'one' | 'all'"""
    global _pg
    with _lock:
        if MODE == "pg":
            import psycopg2
            import psycopg2.extras
            sql_pg = sql.replace("?", "%s")
            for attempt in range(2):
                try:
                    with _pg_conn().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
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


# ---------------- REST backend (Supabase API) ----------------
def _rest_headers(key=None, prefer=None):
    key = key or SB_KEY
    h = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if prefer:
        h["Prefer"] = prefer
    return h


def _rest(method, table, params=None, body=None, prefer=None):
    import requests
    r = requests.request(method, f"{SB_URL}/rest/v1/{table}", params=params, json=body,
                         headers=_rest_headers(prefer=prefer), timeout=30)
    if not r.ok:
        msg = r.text[:300]
        if r.status_code == 404 or "does not exist" in msg or "schema cache" in msg:
            raise RuntimeError(f"Supabase me table '{table}' nahi mili. SQL Editor me hisab tables wala SQL chalayein. ({msg})")
        if r.status_code in (401, 403) or "permission denied" in msg:
            raise RuntimeError(f"Supabase ne permission nahi di — SUPABASE_KEY (secret key) aur GRANT wala SQL check karein. ({msg})")
        raise RuntimeError(f"Supabase error {r.status_code}: {msg}")
    return r.json() if r.text and method == "GET" else None


def _filters(eq=None, gte=None, lte=None, lt=None, neq=None):
    p = []
    for d, op in ((eq, "eq"), (gte, "gte"), (lte, "lte"), (lt, "lt"), (neq, "neq")):
        for k, v in (d or {}).items():
            p.append((k, f"{op}.{v}"))
    return p


# ---------------- common data API (teeno backend ke liye) ----------------
def sel(table, eq=None, gte=None, lte=None, lt=None, neq=None, order=None):
    """order: list of column names"""
    table = _t(table)
    if MODE == "rest":
        out, off, page = [], 0, 1000
        base = [("select", "*")] + _filters(eq, gte, lte, lt, neq)
        if order:
            base.append(("order", ",".join(f"{c}.asc" for c in order)))
        while True:
            rows = _rest("GET", table, base + [("limit", page), ("offset", off)]) or []
            out += rows
            if len(rows) < page:
                return out
            off += page
    where, params = [], []
    for d, op in ((eq, "="), (gte, ">="), (lte, "<="), (lt, "<"), (neq, "<>")):
        for k, v in (d or {}).items():
            where.append(f"{k} {op} ?")
            params.append(v)
    sql = f"SELECT * FROM {table}" + (" WHERE " + " AND ".join(where) if where else "")
    if order:
        sql += " ORDER BY " + ", ".join(order)
    return run(sql, params, "all")


def ins(table, row):
    table = _t(table)
    if MODE == "rest":
        return _rest("POST", table, body=row, prefer="return=minimal")
    cols = ", ".join(row)
    run(f"INSERT INTO {table}({cols}) VALUES({', '.join('?' for _ in row)})", list(row.values()))


def ups(table, row, key, ignore=False):
    """key column par takraav ho to: ignore=True -> chhod do, warna update"""
    table = _t(table)
    if MODE == "rest":
        return _rest("POST", table, params={"on_conflict": key}, body=row,
                     prefer=("resolution=ignore-duplicates" if ignore else "resolution=merge-duplicates") + ",return=minimal")
    cols = list(row)
    tail = "DO NOTHING" if ignore else "DO UPDATE SET " + ", ".join(f"{c}=excluded.{c}" for c in cols if c != key)
    run(f"INSERT INTO {table}({', '.join(cols)}) VALUES({', '.join('?' for _ in cols)}) ON CONFLICT({key}) {tail}",
        list(row.values()))


def upd(table, values, eq):
    table = _t(table)
    if MODE == "rest":
        return _rest("PATCH", table, params=_filters(eq), body=values, prefer="return=minimal")
    sets = ", ".join(f"{k}=?" for k in values)
    wh = " AND ".join(f"{k}=?" for k in eq)
    run(f"UPDATE {table} SET {sets} WHERE {wh}", [*values.values(), *eq.values()])


def dele(table, eq):
    table = _t(table)
    if MODE == "rest":
        return _rest("DELETE", table, params=_filters(eq), prefer="return=minimal")
    wh = " AND ".join(f"{k}=?" for k in eq)
    run(f"DELETE FROM {table} WHERE {wh}", list(eq.values()))


def _hash(p: str) -> str:
    return hashlib.sha256(("snhisab::" + p).encode()).hexdigest()


def init_db():
    if MODE != "rest":   # REST me tables SQL Editor se banti hain
        idcol = "SERIAL PRIMARY KEY" if MODE == "pg" else "INTEGER PRIMARY KEY AUTOINCREMENT"
        num = "DOUBLE PRECISION" if MODE == "pg" else "REAL"
        for s in [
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
        ]:
            run(s.replace("hisab_", PREFIX + "_"))
    settings = {r["key"]: r["value"] for r in sel("hisab_settings")}
    if "password_hash" not in settings:   # pehli baar: default data
        for h in DEFAULT_EXPENSE_HEADS:
            ups("hisab_heads", {"name": h, "htype": "EXPENSE"}, "name", ignore=True)
        for h in DEFAULT_INCOME_HEADS:
            ups("hisab_heads", {"name": h, "htype": "INCOME"}, "name", ignore=True)
    have_modes = {r["mode"] for r in sel("hisab_opening")}
    for m in MODES:
        if m not in have_modes:
            ups("hisab_opening", {"mode": m, "amount": 0}, "mode", ignore=True)
    defaults = {"company": "SN Softech Solutions", "password_hash": _hash("1234"),
                "gemini_key": "", "gemini_model": "gemini-3.5-flash"}
    for k, v in defaults.items():
        if k not in settings:
            ups("hisab_settings", {"key": k, "value": v}, "key", ignore=True)
    if settings.get("gemini_model") in ("", "gemini-2.5-flash"):
        set_setting("gemini_model", "gemini-3.5-flash")


# ---------------- settings ----------------
def get_setting(key, default=""):
    r = sel("hisab_settings", eq={"key": key})
    return r[0]["value"] if r and r[0]["value"] is not None else default


def set_setting(key, value):
    ups("hisab_settings", {"key": key, "value": str(value)}, "key")


def gemini_key():
    """Secrets / config me GEMINI_API_KEY ho to wahi, warna Settings wali"""
    return _secret("GEMINI_API_KEY") or get_setting("gemini_key")


def check_password(p):
    return _hash(p) == get_setting("password_hash")


def change_password(new_p):
    set_setting("password_hash", _hash(new_p))


# ---------------- masters ----------------
def list_parties():
    return sorted(sel("hisab_parties"), key=lambda r: r["name"].lower())


def party_names():
    return [p["name"] for p in list_parties()]


def upsert_party(name, phone="", opening=0.0, notes=""):
    name = (name or "").strip()
    if name:
        ups("hisab_parties", {"name": name, "phone": phone or "", "opening": float(opening or 0), "notes": notes or ""}, "name")


def ensure_party(name):
    name = (name or "").strip()
    if name:
        ups("hisab_parties", {"name": name}, "name", ignore=True)


def delete_party(name):
    dele("hisab_parties", {"name": name})


def list_heads(htype=None):
    rows = sel("hisab_heads", eq={"htype": htype} if htype else None)
    return sorted(rows, key=lambda r: (r["htype"], r["name"].lower()))


def head_names(htype=None):
    return [h["name"] for h in list_heads(htype)]


def ensure_head(name, htype):
    name = (name or "").strip()
    if name:
        ups("hisab_heads", {"name": name, "htype": htype}, "name", ignore=True)


def delete_head(name):
    dele("hisab_heads", {"name": name})


def get_opening_balances():
    return {r["mode"]: float(r["amount"] or 0) for r in sel("hisab_opening")}


def set_opening_balance(mode, amount):
    ups("hisab_opening", {"mode": mode, "amount": float(amount or 0)}, "mode")


# ---------------- entries ----------------
def add_entry(edate, etype, amount, mode, party="", head="", reference="", note="", source="manual", etime=""):
    etype = "IN" if str(etype).upper().startswith("IN") else "OUT"
    party = (party or "").strip()
    head = (head or "").strip()
    ensure_party(party)
    ensure_head(head, "INCOME" if etype == "IN" else "EXPENSE")
    ins("hisab_entries", {"edate": str(edate), "etime": etime or "", "etype": etype, "party": party, "head": head,
                          "amount": float(amount), "mode": mode, "reference": reference or "", "note": note or "",
                          "source": source})


def update_entry(eid, **fields):
    allowed = ["edate", "etime", "etype", "party", "head", "amount", "mode", "reference", "note"]
    fields = {k: (str(v) if k == "edate" else v) for k, v in fields.items() if k in allowed}
    if not fields:
        return
    if "party" in fields:
        ensure_party(fields["party"])
    if "head" in fields:
        ensure_head(fields["head"], "INCOME" if fields.get("etype") == "IN" else "EXPENSE")
    upd("hisab_entries", fields, {"id": int(eid)})


def delete_entry(eid):
    dele("hisab_entries", {"id": int(eid)})

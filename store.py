"""Database layer. SQLite by default; set DATABASE_URL for PostgreSQL."""
import json, os, time
from sqlalchemy import create_engine, text

url = os.getenv("DATABASE_URL", "sqlite:///facet.db").replace("postgres://", "postgresql://", 1)
db = create_engine(url, pool_pre_ping=True)
with db.begin() as c:
    c.execute(text("CREATE TABLE IF NOT EXISTS readings (ts DOUBLE PRECISION, source TEXT, device_id TEXT, co2 REAL, temp REAL, hum REAL, score REAL)"))
    c.execute(text("CREATE INDEX IF NOT EXISTS ix_r ON readings (source, ts)"))
    c.execute(text("CREATE TABLE IF NOT EXISTS alerts (ts DOUBLE PRECISION, source TEXT, kind TEXT, value REAL, cleared DOUBLE PRECISION, ack INTEGER DEFAULT 0)"))
    c.execute(text("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)"))

DEFAULTS = {"co2_max": 1000, "temp_min": 20.0, "temp_max": 28.0, "hum_min": 40, "hum_max": 60,
            "alerts_on": True, "device_id": "FACET-001", "room": "Study room", "stale_after": 10}

def run(sql, **p):
    with db.begin() as c: c.execute(text(sql), p)

def rows(sql, **p):
    with db.connect() as c: return [dict(r) for r in c.execute(text(sql), p).mappings()]

def get(k, default=None):
    r = rows("SELECT v FROM kv WHERE k=:k", k=k)
    return json.loads(r[0]["v"]) if r else default

def put(k, v):
    run("INSERT INTO kv (k,v) VALUES (:k,:v) ON CONFLICT (k) DO UPDATE SET v=excluded.v", k=k, v=json.dumps(v))

def settings(): return {**DEFAULTS, **get("settings", {})}

def add(source, device_id, co2, temp, hum, ts=None):
    from engine import compute_focus
    ts, s = ts or time.time(), settings()
    run("INSERT INTO readings VALUES (:ts,:so,:d,:c,:t,:h,:sc)", ts=ts, so=source, d=device_id,
        c=co2, t=temp, h=hum, sc=compute_focus(co2, temp, hum)[0])
    if not s["alerts_on"]: return
    for kind, val, bad in [("High CO₂", co2, co2 > s["co2_max"]),
                           ("Low temperature", temp, temp < s["temp_min"]), ("High temperature", temp, temp > s["temp_max"]),
                           ("Low humidity", hum, hum < s["hum_min"]), ("High humidity", hum, hum > s["hum_max"])]:
        active = rows("SELECT 1 AS x FROM alerts WHERE source=:s AND kind=:k AND cleared IS NULL", s=source, k=kind)
        if bad and not active:
            run("INSERT INTO alerts (ts,source,kind,value) VALUES (:t,:s,:k,:v)", t=ts, s=source, k=kind, v=val)
        elif not bad and active:
            run("UPDATE alerts SET cleared=:t WHERE source=:s AND kind=:k AND cleared IS NULL", t=ts, s=source, k=kind)

import math
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

STATUSES = ("Running", "Idle", "Maintenance", "Breakdown")

def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db

def initialize(path):
    with closing(connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS machines (
                code TEXT PRIMARY KEY, name TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Running','Idle','Maintenance','Breakdown')));
            CREATE TABLE IF NOT EXISTS machine_readings (
                id INTEGER PRIMARY KEY, machine_code TEXT NOT NULL REFERENCES machines(code),
                recorded_at TEXT NOT NULL, temperature_c REAL NOT NULL CHECK(temperature_c >= -273.15),
                vibration_mm_s REAL NOT NULL CHECK(vibration_mm_s >= 0),
                source TEXT NOT NULL CHECK(source IN ('Manual','Simulated')));
            CREATE INDEX IF NOT EXISTS reading_machine ON machine_readings(machine_code, id);
        """)

def save_machine(path, code, name, status):
    code, name = code.strip().upper(), name.strip()
    if not code or not name or status not in STATUSES:
        raise ValueError("Enter a machine code, name, and valid status.")
    with closing(connect(path)) as db, db:
        db.execute("""INSERT INTO machines VALUES (?,?,?) ON CONFLICT(code) DO UPDATE
                   SET name=excluded.name,status=excluded.status""", (code,name,status))

def save_reading(path, code, temp, vibration, source):
    if not all(map(math.isfinite, (temp,vibration))) or temp < -273.15 or vibration < 0:
        raise ValueError("Enter valid temperature and vibration readings.")
    with closing(connect(path)) as db, db:
        db.execute("""INSERT INTO machine_readings
                   (machine_code,recorded_at,temperature_c,vibration_mm_s,source) VALUES (?,?,?,?,?)""",
                   (code,datetime.now(timezone.utc).isoformat(timespec="seconds"),temp,vibration,source))

def factory_page(st, path):
    st.header("Factory dashboard")
    try:
        initialize(path)
        with closing(connect(path)) as db:
            machines = [dict(r) for r in db.execute("SELECT * FROM machines ORDER BY code")]
        metrics = [("Registered", len(machines))]
        metrics.extend((status, sum(m["status"]==status for m in machines)) for status in STATUSES)
        for column,(label,count) in zip(st.columns(len(metrics)),metrics):
            column.metric(label,count)
        if machines:
            st.dataframe(machines, hide_index=True)
        else:
            st.info("Register a machine to begin.")
        with st.form("machine"):
            st.subheader("Register or update a machine")
            code = st.text_input("Machine code",max_chars=40)
            name = st.text_input("Machine name",max_chars=120)
            status = st.selectbox("Status",STATUSES)
            if st.form_submit_button("Save machine"):
                save_machine(path,code,name,status)
                st.rerun()
        if machines:
            machine = st.selectbox("Machine readings",[m["code"] for m in machines])
            with st.form("reading"):
                temp = st.number_input("Temperature (°C)", min_value=-273.15)
                vibration = st.number_input("Vibration (mm/s)",min_value=0.0)
                source = st.selectbox("Reading source",["Manual","Simulated"])
                if st.form_submit_button("Record reading"):
                    save_reading(path,machine,temp,vibration,source)
                    st.rerun()
            with closing(connect(path)) as db:
                readings = db.execute("""SELECT recorded_at,temperature_c,vibration_mm_s,source
                                       FROM machine_readings WHERE machine_code=? ORDER BY id DESC LIMIT 500""",(machine,))
                st.dataframe([dict(r) for r in readings],hide_index=True)
    except ValueError as exc:
        st.error(str(exc))
    except sqlite3.Error:
        st.error("Factory records are unavailable. Ask the administrator to check the database configuration.")

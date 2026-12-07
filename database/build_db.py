"""Build the EarthScape SQLite database (also exportable to MongoDB via the JSON export).
Creates: users (bcrypt), stations, climate_records, alerts, support_tickets, alert_config, notifications, audit_log, perf_log. Populates from the raw CSV."""
import sqlite3, pathlib, sys, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/"src"))
import pandas as pd
from alerts import check as check_alerts
import db as _db, security
BASE=pathlib.Path(__file__).resolve().parents[1]; DB=BASE/"database"/"earthscape.db"
if DB.exists(): DB.unlink()
con=_db.connect(DB); cur=con.cursor()   # creates every table (users, stations, climate_records, alerts, support_tickets,
                                         # alert_config, notifications, audit_log, perf_log) - see src/db.py
# demo users - bcrypt (salted, work factor 12) hashes; the app authenticates against this table
security.ensure_demo_users(con)
coords={"Karachi":(24.86,67.0),"Lahore":(31.55,74.34),"Islamabad":(33.73,73.09),"Quetta":(30.18,66.99),"Peshawar":(34.01,71.58)}
for name,(la,lo) in coords.items(): cur.execute("INSERT INTO stations(name,latitude,longitude) VALUES(?,?,?)",(name,la,lo))
sid={r[1]:r[0] for r in cur.execute("SELECT station_id,name FROM stations")}
df=pd.read_csv(BASE/"data"/"raw"/"climate_records.csv")
for _,r in df.iterrows():
    cur.execute("INSERT INTO climate_records(station_id,date,source,temperature_c,rainfall_mm,humidity_pct,co2_ppm) VALUES(?,?,?,?,?,?,?)",
        (sid[r.station],r.date,r.source,None if pd.isna(r.temperature_c) else r.temperature_c,r.rainfall_mm,r.humidity_pct,r.co2_ppm))
for date,station,typ,msg in check_alerts(df.fillna(0)):
    cur.execute("INSERT INTO alerts(station,date,type,message) VALUES(?,?,?,?)",(station,str(date)[:10],typ,msg))
con.commit()
counts={t:cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ["users","stations","climate_records","alerts"]}
print("DB built:",counts)
# MongoDB-ready export
df.to_json(BASE/"database"/"climate_records_mongo_export.json",orient="records")
con.close()

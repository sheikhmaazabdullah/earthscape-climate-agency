"""EarthScape Climate Agency - Climate Intelligence Platform.

Big Data eProject dashboard: Hadoop MapReduce monthly aggregates, ML anomaly
detection / trend forecast / correlations, threshold alerting and support,
over 9,135 daily climate records from 5 Pakistani stations (2020-2024).

Login: demo accounts (admin / analyst / viewer) are seeded from environment variables - see README.
Authentication: bcrypt hashes in the SQLite users table; role-based page access (src/security.py)
Run: streamlit run app.py
"""
import pathlib
import re
import sys
import time

_T0 = time.perf_counter()   # page-load timer (recorded in footer())

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(pathlib.Path(__file__).parent / "src"))
from ml_models import HAS_SKLEARN, correlations, detect_anomalies, forecast_trend
from alerts import (DEFAULT_THRESHOLDS, LIMITS, LABELS, get_thresholds, save_thresholds,
                    reset_thresholds, check as check_alerts)
import db as dbm
import security
import notify
import perf
import tickets
import backup as backupm
from stream_engine import StreamEngine, combine_summary

BASE = pathlib.Path(__file__).parent

# Streamlit >= 1.50 replaced use_container_width=True with width="stretch" (old form is being removed)
_V = tuple(int(x) for x in re.findall(r"\d+", st.__version__)[:2])
STRETCH = {"width": "stretch"} if _V >= (1, 50) else {"use_container_width": True}

# ---------------------------------------------------------------- constants

STATION_COORDS = {  # station -> (lat, lon)
    "Karachi": (24.8608, 67.0011), "Lahore": (31.5497, 74.3436),
    "Islamabad": (33.7294, 73.0931), "Quetta": (30.1798, 66.9750),
    "Peshawar": (34.0151, 71.5249),
}
SEVERITY = {"HEAT": "High", "FLOOD_RISK": "High", "CO2": "Moderate"}
TYPE_LABEL = {"HEAT": "Extreme heat", "FLOOD_RISK": "Flood risk", "CO2": "CO2 threshold"}

PLOT_CFG = {"scrollZoom": True, "displaylogo": False, "responsive": True,
            "modeBarButtonsToRemove": ["lasso2d", "select2d"]}

st.set_page_config(page_title="EarthScape Climate Agency",
                   page_icon="🌍", layout="wide",
                   initial_sidebar_state="expanded")

# ---------------------------------------------------------------- styling
st.markdown("""
<style>
  .block-container {padding-top: 1.2rem; max-width: 1500px;}
  #MainMenu, footer {visibility: hidden;}
  .hero {background: linear-gradient(120deg,#0E2A3F 0%,#0B3D3A 55%,#0E5A46 100%);
         border:1px solid rgba(45,212,167,.35); border-radius:16px;
         padding:26px 30px; margin-bottom:18px;}
  .hero h1 {color:#F2F8F5; font-size:2.05rem; margin:0 0 4px 0; font-weight:800; letter-spacing:.2px;}
  .hero p {color:#BFE8D8; margin:0; font-size:1.0rem;}
  .hero .chips {margin-top:12px;}
  .chip {display:inline-block; background:rgba(45,212,167,.14); color:#8FF0CE;
         border:1px solid rgba(45,212,167,.4); border-radius:999px;
         padding:3px 12px; font-size:.8rem; margin-right:8px;}
  .kpi {background:#121E33; border:1px solid rgba(120,160,220,.18); border-top:3px solid #2DD4A7;
        border-radius:12px; padding:14px 16px 10px 16px; min-height:96px;}
  .kpi .label {color:#9FB3CC; font-size:.78rem; text-transform:uppercase; letter-spacing:.08em;}
  .kpi .value {color:#F2F8F5; font-size:1.65rem; font-weight:700; line-height:1.25;}
  .kpi .sub {color:#7FD8BC; font-size:.82rem;}
  .card {background:#121E33; border:1px solid rgba(120,160,220,.18); border-radius:12px; padding:18px 20px; color:#DCE6F2;}
  .card b, .card strong {color:#F2F8F5;}
  .card code {background:#0B1220 !important; color:#8FF0CE !important; padding:1px 6px; border-radius:6px;}
  .sect {font-size:1.25rem; font-weight:700; margin:10px 0 2px 0;}
  .sectsub {opacity:.75; font-size:.92rem; margin-bottom:10px;}
  .foot {color:#63768F; font-size:.8rem; text-align:center; margin-top:28px;
         border-top:1px solid rgba(120,160,220,.15); padding-top:12px;}
  .brand {background: linear-gradient(150deg,#0E2A3F,#0E5A46); border-radius:14px;
          padding:28px; border:1px solid rgba(45,212,167,.35); height:100%;}
  .brand h1 {color:#F2F8F5; font-size:2.2rem; font-weight:800; margin:0 0 6px 0;}
  .brand p {color:#BFE8D8;}
  .brand .stat {color:#F2F8F5; font-size:1.3rem; font-weight:700;}
  .brand .statlabel {color:#9FD8C6; font-size:.78rem; text-transform:uppercase; letter-spacing:.07em;}
  div[data-testid="stSidebar"] .sb-title {font-weight:800; font-size:1.15rem;}
  div[data-testid="stSidebar"] .sb-sub {opacity:.75; font-size:.8rem; margin-bottom:8px;}
</style>
""", unsafe_allow_html=True)


def kpi(col, label, value, sub=""):
    col.markdown(f'<div class="kpi"><div class="label">{label}</div>'
                 f'<div class="value">{value}</div><div class="sub">{sub}</div></div>',
                 unsafe_allow_html=True)


def style_fig(fig, height=380):
    fig.update_layout(template="plotly_dark", height=height,
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color="#D7E3F2", size=12),
                      margin=dict(l=10, r=10, t=44, b=10),
                      legend=dict(orientation="h", y=1.12, x=0))
    fig.update_xaxes(gridcolor="rgba(120,160,220,.12)")
    fig.update_yaxes(gridcolor="rgba(120,160,220,.12)")
    return fig


def footer():
    if page != "Live Stream":   # the stream page runs a deliberate multi-second loop
        perf.record(f"page:{page}", time.perf_counter() - _T0, note=f"role={role}")
    st.markdown('<div class="foot">EarthScape Climate Agency — Big Data eProject · '
                'Hadoop MapReduce · Machine Learning · Pakistan climate data 2020–2024</div>',
                unsafe_allow_html=True)


# ---------------------------------------------------------------- data
@st.cache_data
def load_data():
    df = pd.read_csv(BASE / "data" / "raw" / "climate_records.csv", parse_dates=["date"])
    return detect_anomalies(df)


@st.cache_data
def load_monthly():
    return pd.read_csv(BASE / "data" / "processed" / "monthly_summary.csv")


@st.cache_resource
def init_db():
    """Create/upgrade tables and make sure the demo users exist with bcrypt hashes."""
    con = dbm.connect()
    security.ensure_demo_users(con)
    legacy = BASE / "data" / "support_tickets.txt"
    if legacy.exists():
        tickets.import_legacy(legacy, con)
    con.close()
    return True


@st.cache_data
def load_alerts(df, th_items):
    rows = check_alerts(df, dict(th_items))
    a = pd.DataFrame(rows, columns=["date", "station", "type", "detail"])
    a["date"] = pd.to_datetime(a["date"])
    if a.empty:
        a["severity"] = pd.Series(dtype=str)
        a["label"] = pd.Series(dtype=str)
        return a
    a["severity"] = a["type"].map(SEVERITY)
    a["label"] = a["type"].map(TYPE_LABEL)
    return a.sort_values("date", ascending=False).reset_index(drop=True)


@st.cache_data
def station_trends(df):
    out = {}
    for s, d in df.groupby("station"):
        d = d.dropna(subset=["temperature_c"])
        t = (d["date"] - d["date"].min()).dt.days
        out[s] = float(np.polyfit(t, d["temperature_c"], 1)[0] * 365)
    return out


init_db()
TH = get_thresholds()
df_all = load_data()
monthly_all = load_monthly()
alerts_all = load_alerts(df_all, tuple(sorted(TH.items())))
trends = station_trends(df_all)
STATIONS = sorted(df_all.station.unique())

# ---------------------------------------------------------------- login
if "user" not in st.session_state:
    left, right = st.columns([1.25, 1], gap="large")
    with left:
        st.markdown(f"""
        <div class="brand">
          <h1>🌍 EarthScape Climate Agency</h1>
          <p>Climate intelligence for Pakistan — Big Data processing, machine
             learning and early-warning alerts over five years of daily weather
             observations from five stations.</p>
          <br>
          <table><tr>
            <td style="padding-right:34px"><div class="stat">{len(df_all):,}</div>
                <div class="statlabel">Daily records</div></td>
            <td style="padding-right:34px"><div class="stat">{df_all.station.nunique()}</div>
                <div class="statlabel">Stations</div></td>
            <td style="padding-right:34px"><div class="stat">{int(df_all.is_anomaly.sum())}</div>
                <div class="statlabel">Anomalies found</div></td>
            <td><div class="stat">{len(alerts_all):,}</div>
                <div class="statlabel">Alerts raised</div></td>
          </tr></table>
          <br>
          <p style="font-size:.85rem">Hadoop MapReduce · Isolation Forest + z-score
             detection · Trend forecasting · Threshold alerting</p>
        </div>""", unsafe_allow_html=True)
    with right:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.subheader("Sign in")
        st.caption("Authorised agency staff only. Passwords are bcrypt-hashed; 5 failed attempts lock the account for 5 minutes.")
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        if st.button("Login", **STRETCH, type="primary"):
            res = security.authenticate(u, p)
            if res["ok"]:
                st.session_state.user = (u.strip(), res["role"])
                st.rerun()
            else:
                st.error(res["message"])
        with st.expander("Demo accounts (for evaluation)"):
            st.markdown("- **admin** — full access incl. Admin tickets\n"
                        "- **analyst** — analysis pages, stream, alert thresholds\n"
                        "- **viewer** — read-only role (no ML / MapReduce / stream pages)\n"
                        "Passwords are set with the EARTHSCAPE_ADMIN_PASSWORD, EARTHSCAPE_ANALYST_PASSWORD "
                        "and EARTHSCAPE_VIEWER_PASSWORD environment variables before first run.")
        st.markdown('</div>', unsafe_allow_html=True)
    st.stop()

user, role = st.session_state.user

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown('<div class="sb-title">🌍 EarthScape</div>'
                '<div class="sb-sub">Climate Intelligence Platform</div>',
                unsafe_allow_html=True)
    st.success(f"Signed in: **{user}** · {role.title()}")
    if st.button("Logout", **STRETCH):
        security.audit(user, "logout")
        del st.session_state.user
        st.rerun()
    st.divider()
    PAGES = security.pages_for(role)
    page = st.radio("Navigate", PAGES)
    st.caption(f"🔔 {notify.count():,} notifications logged")
    st.divider()
    st.markdown("**Global filters**")
    station_sel = st.selectbox("Station", ["All stations"] + STATIONS)
    dmin, dmax = df_all.date.min().date(), df_all.date.max().date()
    dr = st.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax)
    if isinstance(dr, tuple) and len(dr) == 2:
        start, end = pd.Timestamp(dr[0]), pd.Timestamp(dr[1])
    else:
        start, end = pd.Timestamp(dmin), pd.Timestamp(dmax)
    st.caption(f"Data coverage: {dmin} → {dmax} · {len(df_all):,} records")

# Authorisation guard: a role can only render pages listed for it in security.PAGE_ACCESS
if not security.can_access(role, page):
    security.audit(user, "access_denied", page)
    st.error(f"Your role ({role}) does not have access to “{page}”.")
    st.stop()

df = df_all[(df_all.date >= start) & (df_all.date <= end)]
if station_sel != "All stations":
    df = df[df.station == station_sel]
monthly = monthly_all if station_sel == "All stations" else monthly_all[monthly_all.station == station_sel]
alerts = alerts_all[(alerts_all.date >= start) & (alerts_all.date <= end)]
if station_sel != "All stations":
    alerts = alerts[alerts.station == station_sel]
one_station = station_sel if station_sel != "All stations" else "Karachi"

# ================================================================ OVERVIEW
if page == "Overview":
    st.markdown(f"""
    <div class="hero"><h1>Climate Intelligence Overview</h1>
    <p>Five stations · {start.date()} → {end.date()} · Pakistan, 2020–2024</p>
    <div class="chips"><span class="chip">Hadoop MapReduce</span>
    <span class="chip">ML anomaly detection</span><span class="chip">Trend forecast</span>
    <span class="chip">{len(alerts):,} active alerts in view</span></div></div>""",
                unsafe_allow_html=True)
    c = st.columns(6)
    kpi(c[0], "Records in view", f"{len(df):,}", f"of {len(df_all):,} total")
    kpi(c[1], "Stations", f"{df.station.nunique()}", "of 5 reporting")
    kpi(c[2], "Avg temperature", f"{df.temperature_c.mean():.1f} °C",
        f"max {df.temperature_c.max():.1f} °C")
    kpi(c[3], "Total rainfall", f"{df.rainfall_mm.sum():,.0f} mm",
        f"wettest day {df.rainfall_mm.max():.0f} mm")
    kpi(c[4], "Anomalies", f"{int(df.is_anomaly.sum())}", "z-score |z| > 3")
    warmest = max(trends, key=trends.get)
    kpi(c[5], "Fastest warming", warmest, f"+{trends[warmest]:.3f} °C / year")

    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.markdown('<div class="sect">Station network — Pakistan</div>'
                    '<div class="sectsub">Marker colour = warming trend, size = mean temperature. '
                    'Scroll to zoom the map.</div>', unsafe_allow_html=True)
        mstats = df_all.groupby("station").agg(avg_temp=("temperature_c", "mean"),
                                                rain=("rainfall_mm", "sum")).reset_index()
        mstats["lat"] = mstats.station.map(lambda s: STATION_COORDS[s][0])
        mstats["lon"] = mstats.station.map(lambda s: STATION_COORDS[s][1])
        mstats["trend"] = mstats.station.map(trends)
        map_kw = dict(lat="lat", lon="lon", hover_name="station",
                      color="trend", size="avg_temp", size_max=26, zoom=4.6,
                      center={"lat": 29.9, "lon": 69.3},
                      color_continuous_scale="RdYlBu_r",
                      labels={"trend": "°C/yr", "avg_temp": "Avg °C", "rain": "Rain mm"},
                      height=430)
        if hasattr(px, "scatter_map"):  # plotly >= 6 renamed scatter_mapbox
            fig = px.scatter_map(mstats, map_style="open-street-map", **map_kw)
        else:
            fig = px.scatter_mapbox(mstats, mapbox_style="open-street-map", **map_kw)
        fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                          margin=dict(l=0, r=0, t=10, b=0), font=dict(color="#D7E3F2"))
        st.plotly_chart(fig, **STRETCH, config=PLOT_CFG)
    with right:
        st.markdown('<div class="sect">Station comparison</div>'
                    '<div class="sectsub">Mean temperature 2020–2024, values on bars.</div>',
                    unsafe_allow_html=True)
        comp = df_all.groupby("station")["temperature_c"].mean().sort_values()
        fig = px.bar(comp, orientation="h", text=comp.round(1),
                     labels={"value": "Avg temperature (°C)", "station": "Station"},
                     color=comp.values, color_continuous_scale="Turbo")
        fig.update_traces(textposition="outside")
        fig.update_layout(coloraxis_showscale=False)
        st.plotly_chart(style_fig(fig, 430), **STRETCH, config=PLOT_CFG)

    st.markdown('<div class="sect">Temperature — daily observations with anomalies</div>'
                '<div class="sectsub">Red markers are the z-score anomalies (|z| &gt; 3 within each '
                'station-month). Scroll over the chart to zoom; drag the slider to move through time.</div>',
                unsafe_allow_html=True)
    fig = go.Figure()
    for s, d in df.groupby("station"):
        fig.add_trace(go.Scatter(x=d.date, y=d.temperature_c, mode="lines", name=s,
                                 line=dict(width=1.2)))
        a = d[d.is_anomaly]
        fig.add_trace(go.Scatter(x=a.date, y=a.temperature_c, mode="markers",
                                 name=f"{s} anomaly", marker=dict(color="#FF5252", size=8,
                                 symbol="x", line=dict(width=1.4, color="white")),
                                 showlegend=False))
    fig.update_layout(xaxis=dict(rangeslider=dict(visible=True, thickness=0.06)),
                      yaxis_title="Temperature (°C)", xaxis_title="Date")
    st.plotly_chart(style_fig(fig, 430), **STRETCH, config=PLOT_CFG)

    st.markdown('<div class="sect">Seasonal heatmap — mean temperature by station and month</div>'
                '<div class="sectsub">Each cell is the 5-year mean for that calendar month.</div>',
                unsafe_allow_html=True)
    hm = df_all.assign(m=df_all.date.dt.month).groupby(["station", "m"])["temperature_c"].mean().unstack()
    fig = px.imshow(hm, labels=dict(x="Month", y="Station", color="°C"),
                    x=[pd.Timestamp(2020, m, 1).strftime("%b") for m in hm.columns],
                    color_continuous_scale="RdYlBu_r", aspect="auto", text_auto=".1f")
    st.plotly_chart(style_fig(fig, 330), **STRETCH, config=PLOT_CFG)
    footer()

# ================================================================ STATION EXPLORER
elif page == "Station Explorer":
    st.markdown(f'<div class="hero"><h1>Station Explorer — {one_station}</h1>'
                f'<p>Deep dive into one observing station. Use the global Station filter '
                f'(currently: {station_sel}) — Karachi is shown when "All stations" is selected.</p></div>',
                unsafe_allow_html=True)
    d = df_all[df_all.station == one_station]
    dm = monthly_all[monthly_all.station == one_station]
    c = st.columns(6)
    kpi(c[0], "Avg temperature", f"{d.temperature_c.mean():.1f} °C")
    kpi(c[1], "Hottest day", f"{d.temperature_c.max():.1f} °C",
        str(d.loc[d.temperature_c.idxmax(), 'date'].date()))
    kpi(c[2], "Coldest day", f"{d.temperature_c.min():.1f} °C",
        str(d.loc[d.temperature_c.idxmin(), 'date'].date()))
    kpi(c[3], "Total rainfall", f"{d.rainfall_mm.sum():,.0f} mm",
        f"wettest {d.rainfall_mm.max():.0f} mm")
    kpi(c[4], "Anomalies", f"{int(d.is_anomaly.sum())}", "of 30 nationwide")
    kpi(c[5], "Warming trend", f"{trends[one_station]:+.3f}", "°C per year")

    st.markdown('<div class="sect">Monthly climatology</div>'
                '<div class="sectsub">Mean monthly temperature from the MapReduce aggregates, '
                'with rainfall on the second axis.</div>', unsafe_allow_html=True)
    dm = dm.assign(dt=pd.to_datetime(dm.year_month + "-01"))
    fig = go.Figure()
    fig.add_trace(go.Bar(x=dm.dt, y=dm.total_rainfall_mm, name="Rainfall (mm)",
                         marker_color="#4C9BE8", yaxis="y2", opacity=0.55))
    fig.add_trace(go.Scatter(x=dm.dt, y=dm.avg_temp_c, name="Avg temp (°C)",
                             line=dict(color="#FFB74D", width=2.4)))
    fig.update_layout(yaxis=dict(title="Avg temperature (°C)"),
                      yaxis2=dict(title="Rainfall (mm)", overlaying="y", side="right",
                                  gridcolor="rgba(0,0,0,0)"))
    st.plotly_chart(style_fig(fig, 400), **STRETCH, config=PLOT_CFG)

    left, right = st.columns(2, gap="large")
    with left:
        st.markdown('<div class="sect">Temperature distribution</div>', unsafe_allow_html=True)
        fig = px.histogram(d, x="temperature_c", nbins=45, color_discrete_sequence=["#2DD4A7"],
                           labels={"temperature_c": "Temperature (°C)"})
        st.plotly_chart(style_fig(fig, 320), **STRETCH, config=PLOT_CFG)
    with right:
        st.markdown('<div class="sect">Temperature vs humidity</div>', unsafe_allow_html=True)
        fig = px.scatter(d, x="humidity_pct", y="temperature_c", color="co2_ppm",
                         color_continuous_scale="Viridis", opacity=0.5,
                         labels={"humidity_pct": "Humidity (%)", "temperature_c": "Temperature (°C)",
                                 "co2_ppm": "CO2 ppm"})
        st.plotly_chart(style_fig(fig, 320), **STRETCH, config=PLOT_CFG)

    left, right = st.columns(2, gap="large")
    with left:
        st.markdown('<div class="sect">Top 10 hottest days</div>', unsafe_allow_html=True)
        hot = d.nlargest(10, "temperature_c")[["date", "temperature_c", "humidity_pct", "co2_ppm"]].copy()
        hot["date"] = hot.date.dt.date
        st.dataframe(hot, **STRETCH, hide_index=True)
    with right:
        st.markdown('<div class="sect">Top 10 wettest days</div>', unsafe_allow_html=True)
        wet = d.nlargest(10, "rainfall_mm")[["date", "rainfall_mm", "temperature_c"]].copy()
        wet["date"] = wet.date.dt.date
        st.dataframe(wet, **STRETCH, hide_index=True)
    footer()

# ================================================================ MAPREDUCE EXPLORER
elif page == "MapReduce Explorer":
    st.markdown('<div class="hero"><h1>MapReduce Explorer</h1>'
                '<p>How 9,135 raw daily records become 300 monthly aggregates — '
                'the Hadoop Streaming job at the heart of EarthScape.</p></div>',
                unsafe_allow_html=True)
    c = st.columns(4)
    kpi(c[0], "Input records", f"{len(df_all):,}", "data/raw/climate_records.csv")
    kpi(c[1], "HDFS-style partitions", "300", "station x year-month folders")
    kpi(c[2], "Map output", "9,135", "one (station, month) key per record")
    kpi(c[3], "Reduce output", f"{len(monthly_all)}", "monthly aggregate rows")
    st.markdown('<div class="sect">Pipeline</div>', unsafe_allow_html=True)
    st.graphviz_chart("""
    digraph {
      rankdir=LR; bgcolor="transparent";
      node [shape=box, style="rounded,filled", fillcolor="#121E33", color="#2DD4A7",
            fontcolor="#E9EFF8", fontname="sans-serif", fontsize=11];
      edge [color="#7FD8BC", fontcolor="#9FB3CC", fontname="sans-serif", fontsize=10];
      raw [label="Raw CSV\\n9,135 records"];
      ingest [label="Ingest & clean\\nsrc/ingest.py"];
      part [label="Partitioned storage\\n300 partitions"];
      mapper [label="Mapper\\nmapreduce/mapper.py"];
      shuffle [label="Shuffle & sort\\nby (station, month)"];
      reducer [label="Reducer\\nmapreduce/reducer.py"];
      monthly [label="Monthly summary\\n300 rows"];
      store [label="SQLite + MongoDB\\nexport"];
      dash [label="This dashboard"];
      raw -> ingest -> part -> mapper -> shuffle -> reducer -> monthly -> store -> dash;
    }""")
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown('<div class="sect">Mapper — emits (station, month) keys</div>', unsafe_allow_html=True)
        st.code((BASE / "mapreduce" / "mapper.py").read_text(), language="python")
    with right:
        st.markdown('<div class="sect">Reducer — aggregates each key</div>', unsafe_allow_html=True)
        st.code((BASE / "mapreduce" / "reducer.py").read_text(), language="python")
    st.markdown(f'<div class="sect">Monthly aggregates — {station_sel}</div>'
                '<div class="sectsub">The table now follows the global Station filter. '
                '300 rows = 5 stations x 60 months.</div>', unsafe_allow_html=True)
    fig = px.line(monthly.assign(dt=pd.to_datetime(monthly.year_month + "-01")),
                  x="dt", y="avg_temp_c", color="station", markers=True,
                  labels={"dt": "Month", "avg_temp_c": "Avg temperature (°C)", "station": "Station"})
    st.plotly_chart(style_fig(fig, 380), **STRETCH, config=PLOT_CFG)
    st.dataframe(monthly, **STRETCH, hide_index=True, height=340)
    st.download_button("Download monthly summary (CSV)", monthly.to_csv(index=False),
                       "monthly_summary.csv", "text/csv")
    footer()

# ================================================================ ML LAB
elif page == "ML Lab":
    st.markdown('<div class="hero"><h1>Machine Learning Lab</h1>'
                '<p>Two independent anomaly detectors, correlation analysis and a '
                'least-squares trend forecast — all computed from the same 9,135 records.</p></div>',
                unsafe_allow_html=True)
    st.markdown(f'<div class="sect">Anomaly detection — {one_station}</div>'
                '<div class="sectsub">Headline detector: per station-month z-score, |z| &gt; 3 '
                '(deterministic — the same 30 anomalies on every machine).</div>',
                unsafe_allow_html=True)
    d = df_all[df_all.station == one_station]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d.date, y=d.temperature_c, mode="lines", name="Temperature",
                             line=dict(color="#4C9BE8", width=1.2)))
    a = d[d.is_anomaly]
    fig.add_trace(go.Scatter(x=a.date, y=a.temperature_c, mode="markers", name="Anomaly (z-score)",
                             marker=dict(color="#FF5252", size=10, symbol="x",
                                         line=dict(width=1.6, color="white"))))
    if HAS_SKLEARN:
        iso = d[d.anomaly_iso & ~d.is_anomaly]
        fig.add_trace(go.Scatter(x=iso.date, y=iso.temperature_c, mode="markers",
                                 name="Isolation Forest only",
                                 marker=dict(color="#FFC24B", size=7, symbol="circle-open",
                                             line=dict(width=1.6))))
    fig.update_layout(xaxis=dict(rangeslider=dict(visible=True, thickness=0.06)),
                      yaxis_title="Temperature (°C)")
    st.plotly_chart(style_fig(fig, 420), **STRETCH, config=PLOT_CFG)
    atab = a[["date", "temperature_c", "rainfall_mm", "humidity_pct", "co2_ppm", "temp_z"]].copy()
    atab["date"] = atab.date.dt.date
    atab = atab.rename(columns={"temp_z": "z-score"}).round(2)
    st.dataframe(atab, **STRETCH, hide_index=True)

    st.markdown('<div class="sect">Detector comparison — why two detectors?</div>'
                '<div class="sectsub">The z-score set is the reported result because it is '
                'deterministic. Isolation Forest is an independent cross-check; its count '
                'moves slightly with the scikit-learn version, so it never feeds the headline.</div>',
                unsafe_allow_html=True)
    z_n = int(df_all.is_anomaly.sum())
    if HAS_SKLEARN:
        iso_n = int(df_all.anomaly_iso.sum())
        both = int((df_all.is_anomaly & df_all.anomaly_iso).sum())
        union = int((df_all.is_anomaly | df_all.anomaly_iso).sum())
        c = st.columns(4)
        kpi(c[0], "z-score anomalies", f"{z_n}", "headline result")
        kpi(c[1], "Isolation Forest", f"{iso_n}", "independent detector")
        kpi(c[2], "Found by both", f"{both}", "agreement")
        kpi(c[3], "Union", f"{union}", "either detector")
        per = df_all.groupby("station").agg(z=("is_anomaly", "sum"), iso=("anomaly_iso", "sum")).reset_index()
        fig = px.bar(per.melt(id_vars="station", var_name="detector", value_name="count"),
                     x="station", y="count", color="detector", barmode="group",
                     color_discrete_map={"z": "#FF5252", "iso": "#FFC24B"})
        st.plotly_chart(style_fig(fig, 300), **STRETCH, config=PLOT_CFG)
    else:
        st.info("scikit-learn is not installed in this environment, so only the "
                "deterministic z-score detector is shown (30 anomalies).")

    left, right = st.columns(2, gap="large")
    with left:
        st.markdown('<div class="sect">Correlation analysis</div>'
                    '<div class="sectsub">Pearson correlation across all stations and years, '
                    'with colour scale legend.</div>', unsafe_allow_html=True)
        corr = correlations(df_all)
        fig = px.imshow(corr, text_auto=".2f", color_continuous_scale="RdBu_r",
                        zmin=-1, zmax=1, labels=dict(color="r"),
                        x=["Temperature", "Rainfall", "Humidity", "CO2"],
                        y=["Temperature", "Rainfall", "Humidity", "CO2"])
        st.plotly_chart(style_fig(fig, 360), **STRETCH, config=PLOT_CFG)
        st.caption("Temperature vs humidity **-0.71** · temperature vs rainfall **-0.36** · "
                   "temperature vs CO2 **+0.26** — hotter days are drier, and the slow CO2 "
                   "rise tracks the warming trend.")
    with right:
        st.markdown(f'<div class="sect">Trend forecast — {one_station}</div>'
                    '<div class="sectsub">Least-squares linear trend on daily data, projected '
                    '365 days with a ±1.96σ residual band.</div>', unsafe_allow_html=True)
        fut, per_year = forecast_trend(df_all, one_station)
        hist = df_all[df_all.station == one_station].copy()
        hist["t"] = (hist.date - hist.date.min()).dt.days
        slope, intercept = np.polyfit(hist.t, hist.temperature_c, 1)
        resid_sd = float(np.std(hist.temperature_c - (slope * hist.t + intercept)))
        monthly_hist = hist.set_index("date").resample("ME")["temperature_c"].mean().reset_index()
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=monthly_hist.date, y=monthly_hist.temperature_c,
                                 mode="lines", name="Monthly mean (observed)",
                                 line=dict(color="#4C9BE8", width=1.8)))
        fig.add_trace(go.Scatter(x=fut.date, y=fut.predicted_temp_c + 1.96 * resid_sd,
                                 mode="lines", line=dict(width=0), showlegend=False))
        fig.add_trace(go.Scatter(x=fut.date, y=fut.predicted_temp_c - 1.96 * resid_sd,
                                 mode="lines", line=dict(width=0), fill="tonexty",
                                 fillcolor="rgba(45,212,167,.18)", name="±1.96σ band"))
        fig.add_trace(go.Scatter(x=fut.date, y=fut.predicted_temp_c, mode="lines",
                                 name="Trend forecast", line=dict(color="#2DD4A7", width=2.2, dash="dash")))
        fig.update_layout(yaxis_title="Temperature (°C)")
        st.plotly_chart(style_fig(fig, 360), **STRETCH, config=PLOT_CFG)
        st.metric(f"Warming rate — {one_station}", f"{per_year:+.3f} °C / year")
    footer()

# ================================================================ ALERTS CENTER
elif page == "Alerts Center":
    st.markdown('<div class="hero"><h1>Alerts Center</h1>'
                '<p>Threshold-based early warnings evaluated on every daily record. '
                'Thresholds are stored in the database and editable by Analyst/Admin; every alert '
                'that fires can be sent to the notification log.</p></div>',
                unsafe_allow_html=True)
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))
    c = st.columns(4)
    kpi(c[0], "Heat threshold", f"{TH['temp_c']:.0f} °C", "daily temperature")
    kpi(c[1], "Flood-risk threshold", f"{TH['rainfall_mm']:.0f} mm", "rain in one day")
    kpi(c[2], "CO2 threshold", f"{TH['co2_ppm']:.0f} ppm", "daily mean concentration")
    kpi(c[3], "Alerts in view", f"{len(alerts):,}", f"of {len(alerts_all):,} total")
    if security.can_edit_alerts(role):
        with st.expander("⚙️ Edit alert thresholds (Analyst / Admin)"):
            with st.form("th_form"):
                fc = st.columns(3)
                new_th = {k: fc[i].number_input(LABELS[k], min_value=LIMITS[k][0], max_value=LIMITS[k][1],
                                                value=float(TH[k]), step=1.0)
                          for i, k in enumerate(["temp_c", "rainfall_mm", "co2_ppm"])}
                b1, b2 = st.columns(2)
                do_save = b1.form_submit_button("Save thresholds", type="primary")
                do_reset = b2.form_submit_button("Reset to defaults")
            if do_save or do_reset:
                try:
                    if do_reset:
                        reset_thresholds(user)
                    else:
                        save_thresholds(new_th, user)
                    st.session_state["flash"] = ("Thresholds reset to defaults." if do_reset else
                                                 "Thresholds saved — alerts recalculated.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
    else:
        st.caption("🔒 Read-only: your role (Viewer) cannot change thresholds.")
    if not alerts.empty:
        counts = alerts.type.value_counts()
        c = st.columns(3)
        for i, t in enumerate(["HEAT", "FLOOD_RISK", "CO2"]):
            kpi(c[i], TYPE_LABEL[t], f"{int(counts.get(t, 0)):,}", f"severity: {SEVERITY[t]}")
        st.markdown('<div class="sect">Alerts per month by type</div>', unsafe_allow_html=True)
        am = alerts.assign(ym=alerts.date.dt.to_period("M").dt.to_timestamp())
        amc = am.groupby(["ym", "label"]).size().reset_index(name="count")
        fig = px.bar(amc, x="ym", y="count", color="label",
                     color_discrete_map={"Extreme heat": "#FF6B6B", "Flood risk": "#4C9BE8",
                                         "CO2 threshold": "#FFC24B"},
                     labels={"ym": "Month", "count": "Alerts", "label": "Type"})
        st.plotly_chart(style_fig(fig, 340), **STRETCH, config=PLOT_CFG)
        st.markdown('<div class="sect">Alert register</div>'
                    '<div class="sectsub">Newest first. Filter with the type selector; '
                    'download the filtered register as CSV.</div>', unsafe_allow_html=True)
        types = st.multiselect("Alert types", ["HEAT", "FLOOD_RISK", "CO2"],
                               default=["HEAT", "FLOOD_RISK", "CO2"],
                               format_func=lambda t: TYPE_LABEL[t])
        reg = alerts[alerts.type.isin(types)].copy()
        reg["date"] = reg.date.dt.date
        reg = reg[["date", "station", "label", "severity", "detail"]].rename(
            columns={"label": "type", "detail": "reading"})
        st.dataframe(reg, **STRETCH, hide_index=True, height=380)
        st.download_button("Download alert register (CSV)", reg.to_csv(index=False),
                           "alert_register.csv", "text/csv")
    else:
        st.info("No alerts in the current filter view.")
    st.markdown('<div class="sect">Notification log</div>'
                '<div class="sectsub">Every alert is written once (de-duplicated) to the log with severity and '
                'recipient roles. Live-stream alerts appear here the moment they fire. Email / webhook '
                'delivery switches on when the EARTHSCAPE_* environment variables are set (see User Guide).</div>',
                unsafe_allow_html=True)
    if security.can_edit_alerts(role) and not alerts.empty:
        if st.button(f"Send notifications for the {len(alerts):,} alerts in view"):
            res = notify.dispatch(alerts, channel="batch")
            security.audit(user, "notifications_dispatched", f"new={res['new']}")
            st.success(f"{res['new']:,} new notification(s) logged ({res['already_logged']:,} already logged). "
                       f"Delivery: {res['delivery']}.")
    nlog = notify.list_notifications(300)
    if nlog.empty:
        st.info("No notifications logged yet.")
    else:
        st.dataframe(nlog, **STRETCH, hide_index=True, height=300)
        st.download_button("Download notification log (CSV)", nlog.to_csv(index=False),
                           "notification_log.csv", "text/csv")
    footer()

# ================================================================ DATA & QUALITY
elif page == "Data & Quality":
    st.markdown('<div class="hero"><h1>Data & Quality</h1>'
                '<p>Where the data comes from, how it is cleaned, and how it is stored — '
                'the full lineage an examiner can audit.</p></div>', unsafe_allow_html=True)
    raw = pd.read_csv(BASE / "data" / "raw" / "climate_records.csv")
    c = st.columns(4)
    kpi(c[0], "Raw records", f"{len(raw):,}")
    kpi(c[1], "Stations", f"{raw.station.nunique()}", ", ".join(STATIONS))
    kpi(c[2], "Date span", "2020 → 2024", "5 complete years")
    kpi(c[3], "Missing temperatures", f"{int(raw.temperature_c.isna().sum())}",
        "handled by station-median imputation in the clean dataset")
    st.markdown('<div class="sect">Missing values in the raw extract (before cleaning)</div>',
                unsafe_allow_html=True)
    miss = raw.isna().sum().reset_index()
    miss.columns = ["column", "missing"]
    fig = px.bar(miss, x="column", y="missing", text="missing",
                 color_discrete_sequence=["#FFC24B"], labels={"missing": "Missing cells"})
    st.plotly_chart(style_fig(fig, 280), **STRETCH, config=PLOT_CFG)
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown('<div class="sect">Data dictionary</div>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([
            ["date", "Observation date (daily)"],
            ["station", "Karachi, Lahore, Islamabad, Quetta, Peshawar"],
            ["temperature_c", "Daily mean temperature, °C"],
            ["rainfall_mm", "Daily rainfall total, mm"],
            ["humidity_pct", "Daily mean relative humidity, %"],
            ["co2_ppm", "Daily mean CO2 concentration, ppm"],
            ["is_anomaly", "z-score anomaly flag (|z| > 3, per station-month)"],
            ["temp_z", "Temperature z-score within its station-month"],
        ], columns=["column", "meaning"]), **STRETCH, hide_index=True)
    with right:
        st.markdown('<div class="sect">Lineage & storage</div>', unsafe_allow_html=True)
        st.markdown("""
        <div class="card">
        <b>Sources</b> — project dataset generated for the five stations
        (src/generate_sample_data.py); a live-data fetcher for the Open-Meteo
        archive API is included (src/fetch_openmeteo.py) and was used to pull
        1,827 real Karachi rows during development.<br><br>
        <b>Cleaning</b> — ingestion validates types and ranges; the clean
        dataset (data/processed/climate_records_clean.csv) imputes missing
        temperatures with the station median.<br><br>
        <b>Storage</b> — partitioned files (300 station x month partitions),
        SQLite database (database/earthscape.db) with a dated backup, and a
        MongoDB JSON export for the NoSQL requirement.<br><br>
        <b>Processing</b> — Hadoop Streaming MapReduce (mapper/reducer in
        mapreduce/) produces the 300-row monthly summary used across this app.
        </div>""", unsafe_allow_html=True)
    st.markdown('<div class="sect">Sample of the analysis dataset</div>', unsafe_allow_html=True)
    st.dataframe(df_all.head(100), **STRETCH, hide_index=True, height=300)

    st.markdown('<div class="sect">Performance & monitoring</div>'
                '<div class="sectsub">Stage timings are stored in the database (perf_log). Run the benchmark to time '
                'ingest, partitioning, MapReduce, ML and a DB query on the real data; page-load times are recorded '
                'automatically as you use the app.</div>', unsafe_allow_html=True)
    snap = perf.system_snapshot()
    pc = st.columns(4)
    if snap:
        kpi(pc[0], "CPU utilisation", f"{snap['cpu_pct']:.0f} %", f"{snap['cores']} logical cores")
        kpi(pc[1], "Memory", f"{snap['mem_pct']:.0f} %", f"{snap['mem_used_gb']} GB in use")
        kpi(pc[2], "Disk (project drive)", f"{snap['disk_pct']:.0f} %", "used")
    else:
        pc[0].info("Install psutil to show CPU / memory / disk.")
    if st.button("▶ Run pipeline benchmark", type="primary"):
        with st.spinner("Timing every pipeline stage…"):
            perf.benchmark()
        st.success("Benchmark stored.")
    bench = perf.latest_benchmark()
    if bench.empty:
        st.info("No timings yet — press “Run pipeline benchmark”.")
    else:
        bench = bench.assign(rows_per_s=(bench.rows / bench.seconds.clip(lower=1e-4)).round(0))
        total = bench.seconds.sum()
        kpi(pc[3], "Pipeline total", f"{total:.2f} s", f"{len(bench)} stages, latest run")
        figb = px.bar(bench, x="seconds", y="stage", orientation="h", text="seconds",
                      color_discrete_sequence=["#2DD4A7"], labels={"seconds": "Seconds", "stage": ""})
        figb.update_traces(texttemplate="%{text:.3f} s")
        figb.update_yaxes(autorange="reversed")
        st.plotly_chart(style_fig(figb, 330), **STRETCH, config=PLOT_CFG)
        st.dataframe(bench[["stage", "seconds", "rows", "rows_per_s", "note", "ts"]],
                     **STRETCH, hide_index=True)
    pg = perf.page_summary()
    lc, rc = st.columns(2, gap="large")
    with lc:
        st.markdown('<div class="sect">Page-load times</div>'
                    '<div class="sectsub">Seconds from request to fully rendered page (first load includes data caching).</div>',
                    unsafe_allow_html=True)
        st.dataframe(pg if not pg.empty else pd.DataFrame({"info": ["Navigate around the app to collect timings."]}),
                     **STRETCH, hide_index=True)
    with rc:
        st.markdown('<div class="sect">Optimisation strategies in use</div>', unsafe_allow_html=True)
        st.markdown("""<div class="card">
        • <b>Partitioning</b> by year / month / station — jobs read only the partitions they need.<br>
        • <b>MapReduce pre-aggregation</b> — dashboards read 300 monthly rows instead of 9,135 daily rows.<br>
        • <b>Caching</b> — <code>st.cache_data</code> keeps the dataset, anomaly flags, alerts and trends in memory.<br>
        • <b>Vectorised pandas / numpy</b> in the ML layer; IsolationForest is optional.<br>
        • <b>Best-effort monitoring</b> — timing writes never block or break a page.</div>""",
                    unsafe_allow_html=True)
    footer()

# ================================================================ LIVE STREAM
elif page == "Live Stream":
    st.markdown('<div class="hero"><h1>Live Stream</h1>'
                '<p>Real-time sensor readings scored against the batch history; alerts go straight to the '
                'notification log. Batch and stream numbers are combined below.</p></div>', unsafe_allow_html=True)
    ss = st.session_state
    cc = st.columns(4)
    stn = cc[0].selectbox("Station", STATIONS, index=STATIONS.index(one_station) if one_station in STATIONS else 0)
    n_read = cc[1].slider("Readings per run", 10, 120, 40)
    gap = cc[2].slider("Seconds between readings", 0.05, 1.0, 0.15, 0.05)
    inject = cc[3].checkbox("Inject extreme events (demo)", value=True,
                            help="Forces an occasional heat / flood / CO2 event so alerts are visible in a short demo.")
    sig = (stn, inject, tuple(sorted(TH.items())))
    if ss.get("stream_sig") != sig:      # station or thresholds changed -> fresh engine + buffer
        ss.stream_sig, ss.stream_readings = sig, []
        ss.stream_engine = StreamEngine(df_all, stn, TH, inject_events=inject)
    b1, b2, _ = st.columns([1, 1, 4])
    run = b1.button("▶ Start stream", type="primary")
    if b2.button("Clear readings"):
        ss.stream_sig = None
        st.rerun()
    kpi_ph, chart_ph, feed_ph = st.empty(), st.empty(), st.empty()

    def draw(readings, k):
        eng = ss.stream_engine
        if not readings:
            kpi_ph.info("No readings yet — press “Start stream”.")
            return
        last, sd = readings[-1], pd.DataFrame(readings)
        n_alerts = int(sd["alerts"].map(len).sum())
        with kpi_ph.container():
            cs = st.columns(5)
            kpi(cs[0], "Latest temperature", f"{last['temperature_c']} °C", f"z = {last['temp_z']:+.1f} vs batch")
            kpi(cs[1], "Rolling average (10)", f"{last['rolling_avg_temp']:.1f} °C",
                f"batch mean {eng.base['t_mu']:.1f} °C (month {eng.month})")
            kpi(cs[2], "Readings streamed", f"{len(readings):,}", stn)
            kpi(cs[3], "Stream alerts", f"{n_alerts}", "logged to notifications")
            kpi(cs[4], "Anomalies |z|>3", f"{int(sd.is_anomaly.sum())}", "vs batch station-month")
        d = sd.tail(120)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=d.seq, y=d.temperature_c, mode="lines+markers", name="Temperature",
                                 line=dict(color="#4C9BE8", width=1.6), marker=dict(size=5)))
        fig.add_trace(go.Scatter(x=d.seq, y=d.rolling_avg_temp, mode="lines", name="Rolling avg (10)",
                                 line=dict(color="#2DD4A7", width=2.4)))
        fig.add_hline(y=eng.base["t_mu"], line=dict(color="#9FB3CC", dash="dash"), annotation_text="batch mean")
        fig.add_hline(y=TH["temp_c"], line=dict(color="#FF6B6B", dash="dot"), annotation_text="heat threshold")
        hit = d[d["alerts"].map(len) > 0]
        if not hit.empty:
            fig.add_trace(go.Scatter(x=hit.seq, y=hit.temperature_c, mode="markers", name="Alert",
                                     marker=dict(color="#FF6B6B", size=12, symbol="x")))
        fig.update_layout(xaxis_title="Reading #", yaxis_title="Temperature (°C)")
        chart_ph.plotly_chart(style_fig(fig, 340), **STRETCH, config=PLOT_CFG, key=f"sc_{k}")
        feed = sd[sd["alerts"].map(len) > 0]
        if not feed.empty:
            feed_ph.dataframe(pd.DataFrame(
                [{"time": r.ts.strftime("%H:%M:%S"), "type": t, "reading": dd, "station": r.station}
                 for r in feed.itertuples() for t, dd in r.alerts][::-1]),
                **STRETCH, hide_index=True, height=200)

    if run:
        for i in range(n_read):
            r = ss.stream_engine.next_reading()
            ss.stream_readings.append(r)
            for t, dd in r["alerts"]:
                notify.dispatch_live(r["station"], t, dd, r["ts"].isoformat(timespec="microseconds"))
            draw(ss.stream_readings, i)
            time.sleep(gap)
        ss.stream_readings = ss.stream_readings[-5000:]
    else:
        draw(ss.stream_readings, "static")

    cs_ = combine_summary(df_all, stn, ss.stream_readings, TH, month=ss.stream_engine.month)
    st.markdown('<div class="sect">Batch + stream — combined view</div>'
                '<div class="sectsub">The stream is baselined on the batch history for the same station and calendar '
                'month, and uses the same alert thresholds, so both feed one picture.</div>', unsafe_allow_html=True)
    fmt = lambda v, u="": "—" if v is None else f"{v:,}{u}"
    st.dataframe(pd.DataFrame([
        ["Records", fmt(cs_["batch_records"]), fmt(cs_["stream_records"]), fmt(cs_["total_records"])],
        [f"Mean temperature (batch = same calendar month)", fmt(cs_["batch_mean_temp"], " °C"), fmt(cs_["stream_mean_temp"], " °C"),
         "stream vs batch: " + fmt(cs_["delta_temp"], " °C")],
        ["Alerts raised", fmt(cs_["batch_alerts"]), fmt(cs_["stream_alerts"]), fmt(cs_["total_alerts"])],
    ], columns=["Metric", "Batch (history, MapReduce-era data)", "Stream (live, this session)", "Combined"]),
        **STRETCH, hide_index=True)
    st.caption("Readings are simulated (no physical sensors); the engine in src/stream_engine.py is the same code "
               "the command-line simulator uses. The feed is held per browser session.")
    footer()

# ================================================================ USER GUIDE & FAQ
elif page == "User Guide & FAQ":
    st.markdown('<div class="hero"><h1>User Guide & FAQ</h1>'
                '<p>Quick start, role permissions, a tour of every page, step-by-step tutorials and answers '
                'to common questions.</p></div>', unsafe_allow_html=True)
    gp = BASE / "docs" / "USER_GUIDE.md"
    if not gp.exists():
        st.error("docs/USER_GUIDE.md is missing from this installation.")
    else:
        txt = gp.read_text(encoding="utf-8")
        secs = {}
        for part in re.split(r"^## ", txt, flags=re.M)[1:]:
            title, _, body = part.partition("\n")
            secs[title.strip()] = body
        for tab, (title, body) in zip(st.tabs(list(secs)), secs.items()):
            with tab:
                if title.lower().startswith("faq"):
                    for qa in re.split(r"^### ", body, flags=re.M)[1:]:
                        q, _, a = qa.partition("\n")
                        with st.expander(q.strip()):
                            st.markdown(a.strip())
                else:
                    st.markdown(body.strip())
        st.download_button("Download USER_GUIDE.md", txt, "USER_GUIDE.md", "text/markdown")
    footer()

# ================================================================ SUPPORT
elif page == "Support":
    st.markdown('<div class="hero"><h1>Feedback & Support</h1>'
                '<p>Report a data issue or request a feature. Tickets are stored in the database (message '
                'encrypted at rest) and reviewed by the Admin role.</p></div>',
                unsafe_allow_html=True)
    left, right = st.columns([1.4, 1], gap="large")
    with left:
        with st.form("support", clear_on_submit=True):
            cat = st.selectbox("Category", tickets.CATEGORIES)
            msg = st.text_area("Describe your issue / feedback", height=140, max_chars=4000)
            sent = st.form_submit_button("Submit ticket", type="primary")
        if sent and msg.strip():
            tid = tickets.create(user, cat, msg)
            st.success(f"Ticket #{tid} saved. The admin team can see it under Admin — Support Tickets.")
        elif sent:
            st.warning("Please write a message before submitting.")
        mine = tickets.list_all()
        mine = mine[mine.username == user][["ticket_id", "created_at", "category", "status", "message"]]
        st.markdown('<div class="sect">Your tickets</div>', unsafe_allow_html=True)
        if mine.empty:
            st.caption("You have not submitted any tickets yet.")
        else:
            st.dataframe(mine, **STRETCH, hide_index=True, height=220)
    with right:
        st.markdown("""<div class="card"><b>Before you submit</b><br><br>
        • How-to questions: see <b>User Guide & FAQ</b>.<br>
        • Data questions: check <b>Data & Quality</b> for lineage and cleaning rules (Analyst/Admin).<br>
        • Alert questions: thresholds are listed at the top of the <b>Alerts Center</b>.<br>
        • Anomaly questions: the detector comparison in the <b>ML Lab</b> explains both methods.</div>""",
                    unsafe_allow_html=True)
    footer()

# ================================================================ ADMIN — TICKETS
elif page == "Admin — Support Tickets":
    st.markdown('<div class="hero"><h1>Admin — Support Tickets</h1>'
                '<p>All submitted feedback, newest first. Visible to the Admin role only; messages are '
                'decrypted for display.</p></div>', unsafe_allow_html=True)
    tk = tickets.list_all()
    _c = st.columns(4)
    kpi(_c[0], "Tickets on file", f"{len(tk)}")
    for i, stt in enumerate(tickets.STATUSES):
        kpi(_c[i + 1], stt, f"{int((tk.status == stt).sum())}")
    if tk.empty:
        st.markdown("""<div class="card"><b>No tickets yet.</b><br>
        When a user submits the Support form, their ticket appears here with username, category,
        status and message. Try it: open <b>Support</b>, submit a test ticket, and return to this page.</div>""",
                    unsafe_allow_html=True)
    else:
        st.dataframe(tk, **STRETCH, hide_index=True, height=380)
        with st.form("tk_status"):
            f1, f2, f3 = st.columns([1, 1, 1])
            tid = f1.selectbox("Ticket", tk.ticket_id.tolist())
            new_status = f2.selectbox("New status", list(tickets.STATUSES))
            f3.write("")
            if f3.form_submit_button("Update status", type="primary"):
                tickets.set_status(tid, new_status, user)
                st.rerun()
    footer()

# ================================================================ ADMIN — SECURITY & BACKUPS
else:
    st.markdown('<div class="hero"><h1>Admin — Security & Backups</h1>'
                '<p>Encrypted backups, encryption status and the audit trail. Visible to the Admin role only.</p></div>',
                unsafe_allow_html=True)
    import datetime as _dt
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))
    bl = backupm.list_backups()
    age_h = None
    if bl:
        age_h = (_dt.datetime.now() - _dt.datetime.strptime(bl[0]["stamp"], "%Y-%m-%d_%H%M%S")).total_seconds() / 3600
    _con = dbm.connect()
    n_users, n_bcrypt = _con.execute("SELECT COUNT(*), SUM(password_hash LIKE '$2%') FROM users").fetchone()
    n_tk, n_tk_enc = _con.execute("SELECT COUNT(*), SUM(message LIKE 'enc:v1:%') FROM support_tickets").fetchone()
    fails = _con.execute("SELECT COUNT(*) FROM audit_log WHERE event IN ('login_failed','login_blocked') "
                         "AND ts > datetime('now','-1 day')").fetchone()[0]
    audit_df = pd.read_sql_query("SELECT ts, username, event, detail FROM audit_log ORDER BY event_id DESC LIMIT 200", _con)
    _con.close()
    c = st.columns(4)
    kpi(c[0], "Encrypted backups", f"{len(bl)}", "sets kept (14 newest)")
    kpi(c[1], "Latest backup", "none" if age_h is None else (f"{age_h:.1f} h ago" if age_h < 48 else f"{age_h/24:.0f} d ago"),
        "Fernet-encrypted .db + .sql")
    kpi(c[2], "Passwords bcrypt-hashed", f"{int(n_bcrypt or 0)} / {n_users}", "work factor 12, salted")
    kpi(c[3], "Failed logins (24 h)", f"{fails}", "5 failures lock an account for 5 min")
    st.markdown('<div class="sect">Encrypted backups</div>', unsafe_allow_html=True)
    if age_h is None or age_h > 26:
        st.warning("No backup in the last 24 hours. Install the daily scheduled task: run "
                   "scripts\\schedule_backup.bat (Windows Task Scheduler) — see the User Guide.")
    b1, b2, _ = st.columns([1, 1, 3])
    if b1.button("Run encrypted backup now", type="primary"):
        res = backupm.create_backup()
        security.audit(user, "backup_manual", res["stamp"])
        st.session_state["flash"] = f"Backup written: {res['files'][0]} ({res['row_counts'].get('climate_records'):,} records)"
        st.rerun()
    if b2.button("Verify latest backup") and bl:
        v = backupm.verify(backupm.OUT / f"earthscape_{bl[0]['stamp']}.db.enc")
        (st.success if v["integrity_ok"] and v["hashes_ok"] is not False else st.error)(
            f"Integrity check: {'OK' if v['integrity_ok'] else 'FAILED'} · {v['climate_records']:,} climate records · "
            f"hashes {'match manifest' if v['hashes_ok'] else ('n/a' if v['hashes_ok'] is None else 'MISMATCH')}")
    st.dataframe(pd.DataFrame(bl, columns=["stamp", "size_kb", "records"]),
                 **STRETCH, hide_index=True, height=200)
    st.markdown('<div class="sect">Encryption status</div>', unsafe_allow_html=True)
    st.markdown(f"""<div class="card">
    • <b>Passwords</b> — bcrypt (salted, cost 12): {int(n_bcrypt or 0)} of {n_users} accounts.<br>
    • <b>Support-ticket messages</b> — Fernet (AES-128-CBC + HMAC) at rest: {int(n_tk_enc or 0)} of {n_tk} tickets.<br>
    • <b>Backups</b> — Fernet-encrypted; key in <code>config/encryption.key</code> (or env <code>EARTHSCAPE_KEY</code>).<br>
    • <b>In transit</b> — run <code>python scripts/run_secure.py</code> to serve the dashboard over HTTPS (self-signed TLS).<br>
    • <b>Not encrypted</b> — the live SQLite file and the climate CSVs (public-style weather data); SQLite file
      encryption would need SQLCipher.</div>""", unsafe_allow_html=True)
    st.markdown('<div class="sect">Audit log (latest 200 events)</div>', unsafe_allow_html=True)
    st.dataframe(audit_df, **STRETCH, hide_index=True, height=320)
    footer()

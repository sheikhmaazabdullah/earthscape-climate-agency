"""EarthScape Climate Agency - Climate Intelligence Platform.

Big Data eProject dashboard: Hadoop MapReduce monthly aggregates, ML anomaly
detection / trend forecast / correlations, threshold alerting and support,
over 9,135 daily climate records from 5 Pakistani stations (2020-2024).

Accounts are configured via environment variables (see README - Authentication).
Run: streamlit run app.py
"""
import pathlib
import sys

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(pathlib.Path(__file__).parent / "src"))
from ml_models import HAS_SKLEARN, correlations, detect_anomalies, forecast_trend
from alerts import THRESHOLDS, check as check_alerts

BASE = pathlib.Path(__file__).parent

# ---------------------------------------------------------------- accounts
import os


def _load_users():
    # Accounts come from environment variables - no credentials live in this code.
    # Set one or more of: EARTHSCAPE_ADMIN_PASSWORD, EARTHSCAPE_ANALYST_PASSWORD,
    # EARTHSCAPE_VIEWER_PASSWORD. The username is the role name.
    users = {}
    for role in ("admin", "analyst", "viewer"):
        pw = os.environ.get(f"EARTHSCAPE_{role.upper()}_PASSWORD")
        if pw:
            users[role] = (pw, role)
    return users


USERS = _load_users()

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
  .card {background:#121E33; border:1px solid rgba(120,160,220,.18); border-radius:12px; padding:18px 20px;}
  .sect {color:#F2F8F5; font-size:1.25rem; font-weight:700; margin:10px 0 2px 0;}
  .sectsub {color:#9FB3CC; font-size:.92rem; margin-bottom:10px;}
  .foot {color:#63768F; font-size:.8rem; text-align:center; margin-top:28px;
         border-top:1px solid rgba(120,160,220,.15); padding-top:12px;}
  .brand {background: linear-gradient(150deg,#0E2A3F,#0E5A46); border-radius:14px;
          padding:28px; border:1px solid rgba(45,212,167,.35); height:100%;}
  .brand h1 {color:#F2F8F5; font-size:2.2rem; font-weight:800; margin:0 0 6px 0;}
  .brand p {color:#BFE8D8;}
  .brand .stat {color:#F2F8F5; font-size:1.3rem; font-weight:700;}
  .brand .statlabel {color:#9FD8C6; font-size:.78rem; text-transform:uppercase; letter-spacing:.07em;}
  div[data-testid="stSidebar"] .sb-title {color:#F2F8F5; font-weight:800; font-size:1.15rem;}
  div[data-testid="stSidebar"] .sb-sub {color:#9FB3CC; font-size:.8rem; margin-bottom:8px;}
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


@st.cache_data
def load_alerts(df):
    rows = check_alerts(df)
    a = pd.DataFrame(rows, columns=["date", "station", "type", "detail"])
    if a.empty:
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


df_all = load_data()
monthly_all = load_monthly()
alerts_all = load_alerts(df_all)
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
        st.caption("Authorised agency staff only. Role-based access: Admin, Analyst, Viewer.")
        if not USERS:
            st.warning("No accounts configured. Set EARTHSCAPE_ADMIN_PASSWORD (and optionally "
                       "EARTHSCAPE_ANALYST_PASSWORD / EARTHSCAPE_VIEWER_PASSWORD) in your "
                       "environment, then restart. See README - Authentication.")
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        if st.button("Login", use_container_width=True, type="primary"):
            if u in USERS and USERS[u][0] == p:
                st.session_state.user = (u, USERS[u][1])
                st.rerun()
            else:
                st.error("Invalid credentials.")
        with st.expander("Running locally?"):
            st.markdown("Accounts are set through environment variables — "
                        "see **README → Authentication** for the exact commands.")
        st.markdown('</div>', unsafe_allow_html=True)
    st.stop()

user, role = st.session_state.user

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown('<div class="sb-title">🌍 EarthScape</div>'
                '<div class="sb-sub">Climate Intelligence Platform</div>',
                unsafe_allow_html=True)
    st.success(f"Signed in: **{user}** · {role.title()}")
    if st.button("Logout", use_container_width=True):
        del st.session_state.user
        st.rerun()
    st.divider()
    PAGES = ["Overview", "Station Explorer", "MapReduce Explorer", "ML Lab",
             "Alerts Center", "Data & Quality", "Support"] + \
            (["Admin — Support Tickets"] if role == "admin" else [])
    page = st.radio("Navigate", PAGES)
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
        st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)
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
        st.plotly_chart(style_fig(fig, 430), use_container_width=True, config=PLOT_CFG)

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
    st.plotly_chart(style_fig(fig, 430), use_container_width=True, config=PLOT_CFG)

    st.markdown('<div class="sect">Seasonal heatmap — mean temperature by station and month</div>'
                '<div class="sectsub">Each cell is the 5-year mean for that calendar month.</div>',
                unsafe_allow_html=True)
    hm = df_all.assign(m=df_all.date.dt.month).groupby(["station", "m"])["temperature_c"].mean().unstack()
    fig = px.imshow(hm, labels=dict(x="Month", y="Station", color="°C"),
                    x=[pd.Timestamp(2020, m, 1).strftime("%b") for m in hm.columns],
                    color_continuous_scale="RdYlBu_r", aspect="auto", text_auto=".1f")
    st.plotly_chart(style_fig(fig, 330), use_container_width=True, config=PLOT_CFG)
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
    st.plotly_chart(style_fig(fig, 400), use_container_width=True, config=PLOT_CFG)

    left, right = st.columns(2, gap="large")
    with left:
        st.markdown('<div class="sect">Temperature distribution</div>', unsafe_allow_html=True)
        fig = px.histogram(d, x="temperature_c", nbins=45, color_discrete_sequence=["#2DD4A7"],
                           labels={"temperature_c": "Temperature (°C)"})
        st.plotly_chart(style_fig(fig, 320), use_container_width=True, config=PLOT_CFG)
    with right:
        st.markdown('<div class="sect">Temperature vs humidity</div>', unsafe_allow_html=True)
        fig = px.scatter(d, x="humidity_pct", y="temperature_c", color="co2_ppm",
                         color_continuous_scale="Viridis", opacity=0.5,
                         labels={"humidity_pct": "Humidity (%)", "temperature_c": "Temperature (°C)",
                                 "co2_ppm": "CO2 ppm"})
        st.plotly_chart(style_fig(fig, 320), use_container_width=True, config=PLOT_CFG)

    left, right = st.columns(2, gap="large")
    with left:
        st.markdown('<div class="sect">Top 10 hottest days</div>', unsafe_allow_html=True)
        hot = d.nlargest(10, "temperature_c")[["date", "temperature_c", "humidity_pct", "co2_ppm"]].copy()
        hot["date"] = hot.date.dt.date
        st.dataframe(hot, use_container_width=True, hide_index=True)
    with right:
        st.markdown('<div class="sect">Top 10 wettest days</div>', unsafe_allow_html=True)
        wet = d.nlargest(10, "rainfall_mm")[["date", "rainfall_mm", "temperature_c"]].copy()
        wet["date"] = wet.date.dt.date
        st.dataframe(wet, use_container_width=True, hide_index=True)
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
    st.plotly_chart(style_fig(fig, 380), use_container_width=True, config=PLOT_CFG)
    st.dataframe(monthly, use_container_width=True, hide_index=True, height=340)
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
    st.plotly_chart(style_fig(fig, 420), use_container_width=True, config=PLOT_CFG)
    atab = a[["date", "temperature_c", "rainfall_mm", "humidity_pct", "co2_ppm", "temp_z"]].copy()
    atab["date"] = atab.date.dt.date
    atab = atab.rename(columns={"temp_z": "z-score"}).round(2)
    st.dataframe(atab, use_container_width=True, hide_index=True)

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
        st.plotly_chart(style_fig(fig, 300), use_container_width=True, config=PLOT_CFG)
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
        st.plotly_chart(style_fig(fig, 360), use_container_width=True, config=PLOT_CFG)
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
        st.plotly_chart(style_fig(fig, 360), use_container_width=True, config=PLOT_CFG)
        st.metric(f"Warming rate — {one_station}", f"{per_year:+.3f} °C / year")
    footer()

# ================================================================ ALERTS CENTER
elif page == "Alerts Center":
    st.markdown('<div class="hero"><h1>Alerts Center</h1>'
                '<p>Threshold-based early warnings evaluated on every daily record. '
                'Thresholds are configuration, not code — they live in src/alerts.py.</p></div>',
                unsafe_allow_html=True)
    c = st.columns(4)
    kpi(c[0], "Heat threshold", f"{THRESHOLDS['temp_c']:.0f} °C", "daily temperature")
    kpi(c[1], "Flood-risk threshold", f"{THRESHOLDS['rainfall_mm']:.0f} mm", "rain in one day")
    kpi(c[2], "CO2 threshold", f"{THRESHOLDS['co2_ppm']:.0f} ppm", "daily mean concentration")
    kpi(c[3], "Alerts in view", f"{len(alerts):,}", f"of {len(alerts_all):,} total")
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
        st.plotly_chart(style_fig(fig, 340), use_container_width=True, config=PLOT_CFG)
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
        st.dataframe(reg, use_container_width=True, hide_index=True, height=380)
        st.download_button("Download alert register (CSV)", reg.to_csv(index=False),
                           "alert_register.csv", "text/csv")
    else:
        st.info("No alerts in the current filter view.")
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
    st.plotly_chart(style_fig(fig, 280), use_container_width=True, config=PLOT_CFG)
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
        ], columns=["column", "meaning"]), use_container_width=True, hide_index=True)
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
    st.dataframe(df_all.head(100), use_container_width=True, hide_index=True, height=300)
    footer()

# ================================================================ SUPPORT
elif page == "Support":
    st.markdown('<div class="hero"><h1>Feedback & Support</h1>'
                '<p>Report a data issue or request a feature. Tickets are stored with '
                'your username and reviewed by the Admin role.</p></div>',
                unsafe_allow_html=True)
    left, right = st.columns([1.4, 1], gap="large")
    with left:
        with st.form("support"):
            cat = st.selectbox("Category", ["Data issue", "Chart / dashboard", "Alert question",
                                            "Feature request", "Other"])
            msg = st.text_area("Describe your issue / feedback", height=140)
            sent = st.form_submit_button("Submit ticket", type="primary")
            if sent and msg.strip():
                with open(BASE / "data" / "support_tickets.txt", "a") as fh:
                    fh.write(f"{user} | {cat} | {msg.strip()}\n")
                st.success("Ticket saved. The admin team can see it under "
                           "Admin — Support Tickets.")
            elif sent:
                st.warning("Please write a message before submitting.")
    with right:
        st.markdown("""<div class="card"><b>Before you submit</b><br><br>
        • Data questions: check <b>Data & Quality</b> for lineage and cleaning rules.<br>
        • Alert questions: thresholds are listed at the top of the <b>Alerts Center</b>.<br>
        • Anomaly questions: the detector comparison in the <b>ML Lab</b> explains
          both methods and why the counts differ.</div>""", unsafe_allow_html=True)
    footer()

# ================================================================ ADMIN
else:
    st.markdown('<div class="hero"><h1>Admin — Support Tickets</h1>'
                '<p>All submitted feedback, in submission order. Visible to the Admin role only.</p></div>',
                unsafe_allow_html=True)
    f = BASE / "data" / "support_tickets.txt"
    lines = [ln.strip() for ln in f.read_text().splitlines() if ln.strip()] if f.exists() else []
    _c = st.columns(4)
    kpi(_c[0], "Tickets on file", f"{len(lines)}")
    if lines:
        rows = []
        for ln in lines:
            parts = [p.strip() for p in ln.split("|")]
            if len(parts) >= 3:
                rows.append({"user": parts[0], "category": parts[1],
                             "message": " | ".join(parts[2:])})
            else:
                rows.append({"user": ln.split(":")[0], "category": "—",
                             "message": ln.split(":", 1)[-1].strip()})
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True, height=380)
    else:
        st.markdown("""<div class="card"><b>No tickets yet.</b><br>
        When a user submits the Support form, their ticket appears here as a row
        with username, category and message. Try it: open <b>Support</b>, submit a
        test ticket, and return to this page.</div>""", unsafe_allow_html=True)
    footer()

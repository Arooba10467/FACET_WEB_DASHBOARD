import random, time
from html import escape
from datetime import datetime, timezone, timedelta
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import store
from ml_predictor import load_model, predict
from engine import compute_focus, zone_of, advice, W_CO2, W_TEMP, W_HUM

st.set_page_config(page_title="FACET", page_icon="🧭", layout="wide")
# fallback light theme if .streamlit/config.toml is missing from the deployment
for k, v in {"base": "light", "primaryColor": "#0D9488", "backgroundColor": "#F4F7F9",
             "secondaryBackgroundColor": "#FFFFFF", "textColor": "#14283F"}.items():
    st._config.set_option(f"theme.{k}", v)
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
html,body,[class*="st-"]:not([data-testid="stIconMaterial"]){font-family:Inter,sans-serif}
[data-testid="stSidebar"]{background:#14283F} [data-testid="stSidebar"] :is(p,label,h1,h2,span){color:#E6EEF5}
[data-testid="stVerticalBlockBorderWrapper"],[data-testid="stMetric"]{background:#fff;border-radius:12px}
[data-testid="stMetric"]{border:1px solid #E2E8EE;padding:14px}
[data-testid="stMetric"] *{color:#14283F !important}
[data-stale="true"],.element-container,.stElementContainer{opacity:1 !important;transition:none !important}
.st-key-page [role="radiogroup"] label{width:100%;padding:7px 10px;border-radius:8px}
.st-key-page [role="radiogroup"] label>div:first-child{display:none}
.st-key-page [role="radiogroup"] label:has(input:checked){background:#1F4254}
.st-key-page label:has(input:checked) p{color:#5EEAD4;font-weight:600}
.top{display:flex;justify-content:space-between;background:#fff;color:#14283F;border:1px solid #E2E8EE;border-radius:12px;padding:12px 18px}
.top b{padding:2px 12px;border-radius:20px;font-size:13px}
</style>""", unsafe_allow_html=True)

PKT = timezone(timedelta(hours=5))
PARAMS = {"co2": ("CO₂", "ppm", "#0D9488"), "temp": ("Temperature", "°C", "#4A7FC1"), "hum": ("Humidity", "% RH", "#8B6FB5")}
RANGES = {"15 minutes": 900, "1 hour": 3600, "6 hours": 21600, "24 hours": 86400, "All": 1e10}
PAGES = ["Overview", "Environmental analytics", "Focus score analysis", "Recommendations",
         "Environmental sessions", "Alerts", "Device health", "Settings", "About the project", "Machine learning"]
fmt = lambda t: datetime.fromtimestamp(t, PKT).strftime("%d %b %H:%M:%S")

st.sidebar.title("FACET")
if "goto" in st.session_state: st.session_state.page = st.session_state.pop("goto")
page = st.sidebar.radio("Workspace", PAGES, key="page")
mode = st.sidebar.radio("Data source", ["Simulated live feed", "MQTT hardware"])
src = "sim" if mode.startswith("Sim") else "mqtt"

def fill_gaps(window=3600):
    """Simulated mode only: fill periods in the last hour when no tab was recording."""
    now = time.time()
    r = store.rows("SELECT * FROM readings WHERE source='sim' AND ts>=:t ORDER BY ts", t=now - window - 86400)
    if not r: return
    new = []
    for a, b in zip(r, r[1:] + [{**r[-1], "ts": now}]):
        start, gap = max(a["ts"], now - window), b["ts"] - max(a["ts"], now - window)
        if b["ts"] - a["ts"] <= 10 or gap <= 8: continue
        n = int(gap // 8) + 1
        for i in range(1, n):
            ts = start + gap*i/n
            f = (ts - a["ts"]) / (b["ts"] - a["ts"])
            v = {k: a[k] + (b[k] - a[k])*f + random.gauss(0, sd) for k, sd in [("co2", 12), ("temp", .08), ("hum", .3)]}
            new.append({"ts": ts, "d": a["device_id"], **v, "sc": compute_focus(v["co2"], v["temp"], v["hum"])[0]})
    if new:
        with store.db.begin() as c:
            c.execute(store.text("INSERT INTO readings VALUES (:ts,'sim',:d,:co2,:temp,:hum,:sc)"), new)

def simulate():
    s = store.settings()
    last = store.rows("SELECT * FROM readings WHERE source='sim' ORDER BY ts DESC LIMIT 1")
    if last and time.time() - last[0]["ts"] < 1.9: return
    p = last[0] if last else {"co2": 600, "temp": 23, "hum": 50}
    # random walk with a gentle pull back to typical indoor values
    step = lambda v, mid, n, lo, hi: min(hi, max(lo, v + (mid - v)*0.01 + random.gauss(0, n)))
    store.add("sim", s["device_id"], step(p["co2"], 850, 25, 420, 1950),
              step(p["temp"], 24, .15, 17, 33), step(p["hum"], 52, .6, 22, 88))

def cut():  # charts advance in 10-second steps, so they are not redrawn on every reading
    return time.time() // 10 * 10

def history(seconds=1e10):
    d = pd.DataFrame(store.rows("SELECT * FROM readings WHERE source=:s AND ts>=:t ORDER BY ts",
                                s=src, t=cut() - seconds))
    if len(d): d["time"] = pd.to_datetime(d.ts, unit="s", utc=True).dt.tz_convert(PKT)
    return d

def chart(d, col, title, color, height=260, spark=False):
    d = d[d.ts < cut()]
    if d.empty: return st.caption("Chart starts in a few seconds.")
    step = max(1, len(d)//1500)
    d = d.iloc[::step]
    y = d[col].mask(d.ts.diff() > 10*step)  # break the line where nothing was recorded
    f = go.Figure(go.Scatter(x=d.time, y=y, line=dict(color=color, width=2)))
    f.update_layout(title=title, height=height, margin=dict(l=10, r=10, t=40, b=10),
                    paper_bgcolor="white", plot_bgcolor="white", font_color="#14283F", uirevision=col)
    f.update_yaxes(gridcolor="#E9EEF2", automargin=True)
    f.update_xaxes(automargin=True)
    if spark:
        f.update_layout(margin=dict(l=4, r=4, t=4, b=4))
        f.update_xaxes(visible=False); f.update_yaxes(visible=False)
    st.plotly_chart(f, use_container_width=True, theme=None, key=f"{page}-{col}",
                    config={"displayModeBar": False, "staticPlot": spark})

def gauge(score):
    zone, color = zone_of(score)
    st.markdown(f"""<div style="background:#fff;border-radius:12px;padding:14px">
<div style="width:180px;height:180px;margin:auto;border-radius:50%;display:flex;align-items:center;justify-content:center;background:conic-gradient({color} {score}%,#E3EFEC 0)">
<div style="width:146px;height:146px;border-radius:50%;background:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;color:#14283F">
<b style="font-size:44px;line-height:1">{int(score)}</b><span style="color:{color}">{zone}</span></div></div></div>""", unsafe_allow_html=True)

def overview(d, r):
    s = store.settings()
    a, *cols = st.columns([1.6, 1, 1, 1])
    with a: gauge(r["score"])
    ok = {"co2": r["co2"] <= s["co2_max"], "temp": s["temp_min"] <= r["temp"] <= s["temp_max"],
          "hum": s["hum_min"] <= r["hum"] <= s["hum_max"]}
    for col, (k, (name, unit, color)), comfort in zip(cols, PARAMS.items(), compute_focus(r["co2"], r["temp"], r["hum"])[1:]):
        with col:
            st.metric(f"{name} ({unit})", f"{r[k]:.1f}" if k == "temp" else f"{r[k]:.0f}")
            st.caption(("🟢 In target" if ok[k] else "🟠 Out of target") + f" · comfort {comfort:.0f}/100")
            chart(d[d.ts < cut()].tail(60), k, "", color, 90, spark=True)
    left, right = st.columns([2.2, 1])
    with left: chart(d[d.ts < cut()].tail(1800), "score", "Focus Score, recent readings", "#0D9488")
    with right.container(border=True):
        name, val, tip = advice(r)[0]
        st.subheader("Keep the good air flowing" if r["score"] >= 80 else f"Check {name}")
        st.write("Conditions are suitable. No action needed." if r["score"] >= 80 else tip)
        for label, target in [("All recommendations", "Recommendations"), ("Sessions", "Environmental sessions")]:
            if st.button(label): st.session_state.goto = target; st.rerun()
    st.subheader("Latest readings")
    st.dataframe(d.tail(8).iloc[::-1][["time", "device_id", "co2", "temp", "hum", "score"]].round(1), hide_index=True, use_container_width=True)

def analytics(d, r):
    d = history(RANGES[st.radio("Time range", list(RANGES), index=1, horizontal=True, key="range")])
    if d.empty: return st.info("No readings in this range.")
    for k, (name, unit, color) in PARAMS.items(): chart(d, k, f"{name} ({unit})", color)
    st.subheader("Time in each zone")
    share = d[d.ts < cut()].score.map(lambda x: zone_of(x)[0]).value_counts(normalize=True) * 100
    zones = ["Optimal", "Acceptable", "Degraded", "Poor"]
    bar = go.Figure(go.Bar(x=zones, y=[share.get(z, 0) for z in zones],
                           marker_color=["#0D9488", "#B8922E", "#C9702F", "#B23A3A"]))
    bar.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor="white",
                      plot_bgcolor="white", font_color="#14283F", yaxis_title="% of readings")
    st.plotly_chart(bar, use_container_width=True, theme=None)
    st.dataframe(d[["time", "co2", "temp", "hum", "score"]].tail(200).iloc[::-1].round(1), hide_index=True, use_container_width=True)

def analysis(d, r):
    a, b = st.columns([1, 2])
    with a: gauge(r["score"])
    scores = compute_focus(r["co2"], r["temp"], r["hum"])[1:]
    with b:
        st.table(pd.DataFrame([{"Parameter": p[0], "Comfort score": f"{v:.1f}", "Weight": f"{w:.0%}", "Contribution": f"{v*w:.1f}"}
                 for p, v, w in zip(PARAMS.values(), scores, (W_CO2, W_TEMP, W_HUM))]).set_index("Parameter"))
        st.code("Focus Score = 0.5×CO2_score + 0.3×Temperature_score + 0.2×Humidity_score")
        st.caption("Each reading is converted to 0–100 by straight-line interpolation between fixed points, then weighted. "
                   "Zones: Optimal ≥80, Acceptable ≥60, Degraded ≥35, otherwise Poor.")
    chart(d.tail(1800), "score", "Focus Score history", "#0D9488")
    st.subheader("What-if explorer")
    st.caption("Try any conditions. These values are not recorded.")
    x, y, z = st.columns(3)
    co2 = x.slider("CO₂ (ppm)", 400, 2000, 800, 10, key="w_co2")
    temp = y.slider("Temperature (°C)", 16.0, 60.0, 23.0, .5, key="w_temp")
    hum = z.slider("Humidity (%)", 20, 95, 50, key="w_hum")
    score = compute_focus(co2, temp, hum)[0]
    st.metric("What-if Focus Score", f"{score:.1f} · {zone_of(score)[0]}")
    xs = list(range(400, 2001, 20))
    f = go.Figure(go.Scatter(x=xs, y=[compute_focus(v, temp, hum)[0] for v in xs], line_color="#0D9488"))
    f.add_scatter(x=[co2], y=[score], mode="markers", marker=dict(size=12, color="#14283F"))
    f.update_layout(title="Score as CO₂ changes", height=260, showlegend=False, margin=dict(l=10, r=10, t=40, b=10),
                    paper_bgcolor="white", plot_bgcolor="white", font_color="#14283F")
    st.plotly_chart(f, use_container_width=True, theme=None, key="whatif")

def recommendations(d, r):
    if r["score"] >= 80: st.success("Conditions are in the Optimal zone. No action needed.")
    for i, (name, val, tip) in enumerate(advice(r)):
        with st.container(border=True):
            st.subheader(f"{name}: {val:.0f}/100" + (" (weakest)" if i == 0 else ""))
            st.write(tip if val < 100 else "Within the best range. Keep current conditions.")

def sessions(d, r):
    active = store.get(f"active_{src}")
    if active:
        st.info(f"Recording '{active['name']}' since {fmt(active['start'])}")
        rating = st.radio("How focused did you feel? (answer before ending)", [1, 2, 3, 4, 5], index=None, horizontal=True)
        if st.button("End session"):
            store.put(f"sessions_{src}", store.get(f"sessions_{src}", []) + [{**active, "end": time.time(), "rating": rating}])
            store.put(f"active_{src}", None); st.rerun()
    else:
        name = st.text_input("Session name", "Study session")
        if st.button("Start session", type="primary"):
            store.put(f"active_{src}", {"name": name, "start": time.time()}); st.rerun()
    everything = history()
    summary = []
    for q in store.get(f"sessions_{src}", []):
        x = everything[everything.ts.between(q["start"], q["end"])]
        if len(x): summary.append({"Session": q["name"], "Start": fmt(q["start"]), "Self-rating": q.get("rating"),
                                   **{f"Avg {k}": round(x[k].mean(), 1) for k in ("score", "co2", "temp", "hum")}})
    if summary:
        t = pd.DataFrame(summary)
        st.subheader("Score compared with self-rating")
        st.dataframe(t, hide_index=True, use_container_width=True)
        st.download_button("Export session summary (CSV)", t.to_csv(index=False), f"facet_{src}_summary.csv")
        rated = t.dropna(subset=["Self-rating"])
        if len(rated) >= 3: st.plotly_chart(
            go.Figure(go.Scatter(x=rated["Avg score"], y=rated["Self-rating"], mode="markers", marker=dict(size=11, color="#0D9488")),
                      layout=dict(height=260, xaxis_title="Average Focus Score", yaxis_title="Self-rating (1–5)")),
            use_container_width=True)
    for i, s in reversed(list(enumerate(store.get(f"sessions_{src}", [])))):
        x = everything[everything.ts.between(s["start"], s["end"])]
        if x.empty: continue
        with st.expander(f"{s['name']} · {fmt(s['start'])}"):
            for col, (k, n) in zip(st.columns(4), [("score","Focus Score"),("co2","CO₂ ppm"),("temp","Temp °C"),("hum","Humidity %")]):
                col.metric(f"Average {n}", f"{x[k].mean():.1f}")
            st.download_button("Export CSV", x.drop(columns="time").to_csv(index=False), f"session_{i+1}.csv", key=f"dl{i}")
    st.download_button("Export all readings (CSV)", everything.drop(columns="time").to_csv(index=False), f"facet_{src}.csv")

def acknowledge(ts=None, kind=None):
    if ts is None: store.run("UPDATE alerts SET ack=1 WHERE source=:s", s=src)
    else: store.run("UPDATE alerts SET ack=1 WHERE source=:s AND ts=:t AND kind=:k", s=src, t=ts, k=kind)
    st.toast("Alert acknowledged")

def alerts(d, r):
    a = store.rows("SELECT * FROM alerts WHERE source=:s ORDER BY ts DESC LIMIT 200", s=src)
    new = [x for x in a if not x["ack"]]
    x1, x2 = st.columns(2)
    x1.metric("Active conditions", sum(x["cleared"] is None for x in a))
    x2.metric("Not yet acknowledged", len(new))
    st.button("Acknowledge all", on_click=acknowledge, disabled=not new, key="ack_all")
    for x in new[:5]:
        left, right = st.columns([4, 1])
        state = "still active" if x["cleared"] is None else "now cleared"
        left.warning(f"{x['kind']} at {fmt(x['ts'])}, value {x['value']:.0f} ({state})")
        right.button("Acknowledge", on_click=acknowledge, args=(x["ts"], x["kind"]), key=f"ack{x['ts']}{x['kind']}")
    if not new: st.success("No alerts waiting for acknowledgement.")
    st.subheader("Alert history")
    st.dataframe([{"Time": fmt(x["ts"]), "Alert": x["kind"], "Value": round(x["value"], 1),
                   "Status": "Active" if x["cleared"] is None else f"Cleared {fmt(x['cleared'])}",
                   "Acknowledged": "Yes" if x["ack"] else "No"} for x in a], use_container_width=True)

def health(d, r):
    s, hb = store.settings(), store.get("heartbeat")
    age = time.time() - r["ts"] if r else None
    a, b, c = st.columns(3)
    if src == "sim":
        a.metric("Device", "Simulated"); b.metric("MQTT", "Not used")
    else:
        a.metric("Device", "Receiving" if age is not None and age <= s["stale_after"] else "Not receiving")
        live = hb and time.time() - hb["ts"] < 10
        b.metric("MQTT broker", ("Connected" if hb["connected"] else "Disconnected") if live else "Receiver not running")
    c.metric("Data age", f"{age:.0f} s" if age is not None else "No data")
    if r: st.json({"device_id": r["device_id"], "last_reading": fmt(r["ts"]), "co2": round(r["co2"]),
                   "temperature": round(r["temp"], 1), "humidity": round(r["hum"], 1)})
    st.metric("Readings in last 24 hours", len(d))

def settings_page():
    s = store.settings()
    with st.form("cfg"):
        st.caption("Thresholds control alerts and 'In target' labels only. The Focus Score formula is fixed.")
        n = {"co2_max": st.number_input("Maximum CO₂ (ppm)", 400, 5000, s["co2_max"]),
             "temp_min": st.number_input("Minimum temperature (°C)", 0.0, 60.0, s["temp_min"]),
             "temp_max": st.number_input("Maximum temperature (°C)", 0.0, 60.0, s["temp_max"]),
             "hum_min": st.number_input("Minimum humidity (%)", 0, 100, s["hum_min"]),
             "hum_max": st.number_input("Maximum humidity (%)", 0, 100, s["hum_max"]),
             "alerts_on": st.checkbox("Record alerts", s["alerts_on"]),
             "device_id": st.text_input("Device ID", s["device_id"]),
             "room": st.text_input("Room", s["room"]),
             "stale_after": st.number_input("Mark device offline after (seconds)", 4, 120, s["stale_after"])}
        if st.form_submit_button("Save settings"):
            if n["temp_min"] >= n["temp_max"] or n["hum_min"] >= n["hum_max"]: st.error("Each minimum must be below its maximum.")
            else:
                store.put("settings", n)
                if not n["alerts_on"]: store.run("UPDATE alerts SET cleared=:t WHERE cleared IS NULL", t=time.time())
                st.success("Settings saved")

def about(d, r):
    st.subheader("Problem and aim")
    st.write("Indoor air and comfort conditions are easy to overlook while studying. FACET monitors CO₂, temperature and "
             "humidity and summarises them as an environmental suitability score from 0 to 100.")
    st.subheader("Architecture")
    st.graphviz_chart('digraph{rankdir=LR;node[shape=box,style="rounded,filled",fillcolor="#E3F4F1"];'
        '"MH-Z19C + SHT30"->"Wemos D1 Mini"->"MQTT broker"->"Python receiver"->"Database"->"Streamlit dashboard"}')
    st.subheader("Current status and limitations")
    st.markdown("- Dashboard and Focus Score engine: working with simulated data.\n"
                "- Hardware integration: code written, not yet tested on the device.\n"
                "- Validation against user focus ratings: still to be done.\n"
                "- The score does not measure cognition and is not a clinical assessment.")

get_model = st.cache_resource(load_model)

def ml_page(d, r):
    model, rep = get_model()
    best = rep["best"]
    st.info("Predicts whether a room is occupied, from CO₂, temperature and humidity. It is separate from the Focus Score "
            "and says nothing about concentration or comfort.")
    label, p, outside = predict(model, rep, r["co2"], r["temp"], r["hum"])
    a, b, c = st.columns(3)
    a.metric("ML prediction", label)
    b.metric("Model estimate of 'occupied'", f"{p:.0%}")
    c.metric("Rule-based category", zone_of(r["score"])[0])
    st.caption(f"Model: {best}. Input: {'SIMULATED' if src == 'sim' else 'HARDWARE'} reading from {fmt(r['ts'])} "
               f"(CO₂ {r['co2']:.0f} ppm, {r['temp']:.1f} °C, {r['hum']:.0f}% RH).")
    if outside: st.warning(f"Outside the training range: {', '.join(outside)}. Do not rely on this prediction.")
    st.subheader("Evaluation on unseen time periods")
    table = [{"Model": n, "Cross-validation F1": round(v["cv_f1"], 3), "Test set": t,
              **{k.title(): round(x[k], 3) for k in ("accuracy", "precision", "recall", "f1")}}
             for n, v in rep["results"].items() for t, x in v["tests"].items()]
    table += [{"Model": "Baseline (always empty)", "Test set": t, **{k.title(): round(x[k], 3) for k in ("accuracy", "precision", "recall", "f1")}}
              for t, x in rep["baseline"].items()]
    st.dataframe(pd.DataFrame(table), hide_index=True, use_container_width=True)
    st.subheader(f"Confusion matrices: {best}")
    for col, (name, x) in zip(st.columns(2), rep["results"][best]["tests"].items()):
        f = go.Figure(go.Heatmap(z=x["confusion"], x=["Predicted empty", "Predicted occupied"], y=["Empty", "Occupied"],
                                 text=x["confusion"], texttemplate="%{text}", colorscale="Teal", showscale=False))
        f.update_layout(title=name, height=280, margin=dict(l=10, r=10, t=40, b=10), paper_bgcolor="white", font_color="#14283F")
        f.update_yaxes(autorange="reversed")
        col.plotly_chart(f, use_container_width=True, theme=None, key=f"cm{name}")
    st.subheader("Feature importance")
    f = go.Figure(go.Bar(x=list(rep["importance"]), y=list(rep["importance"].values()), marker_color="#0D9488"))
    f.update_layout(height=260, yaxis_title="Drop in F1 when shuffled", margin=dict(l=10, r=10, t=10, b=10),
                    paper_bgcolor="white", plot_bgcolor="white", font_color="#14283F")
    st.plotly_chart(f, use_container_width=True, theme=None, key="imp")
    st.caption("Data: UCI Occupancy Detection (Candanedo, CC BY 4.0), one office room, February 2015. Training ranges: "
               + ", ".join(f"{k} {lo:.0f}–{hi:.0f}" for k, (lo, hi) in rep["ranges"].items()) + ".")

VIEWS = dict(zip(PAGES, [overview, analytics, analysis, recommendations, sessions, alerts, health, None, about, ml_page]))

@st.fragment(run_every=2)
def feed():  # keeps simulation and recording running on every page
    if src == "sim":
        fill_gaps()
        simulate()

def body():
    s = store.settings()
    d = history(86400)
    r = d.iloc[-1].to_dict() if len(d) else None
    live = r is not None and time.time() - r["ts"] <= s["stale_after"]
    label, bg, fg = (("SIMULATED DATA", "#E3F4F1", "#0F766E") if src == "sim" else
                     ("LIVE HARDWARE", "#E3F6E8", "#166534") if live else ("NO LIVE HARDWARE DATA", "#FDE8E8", "#991B1B"))
    st.markdown(f'<div class="top"><span>{escape(s["room"])} · {fmt(time.time())}</span>'
                f'<b style="background:{bg};color:{fg}">{label}</b></div>', unsafe_allow_html=True)
    if src == "mqtt" and not live:
        st.info("Hardware mode is selected, but no sensor data is arriving. It needs the Wemos publishing to an MQTT broker "
                "and mqtt_receiver.py writing to the same database as this app. Choose 'Simulated live feed' for a demo.")
    if r is None and page != "Device health": return st.write("No readings in the last 24 hours." + (" Hardware mode needs mqtt_receiver.py running and writing to the same database." if src == "mqtt" else ""))
    VIEWS[page](d, r)

feed()
st.title(page)
if page == "About the project": about(None, None)
elif page == "Settings": settings_page()
elif page == "Environmental sessions": body()  # no auto-refresh, so typing is not interrupted
else: st.fragment(run_every=2)(body)()
st.caption("An environmental suitability indicator. It does not measure cognition or give clinical advice.")

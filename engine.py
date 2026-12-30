"""Focus Score engine: normalization and weights unchanged from the FYP-I proposal (7.1, 7.2)."""
def interp(x, pts):
    if x <= pts[0][0]: return pts[0][1]
    if x >= pts[-1][0]: return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1: return y0 + (x - x0) / (x1 - x0) * (y1 - y0)

def norm_co2(v):  return interp(v, [(400,100),(800,85),(1000,60),(1400,25),(2000,0)])
def norm_temp(v): return interp(v, [(16,40),(20,100),(24,100),(28,40),(32,10),(45,3),(60,0)])
def norm_hum(v):  return interp(v, [(20,40),(40,100),(60,100),(80,40),(95,10)])

W_CO2, W_TEMP, W_HUM = 0.5, 0.3, 0.2

def compute_focus(co2, temp, hum):
    c, t, h = norm_co2(co2), norm_temp(temp), norm_hum(hum)
    return W_CO2*c + W_TEMP*t + W_HUM*h, c, t, h

def zone_of(s):
    if s >= 80: return "Optimal", "#0D9488"
    if s >= 60: return "Acceptable", "#B8922E"
    if s >= 35: return "Degraded", "#C9702F"
    return "Poor", "#B23A3A"

def advice(r):
    """(parameter, score, text) tuples, weakest first."""
    _, c, t, h = compute_focus(r["co2"], r["temp"], r["hum"])
    items = [
        ("CO₂", c, "Open a window or door, or increase ventilation."),
        ("Temperature", t, "Warm the room or close cold draughts." if r["temp"] < 20 else "Use a fan or cooling and improve airflow."),
        ("Humidity", h, "Air is dry: consider a humidifier." if r["hum"] < 40 else "Use a dehumidifier or ventilate to lower humidity."),
    ]
    return sorted(items, key=lambda x: x[1])

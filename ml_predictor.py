"""Loads the saved model; retrains from data/ if the file cannot be loaded (e.g. version mismatch)."""
import joblib, pandas as pd, sklearn
from train_model import FEATURES, train

def load_model():
    try:
        b = joblib.load("trained_model.pkl")
        if b["report"]["sklearn"] == sklearn.__version__: return b["model"], b["report"]
    except Exception:
        pass
    return train()

def predict(model, report, co2, temp, hum):
    """Inputs: ppm, degrees C, %RH. Returns (label, probability of occupied, out-of-range features)."""
    values = {"CO2": co2, "Temperature": temp, "Humidity": hum}
    p = float(model.predict_proba(pd.DataFrame([values])[FEATURES])[0, 1])
    outside = [f for f, v in values.items() if not report["ranges"][f][0] <= v <= report["ranges"][f][1]]
    return ("Occupied" if p >= 0.5 else "Empty"), p, outside

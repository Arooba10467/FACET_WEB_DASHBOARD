"""Train occupancy models on the UCI Occupancy Detection data. Run: python train_model.py"""
import json
import joblib, pandas as pd, sklearn
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import GroupKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

FEATURES = ["CO2", "Temperature", "Humidity"]

def load(name):
    d = pd.read_csv(f"data/{name}.txt", parse_dates=["date"]).dropna().drop_duplicates("date")
    return d[d.CO2.between(300, 10000) & d.Temperature.between(-40, 85) & d.Humidity.between(0, 100)]

def models():
    return {"Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced")),
            "Decision Tree": DecisionTreeClassifier(max_depth=4, min_samples_leaf=50, class_weight="balanced", random_state=42),
            "Random Forest": RandomForestClassifier(n_estimators=100, max_depth=6, min_samples_leaf=50,
                                                    class_weight="balanced", random_state=42)}

def scores(y, p):
    return {"accuracy": accuracy_score(y, p), "precision": precision_score(y, p, zero_division=0),
            "recall": recall_score(y, p), "f1": f1_score(y, p), "confusion": confusion_matrix(y, p).tolist()}

def train():
    tr = load("datatraining")
    X, y = tr[FEATURES], tr.Occupancy
    tests = {"Test period 1 (2-4 Feb)": load("datatest"), "Test period 2 (11-18 Feb)": load("datatest2")}
    report = {"sklearn": sklearn.__version__, "train_rows": len(tr), "results": {},
              "ranges": {f: [float(X[f].min()), float(X[f].max())] for f in FEATURES}}
    fitted = {}
    for name, m in models().items():
        # whole days are held out together, so neighbouring minutes never straddle a fold
        cv = cross_val_score(m, X, y, groups=tr.date.dt.date.astype(str), cv=GroupKFold(5), scoring="f1")
        fitted[name] = m.fit(X, y)
        report["results"][name] = {"cv_f1": cv.mean(), "cv_std": cv.std(),
            "tests": {t: scores(d.Occupancy, m.predict(d[FEATURES])) for t, d in tests.items()}}
    report["baseline"] = {t: scores(d.Occupancy, DummyClassifier(strategy="most_frequent").fit(X, y).predict(d[FEATURES]))
                          for t, d in tests.items()}
    best = max(report["results"], key=lambda n: report["results"][n]["cv_f1"])  # test data is not used to choose
    report["best"] = best
    both = pd.concat(tests.values())
    imp = permutation_importance(fitted[best], both[FEATURES], both.Occupancy, scoring="f1", n_repeats=5, random_state=42)
    report["importance"] = dict(zip(FEATURES, imp.importances_mean.tolist()))
    return fitted[best], report

if __name__ == "__main__":
    model, report = train()
    joblib.dump({"model": model, "report": report}, "trained_model.pkl", compress=3)
    json.dump(report, open("evaluation_results.json", "w"), indent=2)
    print(json.dumps(report, indent=1))

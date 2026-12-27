import json
from pathlib import Path
import joblib
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

DATA_PATH = Path("data/indian_med_overdose.csv")
ARTIFACT_DIR = Path("ml/artifacts")


def main() -> None:
    df = pd.read_csv(DATA_PATH)

    if "dose_to_max_ratio" not in df.columns:
        df["dose_to_max_ratio"] = df["daily_dose_mg"] / df["ref_daily_max_mg"].replace(0, 1)
    if "mg_per_kg_24h" not in df.columns:
        df["mg_per_kg_24h"] = df["daily_dose_mg"] / df["weight_kg"].replace(0, 1)
    if "overdose_label" not in df.columns:
        df["overdose_label"] = (df["risk_level"].astype(str).str.upper() == "HIGH").astype(int)

    feature_cols = [
        "ingredient",
        "weight_kg",
        "dose_to_max_ratio",
        "mg_per_kg_24h",
        "duplicate_count",
        "organ_impairment",
        "sedative_overlap",
    ]
    X = df[feature_cols]
    y = df["overdose_label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    preprocessor = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), ["ingredient"]),
        ("num", StandardScaler(), [
            "weight_kg",
            "dose_to_max_ratio",
            "mg_per_kg_24h",
            "duplicate_count",
            "organ_impairment",
            "sedative_overlap",
        ]),
    ])

    candidates = {
        "logreg": LogisticRegression(max_iter=1000, class_weight="balanced"),
        "rf": RandomForestClassifier(n_estimators=200, random_state=42, class_weight="balanced"),
    }

    best_name = None
    best_model = None
    best_recall = -1.0
    report = {}

    for name, clf in candidates.items():
        pipe = Pipeline([("prep", preprocessor), ("clf", clf)])
        pipe.fit(X_train, y_train)
        probs = pipe.predict_proba(X_test)[:, 1]
        preds = (probs >= 0.5).astype(int)

        metrics = {
            "recall": round(float(recall_score(y_test, preds)), 4),
            "f1": round(float(f1_score(y_test, preds)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, probs)), 4),
        }
        report[name] = metrics
        if metrics["recall"] > best_recall:
            best_recall = metrics["recall"]
            best_name = name
            best_model = pipe

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(best_model, ARTIFACT_DIR / "model.joblib")
    report["selected"] = best_name
    (ARTIFACT_DIR / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

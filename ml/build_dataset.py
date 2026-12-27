from pathlib import Path
import numpy as np
import pandas as pd

OUT_PATH = Path("data/processed/regimen_training.csv")
CATALOG_PATH = Path("data/processed/drug_catalog.csv")


def build_default_catalog() -> pd.DataFrame:
    rows = [
        {"ingredient": "acetaminophen", "ref_daily_max_mg": 4000.0, "cns_depressant": 0, "hepatotoxic": 1},
        {"ingredient": "ibuprofen", "ref_daily_max_mg": 2400.0, "cns_depressant": 0, "hepatotoxic": 0},
        {"ingredient": "diphenhydramine", "ref_daily_max_mg": 300.0, "cns_depressant": 1, "hepatotoxic": 0},
        {"ingredient": "alprazolam", "ref_daily_max_mg": 4.0, "cns_depressant": 1, "hepatotoxic": 0},
    ]
    return pd.DataFrame(rows)


def main(n_rows: int = 2000, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    catalog = build_default_catalog()
    catalog.to_csv(CATALOG_PATH, index=False)

    ref_map = catalog.set_index("ingredient")["ref_daily_max_mg"].to_dict()
    cns_map = catalog.set_index("ingredient")["cns_depressant"].to_dict()
    hep_map = catalog.set_index("ingredient")["hepatotoxic"].to_dict()

    ingredients = rng.choice(catalog["ingredient"].tolist(), size=n_rows)
    weight_kg = rng.uniform(45.0, 105.0, size=n_rows)
    organ_impairment = rng.binomial(1, 0.15, size=n_rows)
    duplicate_count = rng.integers(1, 4, size=n_rows)
    sedative_overlap = rng.binomial(1, 0.20, size=n_rows)

    ref_max = np.array([ref_map[i] for i in ingredients])
    cns_flag = np.array([cns_map[i] for i in ingredients])
    hep_flag = np.array([hep_map[i] for i in ingredients])

    ratio_draw = rng.lognormal(mean=-0.35, sigma=0.55, size=n_rows)
    daily_dose_mg = np.round(ref_max * ratio_draw, 2)
    dose_to_max_ratio = daily_dose_mg / ref_max
    mg_per_kg_24h = daily_dose_mg / weight_kg

    risk_logit = (
        -2.2
        + 2.4 * np.clip(dose_to_max_ratio, 0, 3.0)
        + 0.9 * (duplicate_count - 1)
        + 1.1 * organ_impairment * hep_flag
        + 1.0 * sedative_overlap * cns_flag
    )
    prob = 1.0 / (1.0 + np.exp(-risk_logit))
    overdose_label = rng.binomial(1, np.clip(prob, 0.01, 0.99))

    df = pd.DataFrame({
        "ingredient": ingredients,
        "weight_kg": np.round(weight_kg, 1),
        "daily_dose_mg": daily_dose_mg,
        "ref_daily_max_mg": ref_max,
        "dose_to_max_ratio": np.round(dose_to_max_ratio, 4),
        "mg_per_kg_24h": np.round(mg_per_kg_24h, 4),
        "duplicate_count": duplicate_count,
        "organ_impairment": organ_impairment,
        "sedative_overlap": sedative_overlap,
        "overdose_label": overdose_label,
    })
    df.to_csv(OUT_PATH, index=False)
    print(f"Wrote {len(df)} rows to {OUT_PATH} (positives={overdose_label.sum()})")


if __name__ == "__main__":
    main()
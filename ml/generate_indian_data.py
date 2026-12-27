import os
import random
import pandas as pd

INDIAN_MEDS = [
    {"ingredient": "paracetamol", "brand_examples": "Dolo-650 / Crocin / Calpol", "ref_max_mg": 4000, "sedative": 0},
    {"ingredient": "ibuprofen", "brand_examples": "Brufen / Combiflam", "ref_max_mg": 2400, "sedative": 0},
    {"ingredient": "diclofenac", "brand_examples": "Voveran / Dynapar", "ref_max_mg": 150, "sedative": 0},
    {"ingredient": "aceclofenac", "brand_examples": "Zerodol / Hifenac", "ref_max_mg": 200, "sedative": 0},
    {"ingredient": "aspirin", "brand_examples": "Ecosprin / Disprin", "ref_max_mg": 4000, "sedative": 0},
    {"ingredient": "cetirizine", "brand_examples": "Cetzine / Okacet", "ref_max_mg": 10, "sedative": 1},
    {"ingredient": "diphenhydramine", "brand_examples": "Benadryl", "ref_max_mg": 300, "sedative": 1},
    {"ingredient": "alprazolam", "brand_examples": "Alprax / Restyl", "ref_max_mg": 4, "sedative": 1},
    {"ingredient": "tramadol", "brand_examples": "Ultracet / Tramazac", "ref_max_mg": 400, "sedative": 1},
    {"ingredient": "metformin", "brand_examples": "Glycomet / Glucophage", "ref_max_mg": 2550, "sedative": 0},
]

def build_dataset(rows=2500, out_csv="data/indian_med_overdose.csv"):
    random.seed(42)
    records = []

    for _ in range(rows):
        med = random.choice(INDIAN_MEDS)
        weight_kg = round(random.uniform(40, 105), 1)
        ref_max = med["ref_max_mg"]

        multiplier = random.choice([
            random.uniform(0.25, 0.85),
            random.uniform(0.86, 1.25),
            random.uniform(1.26, 2.4),
        ])
        daily_dose_mg = round(ref_max * multiplier, 1)
        duplicate_count = random.choices([1, 2, 3], weights=[0.6, 0.3, 0.1])[0]
        organ_impairment = random.choices([0, 1], weights=[0.75, 0.25])[0]
        sedative_overlap = 1 if (med["sedative"] == 1 and random.random() < 0.4) else 0

        ratio = daily_dose_mg / ref_max
        risk_score = ratio + (0.25 * (duplicate_count - 1)) + (0.35 * organ_impairment) + (0.3 * sedative_overlap)

        if risk_score >= 1.35 or ratio >= 1.5:
            risk_level = "HIGH"
        elif risk_score >= 0.95 or ratio >= 1.0:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"

        records.append({
            "ingredient": med["ingredient"],
            "brand_examples": med["brand_examples"],
            "weight_kg": weight_kg,
            "daily_dose_mg": daily_dose_mg,
            "ref_daily_max_mg": ref_max,
            "duplicate_count": duplicate_count,
            "organ_impairment": organ_impairment,
            "sedative_overlap": sedative_overlap,
            "risk_level": risk_level,
        })

    df = pd.DataFrame(records)
    df.to_csv(out_csv, index=False)
    print(f"Saved {len(df)} rows to {out_csv}")
    print(df["risk_level"].value_counts())

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    build_dataset()
import csv
import json
import re
from pathlib import Path

RAW_DIR = Path("data/raw_kaggle")
OUT_FILE = Path("data/indian_med_catalog.json")

NAME_COLS = ["name", "product_name", "medicine_name", "brand_name"]
COMP_COLS = [
    "short_composition1",
    "short_composition2",
    "salt_composition",
    "active_ingredient_1",
    "active_ingredient_2",
]


def clean_salt(text: str) -> str:
    text = re.sub(r"\([^)]*\)", "", text or "")
    return " ".join(text.strip().split()).lower()


def main() -> None:
    csv_files = list(RAW_DIR.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV found in {RAW_DIR.resolve()}")

    src = csv_files[0]
    catalog = {}

    with src.open("r", encoding="utf-8", errors="ignore", newline="") as f:
        reader = csv.DictReader(f)
        headers = {h.strip().lower(): h for h in (reader.fieldnames or [])}

        name_col = next((headers[c] for c in NAME_COLS if c in headers), None)
        comp_cols = [headers[c] for c in COMP_COLS if c in headers]
        if not name_col or not comp_cols:
            raise ValueError(f"Unrecognized columns: {list(headers.keys())}")

        for row in reader:
            brand = (row.get(name_col) or "").strip()
            if not brand:
                continue

            salts = []
            for col in comp_cols:
                val = clean_salt(row.get(col) or "")
                if val and val not in salts:
                    salts.append(val)

            key = brand.lower()
            if key not in catalog:
                catalog[key] = {
                    "brand_name": brand,
                    "compositions": salts,
                    "manufacturer": (row.get(headers.get("manufacturer_name", ""), "") or "").strip(),
                }

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(list(catalog.values()), ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(catalog)} medicines to {OUT_FILE}")


if __name__ == "__main__":
    main()

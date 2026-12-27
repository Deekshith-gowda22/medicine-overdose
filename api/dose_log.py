from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/log", tags=["dose-log"])

LOG_FILE = Path(__file__).resolve().parent.parent / "data" / "dose_logs.json"

DEFAULT_DAILY_MAX_MG = 4000.0
DEFAULT_MIN_INTERVAL_HRS = 4.0

SALT_LIMITS = {
    "paracetamol": {"max_24h_mg": 4000.0, "min_interval_hrs": 4.0},
    "acetaminophen": {"max_24h_mg": 4000.0, "min_interval_hrs": 4.0},
    "ibuprofen": {"max_24h_mg": 1200.0, "min_interval_hrs": 6.0},
    "aspirin": {"max_24h_mg": 4000.0, "min_interval_hrs": 4.0},
    "diclofenac": {"max_24h_mg": 150.0, "min_interval_hrs": 8.0},
    "cetirizine": {"max_24h_mg": 10.0, "min_interval_hrs": 24.0},
    "azithromycin": {"max_24h_mg": 500.0, "min_interval_hrs": 24.0},
}


class DoseLogRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    brand_name: str
    compositions: List[str] = Field(default_factory=list)
    strength_mg: float = Field(..., gt=0)
    tablets: float = Field(1.0, gt=0)
    taken_at: Optional[datetime] = None


def _load_db() -> dict:
    if not LOG_FILE.exists():
        return {}
    try:
        return json.loads(LOG_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _save_db(db: dict) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOG_FILE.write_text(json.dumps(db, indent=2), encoding="utf-8")


def _normalize_salt(raw: str) -> str:
    cleaned = re.sub(r"\(.*?\)", "", raw).strip().lower()
    cleaned = re.sub(r"\s+\d+(\.\d+)?\s*(mg|mcg|g|ml)\b", "", cleaned).strip()
    return cleaned or raw.strip().lower()


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def evaluate_user_log(entries: List[dict]) -> dict:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)

    recent = [e for e in entries if _parse_iso(e["taken_at"]) >= cutoff]
    salt_totals: dict[str, float] = defaultdict(float)
    salt_brands: dict[str, set[str]] = defaultdict(set)
    salt_times: dict[str, list[datetime]] = defaultdict(list)

    for entry in recent:
        dose_mg = float(entry["strength_mg"]) * float(entry["tablets"])
        dt = _parse_iso(entry["taken_at"])
        salts = entry.get("compositions") or [entry["brand_name"]]
        for s in salts:
            key = _normalize_salt(s)
            salt_totals[key] += dose_mg
            salt_brands[key].add(entry["brand_name"])
            salt_times[key].append(dt)

    warnings: List[dict] = []
    salt_summary: List[dict] = []
    overall = "SAFE"

    for salt, total_mg in salt_totals.items():
        limits = SALT_LIMITS.get(
            salt,
            {"max_24h_mg": DEFAULT_DAILY_MAX_MG, "min_interval_hrs": DEFAULT_MIN_INTERVAL_HRS},
        )
        max_mg = limits["max_24h_mg"]
        min_hrs = limits["min_interval_hrs"]
        brands = sorted(salt_brands[salt])
        times = sorted(salt_times[salt])

        status = "SAFE"
        if len(brands) >= 2:
            warnings.append({
                "type": "duplicate_salt",
                "severity": "HIGH RISK" if total_mg > max_mg else "CAUTION",
                "message": f"Duplicate salt '{salt}' found across: {', '.join(brands)}.",
            })
            status = "CAUTION"

        if total_mg > max_mg:
            warnings.append({
                "type": "daily_limit_exceeded",
                "severity": "HIGH RISK",
                "message": f"{salt.title()} total is {total_mg:.0f} mg in 24h (limit: {max_mg:.0f} mg).",
            })
            status = "HIGH RISK"
        elif total_mg >= 0.8 * max_mg and status == "SAFE":
            warnings.append({
                "type": "approaching_limit",
                "severity": "CAUTION",
                "message": f"{salt.title()} is at {total_mg:.0f} mg / {max_mg:.0f} mg (80%+ of 24h limit).",
            })
            status = "CAUTION"

        if len(times) >= 2:
            for prev_t, curr_t in zip(times, times[1:]):
                gap_hrs = (curr_t - prev_t).total_seconds() / 3600.0
                if gap_hrs < min_hrs:
                    warnings.append({
                        "type": "interval_too_short",
                        "severity": "CAUTION" if status != "HIGH RISK" else "HIGH RISK",
                        "message": f"Two '{salt}' doses were only {gap_hrs:.1f} hrs apart (recommended: {min_hrs:.0f}+ hrs).",
                    })
                    if status == "SAFE":
                        status = "CAUTION"

        if status == "HIGH RISK":
            overall = "HIGH RISK"
        elif status == "CAUTION" and overall == "SAFE":
            overall = "CAUTION"

        salt_summary.append({
            "salt": salt,
            "total_24h_mg": round(total_mg, 1),
            "limit_24h_mg": max_mg,
            "brands": brands,
            "status": status,
        })

    return {
        "overall_risk": overall,
        "salt_summary": salt_summary,
        "warnings": warnings,
        "recent_doses": sorted(recent, key=lambda x: x["taken_at"], reverse=True),
    }


@router.post("/add")
def add_dose(req: DoseLogRequest):
    db = _load_db()
    user_key = req.user_id.strip().lower()
    taken_at = req.taken_at or datetime.now(timezone.utc)
    if taken_at.tzinfo is None:
        taken_at = taken_at.replace(tzinfo=timezone.utc)

    entry = {
        "id": int(datetime.now(timezone.utc).timestamp() * 1000),
        "brand_name": req.brand_name,
        "compositions": req.compositions,
        "strength_mg": req.strength_mg,
        "tablets": req.tablets,
        "taken_at": taken_at.isoformat(),
    }

    db.setdefault(user_key, []).append(entry)
    _save_db(db)

    return {"logged": entry, "evaluation": evaluate_user_log(db[user_key])}


@router.get("/{user_id}")
def get_user_log(user_id: str):
    db = _load_db()
    user_key = user_id.strip().lower()
    return evaluate_user_log(db.get(user_key, []))


@router.delete("/{user_id}/{entry_id}")
def delete_dose(user_id: str, entry_id: int):
    db = _load_db()
    user_key = user_id.strip().lower()
    entries = db.get(user_key, [])
    updated = [e for e in entries if e.get("id") != entry_id]
    if len(updated) == len(entries):
        raise HTTPException(status_code=404, detail="Dose entry not found")
    db[user_key] = updated
    _save_db(db)
    return evaluate_user_log(updated)

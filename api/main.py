import os
import uuid
import joblib
import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from api.db import get_conn, init_db
from api.schemas import AckRequest, PredictRequest, PredictResponse
from notifier.email_audit import send_audit_email
from notifier.mobile_alert import send_mobile_alert

load_dotenv()
from datetime import datetime
from pydantic import BaseModel
from api.step2_models import MedicineClinicalMeta

class DoseEntry(MedicineClinicalMeta):
    brand_name: str
    compositions: list[str] = []
    strength_mg: float
    tablets: float = 1.0
    taken_at: datetime

class StackEvaluationRequest(BaseModel):
    doses: list[DoseEntry]

DB_PATH = os.getenv("DB_PATH", "data/processed/alerts.db")
MODEL_PATH = os.getenv("MODEL_PATH", "ml/artifacts/model.joblib")

app = FastAPI(title="Medicine Overdose Alert API")
from api.dose_log import router as dose_log_router
app.include_router(dose_log_router)
@app.get("/")
def home() -> FileResponse:
    return FileResponse("ui/index.html")
model = None


@app.on_event("startup")
def startup() -> None:
    global model
    init_db(DB_PATH)
    if os.path.exists(MODEL_PATH):
        model = joblib.load(MODEL_PATH)


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest) -> PredictResponse:
    effective_weight_kg = (
        req.patient_weight_kg if req.patient_weight_kg is not None else req.weight_kg
    )
    effective_organ_impairment = (
        bool(req.organ_impairment) or req.hepatic_flag or req.renal_flag
    )
    ratio = req.daily_dose_mg / req.ref_daily_max_mg
    mg_per_kg = req.daily_dose_mg / effective_weight_kg

    row = pd.DataFrame([{
        "ingredient": req.ingredient.lower(),
        "weight_kg": effective_weight_kg,
        "dose_to_max_ratio": ratio,
        "mg_per_kg_24h": mg_per_kg,
        "duplicate_count": req.duplicate_count,
        "organ_impairment": int(effective_organ_impairment),
        "sedative_overlap": req.sedative_overlap,
    }])

    ml_score = float(model.predict_proba(row)[0, 1]) if model is not None else min(ratio / 2.0, 1.0)
    rule_override = ratio >= 1.5 or (req.organ_impairment == 1 and ratio >= 1.0)
    if effective_organ_impairment and ratio >= 0.75:
        rule_override = True
    if req.ingestion_pattern == "STAGGERED" and ratio >= 0.90:
        rule_override = True
    risk_score = max(ml_score, 0.95) if rule_override else ml_score

    if risk_score >= 0.75:
        risk_level = "HIGH"
    elif risk_score >= 0.40:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    alert_id = str(uuid.uuid4())
    ack_token = uuid.uuid4().hex[:16]
    status = "PENDING"

    if risk_level in {"MEDIUM", "HIGH"}:
        mobile_ok = send_mobile_alert(req.mobile_target, alert_id, risk_level, ack_token)
        smtp_ok = send_audit_email(req.recipient_email, alert_id, risk_level, ack_token)
        status = "SERVER_ACCEPTED" if (mobile_ok or smtp_ok) else "DISPATCH_FAILED"
    else:
        smtp_ok = False

    with get_conn(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO alerts (
                alert_id, recipient_email, mobile_target, risk_score,
                risk_level, status, ack_token, smtp_accepted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                alert_id, req.recipient_email, req.mobile_target,
                round(risk_score, 4), risk_level, status, ack_token, int(bool(smtp_ok)),
            ),
        )

    ocr_conf = getattr(req, "ocr_confidence", None)
    ocr_override = bool(getattr(req, "user_verified_override", False))
    requires_confirmation = bool(
        ocr_conf is not None and ocr_conf < 0.75 and not ocr_override
    )

    return PredictResponse(
        alert_id=alert_id,
        risk_score=round(risk_score, 4),
        risk_level=risk_level,
        rule_override=rule_override,
        status=status,
        ack_token=ack_token,
        requires_confirmation=requires_confirmation,
    )


@app.post("/ack")
def acknowledge(req: AckRequest) -> dict:
    with get_conn(DB_PATH) as conn:
        cur = conn.execute(
            "SELECT ack_token, status FROM alerts WHERE alert_id = ?",
            (req.alert_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert not found")
        if row["ack_token"] != req.ack_token:
            raise HTTPException(status_code=403, detail="Invalid ack token")

        conn.execute(
            """
            UPDATE alerts
            SET status = 'ACKNOWLEDGED', acknowledged_at = CURRENT_TIMESTAMP
            WHERE alert_id = ?
            """,
            (req.alert_id,),
        )
    return {"alert_id": req.alert_id, "status": "ACKNOWLEDGED"}


@app.get("/alerts/{alert_id}")
def get_alert(alert_id: str) -> dict:
    with get_conn(DB_PATH) as conn:
        row = conn.execute("SELECT * FROM alerts WHERE alert_id = ?", (alert_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert not found")
        return dict(row)

import json
from pathlib import Path
from fastapi import Query

CATALOG_PATH = Path("data/indian_med_catalog.json")


def load_catalog() -> list[dict]:
    if not CATALOG_PATH.exists():
        return []
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


MED_CATALOG: list[dict] = load_catalog()
BRAND_INDEX: dict[str, dict] = {
    item["brand_name"].lower(): item for item in MED_CATALOG
}


def _match_rank(item: dict, term: str) -> tuple[int, str] | None:
    brand = item["brand_name"].lower()
    salts = item.get("compositions", [])
    if brand.startswith(term):
        return (0, brand)
    if term in brand:
        return (1, brand)
    if any(term in salt for salt in salts):
        return (2, brand)
    return None


@app.get("/medicines/search")
def search_medicines(q: str = Query(..., min_length=2), limit: int = 15):
    term = q.strip().lower()
    ranked = []
    for item in MED_CATALOG:
        rank = _match_rank(item, term)
        if rank is not None:
            ranked.append((rank, item))
    ranked.sort(key=lambda pair: pair[0])
    return {
        "count": len(ranked),
        "results": [item for _, item in ranked[:limit]],
    }


@app.get("/medicines/lookup")
def lookup_medicine(brand_name: str):
    item = BRAND_INDEX.get(brand_name.strip().lower())
    if not item:
        return {"found": False, "brand_name": brand_name, "compositions": []}
    return {"found": True, **item}


from pathlib import Path
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent.parent

@app.get("/manifest.json", include_in_schema=False)
def pwa_manifest():
    return FileResponse(BASE_DIR / "ui" / "manifest.json", media_type="application/manifest+json")

@app.get("/sw.js", include_in_schema=False)
def pwa_service_worker():
    return FileResponse(BASE_DIR / "ui" / "sw.js", media_type="application/javascript")

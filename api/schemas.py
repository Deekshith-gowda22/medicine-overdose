from pydantic import BaseModel, Field
from api.step2_models import PatientContextMeta


class PredictRequest(PatientContextMeta, BaseModel):
    recipient_email: str
    mobile_target: str
    ingredient: str = Field(..., examples=["acetaminophen"])
    weight_kg: float = Field(..., gt=0)
    daily_dose_mg: float = Field(..., gt=0)
    ref_daily_max_mg: float = Field(..., gt=0)
    duplicate_count: int = Field(1, ge=1)
    organ_impairment: int = Field(0, ge=0, le=1)
    sedative_overlap: int = Field(0, ge=0, le=1)


class PredictResponse(BaseModel):
    alert_id: str
    risk_score: float
    risk_level: str
    rule_override: bool
    status: str
    ack_token: str
    requires_confirmation: bool = False


class AckRequest(BaseModel):
    alert_id: str
    ack_token: str
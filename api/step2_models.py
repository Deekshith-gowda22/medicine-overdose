from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

ReleaseProfile = Literal["IR", "SR", "ER", "XR", "DISPERSIBLE", "SYRUP"]
IngestionPattern = Literal["SINGLE_BOLUS", "STAGGERED", "UNKNOWN"]


class MedicineClinicalMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    release_profile: ReleaseProfile = "IR"
    co_ingredients: list[str] = Field(default_factory=list)
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    user_verified_override: bool = False

    @model_validator(mode="after")
    def normalize_co_ingredients(self) -> "MedicineClinicalMeta":
        cleaned: list[str] = []
        seen: set[str] = set()
        for item in self.co_ingredients:
            normalized = item.strip().lower()
            if normalized and normalized not in seen:
                seen.add(normalized)
                cleaned.append(normalized)
        self.co_ingredients = cleaned
        return self

    @property
    def requires_confirmation(self) -> bool:
        return (
            self.ocr_confidence is not None
            and self.ocr_confidence < 0.75
            and not self.user_verified_override
        )


class PatientContextMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ingestion_pattern: IngestionPattern = "UNKNOWN"
    hepatic_flag: bool = False
    renal_flag: bool = False
    patient_weight_kg: float | None = Field(default=None, gt=0, le=350)

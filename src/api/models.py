"""
Pydantic data models for patient data ingestion.

PHI fields are annotated and handled with field-level masking
to support HIPAA compliance requirements.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class Gender(str, Enum):
    MALE = "M"
    FEMALE = "F"
    OTHER = "O"
    UNKNOWN = "U"


class BloodType(str, Enum):
    A_POS = "A+"
    A_NEG = "A-"
    B_POS = "B+"
    B_NEG = "B-"
    AB_POS = "AB+"
    AB_NEG = "AB-"
    O_POS = "O+"
    O_NEG = "O-"
    UNKNOWN = "UNKNOWN"


class InsurancePlan(str, Enum):
    MEDICARE = "MEDICARE"
    MEDICAID = "MEDICAID"
    COMMERCIAL = "COMMERCIAL"
    SELF_PAY = "SELF_PAY"
    OTHER = "OTHER"


# ---------------------------------------------------------------------------
# PHI field marker — used by masking utilities
# ---------------------------------------------------------------------------

PHI_FIELDS: set[str] = {
    "first_name",
    "last_name",
    "date_of_birth",
    "ssn_last4",
    "phone",
    "email",
    "address",
    "mrn",
}


# ---------------------------------------------------------------------------
# Core models
# ---------------------------------------------------------------------------

class PatientDemographics(BaseModel):
    """Direct identifiers — all fields are PHI."""

    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    date_of_birth: date
    gender: Gender
    ssn_last4: Optional[str] = Field(None, pattern=r"^\d{4}$")
    phone: Optional[str] = Field(None, pattern=r"^\+?1?\d{10,15}$")
    email: Optional[str] = Field(None, max_length=254)
    address: Optional[str] = Field(None, max_length=500)

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        pattern = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"
        if not re.match(pattern, v):
            raise ValueError("Invalid email format")
        return v.lower()

    @field_validator("date_of_birth")
    @classmethod
    def dob_not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("Date of birth cannot be in the future")
        return v


class VitalSigns(BaseModel):
    """Clinical measurements with validated physiological ranges."""

    # Temperature in Celsius
    temperature_c: Optional[float] = Field(None, ge=30.0, le=45.0)
    # Heart rate in bpm
    heart_rate_bpm: Optional[int] = Field(None, ge=20, le=300)
    # Systolic blood pressure mmHg
    systolic_bp: Optional[int] = Field(None, ge=50, le=300)
    # Diastolic blood pressure mmHg
    diastolic_bp: Optional[int] = Field(None, ge=20, le=200)
    # Oxygen saturation %
    spo2_pct: Optional[float] = Field(None, ge=50.0, le=100.0)
    # Respiratory rate breaths/min
    respiratory_rate: Optional[int] = Field(None, ge=4, le=60)
    # Weight in kg
    weight_kg: Optional[float] = Field(None, ge=0.5, le=700.0)
    # Height in cm
    height_cm: Optional[float] = Field(None, ge=20.0, le=280.0)

    @model_validator(mode="after")
    def bp_systolic_gt_diastolic(self) -> "VitalSigns":
        if self.systolic_bp is not None and self.diastolic_bp is not None:
            if self.systolic_bp <= self.diastolic_bp:
                raise ValueError(
                    "Systolic BP must be greater than diastolic BP"
                )
        return self

    @property
    def bmi(self) -> Optional[float]:
        if self.weight_kg and self.height_cm:
            height_m = self.height_cm / 100
            return round(self.weight_kg / (height_m ** 2), 1)
        return None


class InsuranceInfo(BaseModel):
    plan_type: InsurancePlan
    member_id: Optional[str] = Field(None, max_length=50)
    group_number: Optional[str] = Field(None, max_length=50)
    payer_name: Optional[str] = Field(None, max_length=200)


class PatientRecord(BaseModel):
    """
    Top-level patient record submitted to the ingestion API.

    mrn (Medical Record Number) is the primary business key.
    patient_id is the internal UUID assigned on creation.
    """

    patient_id: UUID = Field(default_factory=uuid4)
    mrn: str = Field(..., min_length=4, max_length=20, pattern=r"^[A-Z0-9\-]+$")
    facility_id: str = Field(..., min_length=1, max_length=20)
    demographics: PatientDemographics
    vitals: Optional[VitalSigns] = None
    insurance: Optional[InsuranceInfo] = None
    blood_type: Optional[BloodType] = None
    ingested_at: datetime = Field(default_factory=datetime.utcnow)
    source_system: str = Field(..., max_length=50)

    @field_validator("mrn")
    @classmethod
    def mrn_uppercase(cls, v: str) -> str:
        return v.upper()


class PatientIngestionRequest(BaseModel):
    """Wrapper for batch ingestion — supports 1..500 records per call."""

    records: list[PatientRecord] = Field(..., min_length=1, max_length=500)
    batch_id: UUID = Field(default_factory=uuid4)
    submitted_by: str = Field(..., max_length=100)
    submitted_at: datetime = Field(default_factory=datetime.utcnow)


class PatientIngestionResponse(BaseModel):
    batch_id: UUID
    accepted: int
    rejected: int
    errors: list[dict] = Field(default_factory=list)
    processing_time_ms: float


class MaskedPatientRecord(BaseModel):
    """
    De-identified view of a patient record.
    PHI fields are replaced with masked tokens for logging/audit purposes.
    """

    patient_id: UUID
    mrn: str           # masked: last 4 chars only
    facility_id: str
    blood_type: Optional[BloodType]
    ingested_at: datetime
    source_system: str
    has_vitals: bool
    has_insurance: bool

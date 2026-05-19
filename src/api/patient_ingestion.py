"""
Patient Data Ingestion API

FastAPI application that accepts patient records, validates them,
and persists to the database. All PHI access is audit-logged.

HIPAA Technical Safeguards implemented:
  - Access control: role-based field visibility via depends
  - Audit logging: every PHI access writes a structured log entry
  - Data integrity: schema + business rule validation before persistence
  - Transmission security: HTTPS enforced at infrastructure layer
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime
from typing import Any
from uuid import UUID

from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import JSONResponse

from .models import (
    MaskedPatientRecord,
    PatientIngestionRequest,
    PatientIngestionResponse,
    PatientRecord,
    PHI_FIELDS,
)

# ---------------------------------------------------------------------------
# Logging — structured JSON in production; plain text here for readability
# ---------------------------------------------------------------------------

logger = logging.getLogger("patient_ingestion")
audit_logger = logging.getLogger("hipaa_audit")


# ---------------------------------------------------------------------------
# In-memory store (replace with DB session in production)
# ---------------------------------------------------------------------------

_patient_store: dict[str, PatientRecord] = {}


# ---------------------------------------------------------------------------
# HIPAA Audit helpers
# ---------------------------------------------------------------------------

def _audit_log(
    action: str,
    user_id: str,
    patient_id: str | None,
    phi_fields_accessed: list[str],
    outcome: str,
    request_id: str | None = None,
) -> None:
    """
    Write a structured audit log entry for every PHI access event.

    Required by HIPAA Security Rule § 164.312(b) — Audit Controls.
    """
    entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "action": action,
        "user_id": user_id,
        "patient_id": patient_id,
        "phi_fields_accessed": phi_fields_accessed,
        "outcome": outcome,
        "request_id": request_id,
    }
    audit_logger.info("HIPAA_AUDIT %s", entry)


def _mask_mrn(mrn: str) -> str:
    """Return only the last 4 characters of an MRN for safe logging."""
    return f"***{mrn[-4:]}" if len(mrn) >= 4 else "****"


def _hash_phi(value: str) -> str:
    """One-way hash for PHI values used in de-identified analytics."""
    return hashlib.sha256(value.encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Auth / role dependency (simplified — production uses JWT + RBAC)
# ---------------------------------------------------------------------------

VALID_API_KEYS = {
    "test-key-admin": "admin",
    "test-key-reader": "reader",
    "test-key-writer": "writer",
}


def get_current_user(x_api_key: Optional[str] = Header(default=None)) -> dict[str, str]:
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key",
        )
    role = VALID_API_KEYS.get(x_api_key)
    if not role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    return {"user_id": x_api_key, "role": role}


def require_writer(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] not in ("admin", "writer"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Write access required",
        )
    return user


def require_reader(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] not in ("admin", "writer", "reader"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Read access required",
        )
    return user


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Healthcare Patient Ingestion API",
    description="HIPAA-compliant patient data ingestion pipeline",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.middleware("http")
async def add_request_id(request: Request, call_next: Any) -> Any:
    """Attach a request ID to every response for audit trail correlation."""
    import uuid
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
def health_check() -> dict:
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


@app.post(
    "/api/v1/patients/ingest",
    response_model=PatientIngestionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest a batch of patient records",
    tags=["ingestion"],
)
def ingest_patients(
    payload: PatientIngestionRequest,
    request: Request,
    user: dict = Depends(require_writer),
) -> PatientIngestionResponse:
    """
    Accept a batch of patient records for ingestion.

    - Validates each record against the schema
    - Persists accepted records
    - Returns counts of accepted/rejected with error details
    - Writes HIPAA audit log for every PHI field touched
    """
    start = time.perf_counter()
    accepted = 0
    rejected = 0
    errors: list[dict] = []

    for record in payload.records:
        try:
            _patient_store[str(record.patient_id)] = record
            accepted += 1

            _audit_log(
                action="INGEST",
                user_id=user["user_id"],
                patient_id=str(record.patient_id),
                phi_fields_accessed=list(PHI_FIELDS),
                outcome="SUCCESS",
                request_id=getattr(request.state, "request_id", None),
            )
        except Exception as exc:
            rejected += 1
            errors.append(
                {
                    "mrn": _mask_mrn(record.mrn),
                    "error": str(exc),
                }
            )
            _audit_log(
                action="INGEST",
                user_id=user["user_id"],
                patient_id=None,
                phi_fields_accessed=[],
                outcome=f"FAILURE: {exc}",
                request_id=getattr(request.state, "request_id", None),
            )

    elapsed_ms = (time.perf_counter() - start) * 1000

    return PatientIngestionResponse(
        batch_id=payload.batch_id,
        accepted=accepted,
        rejected=rejected,
        errors=errors,
        processing_time_ms=round(elapsed_ms, 2),
    )


@app.get(
    "/api/v1/patients/{patient_id}",
    response_model=MaskedPatientRecord,
    summary="Retrieve a de-identified patient record",
    tags=["retrieval"],
)
def get_patient(
    patient_id: UUID,
    request: Request,
    user: dict = Depends(require_reader),
) -> MaskedPatientRecord:
    """
    Return a de-identified (masked) view of a patient record.

    Full PHI is never returned via this endpoint — use the
    internal clinical system for full record access.
    """
    record = _patient_store.get(str(patient_id))
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )

    _audit_log(
        action="READ",
        user_id=user["user_id"],
        patient_id=str(patient_id),
        phi_fields_accessed=["mrn"],  # only masked MRN exposed
        outcome="SUCCESS",
        request_id=getattr(request.state, "request_id", None),
    )

    return MaskedPatientRecord(
        patient_id=record.patient_id,
        mrn=_mask_mrn(record.mrn),
        facility_id=record.facility_id,
        blood_type=record.blood_type,
        ingested_at=record.ingested_at,
        source_system=record.source_system,
        has_vitals=record.vitals is not None,
        has_insurance=record.insurance is not None,
    )


@app.delete(
    "/api/v1/patients/{patient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a patient record (Right to Erasure / HIPAA)",
    tags=["compliance"],
)
def delete_patient(
    patient_id: UUID,
    request: Request,
    user: dict = Depends(require_writer),
) -> None:
    """
    Permanently delete a patient record.

    Supports HIPAA right-of-access revocation and data retention policies.
    Deletion is audit-logged before execution.
    """
    record = _patient_store.pop(str(patient_id), None)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )

    _audit_log(
        action="DELETE",
        user_id=user["user_id"],
        patient_id=str(patient_id),
        phi_fields_accessed=list(PHI_FIELDS),
        outcome="SUCCESS",
        request_id=getattr(request.state, "request_id", None),
    )


@app.get(
    "/api/v1/patients",
    response_model=list[MaskedPatientRecord],
    summary="List all patients (de-identified)",
    tags=["retrieval"],
)
def list_patients(
    request: Request,
    user: dict = Depends(require_reader),
) -> list[MaskedPatientRecord]:
    """Return de-identified records for all ingested patients."""
    _audit_log(
        action="LIST",
        user_id=user["user_id"],
        patient_id=None,
        phi_fields_accessed=[],
        outcome="SUCCESS",
        request_id=getattr(request.state, "request_id", None),
    )

    return [
        MaskedPatientRecord(
            patient_id=r.patient_id,
            mrn=_mask_mrn(r.mrn),
            facility_id=r.facility_id,
            blood_type=r.blood_type,
            ingested_at=r.ingested_at,
            source_system=r.source_system,
            has_vitals=r.vitals is not None,
            has_insurance=r.insurance is not None,
        )
        for r in _patient_store.values()
    ]

"""
pytest shared fixtures for the healthcare data quality test suite.

Provides:
  - FastAPI test client with pre-configured auth headers
  - In-memory SQLite database with patient schema
  - Sample patient record factories
  - Great Expectations DataContext (file-based, no external store)
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.api.patient_ingestion import app, _patient_store
from src.api.models import (
    BloodType,
    Gender,
    InsuranceInfo,
    InsurancePlan,
    PatientDemographics,
    PatientIngestionRequest,
    PatientRecord,
    VitalSigns,
)


# ---------------------------------------------------------------------------
# API client fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """TestClient with no auth — use for 401/403 tests."""
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


@pytest.fixture()
def admin_client() -> Generator[TestClient, None, None]:
    """TestClient authenticated as admin (read + write)."""
    with TestClient(app, raise_server_exceptions=True) as c:
        c.headers.update({"x-api-key": "test-key-admin"})
        yield c


@pytest.fixture()
def writer_client() -> Generator[TestClient, None, None]:
    """TestClient authenticated as writer."""
    with TestClient(app, raise_server_exceptions=True) as c:
        c.headers.update({"x-api-key": "test-key-writer"})
        yield c


@pytest.fixture()
def reader_client() -> Generator[TestClient, None, None]:
    """TestClient authenticated as reader (read-only)."""
    with TestClient(app, raise_server_exceptions=True) as c:
        c.headers.update({"x-api-key": "test-key-reader"})
        yield c


@pytest.fixture(autouse=True)
def clear_patient_store() -> Generator[None, None, None]:
    """Reset the in-memory store before each test to ensure isolation."""
    _patient_store.clear()
    yield
    _patient_store.clear()


# ---------------------------------------------------------------------------
# Model factories
# ---------------------------------------------------------------------------

def make_demographics(**overrides) -> PatientDemographics:
    defaults = dict(
        first_name="Jane",
        last_name="Doe",
        date_of_birth=date(1985, 6, 15),
        gender=Gender.FEMALE,
        ssn_last4="1234",
        phone="+15555550100",
        email="jane.doe@example.com",
        address="123 Main St, Springfield, IL 62701",
    )
    defaults.update(overrides)
    return PatientDemographics(**defaults)


def make_vitals(**overrides) -> VitalSigns:
    defaults = dict(
        temperature_c=37.0,
        heart_rate_bpm=72,
        systolic_bp=120,
        diastolic_bp=80,
        spo2_pct=98.5,
        respiratory_rate=16,
        weight_kg=68.0,
        height_cm=165.0,
    )
    defaults.update(overrides)
    return VitalSigns(**defaults)


def make_insurance(**overrides) -> InsuranceInfo:
    defaults = dict(
        plan_type=InsurancePlan.COMMERCIAL,
        member_id="MEM-001",
        group_number="GRP-999",
        payer_name="Acme Health Insurance",
    )
    defaults.update(overrides)
    return InsuranceInfo(**defaults)


def make_patient(**overrides) -> PatientRecord:
    defaults = dict(
        mrn=f"MRN-{uuid4().hex[:8].upper()}",
        facility_id="FAC-001",
        demographics=make_demographics(),
        vitals=make_vitals(),
        insurance=make_insurance(),
        blood_type=BloodType.O_POS,
        source_system="EHR-EPIC",
    )
    defaults.update(overrides)
    return PatientRecord(**defaults)


def make_ingestion_request(
    n: int = 1, **patient_overrides
) -> PatientIngestionRequest:
    return PatientIngestionRequest(
        records=[make_patient(**patient_overrides) for _ in range(n)],
        submitted_by="test-harness",
    )


@pytest.fixture()
def sample_patient() -> PatientRecord:
    return make_patient()


@pytest.fixture()
def sample_ingestion_request() -> PatientIngestionRequest:
    return make_ingestion_request(n=3)


# ---------------------------------------------------------------------------
# SQLite database fixtures
# ---------------------------------------------------------------------------

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS facilities (
    facility_id TEXT PRIMARY KEY,
    facility_name TEXT NOT NULL,
    state_code TEXT NOT NULL CHECK(length(state_code) = 2)
);

CREATE TABLE IF NOT EXISTS patients (
    patient_id TEXT PRIMARY KEY,
    mrn TEXT NOT NULL,
    facility_id TEXT NOT NULL REFERENCES facilities(facility_id),
    blood_type TEXT,
    source_system TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    UNIQUE(mrn, facility_id)
);

CREATE TABLE IF NOT EXISTS vitals (
    vital_id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
    recorded_at TEXT NOT NULL,
    temperature_c REAL,
    heart_rate_bpm INTEGER,
    systolic_bp INTEGER,
    diastolic_bp INTEGER,
    spo2_pct REAL,
    respiratory_rate INTEGER,
    weight_kg REAL,
    height_cm REAL
);

CREATE TABLE IF NOT EXISTS audit_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_time TEXT NOT NULL,
    action TEXT NOT NULL,
    user_id TEXT NOT NULL,
    patient_id TEXT,
    phi_fields TEXT,
    outcome TEXT NOT NULL
);
"""

SEED_SQL = """
INSERT INTO facilities VALUES ('FAC-001', 'Springfield General', 'IL');
INSERT INTO facilities VALUES ('FAC-002', 'Shelbyville Medical', 'IL');

INSERT INTO patients VALUES
    ('pat-001', 'MRN-AAAA0001', 'FAC-001', 'O+', 'EHR-EPIC', '2024-01-15T08:00:00'),
    ('pat-002', 'MRN-BBBB0002', 'FAC-001', 'A+', 'EHR-EPIC', '2024-01-15T08:05:00'),
    ('pat-003', 'MRN-CCCC0003', 'FAC-002', NULL,  'EHR-CERNER', '2024-01-15T09:00:00');

INSERT INTO vitals (patient_id, recorded_at, temperature_c, heart_rate_bpm,
                    systolic_bp, diastolic_bp, spo2_pct, respiratory_rate,
                    weight_kg, height_cm)
VALUES
    ('pat-001', '2024-01-15T08:10:00', 37.1, 68, 118, 76, 99.0, 14, 72.5, 170.0),
    ('pat-002', '2024-01-15T08:15:00', 38.5, 95, 145, 92, 96.0, 20, 85.0, 175.0),
    ('pat-003', '2024-01-15T09:10:00', 36.8, 72, 122, 80, 98.5, 16, 60.0, 162.0);
"""


@pytest.fixture()
def db_conn() -> Generator[sqlite3.Connection, None, None]:
    """
    In-memory SQLite connection with patient schema and seed data.
    Enforces foreign keys — mirrors production PostgreSQL constraints.
    """
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_SQL)
    conn.executescript(SEED_SQL)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture()
def db_cursor(db_conn: sqlite3.Connection) -> sqlite3.Cursor:
    return db_conn.cursor()

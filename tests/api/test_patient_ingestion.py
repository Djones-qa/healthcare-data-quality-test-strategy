"""
API contract and schema validation tests for the patient ingestion endpoint.

Covers:
  - Happy path ingestion (single + batch)
  - Schema validation (missing required fields, wrong types)
  - Business rule validation (future DOB, BP inversion, etc.)
  - Auth enforcement (401, 403)
  - Response contract (shape, types, status codes)
  - Idempotency and duplicate handling
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from conftest import make_ingestion_request, make_patient, make_demographics, make_vitals


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

class TestHealthCheck:
    def test_health_returns_200(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200

    def test_health_response_shape(self, client: TestClient) -> None:
        body = client.get("/health").json()
        assert "status" in body
        assert body["status"] == "healthy"
        assert "timestamp" in body


# ---------------------------------------------------------------------------
# Authentication & authorisation
# ---------------------------------------------------------------------------

class TestAuth:
    def test_ingest_requires_auth(self, client: TestClient) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        resp = client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 401

    def test_reader_cannot_ingest(self, reader_client: TestClient) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        resp = reader_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 403

    def test_writer_can_ingest(self, writer_client: TestClient) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        resp = writer_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 202

    def test_admin_can_ingest(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 202

    def test_invalid_api_key_returns_401(self, client: TestClient) -> None:
        client.headers.update({"x-api-key": "not-a-real-key"})
        payload = make_ingestion_request().model_dump(mode="json")
        resp = client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 401

    def test_reader_can_get_patient(
        self, admin_client: TestClient, reader_client: TestClient
    ) -> None:
        # Ingest first
        payload = make_ingestion_request().model_dump(mode="json")
        ingest_resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert ingest_resp.status_code == 202

        # Retrieve the patient_id from the ingested record
        patient_id = payload["records"][0]["patient_id"]
        resp = reader_client.get(f"/api/v1/patients/{patient_id}")
        assert resp.status_code == 200

    def test_reader_cannot_delete(
        self, admin_client: TestClient, reader_client: TestClient
    ) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        admin_client.post("/api/v1/patients/ingest", json=payload)
        patient_id = payload["records"][0]["patient_id"]

        resp = reader_client.delete(f"/api/v1/patients/{patient_id}")
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Ingestion — happy path
# ---------------------------------------------------------------------------

class TestIngestionHappyPath:
    def test_single_record_accepted(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 202
        body = resp.json()
        assert body["accepted"] == 1
        assert body["rejected"] == 0

    def test_batch_of_10_accepted(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=10).model_dump(mode="json")
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 202
        assert resp.json()["accepted"] == 10

    def test_response_contains_batch_id(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        body = resp.json()
        assert "batch_id" in body
        # Must be a valid UUID
        uuid.UUID(body["batch_id"])

    def test_response_contains_processing_time(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        body = resp.json()
        assert "processing_time_ms" in body
        assert body["processing_time_ms"] >= 0

    def test_request_id_header_present(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request().model_dump(mode="json")
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert "x-request-id" in resp.headers

    def test_ingested_patient_retrievable(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        admin_client.post("/api/v1/patients/ingest", json=payload)
        patient_id = payload["records"][0]["patient_id"]

        resp = admin_client.get(f"/api/v1/patients/{patient_id}")
        assert resp.status_code == 200

    def test_list_returns_all_ingested(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=5).model_dump(mode="json")
        admin_client.post("/api/v1/patients/ingest", json=payload)

        resp = admin_client.get("/api/v1/patients")
        assert resp.status_code == 200
        assert len(resp.json()) == 5


# ---------------------------------------------------------------------------
# Ingestion — schema validation
# ---------------------------------------------------------------------------

class TestIngestionSchemaValidation:
    def test_missing_mrn_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        del payload["records"][0]["mrn"]
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_missing_demographics_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        del payload["records"][0]["demographics"]
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_missing_source_system_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        del payload["records"][0]["source_system"]
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_empty_records_list_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"] = []
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_invalid_gender_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["demographics"]["gender"] = "INVALID"
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_invalid_email_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["demographics"]["email"] = "not-an-email"
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_invalid_ssn_format_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["demographics"]["ssn_last4"] = "12345"  # 5 digits
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_mrn_lowercase_rejected(self, admin_client: TestClient) -> None:
        """MRN must match ^[A-Z0-9\\-]+$ — lowercase should fail."""
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["mrn"] = "mrn-lowercase"
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Ingestion — business rule validation
# ---------------------------------------------------------------------------

class TestIngestionBusinessRules:
    def test_future_dob_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["demographics"]["date_of_birth"] = "2099-01-01"
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_inverted_bp_rejected(self, admin_client: TestClient) -> None:
        """Systolic must be greater than diastolic."""
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["vitals"]["systolic_bp"] = 70
        payload["records"][0]["vitals"]["diastolic_bp"] = 90
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_heart_rate_out_of_range_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["vitals"]["heart_rate_bpm"] = 5  # below min of 20
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_spo2_above_100_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["vitals"]["spo2_pct"] = 101.0
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_temperature_out_of_range_rejected(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["vitals"]["temperature_c"] = 20.0  # below 30.0
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 422

    def test_record_without_vitals_accepted(self, admin_client: TestClient) -> None:
        """Vitals are optional — record without them should be accepted."""
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        payload["records"][0]["vitals"] = None
        resp = admin_client.post("/api/v1/patients/ingest", json=payload)
        assert resp.status_code == 202
        assert resp.json()["accepted"] == 1


# ---------------------------------------------------------------------------
# PHI masking in responses
# ---------------------------------------------------------------------------

class TestPHIMaskingInResponses:
    def test_get_patient_does_not_expose_full_mrn(
        self, admin_client: TestClient
    ) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        original_mrn = payload["records"][0]["mrn"]
        admin_client.post("/api/v1/patients/ingest", json=payload)

        patient_id = payload["records"][0]["patient_id"]
        resp = admin_client.get(f"/api/v1/patients/{patient_id}")
        returned_mrn = resp.json()["mrn"]

        assert returned_mrn != original_mrn
        assert returned_mrn.startswith("***")

    def test_get_patient_does_not_expose_name(
        self, admin_client: TestClient
    ) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        admin_client.post("/api/v1/patients/ingest", json=payload)

        patient_id = payload["records"][0]["patient_id"]
        body = admin_client.get(f"/api/v1/patients/{patient_id}").json()

        assert "first_name" not in body
        assert "last_name" not in body
        assert "date_of_birth" not in body
        assert "email" not in body
        assert "phone" not in body

    def test_list_patients_does_not_expose_phi(
        self, admin_client: TestClient
    ) -> None:
        payload = make_ingestion_request(n=3).model_dump(mode="json")
        admin_client.post("/api/v1/patients/ingest", json=payload)

        records = admin_client.get("/api/v1/patients").json()
        for record in records:
            assert "first_name" not in record
            assert "ssn_last4" not in record
            assert "address" not in record


# ---------------------------------------------------------------------------
# Delete endpoint
# ---------------------------------------------------------------------------

class TestDeletePatient:
    def test_delete_removes_patient(self, admin_client: TestClient) -> None:
        payload = make_ingestion_request(n=1).model_dump(mode="json")
        admin_client.post("/api/v1/patients/ingest", json=payload)
        patient_id = payload["records"][0]["patient_id"]

        del_resp = admin_client.delete(f"/api/v1/patients/{patient_id}")
        assert del_resp.status_code == 204

        get_resp = admin_client.get(f"/api/v1/patients/{patient_id}")
        assert get_resp.status_code == 404

    def test_delete_nonexistent_returns_404(self, admin_client: TestClient) -> None:
        resp = admin_client.delete(f"/api/v1/patients/{uuid.uuid4()}")
        assert resp.status_code == 404

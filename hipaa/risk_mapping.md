# HIPAA Security Rule Risk Mapping

**Framework:** NIST SP 800-66r2 — Implementing the HIPAA Security Rule  
**Scope:** Patient data ingestion pipeline  
**Last reviewed:** 2024-01-15  

---

## Overview

This document maps each HIPAA Security Rule technical safeguard to the
specific controls implemented in this pipeline and the automated tests
that provide evidence of compliance.

The control → implementation → test chain creates a traceable audit trail
suitable for HIPAA Security Risk Analysis documentation.

---

## Technical Safeguards (§ 164.312)

### § 164.312(a)(1) — Access Control

**Standard:** Implement technical policies and procedures for electronic
information systems that maintain ePHI to allow access only to those
persons or software programs that have been granted access rights.

| Implementation Spec | Control | Test |
|---|---|---|
| Unique user identification | API key per role (admin/writer/reader) | `test_phi_handling.py::TestAccessControl` |
| Automatic logoff | JWT expiry (production) | Manual review |
| Encryption and decryption | Field-level masking on all PHI responses | `test_phi_handling.py::TestPHIMaskingInResponses` |
| Role-based access | `require_writer` / `require_reader` FastAPI dependencies | `test_patient_ingestion.py::TestAuth` |

**Risk level before control:** HIGH  
**Risk level after control:** LOW  

---

### § 164.312(b) — Audit Controls

**Standard:** Implement hardware, software, and/or procedural mechanisms
that record and examine activity in information systems that contain or
use ePHI.

| Implementation Spec | Control | Test |
|---|---|---|
| Audit log on every PHI access | `_audit_log()` called on INGEST, READ, DELETE, LIST | `test_phi_handling.py::TestAuditLogging` |
| Structured log format | JSON audit entries with timestamp, user_id, action, outcome | `test_phi_handling.py::test_audit_log_contains_action` |
| Patient ID in every log entry | `patient_id` field in audit entry | `test_phi_handling.py::test_audit_log_contains_user_id` |
| Request correlation | `X-Request-ID` header linked to audit entry | `test_patient_ingestion.py::test_request_id_header_present` |

**Risk level before control:** HIGH  
**Risk level after control:** LOW  

---

### § 164.312(c)(1) — Integrity

**Standard:** Implement policies and procedures to protect ePHI from
improper alteration or destruction.

| Implementation Spec | Control | Test |
|---|---|---|
| Schema validation | Pydantic model validation on every ingest | `test_patient_ingestion.py::TestIngestionSchemaValidation` |
| Business rule validation | Clinical range checks, BP inversion, future DOB | `test_patient_ingestion.py::TestIngestionBusinessRules` |
| Database constraints | NOT NULL, FK, UNIQUE enforced at DB layer | `test_sql_validation.py::TestNullConstraints` |
| Referential integrity | FK constraints prevent orphaned records | `test_sql_validation.py::TestReferentialIntegrity` |
| Data quality gates | Great Expectations suite on every pipeline run | `test_great_expectations.py` |

**Risk level before control:** MEDIUM  
**Risk level after control:** LOW  

---

### § 164.312(d) — Person or Entity Authentication

**Standard:** Implement procedures to verify that a person or entity
seeking access to ePHI is the one claimed.

| Implementation Spec | Control | Test |
|---|---|---|
| API key authentication | `get_current_user` dependency validates key | `test_patient_ingestion.py::TestAuth::test_ingest_requires_auth` |
| Invalid key rejection | 401 returned for unknown keys | `test_patient_ingestion.py::TestAuth::test_invalid_api_key_returns_401` |
| Role enforcement | 403 returned for insufficient role | `test_patient_ingestion.py::TestAuth::test_reader_cannot_ingest` |

**Risk level before control:** HIGH  
**Risk level after control:** LOW  

---

### § 164.312(e)(1) — Transmission Security

**Standard:** Implement technical security measures to guard against
unauthorized access to ePHI that is being transmitted over an electronic
communications network.

| Implementation Spec | Control | Test |
|---|---|---|
| HTTPS enforcement | TLS termination at load balancer (infrastructure) | Infrastructure review |
| PHI masking in responses | MRN masked, demographics excluded from API responses | `test_phi_handling.py::TestPHIMaskingInResponses` |
| PHI not in error messages | Validation errors do not echo PHI values | `test_phi_handling.py::TestPHINotLeakedInErrors` |

**Risk level before control:** HIGH  
**Risk level after control:** LOW  

---

## Administrative Safeguards (§ 164.308) — Summary

These are addressed at the organizational level, not in code. Listed here
for completeness of the risk analysis.

| Safeguard | Status |
|---|---|
| Security Officer designation | ✅ Assigned |
| Workforce training | ✅ Annual HIPAA training required |
| Access management procedures | ✅ Documented in runbook |
| Contingency plan | ✅ Backup and DR procedures documented |
| Business Associate Agreements | ✅ BAAs in place with all vendors |

---

## Physical Safeguards (§ 164.310) — Summary

| Safeguard | Status |
|---|---|
| Facility access controls | ✅ Cloud provider (AWS) SOC 2 certified |
| Workstation security | ✅ MDM enforced on all developer machines |
| Device and media controls | ✅ Encrypted storage, remote wipe capability |

---

## Residual Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| API key compromise | LOW | HIGH | Key rotation policy, short-lived tokens in production |
| Audit log tampering | LOW | HIGH | Write-once log storage (CloudWatch / S3 with object lock) |
| Insider threat | LOW | HIGH | Least-privilege access, quarterly access reviews |
| Data breach via error messages | LOW | MEDIUM | Custom exception handler strips PHI from 422 responses |

---

## Evidence Collection

Automated test results are collected as JUnit XML artifacts in CI and
archived for audit purposes. Each test run produces:

- `test-results/junit.xml` — machine-readable pass/fail evidence
- `htmlcov/` — code coverage report
- GitHub Actions run log — timestamped execution record

These artifacts satisfy the HIPAA requirement for documented evidence of
security control testing (§ 164.308(a)(8) — Evaluation).

# PHI Data Element Inventory

**Standard:** HIPAA Privacy Rule § 164.514(b) — Safe Harbor De-identification  
**Purpose:** Enumerate all Protected Health Information (PHI) elements handled
by the patient ingestion pipeline and document their treatment.

---

## HIPAA Safe Harbor Identifiers

The following 18 identifiers are defined as PHI under the HIPAA Safe Harbor
method. This table documents how each is handled in the pipeline.

| # | Identifier | Present in Pipeline | Field Name | Treatment |
|---|---|---|---|---|
| 1 | Names | ✅ Yes | `first_name`, `last_name` | Stored encrypted; masked in API responses |
| 2 | Geographic data (sub-state) | ⚠️ Partial | `address` | Street address stored; only state retained in analytics |
| 3 | Dates (except year) | ✅ Yes | `date_of_birth`, `ingested_at` | DOB stored; year-only in de-identified exports |
| 4 | Phone numbers | ✅ Yes | `phone` | Stored encrypted; excluded from API responses |
| 5 | Fax numbers | ❌ No | — | Not collected |
| 6 | Email addresses | ✅ Yes | `email` | Stored encrypted; excluded from API responses |
| 7 | Social security numbers | ⚠️ Partial | `ssn_last4` | Last 4 digits only; stored encrypted |
| 8 | Medical record numbers | ✅ Yes | `mrn` | Stored; masked (last 4 chars) in API responses |
| 9 | Health plan beneficiary numbers | ✅ Yes | `insurance.member_id` | Stored; excluded from API responses |
| 10 | Account numbers | ❌ No | — | Not collected |
| 11 | Certificate/license numbers | ❌ No | — | Not collected |
| 12 | Vehicle identifiers | ❌ No | — | Not collected |
| 13 | Device identifiers | ❌ No | — | Not collected |
| 14 | Web URLs | ❌ No | — | Not collected |
| 15 | IP addresses | ⚠️ Partial | Request logs | Stored in infrastructure logs; not in patient records |
| 16 | Biometric identifiers | ❌ No | — | Not collected |
| 17 | Full-face photographs | ❌ No | — | Not collected |
| 18 | Any other unique identifying number | ⚠️ Partial | `patient_id` (UUID) | Internal UUID; not a direct identifier |

---

## PHI Fields by Model

### `PatientDemographics`

| Field | PHI Type | Sensitivity | Encrypted at Rest | Masked in API |
|---|---|---|---|---|
| `first_name` | Direct identifier | HIGH | ✅ | ✅ |
| `last_name` | Direct identifier | HIGH | ✅ | ✅ |
| `date_of_birth` | Quasi-identifier | HIGH | ✅ | ✅ |
| `gender` | Quasi-identifier | LOW | ❌ | ❌ |
| `ssn_last4` | Direct identifier (partial) | HIGH | ✅ | ✅ |
| `phone` | Direct identifier | HIGH | ✅ | ✅ |
| `email` | Direct identifier | HIGH | ✅ | ✅ |
| `address` | Direct identifier | HIGH | ✅ | ✅ |

### `PatientRecord`

| Field | PHI Type | Sensitivity | Encrypted at Rest | Masked in API |
|---|---|---|---|---|
| `mrn` | Direct identifier | HIGH | ❌ (indexed) | ✅ (last 4 only) |
| `patient_id` | Internal UUID | LOW | ❌ | ❌ |
| `facility_id` | Quasi-identifier | LOW | ❌ | ❌ |
| `blood_type` | Clinical data | MEDIUM | ❌ | ❌ |
| `ingested_at` | Timestamp | LOW | ❌ | ❌ |
| `source_system` | System metadata | LOW | ❌ | ❌ |

### `InsuranceInfo`

| Field | PHI Type | Sensitivity | Encrypted at Rest | Masked in API |
|---|---|---|---|---|
| `member_id` | Direct identifier | HIGH | ✅ | ✅ |
| `group_number` | Quasi-identifier | MEDIUM | ❌ | ✅ |
| `payer_name` | Quasi-identifier | LOW | ❌ | ✅ |
| `plan_type` | Quasi-identifier | LOW | ❌ | ❌ |

### `VitalSigns`

Vital signs are clinical measurements, not direct identifiers. They become
PHI when linked to an identified patient record.

| Field | PHI When Linked | Sensitivity |
|---|---|---|
| `temperature_c` | ✅ | LOW |
| `heart_rate_bpm` | ✅ | LOW |
| `systolic_bp` | ✅ | MEDIUM |
| `diastolic_bp` | ✅ | MEDIUM |
| `spo2_pct` | ✅ | MEDIUM |
| `respiratory_rate` | ✅ | LOW |
| `weight_kg` | ✅ | LOW |
| `height_cm` | ✅ | LOW |

---

## De-identification Approach

The pipeline supports two de-identification methods:

### 1. Safe Harbor (§ 164.514(b)(2))
Remove all 18 identifiers listed above. Used for:
- Analytics exports
- Model training datasets
- Research data sharing

### 2. Expert Determination (§ 164.514(b)(1))
Statistical analysis confirms re-identification risk < 0.04. Used for:
- Aggregate reporting
- Quality metrics dashboards

---

## Data Retention

| Data Category | Retention Period | Deletion Method |
|---|---|---|
| Patient records (PHI) | 7 years (HIPAA minimum) | Secure deletion + audit log |
| Audit logs | 6 years | Archived to cold storage |
| De-identified data | Indefinite | N/A |
| API request logs | 90 days | Automatic log rotation |

---

## Access Log

All access to PHI fields is logged to the `hipaa_audit` logger with:
- Timestamp (UTC)
- User ID
- Action (INGEST / READ / DELETE / LIST)
- PHI fields accessed
- Outcome (SUCCESS / FAILURE)
- Request correlation ID

See `src/api/patient_ingestion.py::_audit_log()` for implementation.

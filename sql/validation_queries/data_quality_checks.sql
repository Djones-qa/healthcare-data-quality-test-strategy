-- =============================================================================
-- Standalone SQL Data Quality Checks
-- Run these against production PostgreSQL to validate pipeline output.
-- Each query returns 0 rows when the check passes.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- NULL CHECKS — critical fields must never be null
-- ---------------------------------------------------------------------------

-- DQ-001: Patients with null patient_id
SELECT 'DQ-001' AS check_id, 'NULL patient_id' AS description, COUNT(*) AS violations
FROM patients
WHERE patient_id IS NULL;

-- DQ-002: Patients with null MRN
SELECT 'DQ-002' AS check_id, 'NULL mrn' AS description, COUNT(*) AS violations
FROM patients
WHERE mrn IS NULL;

-- DQ-003: Patients with null facility_id
SELECT 'DQ-003' AS check_id, 'NULL facility_id' AS description, COUNT(*) AS violations
FROM patients
WHERE facility_id IS NULL;

-- DQ-004: Patients with null source_system
SELECT 'DQ-004' AS check_id, 'NULL source_system' AS description, COUNT(*) AS violations
FROM patients
WHERE source_system IS NULL;

-- DQ-005: Vitals with null patient_id
SELECT 'DQ-005' AS check_id, 'NULL patient_id in vitals' AS description, COUNT(*) AS violations
FROM vitals
WHERE patient_id IS NULL;

-- DQ-006: Vitals with null recorded_at
SELECT 'DQ-006' AS check_id, 'NULL recorded_at in vitals' AS description, COUNT(*) AS violations
FROM vitals
WHERE recorded_at IS NULL;

-- ---------------------------------------------------------------------------
-- REFERENTIAL INTEGRITY
-- ---------------------------------------------------------------------------

-- DQ-010: Patients referencing non-existent facilities
SELECT 'DQ-010' AS check_id, 'Orphaned patient (no facility)' AS description, COUNT(*) AS violations
FROM patients p
LEFT JOIN facilities f ON p.facility_id = f.facility_id
WHERE f.facility_id IS NULL;

-- DQ-011: Vitals referencing non-existent patients
SELECT 'DQ-011' AS check_id, 'Orphaned vitals (no patient)' AS description, COUNT(*) AS violations
FROM vitals v
LEFT JOIN patients p ON v.patient_id = p.patient_id
WHERE p.patient_id IS NULL;

-- DQ-012: Audit log entries referencing non-existent patients (excluding NULLs)
SELECT 'DQ-012' AS check_id, 'Audit log orphaned patient_id' AS description, COUNT(*) AS violations
FROM audit_log al
LEFT JOIN patients p ON al.patient_id = p.patient_id
WHERE al.patient_id IS NOT NULL AND p.patient_id IS NULL;

-- ---------------------------------------------------------------------------
-- UNIQUENESS
-- ---------------------------------------------------------------------------

-- DQ-020: Duplicate patient_id
SELECT 'DQ-020' AS check_id, 'Duplicate patient_id' AS description, COUNT(*) AS violations
FROM (
    SELECT patient_id
    FROM patients
    GROUP BY patient_id
    HAVING COUNT(*) > 1
) dups;

-- DQ-021: Duplicate MRN within same facility
SELECT 'DQ-021' AS check_id, 'Duplicate MRN per facility' AS description, COUNT(*) AS violations
FROM (
    SELECT mrn, facility_id
    FROM patients
    GROUP BY mrn, facility_id
    HAVING COUNT(*) > 1
) dups;

-- ---------------------------------------------------------------------------
-- CLINICAL VALUE RANGES
-- ---------------------------------------------------------------------------

-- DQ-030: Temperature out of physiological range (30–45°C)
SELECT 'DQ-030' AS check_id, 'Temperature out of range' AS description, COUNT(*) AS violations
FROM vitals
WHERE temperature_c IS NOT NULL
  AND temperature_c NOT BETWEEN 30.0 AND 45.0;

-- DQ-031: Heart rate out of range (20–300 bpm)
SELECT 'DQ-031' AS check_id, 'Heart rate out of range' AS description, COUNT(*) AS violations
FROM vitals
WHERE heart_rate_bpm IS NOT NULL
  AND heart_rate_bpm NOT BETWEEN 20 AND 300;

-- DQ-032: Systolic BP out of range (50–300 mmHg)
SELECT 'DQ-032' AS check_id, 'Systolic BP out of range' AS description, COUNT(*) AS violations
FROM vitals
WHERE systolic_bp IS NOT NULL
  AND systolic_bp NOT BETWEEN 50 AND 300;

-- DQ-033: Diastolic BP out of range (20–200 mmHg)
SELECT 'DQ-033' AS check_id, 'Diastolic BP out of range' AS description, COUNT(*) AS violations
FROM vitals
WHERE diastolic_bp IS NOT NULL
  AND diastolic_bp NOT BETWEEN 20 AND 200;

-- DQ-034: Systolic BP <= diastolic BP (physiological invariant)
SELECT 'DQ-034' AS check_id, 'Systolic <= diastolic BP' AS description, COUNT(*) AS violations
FROM vitals
WHERE systolic_bp IS NOT NULL
  AND diastolic_bp IS NOT NULL
  AND systolic_bp <= diastolic_bp;

-- DQ-035: SpO2 out of range (50–100%)
SELECT 'DQ-035' AS check_id, 'SpO2 out of range' AS description, COUNT(*) AS violations
FROM vitals
WHERE spo2_pct IS NOT NULL
  AND spo2_pct NOT BETWEEN 50.0 AND 100.0;

-- DQ-036: Weight out of range (0.5–700 kg)
SELECT 'DQ-036' AS check_id, 'Weight out of range' AS description, COUNT(*) AS violations
FROM vitals
WHERE weight_kg IS NOT NULL
  AND weight_kg NOT BETWEEN 0.5 AND 700.0;

-- DQ-037: Height out of range (20–280 cm)
SELECT 'DQ-037' AS check_id, 'Height out of range' AS description, COUNT(*) AS violations
FROM vitals
WHERE height_cm IS NOT NULL
  AND height_cm NOT BETWEEN 20.0 AND 280.0;

-- DQ-038: Implausible BMI (< 10 or > 80)
SELECT 'DQ-038' AS check_id, 'Implausible BMI' AS description, COUNT(*) AS violations
FROM vitals
WHERE weight_kg IS NOT NULL
  AND height_cm IS NOT NULL
  AND (weight_kg / POWER(height_cm / 100.0, 2)) NOT BETWEEN 10.0 AND 80.0;

-- ---------------------------------------------------------------------------
-- FORMAT CHECKS
-- ---------------------------------------------------------------------------

-- DQ-040: State codes not exactly 2 uppercase characters
SELECT 'DQ-040' AS check_id, 'Invalid state_code format' AS description, COUNT(*) AS violations
FROM facilities
WHERE LENGTH(state_code) != 2
   OR state_code != UPPER(state_code);

-- DQ-041: MRN contains lowercase characters
SELECT 'DQ-041' AS check_id, 'MRN contains lowercase' AS description, COUNT(*) AS violations
FROM patients
WHERE mrn != UPPER(mrn);

-- ---------------------------------------------------------------------------
-- COMPLETENESS / FRESHNESS
-- ---------------------------------------------------------------------------

-- DQ-050: Patients ingested more than 24 hours ago with no vitals
SELECT 'DQ-050' AS check_id, 'Patients with no vitals after 24h' AS description, COUNT(*) AS violations
FROM patients p
WHERE p.ingested_at < NOW() - INTERVAL '24 hours'
  AND NOT EXISTS (
      SELECT 1 FROM vitals v WHERE v.patient_id = p.patient_id
  );

-- DQ-051: Vitals recorded in the future
SELECT 'DQ-051' AS check_id, 'Future-dated vitals' AS description, COUNT(*) AS violations
FROM vitals
WHERE recorded_at > NOW();

-- DQ-052: Patients ingested in the future
SELECT 'DQ-052' AS check_id, 'Future-dated ingestion' AS description, COUNT(*) AS violations
FROM patients
WHERE ingested_at > NOW();

-- ---------------------------------------------------------------------------
-- SUMMARY VIEW — run all checks and show only failures
-- ---------------------------------------------------------------------------

-- Usage: wrap each check above in a CTE and UNION ALL, then filter violations > 0
-- Example summary query:

WITH checks AS (
    SELECT 'DQ-034' AS check_id, 'Systolic <= diastolic BP' AS description,
           COUNT(*) AS violations
    FROM vitals
    WHERE systolic_bp IS NOT NULL
      AND diastolic_bp IS NOT NULL
      AND systolic_bp <= diastolic_bp

    UNION ALL

    SELECT 'DQ-035', 'SpO2 out of range',
           COUNT(*)
    FROM vitals
    WHERE spo2_pct IS NOT NULL
      AND spo2_pct NOT BETWEEN 50.0 AND 100.0
)
SELECT check_id, description, violations,
       CASE WHEN violations = 0 THEN 'PASS' ELSE 'FAIL' END AS status
FROM checks
ORDER BY status DESC, check_id;

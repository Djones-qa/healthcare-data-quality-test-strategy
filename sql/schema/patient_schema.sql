-- =============================================================================
-- Patient Data Pipeline — Reference Schema DDL
-- Target: PostgreSQL 15+ (SQLite-compatible subset used in CI)
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Facilities
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS facilities (
    facility_id     VARCHAR(20)  PRIMARY KEY,
    facility_name   VARCHAR(200) NOT NULL,
    state_code      CHAR(2)      NOT NULL CHECK (state_code = UPPER(state_code)),
    npi             VARCHAR(10),                    -- National Provider Identifier
    created_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMP    NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE  facilities              IS 'Healthcare facilities that submit patient data';
COMMENT ON COLUMN facilities.npi         IS 'CMS National Provider Identifier (10 digits)';
COMMENT ON COLUMN facilities.state_code  IS 'US state abbreviation (ISO 3166-2)';

-- ---------------------------------------------------------------------------
-- Patients
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS patients (
    patient_id      UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    mrn             VARCHAR(20)  NOT NULL,
    facility_id     VARCHAR(20)  NOT NULL REFERENCES facilities(facility_id),
    blood_type      VARCHAR(10)  CHECK (blood_type IN ('A+','A-','B+','B-','AB+','AB-','O+','O-','UNKNOWN')),
    source_system   VARCHAR(50)  NOT NULL,
    ingested_at     TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMP    NOT NULL DEFAULT NOW(),

    -- A patient MRN is unique within a facility
    CONSTRAINT uq_mrn_facility UNIQUE (mrn, facility_id)
);

CREATE INDEX IF NOT EXISTS idx_patients_facility ON patients(facility_id);
CREATE INDEX IF NOT EXISTS idx_patients_ingested ON patients(ingested_at);

COMMENT ON TABLE  patients              IS 'De-identified patient index — no direct PHI stored here';
COMMENT ON COLUMN patients.mrn         IS 'Medical Record Number — unique per facility';
COMMENT ON COLUMN patients.patient_id  IS 'Internal UUID — not exposed externally';

-- ---------------------------------------------------------------------------
-- Vitals
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS vitals (
    vital_id            BIGSERIAL    PRIMARY KEY,
    patient_id          UUID         NOT NULL REFERENCES patients(patient_id) ON DELETE CASCADE,
    recorded_at         TIMESTAMP    NOT NULL,

    -- Temperature (Celsius): physiological range 30–45°C
    temperature_c       NUMERIC(4,1) CHECK (temperature_c BETWEEN 30.0 AND 45.0),

    -- Heart rate (bpm): physiological range 20–300
    heart_rate_bpm      SMALLINT     CHECK (heart_rate_bpm BETWEEN 20 AND 300),

    -- Blood pressure (mmHg)
    systolic_bp         SMALLINT     CHECK (systolic_bp BETWEEN 50 AND 300),
    diastolic_bp        SMALLINT     CHECK (diastolic_bp BETWEEN 20 AND 200),

    -- Constraint: systolic must exceed diastolic
    CONSTRAINT chk_bp_order CHECK (
        systolic_bp IS NULL OR diastolic_bp IS NULL OR systolic_bp > diastolic_bp
    ),

    -- SpO2 (%): 50–100
    spo2_pct            NUMERIC(4,1) CHECK (spo2_pct BETWEEN 50.0 AND 100.0),

    -- Respiratory rate (breaths/min): 4–60
    respiratory_rate    SMALLINT     CHECK (respiratory_rate BETWEEN 4 AND 60),

    -- Anthropometrics
    weight_kg           NUMERIC(6,2) CHECK (weight_kg BETWEEN 0.5 AND 700.0),
    height_cm           NUMERIC(5,1) CHECK (height_cm BETWEEN 20.0 AND 280.0),

    created_at          TIMESTAMP    NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_vitals_patient    ON vitals(patient_id);
CREATE INDEX IF NOT EXISTS idx_vitals_recorded   ON vitals(recorded_at);

COMMENT ON TABLE vitals IS 'Clinical vital sign measurements linked to patients';

-- ---------------------------------------------------------------------------
-- Audit log
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS audit_log (
    log_id          BIGSERIAL    PRIMARY KEY,
    event_time      TIMESTAMP    NOT NULL DEFAULT NOW(),
    action          VARCHAR(20)  NOT NULL CHECK (action IN ('INGEST','READ','DELETE','LIST','UPDATE')),
    user_id         VARCHAR(100) NOT NULL,
    patient_id      UUID         REFERENCES patients(patient_id) ON DELETE SET NULL,
    phi_fields      TEXT[],                         -- array of PHI field names accessed
    outcome         VARCHAR(200) NOT NULL,
    request_id      UUID,
    ip_address      INET                            -- hashed/masked in production
);

CREATE INDEX IF NOT EXISTS idx_audit_event_time  ON audit_log(event_time);
CREATE INDEX IF NOT EXISTS idx_audit_patient     ON audit_log(patient_id);
CREATE INDEX IF NOT EXISTS idx_audit_user        ON audit_log(user_id);

COMMENT ON TABLE  audit_log             IS 'HIPAA § 164.312(b) audit trail for all PHI access';
COMMENT ON COLUMN audit_log.phi_fields  IS 'Array of PHI field names accessed in this event';
COMMENT ON COLUMN audit_log.request_id  IS 'Correlates to X-Request-ID response header';

-- ---------------------------------------------------------------------------
-- Data quality log (GE checkpoint results)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS dq_run_log (
    run_id          UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
    run_time        TIMESTAMP    NOT NULL DEFAULT NOW(),
    suite_name      VARCHAR(100) NOT NULL,
    total_expectations  INTEGER  NOT NULL,
    passed          INTEGER      NOT NULL,
    failed          INTEGER      NOT NULL,
    success         BOOLEAN      NOT NULL GENERATED ALWAYS AS (failed = 0) STORED,
    details         JSONB
);

COMMENT ON TABLE dq_run_log IS 'Great Expectations checkpoint run history';

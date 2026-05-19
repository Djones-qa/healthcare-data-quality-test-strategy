"""
SQL data quality validation tests.

Covers:
  - Schema integrity (required columns exist, correct types)
  - NOT NULL constraints on critical fields
  - Referential integrity (foreign keys)
  - Uniqueness constraints
  - Row count expectations
  - Orphaned record detection
"""

from __future__ import annotations

import sqlite3

import pytest


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------

class TestSchemaIntegrity:
    """Verify the database schema matches the expected contract."""

    def test_patients_table_exists(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='patients'"
        )
        assert db_cursor.fetchone() is not None

    def test_vitals_table_exists(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='vitals'"
        )
        assert db_cursor.fetchone() is not None

    def test_facilities_table_exists(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='facilities'"
        )
        assert db_cursor.fetchone() is not None

    def test_audit_log_table_exists(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='audit_log'"
        )
        assert db_cursor.fetchone() is not None

    def _get_columns(
        self, cursor: sqlite3.Cursor, table: str
    ) -> set[str]:
        cursor.execute(f"PRAGMA table_info({table})")
        return {row["name"] for row in cursor.fetchall()}

    def test_patients_has_required_columns(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        cols = self._get_columns(db_cursor, "patients")
        required = {"patient_id", "mrn", "facility_id", "source_system", "ingested_at"}
        assert required.issubset(cols), f"Missing columns: {required - cols}"

    def test_vitals_has_required_columns(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        cols = self._get_columns(db_cursor, "vitals")
        required = {"vital_id", "patient_id", "recorded_at"}
        assert required.issubset(cols), f"Missing columns: {required - cols}"

    def test_facilities_has_required_columns(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        cols = self._get_columns(db_cursor, "facilities")
        required = {"facility_id", "facility_name", "state_code"}
        assert required.issubset(cols), f"Missing columns: {required - cols}"


# ---------------------------------------------------------------------------
# NOT NULL constraints
# ---------------------------------------------------------------------------

class TestNullConstraints:
    """Critical fields must never be NULL."""

    def test_patient_id_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM patients WHERE patient_id IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_mrn_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM patients WHERE mrn IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_facility_id_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM patients WHERE facility_id IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_source_system_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM patients WHERE source_system IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_ingested_at_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM patients WHERE ingested_at IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_vitals_patient_id_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM vitals WHERE patient_id IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_vitals_recorded_at_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM vitals WHERE recorded_at IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_facility_name_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM facilities WHERE facility_name IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_state_code_not_null(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM facilities WHERE state_code IS NULL")
        assert db_cursor.fetchone()[0] == 0

    def test_insert_null_mrn_raises(self, db_conn: sqlite3.Connection) -> None:
        """Database should enforce NOT NULL on mrn."""
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO patients (patient_id, mrn, facility_id, source_system, ingested_at) "
                "VALUES ('pat-999', NULL, 'FAC-001', 'TEST', '2024-01-01T00:00:00')"
            )


# ---------------------------------------------------------------------------
# Referential integrity
# ---------------------------------------------------------------------------

class TestReferentialIntegrity:
    """Foreign key relationships must be enforced."""

    def test_all_patient_facility_ids_exist(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            """
            SELECT COUNT(*) FROM patients p
            LEFT JOIN facilities f ON p.facility_id = f.facility_id
            WHERE f.facility_id IS NULL
            """
        )
        orphaned = db_cursor.fetchone()[0]
        assert orphaned == 0, f"{orphaned} patients reference non-existent facilities"

    def test_all_vital_patient_ids_exist(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            """
            SELECT COUNT(*) FROM vitals v
            LEFT JOIN patients p ON v.patient_id = p.patient_id
            WHERE p.patient_id IS NULL
            """
        )
        orphaned = db_cursor.fetchone()[0]
        assert orphaned == 0, f"{orphaned} vital records reference non-existent patients"

    def test_insert_invalid_facility_raises(
        self, db_conn: sqlite3.Connection
    ) -> None:
        """FK constraint must prevent inserting a patient with unknown facility."""
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO patients (patient_id, mrn, facility_id, source_system, ingested_at) "
                "VALUES ('pat-bad', 'MRN-BAD', 'FAC-NONEXISTENT', 'TEST', '2024-01-01T00:00:00')"
            )

    def test_insert_invalid_patient_in_vitals_raises(
        self, db_conn: sqlite3.Connection
    ) -> None:
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO vitals (patient_id, recorded_at) "
                "VALUES ('pat-nonexistent', '2024-01-01T00:00:00')"
            )


# ---------------------------------------------------------------------------
# Uniqueness constraints
# ---------------------------------------------------------------------------

class TestUniquenessConstraints:
    def test_no_duplicate_patient_ids(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT patient_id, COUNT(*) as cnt FROM patients "
            "GROUP BY patient_id HAVING cnt > 1"
        )
        duplicates = db_cursor.fetchall()
        assert len(duplicates) == 0, f"Duplicate patient_ids: {[r[0] for r in duplicates]}"

    def test_no_duplicate_mrn_per_facility(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT mrn, facility_id, COUNT(*) as cnt FROM patients "
            "GROUP BY mrn, facility_id HAVING cnt > 1"
        )
        duplicates = db_cursor.fetchall()
        assert len(duplicates) == 0, f"Duplicate MRN+facility combos: {list(duplicates)}"

    def test_duplicate_mrn_same_facility_raises(
        self, db_conn: sqlite3.Connection
    ) -> None:
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO patients (patient_id, mrn, facility_id, source_system, ingested_at) "
                "VALUES ('pat-dup', 'MRN-AAAA0001', 'FAC-001', 'TEST', '2024-01-01T00:00:00')"
            )

    def test_same_mrn_different_facility_allowed(
        self, db_conn: sqlite3.Connection
    ) -> None:
        """Same MRN at a different facility is a valid cross-facility patient."""
        db_conn.execute(
            "INSERT INTO patients (patient_id, mrn, facility_id, source_system, ingested_at) "
            "VALUES ('pat-cross', 'MRN-AAAA0001', 'FAC-002', 'TEST', '2024-01-01T00:00:00')"
        )
        db_conn.commit()
        cur = db_conn.cursor()
        cur.execute("SELECT COUNT(*) FROM patients WHERE mrn='MRN-AAAA0001'")
        assert cur.fetchone()[0] == 2


# ---------------------------------------------------------------------------
# Row count expectations
# ---------------------------------------------------------------------------

class TestRowCounts:
    def test_seed_patient_count(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM patients")
        assert db_cursor.fetchone()[0] == 3

    def test_seed_facility_count(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM facilities")
        assert db_cursor.fetchone()[0] == 2

    def test_seed_vitals_count(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute("SELECT COUNT(*) FROM vitals")
        assert db_cursor.fetchone()[0] == 3

    def test_every_patient_has_at_least_one_vital(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            """
            SELECT COUNT(*) FROM patients p
            WHERE NOT EXISTS (
                SELECT 1 FROM vitals v WHERE v.patient_id = p.patient_id
            )
            """
        )
        patients_without_vitals = db_cursor.fetchone()[0]
        assert patients_without_vitals == 0


# ---------------------------------------------------------------------------
# State code format
# ---------------------------------------------------------------------------

class TestStateCodeFormat:
    def test_state_codes_are_2_chars(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM facilities WHERE length(state_code) != 2"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_state_codes_are_uppercase(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM facilities WHERE state_code != upper(state_code)"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_insert_invalid_state_code_raises(
        self, db_conn: sqlite3.Connection
    ) -> None:
        """CHECK constraint on state_code length must fire."""
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO facilities VALUES ('FAC-BAD', 'Bad Facility', 'ILL')"
            )

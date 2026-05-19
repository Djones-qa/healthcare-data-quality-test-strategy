"""
Clinical value range validation tests.

Validates that all clinical measurements in the database fall within
physiologically plausible ranges. Out-of-range values indicate data
quality issues — bad sensor readings, unit conversion errors, or
data entry mistakes.

Reference ranges sourced from:
  - NHANES clinical reference ranges
  - AHA/ACC cardiovascular guidelines
  - WHO BMI classification
"""

from __future__ import annotations

import sqlite3

import pytest


# ---------------------------------------------------------------------------
# Temperature
# ---------------------------------------------------------------------------

class TestTemperatureRanges:
    """Normal human temperature: 35.0–42.0°C (95–107.6°F)."""

    def test_no_temperature_below_physiological_minimum(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE temperature_c IS NOT NULL AND temperature_c < 30.0"
        )
        assert db_cursor.fetchone()[0] == 0, "Temperature below 30°C detected"

    def test_no_temperature_above_physiological_maximum(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE temperature_c IS NOT NULL AND temperature_c > 45.0"
        )
        assert db_cursor.fetchone()[0] == 0, "Temperature above 45°C detected"

    def test_temperature_distribution_reasonable(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        """Most temperatures should be in the 35–40°C clinical range."""
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE temperature_c IS NOT NULL"
        )
        total = db_cursor.fetchone()[0]
        if total == 0:
            pytest.skip("No temperature data")

        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals "
            "WHERE temperature_c IS NOT NULL AND temperature_c BETWEEN 35.0 AND 40.0"
        )
        in_range = db_cursor.fetchone()[0]
        pct = in_range / total
        assert pct >= 0.80, f"Only {pct:.0%} of temperatures in 35–40°C range"


# ---------------------------------------------------------------------------
# Heart rate
# ---------------------------------------------------------------------------

class TestHeartRateRanges:
    """Resting heart rate: 20–300 bpm (extreme physiological bounds)."""

    def test_no_heart_rate_below_minimum(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE heart_rate_bpm IS NOT NULL AND heart_rate_bpm < 20"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_no_heart_rate_above_maximum(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE heart_rate_bpm IS NOT NULL AND heart_rate_bpm > 300"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_heart_rate_mostly_in_normal_range(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        """60–100 bpm is the normal adult resting range."""
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE heart_rate_bpm IS NOT NULL"
        )
        total = db_cursor.fetchone()[0]
        if total == 0:
            pytest.skip("No heart rate data")

        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals "
            "WHERE heart_rate_bpm IS NOT NULL AND heart_rate_bpm BETWEEN 40 AND 150"
        )
        in_range = db_cursor.fetchone()[0]
        pct = in_range / total
        assert pct >= 0.70, f"Only {pct:.0%} of heart rates in 40–150 bpm range"


# ---------------------------------------------------------------------------
# Blood pressure
# ---------------------------------------------------------------------------

class TestBloodPressureRanges:
    def test_no_systolic_below_minimum(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE systolic_bp IS NOT NULL AND systolic_bp < 50"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_no_systolic_above_maximum(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE systolic_bp IS NOT NULL AND systolic_bp > 300"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_no_diastolic_below_minimum(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE diastolic_bp IS NOT NULL AND diastolic_bp < 20"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_systolic_always_greater_than_diastolic(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        """Physiological invariant: systolic > diastolic."""
        db_cursor.execute(
            """
            SELECT COUNT(*) FROM vitals
            WHERE systolic_bp IS NOT NULL
              AND diastolic_bp IS NOT NULL
              AND systolic_bp <= diastolic_bp
            """
        )
        violations = db_cursor.fetchone()[0]
        assert violations == 0, f"{violations} records have systolic <= diastolic"

    def test_pulse_pressure_reasonable(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        """Pulse pressure (systolic - diastolic) should be 20–100 mmHg."""
        db_cursor.execute(
            """
            SELECT COUNT(*) FROM vitals
            WHERE systolic_bp IS NOT NULL
              AND diastolic_bp IS NOT NULL
              AND (systolic_bp - diastolic_bp) NOT BETWEEN 20 AND 100
            """
        )
        outliers = db_cursor.fetchone()[0]
        assert outliers == 0, f"{outliers} records have abnormal pulse pressure"


# ---------------------------------------------------------------------------
# Oxygen saturation
# ---------------------------------------------------------------------------

class TestSpO2Ranges:
    def test_no_spo2_above_100(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE spo2_pct IS NOT NULL AND spo2_pct > 100.0"
        )
        assert db_cursor.fetchone()[0] == 0, "SpO2 > 100% is physically impossible"

    def test_no_spo2_below_50(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE spo2_pct IS NOT NULL AND spo2_pct < 50.0"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_spo2_mostly_in_normal_range(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        """Normal SpO2 is 95–100%."""
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE spo2_pct IS NOT NULL"
        )
        total = db_cursor.fetchone()[0]
        if total == 0:
            pytest.skip("No SpO2 data")

        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE spo2_pct IS NOT NULL AND spo2_pct >= 90.0"
        )
        in_range = db_cursor.fetchone()[0]
        pct = in_range / total
        assert pct >= 0.80, f"Only {pct:.0%} of SpO2 readings >= 90%"


# ---------------------------------------------------------------------------
# Weight and height
# ---------------------------------------------------------------------------

class TestAnthropometricRanges:
    def test_no_weight_below_minimum(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE weight_kg IS NOT NULL AND weight_kg < 0.5"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_no_weight_above_maximum(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE weight_kg IS NOT NULL AND weight_kg > 700.0"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_no_height_below_minimum(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE height_cm IS NOT NULL AND height_cm < 20.0"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_no_height_above_maximum(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE height_cm IS NOT NULL AND height_cm > 280.0"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_bmi_in_plausible_range(self, db_cursor: sqlite3.Cursor) -> None:
        """BMI should be between 10 and 80 for any real patient."""
        db_cursor.execute(
            """
            SELECT COUNT(*) FROM vitals
            WHERE weight_kg IS NOT NULL AND height_cm IS NOT NULL
              AND (weight_kg / ((height_cm / 100.0) * (height_cm / 100.0)))
                  NOT BETWEEN 10.0 AND 80.0
            """
        )
        outliers = db_cursor.fetchone()[0]
        assert outliers == 0, f"{outliers} records have implausible BMI"


# ---------------------------------------------------------------------------
# Respiratory rate
# ---------------------------------------------------------------------------

class TestRespiratoryRateRanges:
    def test_no_rr_below_minimum(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE respiratory_rate IS NOT NULL AND respiratory_rate < 4"
        )
        assert db_cursor.fetchone()[0] == 0

    def test_no_rr_above_maximum(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE respiratory_rate IS NOT NULL AND respiratory_rate > 60"
        )
        assert db_cursor.fetchone()[0] == 0


# ---------------------------------------------------------------------------
# Completeness checks
# ---------------------------------------------------------------------------

class TestDataCompleteness:
    """At least some key vitals should be populated — not all NULL."""

    def test_at_least_one_temperature_recorded(
        self, db_cursor: sqlite3.Cursor
    ) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE temperature_c IS NOT NULL"
        )
        assert db_cursor.fetchone()[0] > 0

    def test_at_least_one_bp_recorded(self, db_cursor: sqlite3.Cursor) -> None:
        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE systolic_bp IS NOT NULL"
        )
        assert db_cursor.fetchone()[0] > 0

    def test_vitals_completeness_rate(self, db_cursor: sqlite3.Cursor) -> None:
        """
        At least 80% of vital records should have heart rate populated.
        Adjust threshold based on your data SLA.
        """
        db_cursor.execute("SELECT COUNT(*) FROM vitals")
        total = db_cursor.fetchone()[0]
        if total == 0:
            pytest.skip("No vitals data")

        db_cursor.execute(
            "SELECT COUNT(*) FROM vitals WHERE heart_rate_bpm IS NOT NULL"
        )
        populated = db_cursor.fetchone()[0]
        completeness = populated / total
        assert completeness >= 0.80, (
            f"Heart rate completeness {completeness:.0%} below 80% threshold"
        )

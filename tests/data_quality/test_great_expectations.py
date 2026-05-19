"""
Great Expectations data quality tests.

These tests validate the patient dataset against a defined expectation suite,
demonstrating how GE integrates into a pytest-based CI pipeline.

The tests use GE's in-memory pandas datasource so no external store is needed.
In production, point the DataContext at your PostgreSQL datasource.

Requires: great-expectations>=0.18
"""

from __future__ import annotations

import pandas as pd
import pytest

try:
    import great_expectations as gx
    from great_expectations.core.batch import RuntimeBatchRequest
    GE_AVAILABLE = True
except ImportError:
    GE_AVAILABLE = False

pytestmark = pytest.mark.skipif(
    not GE_AVAILABLE,
    reason="great-expectations not installed",
)


# ---------------------------------------------------------------------------
# Sample dataset fixture
# ---------------------------------------------------------------------------

@pytest.fixture()
def patient_df() -> pd.DataFrame:
    """
    Representative patient dataset for GE validation.
    Mirrors the shape of data produced by the ingestion pipeline.
    """
    return pd.DataFrame(
        {
            "patient_id": [
                "pat-001", "pat-002", "pat-003", "pat-004", "pat-005"
            ],
            "mrn": [
                "MRN-AAAA0001", "MRN-BBBB0002", "MRN-CCCC0003",
                "MRN-DDDD0004", "MRN-EEEE0005",
            ],
            "facility_id": [
                "FAC-001", "FAC-001", "FAC-002", "FAC-001", "FAC-002"
            ],
            "blood_type": ["O+", "A+", None, "B-", "AB+"],
            "source_system": [
                "EHR-EPIC", "EHR-EPIC", "EHR-CERNER",
                "EHR-EPIC", "EHR-CERNER",
            ],
            "temperature_c": [37.1, 38.5, 36.8, 37.0, 36.9],
            "heart_rate_bpm": [68, 95, 72, 80, 65],
            "systolic_bp": [118, 145, 122, 130, 115],
            "diastolic_bp": [76, 92, 80, 85, 75],
            "spo2_pct": [99.0, 96.0, 98.5, 97.0, 99.5],
            "weight_kg": [72.5, 85.0, 60.0, 90.0, 55.0],
            "height_cm": [170.0, 175.0, 162.0, 180.0, 158.0],
        }
    )


@pytest.fixture()
def ge_context():
    """Ephemeral in-memory GE DataContext."""
    context = gx.get_context(mode="ephemeral")
    return context


# ---------------------------------------------------------------------------
# Column existence expectations
# ---------------------------------------------------------------------------

class TestColumnExistence:
    def test_required_columns_exist(self, patient_df: pd.DataFrame) -> None:
        required = {
            "patient_id", "mrn", "facility_id", "source_system",
            "temperature_c", "heart_rate_bpm", "systolic_bp", "diastolic_bp",
        }
        missing = required - set(patient_df.columns)
        assert not missing, f"Missing columns: {missing}"


# ---------------------------------------------------------------------------
# GE expectation suite — run via pandas validator
# ---------------------------------------------------------------------------

class TestGreatExpectationsPatientSuite:
    """
    Runs a curated expectation suite against the patient DataFrame.
    Each test maps to a named GE expectation for traceability.
    """

    def _get_validator(self, context, df: pd.DataFrame):
        ds = context.sources.add_pandas("patient_source")
        asset = ds.add_dataframe_asset("patient_asset")
        batch_request = asset.build_batch_request(dataframe=df)
        return context.get_validator(batch_request=batch_request)

    def test_patient_id_unique(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_unique("patient_id")
        assert result.success, "patient_id contains duplicates"

    def test_patient_id_not_null(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_not_be_null("patient_id")
        assert result.success

    def test_mrn_not_null(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_not_be_null("mrn")
        assert result.success

    def test_mrn_matches_pattern(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_match_regex(
            "mrn", r"^MRN-[A-Z0-9]+$"
        )
        assert result.success, f"MRN format violations: {result.result}"

    def test_facility_id_in_known_set(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_in_set(
            "facility_id", ["FAC-001", "FAC-002"]
        )
        assert result.success

    def test_source_system_in_known_set(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_in_set(
            "source_system", ["EHR-EPIC", "EHR-CERNER", "EHR-MEDITECH"]
        )
        assert result.success

    def test_temperature_in_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_between(
            "temperature_c", min_value=30.0, max_value=45.0
        )
        assert result.success, f"Temperature out of range: {result.result}"

    def test_heart_rate_in_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_between(
            "heart_rate_bpm", min_value=20, max_value=300
        )
        assert result.success

    def test_systolic_bp_in_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_between(
            "systolic_bp", min_value=50, max_value=300
        )
        assert result.success

    def test_diastolic_bp_in_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_between(
            "diastolic_bp", min_value=20, max_value=200
        )
        assert result.success

    def test_spo2_in_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_between(
            "spo2_pct", min_value=50.0, max_value=100.0
        )
        assert result.success

    def test_weight_in_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_between(
            "weight_kg", min_value=0.5, max_value=700.0
        )
        assert result.success

    def test_height_in_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_be_between(
            "height_cm", min_value=20.0, max_value=280.0
        )
        assert result.success

    def test_row_count_within_expected_range(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_table_row_count_to_be_between(
            min_value=1, max_value=100_000
        )
        assert result.success

    def test_blood_type_null_rate_acceptable(
        self, ge_context, patient_df: pd.DataFrame
    ) -> None:
        """Blood type is optional — allow up to 30% null."""
        validator = self._get_validator(ge_context, patient_df)
        result = validator.expect_column_values_to_not_be_null(
            "blood_type", mostly=0.70
        )
        assert result.success, (
            f"Blood type null rate too high: {result.result}"
        )


# ---------------------------------------------------------------------------
# Data profiling smoke test
# ---------------------------------------------------------------------------

class TestDataProfiling:
    def test_dataframe_has_expected_shape(
        self, patient_df: pd.DataFrame
    ) -> None:
        assert patient_df.shape[0] > 0, "DataFrame is empty"
        assert patient_df.shape[1] >= 10, "Fewer columns than expected"

    def test_no_fully_null_columns(self, patient_df: pd.DataFrame) -> None:
        fully_null = [
            col for col in patient_df.columns
            if patient_df[col].isna().all()
        ]
        assert not fully_null, f"Fully null columns: {fully_null}"

    def test_numeric_columns_have_no_negative_vitals(
        self, patient_df: pd.DataFrame
    ) -> None:
        vital_cols = [
            "temperature_c", "heart_rate_bpm", "systolic_bp",
            "diastolic_bp", "spo2_pct", "weight_kg", "height_cm",
        ]
        for col in vital_cols:
            negatives = (patient_df[col] < 0).sum()
            assert negatives == 0, f"{col} has {negatives} negative values"

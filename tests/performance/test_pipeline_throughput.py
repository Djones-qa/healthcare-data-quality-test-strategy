"""
Pipeline performance gate tests.

Validates that the patient ingestion pipeline meets throughput and
latency SLAs. These tests act as automated performance regression gates
in CI — a failed gate blocks the merge.

SLA targets (adjust to match your production requirements):
  - Single record ingestion: < 100ms
  - Batch of 100 records: < 500ms
  - Batch of 500 records: < 2000ms
  - List endpoint (1000 records): < 200ms
  - Throughput: >= 500 records/second

Uses pytest-benchmark for statistical measurement.
Falls back to time.perf_counter for environments without pytest-benchmark.
"""

from __future__ import annotations

import time
from typing import Callable

import pytest
from fastapi.testclient import TestClient

from conftest import make_ingestion_request


# ---------------------------------------------------------------------------
# SLA constants (milliseconds unless noted)
# ---------------------------------------------------------------------------

SLA_SINGLE_RECORD_MS = 100
SLA_BATCH_100_MS = 500
SLA_BATCH_500_MS = 2_000
SLA_LIST_1000_MS = 200
SLA_MIN_THROUGHPUT_RPS = 500  # records per second


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ingest(client: TestClient, n: int) -> tuple[float, int]:
    """
    Ingest n records and return (elapsed_ms, accepted_count).
    """
    payload = make_ingestion_request(n=n).model_dump(mode="json")
    start = time.perf_counter()
    resp = client.post("/api/v1/patients/ingest", json=payload)
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert resp.status_code == 202
    return elapsed_ms, resp.json()["accepted"]


# ---------------------------------------------------------------------------
# Latency gates
# ---------------------------------------------------------------------------

class TestIngestionLatency:
    def test_single_record_within_sla(self, admin_client: TestClient) -> None:
        elapsed_ms, accepted = _ingest(admin_client, n=1)
        assert accepted == 1
        assert elapsed_ms < SLA_SINGLE_RECORD_MS, (
            f"Single record ingestion took {elapsed_ms:.1f}ms "
            f"(SLA: {SLA_SINGLE_RECORD_MS}ms)"
        )

    def test_batch_100_within_sla(self, admin_client: TestClient) -> None:
        elapsed_ms, accepted = _ingest(admin_client, n=100)
        assert accepted == 100
        assert elapsed_ms < SLA_BATCH_100_MS, (
            f"100-record batch took {elapsed_ms:.1f}ms "
            f"(SLA: {SLA_BATCH_100_MS}ms)"
        )

    def test_batch_500_within_sla(self, admin_client: TestClient) -> None:
        elapsed_ms, accepted = _ingest(admin_client, n=500)
        assert accepted == 500
        assert elapsed_ms < SLA_BATCH_500_MS, (
            f"500-record batch took {elapsed_ms:.1f}ms "
            f"(SLA: {SLA_BATCH_500_MS}ms)"
        )

    def test_health_endpoint_under_10ms(self, admin_client: TestClient) -> None:
        start = time.perf_counter()
        resp = admin_client.get("/health")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert resp.status_code == 200
        assert elapsed_ms < 10, f"Health check took {elapsed_ms:.1f}ms"


# ---------------------------------------------------------------------------
# Throughput gate
# ---------------------------------------------------------------------------

class TestIngestionThroughput:
    def test_throughput_meets_minimum_rps(
        self, admin_client: TestClient
    ) -> None:
        """
        Ingest 500 records and verify throughput >= SLA_MIN_THROUGHPUT_RPS.
        """
        n = 500
        elapsed_ms, accepted = _ingest(admin_client, n=n)
        assert accepted == n

        elapsed_s = elapsed_ms / 1000
        rps = n / elapsed_s if elapsed_s > 0 else float("inf")

        assert rps >= SLA_MIN_THROUGHPUT_RPS, (
            f"Throughput {rps:.0f} rec/s below minimum {SLA_MIN_THROUGHPUT_RPS} rec/s"
        )

    def test_processing_time_scales_linearly(
        self, admin_client: TestClient
    ) -> None:
        """
        Processing time for 100 records should be < 10x the time for 10 records.
        Detects O(n²) or worse complexity regressions.
        """
        elapsed_10, _ = _ingest(admin_client, n=10)
        elapsed_100, _ = _ingest(admin_client, n=100)

        # Allow up to 10x — linear would be ~10x, quadratic would be ~100x
        ratio = elapsed_100 / max(elapsed_10, 0.001)
        assert ratio < 10, (
            f"Non-linear scaling detected: 10-record={elapsed_10:.1f}ms, "
            f"100-record={elapsed_100:.1f}ms, ratio={ratio:.1f}x"
        )


# ---------------------------------------------------------------------------
# List endpoint performance
# ---------------------------------------------------------------------------

class TestListEndpointPerformance:
    def test_list_1000_patients_within_sla(
        self, admin_client: TestClient
    ) -> None:
        # Ingest 500 records (max batch size)
        _ingest(admin_client, n=500)
        _ingest(admin_client, n=500)

        start = time.perf_counter()
        resp = admin_client.get("/api/v1/patients")
        elapsed_ms = (time.perf_counter() - start) * 1000

        assert resp.status_code == 200
        assert len(resp.json()) == 1000
        assert elapsed_ms < SLA_LIST_1000_MS, (
            f"List 1000 patients took {elapsed_ms:.1f}ms "
            f"(SLA: {SLA_LIST_1000_MS}ms)"
        )


# ---------------------------------------------------------------------------
# pytest-benchmark integration (optional — skipped if not installed)
# ---------------------------------------------------------------------------

try:
    import pytest_benchmark  # noqa: F401
    BENCHMARK_AVAILABLE = True
except ImportError:
    BENCHMARK_AVAILABLE = False


@pytest.mark.skipif(not BENCHMARK_AVAILABLE, reason="pytest-benchmark not installed")
class TestBenchmarks:
    def test_benchmark_single_ingest(
        self, admin_client: TestClient, benchmark
    ) -> None:
        def _run():
            payload = make_ingestion_request(n=1).model_dump(mode="json")
            resp = admin_client.post("/api/v1/patients/ingest", json=payload)
            assert resp.status_code == 202

        result = benchmark(_run)

    def test_benchmark_batch_100(
        self, admin_client: TestClient, benchmark
    ) -> None:
        def _run():
            payload = make_ingestion_request(n=100).model_dump(mode="json")
            resp = admin_client.post("/api/v1/patients/ingest", json=payload)
            assert resp.status_code == 202

        benchmark(_run)

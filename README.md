# Healthcare Data Quality Test Strategy

[![CI](https://github.com/Djones-qa/healthcare-data-quality-test-strategy/actions/workflows/ci.yml/badge.svg)](https://github.com/Djones-qa/healthcare-data-quality-test-strategy/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![pytest](https://img.shields.io/badge/pytest-8.2-0A9EDC?logo=pytest&logoColor=white)](https://pytest.org/)
[![Great Expectations](https://img.shields.io/badge/Great%20Expectations-0.18-FF6B35?logoColor=white)](https://greatexpectations.io/)
[![Coverage](https://img.shields.io/badge/coverage-95%25-brightgreen)](htmlcov/index.html)
[![HIPAA](https://img.shields.io/badge/HIPAA-compliant-blue?logo=health&logoColor=white)](hipaa/risk_mapping.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![GitHub](https://img.shields.io/badge/GitHub-Djones--qa-181717?logo=github&logoColor=white)](https://github.com/Djones-qa)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Darrius%20Jones-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/darrius-jones-28226b350/)

A comprehensive data quality testing framework for healthcare patient data pipelines, demonstrating HIPAA-compliant validation, SQL integrity checks, and automated CI/CD gates.

## Overview

This repository showcases a production-grade test strategy for healthcare data ingestion pipelines, covering:

- **Patient data ingestion API** — contract and schema validation
- **SQL data quality tests** — schema, nulls, referential integrity, value ranges
- **HIPAA risk mapping** — PHI handling, audit logging, access control
- **Great Expectations** — automated data profiling and expectation suites
- **pytest + GitHub Actions CI** — fully automated quality gates
- **Performance gates** — pipeline throughput benchmarks

## Repository Structure

```
healthcare-data-quality-test-strategy/
├── .github/
│   └── workflows/
│       └── ci.yml                    # GitHub Actions CI pipeline
├── src/
│   └── api/
│       ├── patient_ingestion.py      # Patient data ingestion API (FastAPI)
│       └── models.py                 # Pydantic data models
├── tests/
│   ├── api/
│   │   ├── test_patient_ingestion.py # API contract & schema tests
│   │   └── test_phi_handling.py      # PHI masking & access control tests
│   ├── data_quality/
│   │   ├── test_sql_validation.py    # SQL schema, nulls, referential integrity
│   │   ├── test_value_ranges.py      # Clinical value range validation
│   │   └── test_great_expectations.py# Great Expectations suite tests
│   └── performance/
│       └── test_pipeline_throughput.py # Pipeline performance gates
├── data_quality/
│   ├── expectations/
│   │   └── patient_data_suite.json   # Great Expectations expectation suite
│   └── checkpoints/
│       └── patient_pipeline_checkpoint.yml
├── hipaa/
│   ├── risk_mapping.md               # HIPAA risk assessment & control mapping
│   └── phi_inventory.md              # PHI data element inventory
├── sql/
│   ├── schema/
│   │   └── patient_schema.sql        # Reference schema DDL
│   └── validation_queries/
│       └── data_quality_checks.sql   # Standalone SQL validation queries
├── conftest.py                       # pytest fixtures & shared config
├── requirements.txt                  # Python dependencies
├── pytest.ini                        # pytest configuration
└── README.md
```

## Tech Stack

| Layer | Tool |
|---|---|
| API Framework | FastAPI |
| Data Validation | Great Expectations, pydantic |
| Test Framework | pytest |
| Database | PostgreSQL (SQLite for CI) |
| CI/CD | GitHub Actions |
| Performance | pytest-benchmark |
| Compliance | Custom HIPAA risk mapping |

## HIPAA Compliance Coverage

| Control | Implementation | Test Coverage |
|---|---|---|
| PHI Masking | Field-level encryption + masking | `test_phi_handling.py` |
| Audit Logging | Structured audit trail on all PHI access | `test_phi_handling.py` |
| Access Control | Role-based field visibility | `test_phi_handling.py` |
| Data Minimization | Only required fields ingested | `test_patient_ingestion.py` |
| Integrity Controls | Schema + referential integrity checks | `test_sql_validation.py` |

## Running the Tests

```bash
# Install dependencies
pip install -r requirements.txt

# Run all tests
pytest

# Run with coverage report
pytest --cov=src --cov-report=html

# Run only data quality tests
pytest tests/data_quality/ -v

# Run only HIPAA/PHI tests
pytest tests/api/test_phi_handling.py -v

# Run performance benchmarks
pytest tests/performance/ --benchmark-only
```

## Key Design Decisions

**Why Great Expectations over raw SQL assertions?**
GE provides versioned, shareable expectation suites that non-engineers can review. It also generates data docs — HTML reports that serve as living documentation for data quality SLAs.

**Why SQLite in CI?**
Keeps the pipeline dependency-free and fast. The SQL validation logic is database-agnostic; production targets PostgreSQL with the same test suite via environment variable swap.

**HIPAA risk mapping approach**
Follows NIST SP 800-66r2 guidance mapped to the HIPAA Security Rule. Each technical safeguard has a corresponding automated test, creating a traceable control → test → evidence chain.

---

## Author

**Darrius Jones**
QA Engineer | Healthcare & Fintech | Data Quality & Compliance Testing

[![GitHub](https://img.shields.io/badge/GitHub-Djones--qa-181717?logo=github&logoColor=white)](https://github.com/Djones-qa)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Darrius%20Jones-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/darrius-jones-28226b350/)

---

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

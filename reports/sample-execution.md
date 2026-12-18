# Local baseline execution

Actual local run, 18 December 2026 (Python 3.12.16, Linux). Sandbox integration tests run over loopback HTTP with temporary SQLite DBs.

| Metric | Result |
|---|---:|
| Automated tests | 46 |
| Passed | 46 |
| Failed | 0 |
| Skipped | 0 |
| Statement coverage | 91.37% (180 of 197 measured statements) |
| Coverage threshold | 85% — met |
| Modeled risks with all linked cases passing | 9 / 9 |
| Weighted passing-risk coverage | 100% |
| Manual exploratory cases | 5, not run |

Command:
```bash
python -m pytest -q --junitxml=reports/junit.xml --cov=payment_demo --cov-report=term-missing --cov-report=xml:reports/coverage.xml --cov-report=html:reports/htmlcov --cov-fail-under=85
python scripts/risk_coverage.py
```

See [sample risk coverage](sample-risk-coverage.md) and [seeded defect output](seeded-defect-demo.txt).

This is a measured local QA baseline, not a production certification. The remote GitHub Actions workflow, Docker build and Postman runner were not executed. The 46 cases include additional data variations inside subtests; 46 is the test-method count, not a separate count for each data variation.

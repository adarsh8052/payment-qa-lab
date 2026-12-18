# Payment QA Lab

A reproducible **risk-based payment API testing** portfolio project. It includes a local payment sandbox, automated HTTP tests, risk register, test-case catalog, traceability and risk gates, Postman collection, defect-report exercise and CI configuration.

**Local baseline:** 46/46 automated cases passed · 9/9 modeled risks had all linked automated cases pass · 91.37% measured statement coverage (Python 3.12). See [execution evidence](reports/sample-execution.md) and [risk coverage](reports/sample-risk-coverage.md). The GitHub Actions workflow is supplied but has not been run in a remote repository.

> Educational only: all gateway outcomes and bearer tokens are simulated. No real cards, payment service, settlement, financial transactions or sensitive data. Do not expose this development server to the public internet.

## Business workflow

```mermaid
flowchart TD
    A[Create payment] --> B[Validate auth, amount, currency, key]
    B --> C{Duplicate key or order?}
    C -->|Same key and body| D[Replay existing payment]
    C -->|Conflict| E[409 - no new payment]
    C -->|New| F{Simulated gateway outcome}
    F --> G[SUCCEEDED]
    F --> H[DECLINED]
    F --> I[PENDING]
    I --> J[Reconcile]
    J --> G
    J --> H
    G --> K[Partial or full refund]
    K --> L[Check cumulative refundable balance]
    L --> M[Persist refund or reject]
```

### Architecture

- **System under test:** Python HTTP API + SQLite transactional persistence.
- **Gateway simulator:** approve, decline, pending then success/decline.
- **QA:** pytest runs real HTTP against isolated temp databases and ephemeral ports; no server process to start for automation.
- **Evidence:** JUnit, code-coverage HTML/XML, risk-to-test report.
- **CI:** smoke and regression, coverage threshold and risk gate, artifacts, Python 3.11/3.12.

## Quick start

Python 3.11 or 3.12 recommended. No production dependencies.

```bash
python -m venv .venv
# macOS / Linux:
source .venv/bin/activate
# Windows PowerShell (instead of source):
# .venv\Scripts\Activate.ps1

python -m pip install -r requirements-dev.txt
python -m pytest -q
```

On Windows, use `py -3.12` instead of `python` for creating a virtual environment if needed. The suite also runs without third-party dependencies using `python -m unittest discover -v` (no pytest reports or markers).

### Generate fresh QA evidence

```bash
python -m pytest -m smoke -q
python -m pytest --junitxml=reports/junit.xml --cov=payment_demo --cov-report=term-missing --cov-report=xml:reports/coverage.xml --cov-report=html:reports/htmlcov --cov-fail-under=85
python scripts/risk_coverage.py --junit reports/junit.xml --output reports/risk-coverage.md
```

Open `reports/htmlcov/index.html` for statement coverage. Read `reports/risk-coverage.md` for the actual risk gate. The full regression run is necessary for this gate; smoke-only evidence is intentionally insufficient.

### Start the sandbox for Postman / curl

In another terminal (the standard library is all the server needs):

```bash
python -m payment_demo.server --port 8080 --db data/payments.sqlite3
```

Health and an approved payment (Unix shell syntax):

```bash
curl http://127.0.0.1:8080/health

curl -X POST http://127.0.0.1:8080/payments \
  -H "Authorization: Bearer merchant-a-demo-token" \
  -H "Idempotency-Key: example-key-001" \
  -H "Content-Type: application/json" \
  -d '{"order_id":"example-order-001","amount_minor":10000,"currency":"INR","gateway_scenario":"approve"}'
```

Repeat the request with the **same key and body** to observe 200 with the same payment ID. Change the amount with the same key to observe 409. Use a new order/key for a genuinely new payment. The API uses integer minor units (10000 INR minor units = ₹100.00).

Import [the Postman collection](postman/payment-qa-lab.postman_collection.json) and run the collection in numbered order starting with health. It creates unique run IDs, stores returned IDs and includes HTTP/business assertions. The collection is validated JSON; Postman itself was not executed in the supplied baseline. Detailed contracts: [API contract](docs/api_contract.md).

Stop the service with Ctrl+C. Delete **only your disposable local** `data/payments.sqlite3` while stopped if you want to reset the demo; automated tests always create separate temp DBs.

### Optional Docker run

```bash
docker build -t payment-qa-lab .
docker run --rm -p 127.0.0.1:8080:8080 payment-qa-lab
```

Container data is ephemeral unless you configure storage; Docker build/run is supplied but was not executed for the included baseline.

## Risk-based coverage

| Risk | Critical/high coverage focus |
|---|---|
| R01 – incorrect transaction status | Approval and exact readback |
| R02 – incorrect amount/currency | Minor-unit boundaries and invalid types |
| R03 – duplicate payments | Replays, conflicts, concurrent requests |
| R04 – ambiguous gateway result | Pending outcome and idempotent reconciliation |
| R05 – duplicate/excessive refunds | Partial/full, retries, cumulative and concurrent limits |
| R06 – unauthorized access | Invalid tokens, merchant isolation, no side effects |
| R07 – malformed input / exposure | HTTP errors and public response schema |
| R08 – lost records/race conditions | Persistence across restart, concurrent writes |
| R09 – health availability (medium) | Health smoke |

Likelihood × impact determines priority. See [test plan](docs/test_plan.md), [risk register CSV](docs/risk_register.csv) and [test cases / traceability CSV](docs/test_cases.csv). Passing all modeled risk links is not evidence of zero remaining risk; the project excludes real payment services, browser testing, load capacity and formal security assurance.

## Deliberate defect detection

```bash
python scripts/mutation_demo.py
```

This intentionally breaks the refund invariant **in a temporary copy only** and checks that TC-025 fails with the expected mismatch. The normal implementation remains unchanged. [Defect report](docs/defect_report.md) · [actual seeded-fault output](reports/seeded-defect-demo.txt).

## Repository structure

```text
payment-qa-lab/
├── .github/workflows/ci.yml     # CI smoke, regression, risk gate
├── payment_demo/server.py       # application under test
├── tests/                       # 46 HTTP test methods and traceability metadata
├── docs/
│   ├── api_contract.md
│   ├── risk_register.csv
│   ├── test_cases.csv           # 46 automated + 5 manual-only
│   ├── manual_execution_template.csv
│   ├── test_plan.md
│   ├── defect_report.md
│   └── portfolio_guide.md
├── postman/                     # 18 ordered API requests
├── scripts/                     # catalog/report/defect helpers
├── reports/                     # actual local baseline and seeded-fault evidence
├── Dockerfile
├── pytest.ini
└── requirements-dev.txt
```

## Portfolio / interview

Follow [portfolio guide](docs/portfolio_guide.md) for GitHub upload commands, suggested resume bullets, and interview talking points. Learn and customize the code before presenting it as your own personal project; don't claim real production payment testing.

### Next iterations

Add a browser checkout UI and Playwright tests, signed mock webhooks and retry queues, an external gateway test account, richer auth and a dedicated load-test environment. Those are intentionally not included in this API-first baseline.

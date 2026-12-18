# Payment QA Lab — risk-based test plan

## Objective and scope

Validate the local payment service against the business rules in [api_contract.md](api_contract.md). The application uses fake bearer tokens, deterministic gateway outcomes and SQLite, not real cards, funds or gateway accounts. The QA objective is to detect risks that could cause **incorrect, duplicate, unauthorized or unreconciled financial records**.

| In scope | Out of scope / residual risk |
|---|---|
| API contract, required fields, amount/currency boundaries | Real gateway, banking network, 3-D Secure, fraud systems |
| Payment states, retry idempotency, duplicate order protection | Real settlement, payout, chargeback, tax or FX logic |
| Partial/full refunds, excessive and duplicate refunds | Production key management, PCI compliance, penetration testing |
| Auth boundary, merchant isolation, response field exposure | Browser/UI tests and accessibility |
| Bounded HTTP concurrency and DB persistence | Load capacity, latency SLA, distributed/multi-node recovery |

## Strategy and prioritization

1. Define the business rule.
2. Identify a failure mode and score likelihood and impact on a 1–5 scale.
3. Multiply likelihood × impact. Illustrative values: 1 negligible/rare, 5 severe/very likely. Scores are planning assumptions for this demo, not observed incident likelihood.
4. Classify **Critical 20–25; High 12–19; Medium 6–11; Low 1–5**.
5. Test critical risks first, using positive, negative, boundary, state-machine, concurrency, ownership and recovery tests.
6. Link tests to risks and verify coverage through pytest JUnit evidence, not by counting test cases alone.
7. Record untested scope and failed/skipped/missing tests as residual risk.

The [risk register](risk_register.csv) has nine risks. The [case catalog](test_cases.csv) implements traceability with case IDs, risk IDs, priority, preconditions, actions, expected outcomes and automation references. Select `TC-` rows for regression and `MT-` rows for manual exploration.

## Test design techniques

| Technique | Concrete application |
|---|---|
| Equivalence partitioning | Supported vs unsupported currency; valid vs invalid auth |
| Boundary value analysis | 0, 1, maximum 1,000,000, maximum+1 minor units |
| State transition | Pending → success / decline; final state cannot be changed by reconciliation |
| Decision table | Refund only if payment successful and refund total stays within original amount |
| Negative testing | Malformed JSON, unsupported method/content type, missing key and required fields |
| Race-condition checks | Five simultaneous same-key requests and distinct-key excessive refunds |
| Recovery | Stop and restart server against same SQLite DB; replay original keys |
| Data integrity | Compare exact returned amount, currency, payment IDs and refund total |
| Access control | Auth required; other merchant receives not-found without side effects |

## Test execution

- **Smoke:** six high-value checks, run before the full suite.
- **Regression:** all 46 automated case IDs (several exercise multiple data partitions using subtests).
- **Manual exploration:** five additional manual-only rows, not recorded as executed.
- **Environment:** Python 3.11/3.12, local HTTP, SQLite, ephemeral test port/temp database per test, no external connectivity.
- **Test data:** synthetic orders, fixed fake tokens, integer minor units; no sensitive payment data.
- **Tools:** pytest, unittest-compatible HTTP tests, pytest-cov, Postman, GitHub Actions.

### Entry criteria

- Testable API contract and stable local sandbox.
- Python installed, dependencies installed for pytest.
- Case IDs and risk links present.
- Clean test environment and synthetic data.

### Exit criteria for this demo

- Smoke and regression pass without skipped cases.
- Every cataloged automated case has a passing JUnit result.
- Every documented risk has at least one executed, passing linked automated test and **all** its linked automated tests pass.
- Statement coverage reaches the project-defined threshold of 85%.
- No unresolved critical/high automated failures; any manual findings get documented.
- Manual exploratory tasks and out-of-scope risk are reviewed separately. Passing automated gates does not certify a real payment system.

## Metrics

- Test pass rate = passed / cataloged automated cases.
- Risk execution coverage = risks with at least one executed linked test / identified risks.
- Fully passing risk coverage = risks whose linked automated cases all passed / identified risks.
- Weighted passing risk coverage = sum of risk scores for fully passing risks / total risk scores.
- Statement/code coverage = executed measured statements / all measured statements; distinct from risk coverage.

Use `scripts/risk_coverage.py` to join JUnit results to the case catalog and risk register and fail when evidence is missing, inconsistent, skipped or failed. The supplied baseline is local evidence only.

## Defect handling

Record reproducible steps, environment, expected vs actual, severity, priority, risk/case IDs and evidence. Triage with stakeholders; verify a fix by rerunning the failing case and regression. See [defect_report.md](defect_report.md) for an explicitly seeded lab defect and [manual_execution_template.csv](manual_execution_template.csv) for exploration.

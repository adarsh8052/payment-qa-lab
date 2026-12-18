# Defect reporting exercise

**This is a deliberately seeded defect in an isolated temporary copy**, not an unresolved issue or a defect discovered in a real payment platform. Run `python scripts/mutation_demo.py` after installing dev dependencies. The script replaces the cumulative refund validation with an incorrect per-request-only validation, runs TC-025, and discards the altered copy.

| Field | Value |
|---|---|
| Defect ID | DEMO-001 |
| Summary | Cumulative refund can exceed paid amount under intentionally faulty rule |
| Risk / test | R05 / TC-025 |
| Severity / priority | Critical / P1 (illustrative business assessment) |
| Environment | Local sandbox; isolated seeded mutant; Python/pytest |
| Preconditions | Successful payment for 1000 minor units, valid demo merchant token |
| Steps | Refund 400 with key A, then attempt refund 601 with key B for same payment |
| Expected | Second refund 409 REFUND_EXCEEDS_AVAILABLE, refunded total remains 400 |
| Actual (seeded run) | 201 returned for the second refund; test fails on HTTP status |
| Root cause (seeded) | Validation compares only the new refund, not cumulative total |
| Fix / verification | Check existing total + amount against payment amount within the transaction; normal implementation passes TC-025 and full regression |
| Evidence | [seeded-defect-demo.txt](../reports/seeded-defect-demo.txt); baseline [sample-execution.md](../reports/sample-execution.md) |

## Template for future defects

- Title:
- Environment/build:
- Risk and test case:
- Preconditions/test data:
- Reproduction steps:
- Expected:
- Actual:
- Severity and priority:
- Evidence/log:
- Status and fix:
- Retest/regression result:

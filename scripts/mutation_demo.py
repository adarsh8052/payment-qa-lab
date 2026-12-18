"""Inject a single known defect into an isolated copy and verify that TC-025 detects it."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = "if refunded + amount > row[\"amount_minor\"]:"
MUTANT = "if amount > row[\"amount_minor\"]:  # INTENTIONAL MUTATION"
TEST = "tests/test_refunds.py::RefundTests::test_over_refund_rejected_without_mutation"

with TemporaryDirectory() as temp:
    target = Path(temp)
    for package in ("payment_demo", "tests"):
        shutil.copytree(ROOT / package, target / package, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "pytest.ini", target / "pytest.ini")
    file = target / "payment_demo/server.py"
    code = file.read_text()
    if code.count(ORIGINAL) != 1:
        raise SystemExit("Could not locate exactly one target rule; mutation was not run.")
    file.write_text(code.replace(ORIGINAL, MUTANT))
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", TEST], cwd=target,
                            capture_output=True, text=True)
    print("Seeded defect: cumulative refund check replaced with single-refund amount check.")
    print("Case: TC-025 | Risk: R05 | Intentional fault in temporary copy only.")
    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    if result.returncode == 1 and "201 != 409" in result.stdout:
        print("RESULT: Seeded defect detected; expected 409 but received 201.")
    else:
        raise SystemExit("RESULT: Mutation demo did not detect the expected failure.")

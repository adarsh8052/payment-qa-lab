"""Expose traceability and smoke selection in pytest/JUnit without changing unittest."""
import pytest

SMOKE = {"TC-001", "TC-009", "TC-016", "TC-023", "TC-035", "TC-034"}


def pytest_collection_modifyitems(items):
    seen = set()
    for item in items:
        case_id = getattr(item.obj, "case_id", None)
        risks = getattr(item.obj, "risks", ())
        if not case_id or not risks:
            raise pytest.UsageError(f"Missing case/risk metadata: {item.nodeid}")
        if case_id in seen:
            raise pytest.UsageError(f"Duplicate case ID: {case_id}")
        seen.add(case_id)
        item.user_properties.append(("case_id", case_id))
        item.user_properties.append(("risk_ids", ";".join(risks)))
        item.add_marker(pytest.mark.risk(*risks))
        if case_id in SMOKE:
            item.add_marker(pytest.mark.smoke)

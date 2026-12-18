"""Join JUnit results to the risk register and test catalog; fail on missing/unpassed cases."""
from __future__ import annotations
import argparse
import csv
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def generate(junit, output):
    risks = read_csv(ROOT / "docs/risk_register.csv")
    cases = read_csv(ROOT / "docs/test_cases.csv")
    registry = {r["risk_id"]: r for r in risks}
    catalog = {c["case_id"]: c for c in cases}
    automated = {k: v for k, v in catalog.items() if v["automation"] == "Automated"}
    problems = []
    if len(registry) != len(risks) or len(catalog) != len(cases):
        problems.append("Duplicate risk or case IDs in documentation.")
    for risk in risks:
        score = int(risk["likelihood"]) * int(risk["impact"])
        priority = "Critical" if score >= 20 else "High" if score >= 12 else "Medium" if score >= 6 else "Low"
        if int(risk["score"]) != score or risk["priority"] != priority:
            problems.append(f"Invalid score/priority: {risk['risk_id']}")
    results = {}
    for test in ET.parse(junit).iter("testcase"):
        props = {p.attrib["name"]: p.attrib.get("value", "") for p in test.findall("./properties/property")}
        case_id = props.get("case_id")
        if case_id not in automated or case_id in results:
            problems.append(f"Unknown or duplicate executed case: {case_id!r}")
            continue
        linked = set(props.get("risk_ids", "").split(";"))
        if linked != set(automated[case_id]["risk_ids"].split(";")):
            problems.append(f"{case_id}: JUnit risk metadata differs from catalog.")
        outcome = ("ERROR" if test.find("error") is not None else
                   "FAILED" if test.find("failure") is not None else
                   "SKIPPED" if test.find("skipped") is not None else "PASSED")
        results[case_id] = outcome
    for case_id, case in catalog.items():
        links = set(case["risk_ids"].split(";"))
        if not links <= registry.keys():
            problems.append(f"{case_id} references unknown risks: {links - registry.keys()}")
    for case_id in automated:
        if results.get(case_id) != "PASSED":
            problems.append(f"{case_id}: {results.get(case_id, 'NOT RUN')}")
    covered = 0
    fully_passed = 0
    total_weight = sum(int(r["score"]) for r in risks)
    passed_weight = 0
    lines = ["# Risk coverage report", "",
             "Coverage measures documented risk-to-test links, not financial loss prevented or production readiness.", "",
             "| Risk | Priority | Score | Automated cases | Executed | Passed | Status |",
             "|---|---|---:|---:|---:|---:|---|"]
    for risk in risks:
        rid = risk["risk_id"]
        linked = [cid for cid, c in automated.items() if rid in c["risk_ids"].split(";")]
        executed = sum(results.get(cid) in {"PASSED", "FAILED", "ERROR"} for cid in linked)
        passed = sum(results.get(cid) == "PASSED" for cid in linked)
        if executed:
            covered += 1
        all_passed = bool(linked) and passed == len(linked)
        if all_passed:
            fully_passed += 1
            passed_weight += int(risk["score"])
        else:
            problems.append(f"{rid}: risk not fully passed.")
        status = "PASS" if all_passed else "OPEN"
        lines.append(f"| {rid} | {risk['priority']} | {risk['score']} | {len(linked)} | {executed} | {passed} | {status} |")
    lines += ["", f"- Cataloged automated test cases: **{len(automated)}**",
              f"- Passed automated test cases: **{sum(x == 'PASSED' for x in results.values())} / {len(automated)}**",
              f"- Risks with at least one executed automated case: **{covered} / {len(risks)}**",
              f"- Risks with all linked automated cases passing: **{fully_passed} / {len(risks)}**",
              f"- Weighted passing-risk coverage: **{100 * passed_weight / total_weight:.1f}%** ({passed_weight}/{total_weight} score points)",
              "- Manual-only exploratory cases are listed separately and not counted as executed.",
              "", "## Traceability details", "", "| Case | Risks | Result |", "|---|---|---|"]
    for cid, c in automated.items():
        lines.append(f"| {cid} | {c['risk_ids']} | {results.get(cid, 'NOT RUN')} |")
    lines += ["", "## Gate", "", "**PASS**" if not problems else "**FAIL**"]
    lines.extend(f"- {p}" for p in problems)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Risk gate: {'PASS' if not problems else 'FAIL'}; report: {output}")
    return 1 if problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, default=ROOT / "reports/junit.xml")
    parser.add_argument("--output", type=Path, default=ROOT / "reports/risk-coverage.md")
    args = parser.parse_args()
    try:
        sys.exit(generate(args.junit, args.output))
    except (OSError, ET.ParseError, KeyError, ValueError) as exc:
        print(f"Risk gate could not read valid evidence: {exc}", file=sys.stderr)
        sys.exit(1)

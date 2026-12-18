"""Refresh manual steps + risk-to-case traceability from documented case data and source metadata."""
import ast
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Explicit inputs/actions and expectations for each automated test.
DETAILS = {
"TC-001": ("Approved payment and read back", "Create order with INR 12345, approve; GET returned ID.", "201 SUCCEEDED; exact order/amount/currency; lookup matches."),
"TC-002": ("Decline", "Create with gateway_scenario=decline; reconcile; attempt refund.", "201 DECLINED; stays declined; refund 409."),
"TC-003": ("Supported currencies and minimum", "Create distinct orders with amount_minor=1 for INR, USD, EUR.", "201 for each; exact currency and amount."),
"TC-004": ("Maximum amount", "Create approved order for 1000000 minor units.", "201, amount unchanged."),
"TC-005": ("Invalid amounts", "Submit 0, -1, 1000001, 1.25, string, boolean, null, array and object.", "400 INVALID_REQUEST for all."),
"TC-006": ("Unsupported currencies", "Submit GBP, inr, empty, null, array and object currency values.", "400 INVALID_REQUEST."),
"TC-007": ("Required/extra fields", "Omit each required field in turn; send extra card_number field with fake value.", "400 INVALID_REQUEST; card data not accepted."),
"TC-008": ("Invalid gateway scenario", "Submit unknown, null, array and object gateway_scenario.", "400 INVALID_REQUEST."),
"TC-009": ("Idempotent replay", "Create payment; repeat exact body and Idempotency-Key.", "201 then 200; same payment ID and view."),
"TC-010": ("Key conflict", "Reuse key changing amount, currency, scenario or order; GET original.", "409 IDEMPOTENCY_CONFLICT; original unchanged."),
"TC-011": ("Order uniqueness", "Repeat same order with a different key.", "201 then 409 ORDER_ALREADY_EXISTS."),
"TC-012": ("Concurrent payment retries", "Send 5 matched requests simultaneously with same key/body.", "One 201, four 200; one payment ID."),
"TC-013": ("Concurrent repeated order", "Send 5 simultaneous requests for one order with different keys.", "One 201, four 409 ORDER_ALREADY_EXISTS."),
"TC-014": ("Invalid payment keys", "Send absent, empty, spaced and 65-character idempotency keys.", "400 INVALID_REQUEST."),
"TC-015": ("Invalid order IDs", "Send empty, spaced, 65-character, null, numeric and array order IDs.", "400 INVALID_REQUEST."),
"TC-016": ("Timeout then success", "Create timeout_success; read pending; try refund; reconcile; GET.", "PENDING, refund 409; reconcile SUCCEEDED; exact amount."),
"TC-017": ("Timeout then decline", "Create timeout_decline; reconcile twice.", "PENDING then DECLINED; repeated reconciliation unchanged."),
"TC-018": ("Payment retry after resolution", "Create timeout_success, reconcile, replay original create.", "200 with same ID and final SUCCEEDED state."),
"TC-019": ("Concurrent reconciliation", "Send 5 reconcile requests simultaneously for timeout_success.", "All 200 SUCCEEDED; one stable payment ID."),
"TC-020": ("Tenant-local uniqueness", "Create same order/key as merchants A and B.", "Both 201 with distinct IDs."),
"TC-021": ("Payment restart persistence", "Create payment; stop and restart server using same DB; GET and replay.", "Stored payment unchanged; replay 200 same ID."),
"TC-022": ("Final success remains final", "Create approve payment, then reconcile.", "200 original SUCCEEDED view."),
"TC-023": ("Full refund", "Create 1000 payment; refund 1000; GET payment.", "201 refund; refunded=1000, FULL."),
"TC-024": ("Multiple partial refunds", "Refund 250 then 750 on 1000 payment; GET after each.", "PARTIAL 250 followed by FULL 1000."),
"TC-025": ("Over-refund", "Refund 400 on 1000 payment; try 601; GET.", "409 REFUND_EXCEEDS_AVAILABLE and refunded=400."),
"TC-026": ("Refund retry", "Refund 500 on 1000 payment; repeat same key and body.", "201 then 200 same refund ID; refunded=500."),
"TC-027": ("Refund key conflict", "Refund 300; reuse key for 400.", "409 IDEMPOTENCY_CONFLICT; refunded=300."),
"TC-028": ("Invalid refund amounts", "Try 0, -1, string, decimal, boolean, null and >maximum.", "400 each; zero refunded."),
"TC-029": ("Concurrent excessive refunds", "Send 5 distinct refund keys for 600 each on 1000 payment.", "One 201, four 409; refunded=600."),
"TC-030": ("Concurrent identical refunds", "Send 5 simultaneous 250 refunds with same key on 1000 payment.", "One 201, four 200; one refund ID; refunded=250."),
"TC-031": ("Refund missing key", "Refund without Idempotency-Key.", "400 INVALID_REQUEST."),
"TC-032": ("Refund reconciled success", "Create timeout_success; reconcile then full refund.", "SUCCEEDED then 201 refund; FULL."),
"TC-033": ("Refund restart persistence", "Refund 300; restart with same DB; GET and replay.", "Refunded=300; replay 200 with same refund ID."),
"TC-034": ("Public health smoke", "GET /health without auth.", "200 JSON status=ok."),
"TC-035": ("Missing auth on create", "Create without token; retry with valid token using same key.", "401 then 201; unauthorized call had no side effect."),
"TC-036": ("Invalid auth", "Create with invalid bearer token.", "401 UNAUTHORIZED."),
"TC-037": ("Cross-merchant lookup", "Create as A then GET as B.", "404 NOT_FOUND."),
"TC-038": ("Cross-merchant mutations", "Create pending as A; reconcile as B; then A; attempt refund as B.", "404 for B; state/amount unchanged by B."),
"TC-039": ("Unauthenticated reads and writes", "GET, reconcile and refund without token.", "401 UNAUTHORIZED for each."),
"TC-040": ("Malformed JSON", "Send invalid JSON and JSON array.", "400 INVALID_REQUEST."),
"TC-041": ("Wrong content type", "POST text/plain.", "415 UNSUPPORTED_MEDIA_TYPE."),
"TC-042": ("Oversized body", "Send 17000 ASCII bytes.", "413 INVALID_REQUEST."),
"TC-043": ("Unknown IDs and paths", "GET/reconcile/refund a non-existent payment; GET unknown path.", "404 NOT_FOUND."),
"TC-044": ("Unsupported method", "GET /payments/<valid-id>/refunds.", "405 METHOD_NOT_ALLOWED."),
"TC-045": ("Response data exposure", "Get successful payment and refund responses; inspect keys.", "Only documented public fields; no merchant, key, scenario or token."),
"TC-046": ("Invalid request and key reuse", "Send invalid amount with key then valid request with same key.", "400 then 201; invalid request did not reserve key."),
}
MANUAL = [
("MT-001", "R03;R04", "Exploratory: pending payment retries", "Run Postman timeout request, repeat before and after reconciliation; inspect timeline and IDs.", "One payment ID across retry; only reconciliation resolves outcome."),
("MT-002", "R05", "Exploratory: refund sequencing", "Try 1-unit, partial, remaining, then additional refund; read payment after each.", "Refund total never exceeds original amount; final extra refund rejected."),
("MT-003", "R06;R07", "Exploratory: credential isolation", "Use merchant B token on payment created with A; inspect response and error fields.", "No transaction details or token exposed; no changes."),
("MT-004", "R08", "Exploratory: durable DB", "Start demo with named DB, create approved payment and refund; restart with same DB.", "Both payment and refund balance persist."),
("MT-005", "R07;R09", "Exploratory: response metadata", "Inspect response headers of health, successful and invalid requests.", "Content-Type application/json; Cache-Control no-store."),
]
SMOKE = {"TC-001", "TC-009", "TC-016", "TC-023", "TC-035", "TC-034"}

with (ROOT / "docs/risk_register.csv").open(newline="") as file:
    priorities = {r["risk_id"]: r["priority"] for r in csv.DictReader(file)}
rank = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}
rows = []
for file in sorted((ROOT / "tests").glob("test_*.py")):
    tree = ast.parse(file.read_text())
    classes = {method.name: cls.name for cls in tree.body if isinstance(cls, ast.ClassDef) for method in cls.body if isinstance(method, ast.FunctionDef)}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Name) or decorator.func.id != "case":
                continue
            cid, *risks = [ast.literal_eval(x) for x in decorator.args]
            title, steps, expected = DETAILS[cid]
            priority = max((priorities[r] for r in risks), key=rank.get)
            rows.append([cid, ";".join(risks), priority, "Smoke;Regression" if cid in SMOKE else "Regression",
                         "Automated", title, "Sandbox running; valid demo token unless noted", steps, expected,
                         f"tests/{file.name}::{classes[node.name]}::{node.name}"])
assert {row[0] for row in rows} == DETAILS.keys()
for cid, risks, title, steps, expected in MANUAL:
    priority = max((priorities[r] for r in risks.split(";")), key=rank.get)
    rows.append([cid, risks, priority, "Exploratory", "Manual", title,
                 "Sandbox running; Postman or curl", steps, expected, "Not automated; record result manually"])
with (ROOT / "docs/test_cases.csv").open("w", newline="", encoding="utf-8") as file:
    writer = csv.writer(file)
    writer.writerow(["case_id","risk_ids","priority","suite","automation","title","precondition","steps","expected_result","test_reference"])
    writer.writerows(sorted(rows))
print(f"Wrote {len(rows)} catalog entries")

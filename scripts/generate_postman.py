"""Generate a portable Postman Collection v2.1; run requests in order."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
items = []


def request(name, method, route, expected_status, *, body=None, key=None, token="token_a",
            checks=(), setup=()):
    headers = []
    if token:
        headers.append({"key": "Authorization", "value": "Bearer {{" + token + "}}"})
    if key:
        headers.append({"key": "Idempotency-Key", "value": key})
    req = {"method": method, "header": headers, "url": "{{base_url}}" + route}
    if body is not None:
        headers.append({"key": "Content-Type", "value": "application/json"})
        req["body"] = {"mode": "raw", "raw": json.dumps(body, indent=2),
                       "options": {"raw": {"language": "json"}}}
    tests = [f'pm.test("HTTP {expected_status}", () => pm.response.to.have.status({expected_status}));',
             "const data = pm.response.json();", *checks]
    events = [{"listen":"test", "script":{"type":"text/javascript", "exec":tests}}]
    if setup:
        events.insert(0, {"listen":"prerequest","script":{"type":"text/javascript","exec":list(setup)}})
    items.append({"name": name, "request": req, "event": events})


def check(label, expr, expected):
    return f'pm.test({json.dumps(label)}, () => pm.expect({expr}).to.eql({expected}));'


def value(var):
    return f'pm.collectionVariables.get("{var}")'


def save(var, expr):
    return f'if (data.id) pm.collectionVariables.set("{var}", {expr});'


def error(code):
    return check("Expected error code", "data.error.code", json.dumps(code))


approved = {"order_id": "order-{{run_id}}", "amount_minor":10000,
            "currency":"INR", "gateway_scenario":"approve"}
request("01 Health / new run", "GET", "/health", 200, token=None,
        setup=['pm.collectionVariables.set("run_id", Date.now().toString() + "-" + Math.floor(Math.random() * 100000));',
               'pm.collectionVariables.unset("payment_id");',
               'pm.collectionVariables.unset("refund_id");',
               'pm.collectionVariables.unset("pending_id");'],
        checks=[check("Health is ok","data.status",'"ok"')])
request("02 Create approved payment", "POST", "/payments", 201, body=approved, key="pay-{{run_id}}",
        checks=[check("Successful payment","data.status",'"SUCCEEDED"'),check("Exact amount", "data.amount_minor","10000"),save("payment_id","data.id")])
request("03 Identical payment retry", "POST", "/payments", 200, body=approved, key="pay-{{run_id}}",
        checks=[check("Same payment ID","data.id",value("payment_id"))])
request("04 Changed amount with same key", "POST", "/payments", 409,
        body=dict(approved,amount_minor=9999),key="pay-{{run_id}}",checks=[error("IDEMPOTENCY_CONFLICT")])
request("05 Repeated order with new key", "POST", "/payments", 409,
        body=approved,key="other-{{run_id}}",checks=[error("ORDER_ALREADY_EXISTS")])
request("06 Cross-merchant lookup blocked", "GET", "/payments/{{payment_id}}", 404,token="token_b",checks=[error("NOT_FOUND")])
request("07 Missing auth", "GET", "/payments/{{payment_id}}", 401,token=None,checks=[error("UNAUTHORIZED")])
request("08 Partial refund", "POST", "/payments/{{payment_id}}/refunds", 201,body={"amount_minor":2500},key="refund-{{run_id}}",
        checks=[check("Refund exact amount","data.amount_minor","2500"),save("refund_id","data.id")])
request("09 Refund retry", "POST", "/payments/{{payment_id}}/refunds", 200,body={"amount_minor":2500},key="refund-{{run_id}}",
        checks=[check("Same refund ID","data.id",value("refund_id"))])
request("10 Excessive cumulative refund", "POST", "/payments/{{payment_id}}/refunds", 409,body={"amount_minor":7501},key="excess-{{run_id}}",
        checks=[error("REFUND_EXCEEDS_AVAILABLE")])
request("11 Verify refund balance", "GET", "/payments/{{payment_id}}", 200,
        checks=[check("No double refund","data.refunded_amount_minor","2500"),check("Partial refund state","data.refund_status",'"PARTIAL"')])
request("12 Refund remaining", "POST", "/payments/{{payment_id}}/refunds", 201,body={"amount_minor":7500},key="remain-{{run_id}}",
        checks=[check("Refund amount","data.amount_minor","7500")])
request("13 Verify full refund", "GET", "/payments/{{payment_id}}", 200,
        checks=[check("Total refunded","data.refunded_amount_minor","10000"),check("Fully refunded","data.refund_status",'"FULL"')])
pending = dict(approved, order_id="pending-{{run_id}}", gateway_scenario="timeout_success")
request("14 Simulate unknown outcome", "POST", "/payments", 201,body=pending,key="pending-{{run_id}}",
        checks=[check("Pending state","data.status",'"PENDING"'),save("pending_id","data.id")])
request("15 Retry pending request", "POST", "/payments", 200,body=pending,key="pending-{{run_id}}",
        checks=[check("Same payment ID","data.id",value("pending_id")),check("Still pending","data.status",'"PENDING"')])
request("16 Reconcile pending outcome", "POST", "/payments/{{pending_id}}/reconcile", 200,
        checks=[check("Final success","data.status",'"SUCCEEDED"')])
request("17 Reconcile again", "POST", "/payments/{{pending_id}}/reconcile", 200,
        checks=[check("Same ID","data.id",value("pending_id")),check("Final state stable","data.status",'"SUCCEEDED"')])
request("18 Reject invalid amount", "POST", "/payments", 400,body=dict(approved,order_id="invalid-{{run_id}}",amount_minor=0),key="invalid-{{run_id}}",
        checks=[error("INVALID_REQUEST")])
collection = {"info":{"name":"Payment QA Lab — Local Sandbox",
                       "description":"Start the local API, then run requests in numbered order. All tokens and payment outcomes are fake.",
                       "schema":"https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
              "variable":[{"key":"base_url","value":"http://127.0.0.1:8080"},
                          {"key":"token_a","value":"merchant-a-demo-token"},
                          {"key":"token_b","value":"merchant-b-demo-token"},
                          {"key":"run_id","value":""},{"key":"payment_id","value":""},
                          {"key":"refund_id","value":""},{"key":"pending_id","value":""}],
              "item":items}
path = ROOT / "postman/payment-qa-lab.postman_collection.json"
path.write_text(json.dumps(collection, indent=2) + "\n")
print(f"Generated {len(items)} ordered requests")

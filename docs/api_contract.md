# Sandbox API contract

Base URL: `http://127.0.0.1:8080`. All requests except health require `Authorization: Bearer merchant-a-demo-token` or `merchant-b-demo-token`. These are **public, fake sandbox tokens**, not real credentials. Use JSON for create/refund and `Idempotency-Key` on both. Keys/order IDs accept 1–64 ASCII letters, digits, hyphens, underscores or dots. Merchant cannot access another merchant's payments.

## Endpoints

| Method | Path | Expected success |
|---|---|---|
| GET | /health | 200, status ok |
| POST | /payments | 201 created; 200 replay |
| GET | /payments/:id | 200 current payment view |
| POST | /payments/:id/reconcile | 200 current/final view |
| POST | /payments/:id/refunds | 201 created; 200 replay |

### Create payment

```json
{"order_id":"order-001","amount_minor":10000,"currency":"INR","gateway_scenario":"approve"}
```

Integer minor-unit amount (e.g., INR 10000 = ₹100.00), inclusive 1–1,000,000; allowed currencies INR/USD/EUR. No extra fields. Scenario values:

| Input | Initial status | After reconciliation |
|---|---|---|
| approve | SUCCEEDED | SUCCEEDED |
| decline | DECLINED | DECLINED |
| timeout_success | PENDING | SUCCEEDED |
| timeout_decline | PENDING | DECLINED |

Simulated timeout is represented as an accepted pending record, **not** an actual upstream socket timeout. Reconciliation is a local deterministic stub; no money moves. A decline is a valid created record, not an HTTP validation failure.

Payment response fields: `id`, `order_id`, `amount_minor`, `currency`, `status`, `refunded_amount_minor`, `refund_status` (NONE/PARTIAL/FULL). IDs are server-generated 32-character hex strings.

For the same merchant/key, the exact body returns the **current payment view** with 200 and original ID. A changed body returns 409. Different key + same merchant/order returns 409; the simplified lab permits one payment record per order, even after a decline. In real systems, distinguish an order from individual payment attempts.

### Reconcile

No request body needed. Only PENDING transitions to its predetermined gateway outcome. Repeating reconciliation on a final status returns the same current state.

### Refund

```json
{"amount_minor":2500}
```

Requires successful payment. Amount rules match create; currency inherited. Total refunded must not exceed payment amount. Key scope is the payment ID. Exact replay returns same refund ID and 200 even after the balance reaches zero; changed amount under same key returns 409. Response fields: `id`, `payment_id`, `amount_minor`, `status` (SUCCEEDED). Refund ledger is simulated, synchronous and stored in SQLite.

### Error examples

```json
{"error":{"code":"IDEMPOTENCY_CONFLICT","message":"Key already used with a different request"}}
```

| Status | Code | Meaning |
|---:|---|---|
| 400 | INVALID_REQUEST | Invalid types, sizes, keys, required fields or malformed JSON |
| 401 | UNAUTHORIZED | Missing/invalid fake bearer token |
| 404 | NOT_FOUND | Unknown path/payment or inaccessible payment |
| 405 | METHOD_NOT_ALLOWED | Wrong GET/POST method for known payment resource |
| 409 | IDEMPOTENCY_CONFLICT | Changed request reused key |
| 409 | ORDER_ALREADY_EXISTS | Same merchant/order already exists |
| 409 | PAYMENT_NOT_REFUNDABLE | Payment not successful |
| 409 | REFUND_EXCEEDS_AVAILABLE | Amount exceeds remaining balance |
| 413 | INVALID_REQUEST | Body exceeds 16 KiB |
| 415 | UNSUPPORTED_MEDIA_TYPE | Create/refund body is not JSON |

This contract focuses on implemented GET/POST routes. It does not claim comprehensive HTTP hardening or production readiness.

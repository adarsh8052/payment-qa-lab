from tests.helpers import APITest, case, TOKEN_B


class PaymentTests(APITest):
    @case("TC-001", "R01")
    def test_approved_payment_and_lookup(self):
        body = self.payload(amount=12345)
        status, result = self.pay(body)
        self.assertEqual(status, 201)
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertEqual(result["amount_minor"], 12345)
        self.assertEqual(result["currency"], "INR")
        self.assertEqual(result["order_id"], body["order_id"])
        self.assertEqual(result["refunded_amount_minor"], 0)
        self.assertEqual(self.get(result["id"]), (200, result))

    @case("TC-002", "R04")
    def test_decline_is_final_and_not_refundable(self):
        result = self.payment(scenario="decline")
        self.assertEqual(result["status"], "DECLINED")
        self.assertEqual(self.reconcile(result["id"]), (200, result))
        self.error(self.refund(result["id"], 100), 409, "PAYMENT_NOT_REFUNDABLE")

    @case("TC-003", "R02")
    def test_supported_currency_round_trip(self):
        for currency in ("INR", "USD", "EUR"):
            with self.subTest(currency=currency):
                status, result = self.pay(self.payload(amount=1, currency=currency))
                self.assertEqual(status, 201)
                self.assertEqual(result["currency"], currency)
                self.assertEqual(result["amount_minor"], 1)

    @case("TC-004", "R02")
    def test_max_amount_boundary_accepted(self):
        self.assertEqual(self.payment(amount=1_000_000)["amount_minor"], 1_000_000)

    @case("TC-005", "R02")
    def test_invalid_amounts_rejected(self):
        for amount in (0, -1, 1_000_001, 1.25, "100", True, None, [], {}):
            with self.subTest(amount=amount):
                self.error(self.pay(self.payload(amount=amount)), 400, "INVALID_REQUEST")

    @case("TC-006", "R02")
    def test_invalid_currencies_rejected(self):
        for currency in ("GBP", "inr", "", None, [], {}):
            with self.subTest(currency=currency):
                self.error(self.pay(self.payload(currency=currency)), 400, "INVALID_REQUEST")

    @case("TC-007", "R01", "R07")
    def test_missing_and_extra_fields_rejected(self):
        for field in ("order_id", "amount_minor", "currency", "gateway_scenario"):
            with self.subTest(field=field):
                body = self.payload()
                del body[field]
                self.error(self.pay(body), 400, "INVALID_REQUEST")
        body = self.payload()
        body["card_number"] = "not-a-real-card"
        self.error(self.pay(body), 400, "INVALID_REQUEST")

    @case("TC-008", "R07")
    def test_invalid_gateway_scenario_rejected(self):
        for scenario in ("unknown", None, [], {}):
            with self.subTest(scenario=scenario):
                self.error(self.pay(self.payload(scenario=scenario)), 400, "INVALID_REQUEST")

    @case("TC-009", "R03")
    def test_same_key_same_payload_is_replay(self):
        body = self.payload()
        first = self.pay(body, key="retry-1")
        second = self.pay(body, key="retry-1")
        self.assertEqual(first[0], 201)
        self.assertEqual(second, (200, first[1]))

    @case("TC-010", "R03", "R02")
    def test_same_key_changed_payload_conflicts(self):
        body = self.payload()
        _, original = self.pay(body, key="retry-1")
        for changed in (
                dict(body, amount_minor=99), dict(body, currency="USD"),
                dict(body, gateway_scenario="decline"), dict(body, order_id="other-order")):
            with self.subTest(changed=changed):
                self.error(self.pay(changed, key="retry-1"), 409, "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self.get(original["id"]), (200, original))

    @case("TC-011", "R03")
    def test_same_order_different_keys_conflict(self):
        body = self.payload()
        self.assertEqual(self.pay(body, key="first")[0], 201)
        self.error(self.pay(body, key="second"), 409, "ORDER_ALREADY_EXISTS")

    @case("TC-012", "R03", "R08")
    def test_concurrent_same_idempotency_key_creates_once(self):
        body = self.payload()
        results = self.concurrent(5, lambda _: self.pay(body, key="concurrent"))
        self.assertEqual(sorted(status for status, _ in results), [200, 200, 200, 200, 201])
        self.assertEqual(len({data["id"] for _, data in results}), 1)

    @case("TC-013", "R03", "R08")
    def test_concurrent_same_order_different_keys_creates_once(self):
        body = self.payload()
        results = self.concurrent(5, lambda i: self.pay(body, key=f"request-{i}"))
        self.assertEqual(sorted(status for status, _ in results), [201, 409, 409, 409, 409])
        self.assertTrue(all(data["error"]["code"] == "ORDER_ALREADY_EXISTS"
                            for status, data in results if status == 409))

    @case("TC-014", "R03", "R07")
    def test_idempotency_key_validation(self):
        for key in (None, "", "has space", "x" * 65):
            with self.subTest(key=key):
                self.error(self.request("POST", "/payments", self.payload(), key=key),
                           400, "INVALID_REQUEST")

    @case("TC-015", "R06", "R07")
    def test_order_id_validation(self):
        for order in ("", "has space", "x" * 65, None, 5, []):
            with self.subTest(order=order):
                self.error(self.pay(dict(self.payload(), order_id=order)), 400, "INVALID_REQUEST")

    @case("TC-016", "R04")
    def test_unknown_gateway_outcome_stays_pending_until_reconciled(self):
        result = self.payment(scenario="timeout_success")
        self.assertEqual(result["status"], "PENDING")
        self.assertEqual(self.get(result["id"]), (200, result))
        self.error(self.refund(result["id"], 100), 409, "PAYMENT_NOT_REFUNDABLE")
        code, final = self.reconcile(result["id"])
        self.assertEqual(code, 200)
        self.assertEqual(final["status"], "SUCCEEDED")
        self.assertEqual(final["amount_minor"], result["amount_minor"])
        self.assertEqual(self.get(result["id"]), (200, final))

    @case("TC-017", "R04")
    def test_reconciliation_can_resolve_decline(self):
        result = self.payment(scenario="timeout_decline")
        self.assertEqual(result["status"], "PENDING")
        status, final = self.reconcile(result["id"])
        self.assertEqual(status, 200)
        self.assertEqual(final["status"], "DECLINED")
        self.assertEqual(self.reconcile(result["id"]), (200, final))

    @case("TC-018", "R03", "R04")
    def test_retry_after_reconciliation_returns_same_final_payment(self):
        body = self.payload(scenario="timeout_success")
        _, original = self.pay(body, key="pending-1")
        _, final = self.reconcile(original["id"])
        self.assertEqual(final["status"], "SUCCEEDED")
        self.assertEqual(self.pay(body, key="pending-1"), (200, final))

    @case("TC-019", "R04", "R08")
    def test_concurrent_reconciliation_is_consistent(self):
        result = self.payment(scenario="timeout_success")
        outcomes = self.concurrent(5, lambda _: self.reconcile(result["id"]))
        self.assertTrue(all(code == 200 and data["status"] == "SUCCEEDED" for code, data in outcomes))
        self.assertEqual(len({data["id"] for _, data in outcomes}), 1)

    @case("TC-020", "R06")
    def test_merchants_can_use_same_order_and_key_independently(self):
        body = self.payload()
        a = self.pay(body, key="shared")
        b = self.pay(body, key="shared", token=TOKEN_B)
        self.assertEqual((a[0], b[0]), (201, 201))
        self.assertNotEqual(a[1]["id"], b[1]["id"])

    @case("TC-021", "R08")
    def test_transaction_and_idempotency_persist_after_restart(self):
        body = self.payload()
        _, result = self.pay(body, key="persist")
        self.stop_server(self.server, self.thread)
        self.start_server()
        self.assertEqual(self.get(result["id"]), (200, result))
        self.assertEqual(self.pay(body, key="persist"), (200, result))

    @case("TC-022", "R01")
    def test_successful_reconcile_does_not_change_final_state(self):
        result = self.payment()
        self.assertEqual(self.reconcile(result["id"]), (200, result))

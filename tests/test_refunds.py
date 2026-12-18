from tests.helpers import APITest, case


class RefundTests(APITest):
    @case("TC-023", "R05")
    def test_full_refund(self):
        payment = self.payment(amount=1000)
        status, refund = self.refund(payment["id"], 1000)
        self.assertEqual(status, 201)
        self.assertEqual(refund["status"], "SUCCEEDED")
        self.assertEqual(refund["amount_minor"], 1000)
        self.assertEqual(refund["payment_id"], payment["id"])
        _, result = self.get(payment["id"])
        self.assertEqual(result["refunded_amount_minor"], 1000)
        self.assertEqual(result["refund_status"], "FULL")

    @case("TC-024", "R05")
    def test_partial_refunds_accumulate(self):
        payment_id = self.payment(amount=1000)["id"]
        self.assertEqual(self.refund(payment_id, 250)[0], 201)
        _, first = self.get(payment_id)
        self.assertEqual(first["refunded_amount_minor"], 250)
        self.assertEqual(first["refund_status"], "PARTIAL")
        self.assertEqual(self.refund(payment_id, 750)[0], 201)
        _, final = self.get(payment_id)
        self.assertEqual(final["refunded_amount_minor"], 1000)
        self.assertEqual(final["refund_status"], "FULL")

    @case("TC-025", "R05")
    def test_over_refund_rejected_without_mutation(self):
        payment_id = self.payment(amount=1000)["id"]
        self.assertEqual(self.refund(payment_id, 400)[0], 201)
        self.error(self.refund(payment_id, 601), 409, "REFUND_EXCEEDS_AVAILABLE")
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 400)

    @case("TC-026", "R05")
    def test_refund_replay_does_not_double_refund(self):
        payment_id = self.payment(amount=1000)["id"]
        status, refund = self.refund(payment_id, 500, key="refund-retry")
        self.assertEqual(status, 201)
        self.assertEqual(self.refund(payment_id, 500, key="refund-retry"), (200, refund))
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 500)

    @case("TC-027", "R05")
    def test_refund_same_key_different_amount_conflicts(self):
        payment_id = self.payment(amount=1000)["id"]
        self.assertEqual(self.refund(payment_id, 300, key="refund-key")[0], 201)
        self.error(self.refund(payment_id, 400, key="refund-key"), 409, "IDEMPOTENCY_CONFLICT")
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 300)

    @case("TC-028", "R05", "R02")
    def test_invalid_refund_amounts_rejected(self):
        payment_id = self.payment()["id"]
        for amount in (0, -1, "10", 2.5, True, None, 1_000_001):
            with self.subTest(amount=amount):
                self.error(self.refund(payment_id, amount), 400, "INVALID_REQUEST")
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 0)

    @case("TC-029", "R05", "R08")
    def test_concurrent_distinct_refunds_cannot_exceed_balance(self):
        payment_id = self.payment(amount=1000)["id"]
        results = self.concurrent(5, lambda i: self.refund(payment_id, 600, key=f"refund-{i}"))
        self.assertEqual(sorted(status for status, _ in results), [201, 409, 409, 409, 409])
        self.assertTrue(all(data["error"]["code"] == "REFUND_EXCEEDS_AVAILABLE"
                            for status, data in results if status == 409))
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 600)

    @case("TC-030", "R05", "R08")
    def test_concurrent_refund_replays_create_once(self):
        payment_id = self.payment(amount=1000)["id"]
        results = self.concurrent(5, lambda _: self.refund(payment_id, 250, key="same-refund"))
        self.assertEqual(sorted(status for status, _ in results), [200, 200, 200, 200, 201])
        self.assertEqual(len({data["id"] for _, data in results}), 1)
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 250)

    @case("TC-031", "R05", "R07")
    def test_refund_requires_idempotency_key(self):
        payment_id = self.payment()["id"]
        self.error(self.request("POST", f"/payments/{payment_id}/refunds", {"amount_minor": 100}),
                   400, "INVALID_REQUEST")

    @case("TC-032", "R05", "R04")
    def test_reconciled_success_can_be_refunded(self):
        payment_id = self.payment(amount=100, scenario="timeout_success")["id"]
        self.assertEqual(self.reconcile(payment_id)[1]["status"], "SUCCEEDED")
        self.assertEqual(self.refund(payment_id, 100)[0], 201)
        self.assertEqual(self.get(payment_id)[1]["refund_status"], "FULL")

    @case("TC-033", "R05", "R08")
    def test_refunds_persist_and_replay_after_restart(self):
        payment_id = self.payment(amount=1000)["id"]
        _, refund = self.refund(payment_id, 300, key="persistent-refund")
        self.stop_server(self.server, self.thread)
        self.start_server()
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 300)
        self.assertEqual(self.refund(payment_id, 300, key="persistent-refund"), (200, refund))

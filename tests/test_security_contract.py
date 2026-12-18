from tests.helpers import APITest, case, TOKEN_B


class SecurityContractTests(APITest):
    @case("TC-034", "R09")
    def test_health_smoke(self):
        self.assertEqual(self.request("GET", "/health", token=None), (200, {"status": "ok"}))

    @case("TC-035", "R06")
    def test_missing_auth_cannot_create(self):
        body = self.payload()
        self.error(self.pay(body, key="unauth", token=None), 401, "UNAUTHORIZED")
        self.assertEqual(self.pay(body, key="unauth")[0], 201)

    @case("TC-036", "R06")
    def test_invalid_auth_cannot_create(self):
        self.error(self.pay(token="wrong-token"), 401, "UNAUTHORIZED")

    @case("TC-037", "R06")
    def test_cross_merchant_read_returns_not_found(self):
        payment_id = self.payment()["id"]
        self.error(self.get(payment_id, token=TOKEN_B), 404, "NOT_FOUND")

    @case("TC-038", "R06", "R04", "R05")
    def test_cross_merchant_write_cannot_mutate(self):
        payment_id = self.payment(scenario="timeout_success")["id"]
        self.error(self.reconcile(payment_id, token=TOKEN_B), 404, "NOT_FOUND")
        self.assertEqual(self.get(payment_id)[1]["status"], "PENDING")
        self.reconcile(payment_id)
        self.error(self.refund(payment_id, 100, token=TOKEN_B), 404, "NOT_FOUND")
        self.assertEqual(self.get(payment_id)[1]["refunded_amount_minor"], 0)

    @case("TC-039", "R06")
    def test_missing_auth_on_protected_read_write(self):
        payment_id = self.payment()["id"]
        self.error(self.get(payment_id, token=None), 401, "UNAUTHORIZED")
        self.error(self.reconcile(payment_id, token=None), 401, "UNAUTHORIZED")
        self.error(self.refund(payment_id, 10, token=None), 401, "UNAUTHORIZED")

    @case("TC-040", "R07")
    def test_malformed_json_and_array(self):
        self.error(self.request("POST", "/payments", raw="{broken", key="bad-json"),
                   400, "INVALID_REQUEST")
        self.error(self.request("POST", "/payments", body=[], key="array"), 400, "INVALID_REQUEST")

    @case("TC-041", "R07")
    def test_unsupported_media_type(self):
        self.error(self.request("POST", "/payments", raw="abc", key="bad-media",
                                content_type="text/plain"), 415, "UNSUPPORTED_MEDIA_TYPE")

    @case("TC-042", "R07")
    def test_oversized_body(self):
        self.error(self.request("POST", "/payments", raw="x" * 17000, key="large"),
                   413, "INVALID_REQUEST")

    @case("TC-043", "R07")
    def test_unknown_payment_and_endpoint(self):
        unknown = "0" * 32
        self.error(self.get(unknown), 404, "NOT_FOUND")
        self.error(self.reconcile(unknown), 404, "NOT_FOUND")
        self.error(self.refund(unknown, 1), 404, "NOT_FOUND")
        self.error(self.request("GET", "/unknown"), 404, "NOT_FOUND")

    @case("TC-044", "R07")
    def test_wrong_method_on_known_resource(self):
        payment_id = self.payment()["id"]
        self.error(self.request("GET", f"/payments/{payment_id}/refunds"),
                   405, "METHOD_NOT_ALLOWED")

    @case("TC-045", "R06", "R07")
    def test_response_exposes_only_public_fields(self):
        result = self.payment()
        self.assertEqual(set(result), {"id", "order_id", "amount_minor", "currency",
                         "status", "refunded_amount_minor", "refund_status"})
        _, refund = self.refund(result["id"], 1)
        self.assertEqual(set(refund), {"id", "payment_id", "amount_minor", "status"})

    @case("TC-046", "R07", "R03")
    def test_rejected_payload_does_not_reserve_key(self):
        body = self.payload()
        self.error(self.pay(dict(body, amount_minor=0), key="retry-valid"), 400, "INVALID_REQUEST")
        self.assertEqual(self.pay(body, key="retry-valid")[0], 201)

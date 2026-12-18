"""Minimal HTTP test client; no external service or dependencies required."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread, Barrier
import unittest
from uuid import uuid4

from payment_demo.server import make_server

TOKEN_A = "merchant-a-demo-token"
TOKEN_B = "merchant-b-demo-token"


def case(case_id, *risks):
    """Link automated test methods with documented case and risk IDs."""
    def decorate(fn):
        fn.case_id = case_id
        fn.risks = risks
        return fn
    return decorate


class APITest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "test.sqlite3"
        self.start_server()

    def start_server(self):
        self.server = make_server(self.db_path)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server, self.server, self.thread)

    @staticmethod
    def stop_server(server, thread):
        if thread.is_alive():
            server.shutdown()
            thread.join(timeout=5)
        server.server_close()

    def request(self, method, path, body=None, key=None, token=TOKEN_A, raw=None, content_type="application/json"):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        headers = {}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        if key is not None:
            headers["Idempotency-Key"] = key
        data = raw if raw is not None else (json.dumps(body) if body is not None else None)
        if data is not None:
            headers["Content-Type"] = content_type
        try:
            conn.request(method, path, body=data, headers=headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    @staticmethod
    def payload(amount=10000, currency="INR", scenario="approve", order=None):
        return {"order_id": order or uuid4().hex, "amount_minor": amount,
                "currency": currency, "gateway_scenario": scenario}

    def pay(self, body=None, key=None, token=TOKEN_A):
        return self.request("POST", "/payments", self.payload() if body is None else body,
                            key=uuid4().hex if key is None else key, token=token)

    def payment(self, amount=10000, scenario="approve", token=TOKEN_A):
        status, result = self.pay(self.payload(amount=amount, scenario=scenario), token=token)
        self.assertEqual(status, 201, result)
        return result

    def get(self, payment_id, token=TOKEN_A):
        return self.request("GET", f"/payments/{payment_id}", token=token)

    def reconcile(self, payment_id, token=TOKEN_A):
        return self.request("POST", f"/payments/{payment_id}/reconcile", token=token)

    def refund(self, payment_id, amount, key=None, token=TOKEN_A):
        return self.request("POST", f"/payments/{payment_id}/refunds", {"amount_minor": amount},
                            key=uuid4().hex if key is None else key, token=token)

    def error(self, response, expected_status, code):
        status, data = response
        self.assertEqual(status, expected_status, data)
        self.assertEqual(data["error"]["code"], code)
        self.assertTrue(data["error"]["message"])

    @staticmethod
    def concurrent(count, fn):
        barrier = Barrier(count)
        def run(i):
            barrier.wait(timeout=5)
            return fn(i)
        with ThreadPoolExecutor(max_workers=count) as executor:
            return list(executor.map(run, range(count)))

"""Local-only, deterministic payment sandbox. No card data or real money."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4

TOKENS = {"merchant-a-demo-token": "merchant-a", "merchant-b-demo-token": "merchant-b"}
CURRENCIES = {"INR", "USD", "EUR"}
SCENARIOS = {"approve", "decline", "timeout_success", "timeout_decline"}
MAX_AMOUNT = 1_000_000  # minor units
KEY_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,64}")
ID_PATTERN = re.compile(r"[0-9a-f]{32}")
MAX_BODY = 16_384


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def bad(message: str):
    raise APIError(400, "INVALID_REQUEST", message)


class PaymentStore:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS payments (
                    id TEXT PRIMARY KEY, merchant TEXT NOT NULL,
                    order_id TEXT NOT NULL, idem_key TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
                    currency TEXT NOT NULL, scenario TEXT NOT NULL,
                    status TEXT NOT NULL,
                    UNIQUE(merchant, idem_key), UNIQUE(merchant, order_id)
                );
                CREATE TABLE IF NOT EXISTS refunds (
                    id TEXT PRIMARY KEY, payment_id TEXT NOT NULL REFERENCES payments(id),
                    idem_key TEXT NOT NULL, amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
                    UNIQUE(payment_id, idem_key)
                );
            """)

    @contextmanager
    def transaction(self, write: bool = True):
        db = sqlite3.connect(self.db_path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _payment(db, merchant, payment_id):
        row = db.execute("SELECT * FROM payments WHERE merchant=? AND id=?",
                         (merchant, payment_id)).fetchone()
        if row is None:
            raise APIError(404, "NOT_FOUND", "Payment not found")
        return row

    @staticmethod
    def _view(db, row):
        refunded = db.execute(
            "SELECT COALESCE(SUM(amount_minor), 0) FROM refunds WHERE payment_id=?",
            (row["id"],)).fetchone()[0]
        return {
            "id": row["id"], "order_id": row["order_id"],
            "amount_minor": row["amount_minor"], "currency": row["currency"],
            "status": row["status"], "refunded_amount_minor": refunded,
            "refund_status": ("NONE" if not refunded else
                              "FULL" if refunded == row["amount_minor"] else "PARTIAL"),
        }

    def create_payment(self, merchant, key, body):
        if set(body) != {"order_id", "amount_minor", "currency", "gateway_scenario"}:
            bad("Provide order_id, amount_minor, currency and gateway_scenario only")
        order, amount = body["order_id"], body["amount_minor"]
        currency, scenario = body["currency"], body["gateway_scenario"]
        if not isinstance(order, str) or not KEY_PATTERN.fullmatch(order):
            bad("order_id must contain 1-64 letters, digits, dots, underscores or hyphens")
        if type(amount) is not int or not 1 <= amount <= MAX_AMOUNT:
            bad(f"amount_minor must be an integer from 1 to {MAX_AMOUNT}")
        if not isinstance(currency, str) or currency not in CURRENCIES:
            bad("Unsupported currency")
        if not isinstance(scenario, str) or scenario not in SCENARIOS:
            bad("Unsupported gateway scenario")
        request = (order, amount, currency, scenario)
        with self.transaction() as db:
            existing = db.execute(
                "SELECT * FROM payments WHERE merchant=? AND idem_key=?", (merchant, key)
            ).fetchone()
            if existing:
                original = tuple(existing[k] for k in ("order_id", "amount_minor", "currency", "scenario"))
                if original != request:
                    raise APIError(409, "IDEMPOTENCY_CONFLICT", "Key already used with a different request")
                return 200, self._view(db, existing)
            if db.execute("SELECT 1 FROM payments WHERE merchant=? AND order_id=?",
                          (merchant, order)).fetchone():
                raise APIError(409, "ORDER_ALREADY_EXISTS", "Order already has a payment")
            payment_id = uuid4().hex
            status = {"approve": "SUCCEEDED", "decline": "DECLINED"}.get(scenario, "PENDING")
            db.execute("INSERT INTO payments VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (payment_id, merchant, order, key, amount, currency, scenario, status))
            return 201, self._view(db, self._payment(db, merchant, payment_id))

    def get_payment(self, merchant, payment_id):
        with self.transaction(write=False) as db:
            return 200, self._view(db, self._payment(db, merchant, payment_id))

    def reconcile(self, merchant, payment_id):
        """Resolve simulated unknown gateway outcome; final states remain unchanged."""
        with self.transaction() as db:
            row = self._payment(db, merchant, payment_id)
            if row["status"] == "PENDING":
                outcome = "SUCCEEDED" if row["scenario"] == "timeout_success" else "DECLINED"
                db.execute("UPDATE payments SET status=? WHERE id=?", (outcome, payment_id))
            return 200, self._view(db, self._payment(db, merchant, payment_id))

    def refund(self, merchant, payment_id, key, body):
        if set(body) != {"amount_minor"}:
            bad("Provide amount_minor only")
        amount = body["amount_minor"]
        if type(amount) is not int or not 1 <= amount <= MAX_AMOUNT:
            bad(f"amount_minor must be an integer from 1 to {MAX_AMOUNT}")
        with self.transaction() as db:
            row = self._payment(db, merchant, payment_id)
            old = db.execute("SELECT * FROM refunds WHERE payment_id=? AND idem_key=?",
                             (payment_id, key)).fetchone()
            if old:
                if old["amount_minor"] != amount:
                    raise APIError(409, "IDEMPOTENCY_CONFLICT", "Key already used with a different amount")
                return 200, self._refund_view(old)
            if row["status"] != "SUCCEEDED":
                raise APIError(409, "PAYMENT_NOT_REFUNDABLE", "Only successful payments can be refunded")
            refunded = self._view(db, row)["refunded_amount_minor"]
            if refunded + amount > row["amount_minor"]:
                raise APIError(409, "REFUND_EXCEEDS_AVAILABLE", "Refund exceeds remaining amount")
            refund_id = uuid4().hex
            db.execute("INSERT INTO refunds VALUES (?, ?, ?, ?)",
                       (refund_id, payment_id, key, amount))
            return 201, self._refund_view(db.execute(
                "SELECT * FROM refunds WHERE id=?", (refund_id,)).fetchone())

    @staticmethod
    def _refund_view(row):
        return {"id": row["id"], "payment_id": row["payment_id"],
                "amount_minor": row["amount_minor"], "status": "SUCCEEDED"}


class Handler(BaseHTTPRequestHandler):
    server_version = "PaymentQALab/1.0"

    def log_message(self, fmt, *args):
        if not self.server.quiet:
            super().log_message(fmt, *args)

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _send(self, status, payload):
        data = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _merchant(self):
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or auth[7:] not in TOKENS:
            raise APIError(401, "UNAUTHORIZED", "Valid demo bearer token required")
        return TOKENS[auth[7:]]

    def _key(self):
        key = self.headers.get("Idempotency-Key", "")
        if not KEY_PATTERN.fullmatch(key):
            bad("Idempotency-Key must contain 1-64 letters, digits, dots, underscores or hyphens")
        return key

    def _body(self):
        if self.headers.get_content_type() != "application/json":
            raise APIError(415, "UNSUPPORTED_MEDIA_TYPE", "Use application/json")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            bad("Invalid Content-Length")
        if not 1 <= length <= MAX_BODY:
            raise APIError(413 if length > MAX_BODY else 400, "INVALID_REQUEST", "Invalid body length")
        try:
            body = json.loads(self.rfile.read(length))
        except (UnicodeError, ValueError):
            bad("Malformed JSON")
        if not isinstance(body, dict):
            bad("JSON object required")
        return body

    def _dispatch(self, method):
        path = urlsplit(self.path).path
        try:
            if path == "/health" and method == "GET":
                return self._send(200, {"status": "ok"})
            merchant = self._merchant()
            store = self.server.store
            if path == "/payments" and method == "POST":
                status, result = store.create_payment(merchant, self._key(), self._body())
            else:
                match = re.fullmatch(r"/payments/([0-9a-f]{32})(?:/(reconcile|refunds))?", path)
                if not match:
                    raise APIError(404, "NOT_FOUND", "Route not found")
                payment_id, action = match.groups()
                if method == "GET" and action is None:
                    status, result = store.get_payment(merchant, payment_id)
                elif method == "POST" and action == "reconcile":
                    status, result = store.reconcile(merchant, payment_id)
                elif method == "POST" and action == "refunds":
                    status, result = store.refund(merchant, payment_id, self._key(), self._body())
                else:
                    raise APIError(405, "METHOD_NOT_ALLOWED", "Method not allowed")
            self._send(status, result)
        except APIError as exc:
            self._send(exc.status, {"error": {"code": exc.code, "message": exc.message}})


def make_server(db_path, host="127.0.0.1", port=0, quiet=True):
    server = ThreadingHTTPServer((host, port), Handler)
    server.store = PaymentStore(db_path)
    server.quiet = quiet
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--db", default="data/payments.sqlite3")
    args = parser.parse_args()
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    with make_server(args.db, args.host, args.port, quiet=False) as server:
        print(f"Payment QA sandbox: http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

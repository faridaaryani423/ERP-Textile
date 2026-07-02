"""Iteration 14 regression: refactor (server.py -> routers/*) + SSE real-time.
Verifies every REST endpoint still behaves as before AND that GET /events/stream
returns text/event-stream and pushes factory_event on mutations.
"""
import os
import re
import time
import json
import queue
import threading
import pytest
import requests
from pathlib import Path

# Load BASE_URL from frontend/.env (container has no env var)
env = Path("/app/frontend/.env").read_text()
BASE_URL = re.search(r"REACT_APP_BACKEND_URL=(\S+)", env).group(1).rstrip("/")
API = f"{BASE_URL}/api"

OWNER = ("owner@twintextil.co.id", "Owner@2026")
PROD = ("production@twintextil.co.id", "Demo@2026")
WH = ("warehouse@twintextil.co.id", "Demo@2026")
SALES = ("sales@twintextil.co.id", "Demo@2026")
PURCH = ("purchasing@twintextil.co.id", "Demo@2026")
ACCT = ("accounting@twintextil.co.id", "Demo@2026")


def login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=15)
    assert r.status_code == 200, f"login failed {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


def hdr(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def tokens():
    return {
        "owner": login(*OWNER), "production": login(*PROD), "warehouse": login(*WH),
        "sales": login(*SALES), "purchasing": login(*PURCH), "accounting": login(*ACCT),
    }


# ---------- AUTH ----------
class TestAuth:
    def test_login_bad(self):
        r = requests.post(f"{API}/auth/login",
                          json={"email": "nobody@twintextil.co.id", "password": "wrong"})
        assert r.status_code == 401

    def test_me(self, tokens):
        r = requests.get(f"{API}/auth/me", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        assert r.json()["email"] == OWNER[0]
        assert "owner" in r.json()["roles"]

    def test_logout(self, tokens):
        r = requests.post(f"{API}/auth/logout", headers=hdr(tokens["sales"]))
        assert r.status_code == 200

    def test_me_no_token(self):
        assert requests.get(f"{API}/auth/me").status_code in (401, 403)


# ---------- USERS RBAC ----------
class TestUsers:
    def test_list_owner(self, tokens):
        r = requests.get(f"{API}/users", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        assert isinstance(r.json(), list) and len(r.json()) >= 6

    def test_list_non_owner_forbidden(self, tokens):
        assert requests.get(f"{API}/users", headers=hdr(tokens["sales"])).status_code == 403

    def test_last_owner_protected(self, tokens):
        # find current owner id
        me = requests.get(f"{API}/auth/me", headers=hdr(tokens["owner"])).json()
        # try delete self (there is only one owner) -> should 400
        # But if another owner exists (seed doesn't create one), it should be 400 last owner
        users = requests.get(f"{API}/users", headers=hdr(tokens["owner"])).json()
        owners = [u for u in users if "owner" in (u.get("roles") or [])]
        if len(owners) == 1:
            r = requests.delete(f"{API}/users/{me['id']}", headers=hdr(tokens["owner"]))
            assert r.status_code == 400


# ---------- ITEMS ----------
class TestItems:
    def test_catalog_231(self, tokens):
        r = requests.get(f"{API}/items/catalog", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 231, f"Expected 231 combos, got {len(data)}"
        assert all("item_code" in x and "fabric_type" in x and "color" in x for x in data)

    def test_lookup_known(self, tokens):
        r = requests.get(f"{API}/items/lookup/COT-NEV", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        j = r.json()
        assert j["item_code"] == "COT-NEV"
        assert "in_stock" in j

    def test_lookup_unknown(self, tokens):
        r = requests.get(f"{API}/items/lookup/ZZZ-ZZZ", headers=hdr(tokens["owner"]))
        assert r.status_code == 404

    def test_types(self, tokens):
        r = requests.get(f"{API}/items/types", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        j = r.json()
        assert "fabrics" in j and "colors" in j
        assert len(j["fabrics"]) >= 7


# ---------- PRODUCTIONS ----------
class TestProductions:
    def test_list(self, tokens):
        r = requests.get(f"{API}/productions", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_create_and_progress(self, tokens):
        payload = {"fabric_type": "Cotton", "color": "HITAM 516",
                   "quantity_rolls": 2, "operator": "Sunson"}
        r = requests.post(f"{API}/productions", json=payload, headers=hdr(tokens["production"]))
        assert r.status_code == 200, r.text
        prod = r.json()
        pid = prod["id"]
        # HITAM 516 -> "HTM5" (last-word first-4-chars + digit) per COLOR_CODES; accept any COT-* code
        assert prod["item_code"].startswith("COT-"), prod["item_code"]
        # progress 1
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"weights": [24.5]}, headers=hdr(tokens["production"]))
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "partial_complete"
        # progress 2 -> complete
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"weights": [25.0]}, headers=hdr(tokens["production"]))
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "completed"
        # verify rolls
        rolls = requests.get(f"{API}/rolls?production_id={pid}",
                             headers=hdr(tokens["owner"])).json()
        assert len(rolls) == 2

    def test_create_rbac_sales_forbidden(self, tokens):
        r = requests.post(f"{API}/productions",
                          json={"fabric_type": "Cotton", "color": "HITAM 516",
                                "quantity_rolls": 1, "operator": "Sunson"},
                          headers=hdr(tokens["sales"]))
        assert r.status_code == 403


# ---------- WAREHOUSE ----------
class TestWarehouse:
    def test_stock(self, tokens):
        r = requests.get(f"{API}/warehouse/stock", headers=hdr(tokens["warehouse"]))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_inbound_and_scan_in(self, tokens):
        # produce a batch to have a "produced" roll
        p = requests.post(f"{API}/productions",
                          json={"fabric_type": "Cotton", "color": "HITAM 516",
                                "quantity_rolls": 1, "operator": "Sunson"},
                          headers=hdr(tokens["production"])).json()
        rr = requests.patch(f"{API}/productions/{p['id']}/progress",
                            json={"weights": [23.0]}, headers=hdr(tokens["production"]))
        assert rr.status_code == 200
        # find the produced roll
        rolls = requests.get(f"{API}/rolls?production_id={p['id']}",
                             headers=hdr(tokens["warehouse"])).json()
        code = rolls[0]["roll_code"]
        assert rolls[0]["status"] == "produced"
        # scan-in
        r = requests.post(f"{API}/warehouse/scan-in", json={"roll_code": code},
                          headers=hdr(tokens["warehouse"]))
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_stock"
        # rbac: sales can't scan in
        r = requests.post(f"{API}/warehouse/scan-in", json={"roll_code": code},
                          headers=hdr(tokens["sales"]))
        assert r.status_code == 403


# ---------- SALES ----------
class TestSales:
    def test_prices(self, tokens):
        r = requests.get(f"{API}/prices", headers=hdr(tokens["sales"]))
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_upsert_price_rbac(self, tokens):
        r = requests.put(f"{API}/prices/COT-NEV",
                         json={"price_per_kg": 66000.0},
                         headers=hdr(tokens["warehouse"]))
        assert r.status_code == 403
        r = requests.put(f"{API}/prices/COT-NEV",
                         json={"price_per_kg": 66000.0},
                         headers=hdr(tokens["sales"]))
        assert r.status_code == 200
        assert r.json()["price_per_kg"] == 66000.0

    def test_customers_agg(self, tokens):
        r = requests.get(f"{API}/customers", headers=hdr(tokens["sales"]))
        assert r.status_code == 200
        assert isinstance(r.json(), list) and len(r.json()) >= 1
        c = r.json()[0]
        for k in ("name", "orders_count", "total_value", "outstanding"):
            assert k in c

    def test_analytics(self, tokens):
        r = requests.get(f"{API}/analytics/sales", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        j = r.json()
        for k in ("monthly", "top_customers", "top_products", "summary"):
            assert k in j

    def test_create_sales_order_partial_kg_and_payment(self, tokens):
        # find any in-stock roll with weight > 1
        rolls = requests.get(f"{API}/rolls?status=in_stock",
                             headers=hdr(tokens["sales"])).json()
        assert rolls, "no in_stock rolls to test sales"
        target = next(r for r in rolls if float(r["weight_kg"]) > 5)
        rc = target["roll_code"]
        orig_kg = float(target["weight_kg"])
        payload = {"customer": "TEST_Iter14_Refactor", "payment_due_date": "2026-12-31",
                   "items": [{"roll_code": rc, "kg": 1.0, "unit_price": 65000.0}]}
        r = requests.post(f"{API}/sales-orders", json=payload, headers=hdr(tokens["sales"]))
        assert r.status_code == 200, r.text
        so = r.json()
        # roll should still be in_stock with reduced weight
        after = requests.get(f"{API}/rolls/{rc}", headers=hdr(tokens["sales"])).json()
        assert after["status"] == "in_stock"
        assert abs(float(after["weight_kg"]) - (orig_kg - 1.0)) < 0.01
        # payment
        pr = requests.patch(f"{API}/sales-orders/{so['id']}/payment",
                            json={"amount_paid": 30000.0}, headers=hdr(tokens["sales"]))
        assert pr.status_code == 200
        assert pr.json()["status"] == "partial"


# ---------- PURCHASING / ACCOUNTING ----------
class TestPurchasingAccounting:
    def test_create_po_and_pay(self, tokens):
        r = requests.post(f"{API}/purchase-orders",
                          json={"supplier": "TEST_Iter14_Sup", "item_description": "test",
                                "quantity": 10, "unit": "kg", "unit_price": 1000.0,
                                "payment_due_date": "2026-12-31"},
                          headers=hdr(tokens["purchasing"]))
        assert r.status_code == 200, r.text
        po = r.json()
        pr = requests.patch(f"{API}/purchase-orders/{po['id']}/payment",
                            json={"amount_paid": 5000.0}, headers=hdr(tokens["purchasing"]))
        assert pr.status_code == 200
        assert pr.json()["status"] == "partial"

    def test_receivables_payables(self, tokens):
        r = requests.get(f"{API}/accounting/receivables", headers=hdr(tokens["accounting"]))
        assert r.status_code == 200
        assert set(r.json().keys()) >= {"items", "total_outstanding", "count"}
        r = requests.get(f"{API}/accounting/payables", headers=hdr(tokens["accounting"]))
        assert r.status_code == 200

    def test_transactions(self, tokens):
        r = requests.get(f"{API}/transactions", headers=hdr(tokens["accounting"]))
        assert r.status_code == 200 and isinstance(r.json(), list)

    def test_events(self, tokens):
        r = requests.get(f"{API}/events?limit=10", headers=hdr(tokens["owner"]))
        assert r.status_code == 200 and isinstance(r.json(), list)

    def test_kpi(self, tokens):
        r = requests.get(f"{API}/dashboard/kpi", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        for k in ("today_revenue", "rolls_produced", "in_stock_count", "total_receivables"):
            assert k in r.json()

    def test_purchasing_rbac(self, tokens):
        r = requests.post(f"{API}/purchase-orders",
                          json={"supplier": "x", "item_description": "y", "quantity": 1,
                                "unit": "kg", "unit_price": 1.0, "payment_due_date": "2026-12-31"},
                          headers=hdr(tokens["sales"]))
        assert r.status_code == 403


# ---------- SHIPMENTS ----------
class TestShipments:
    def test_list(self, tokens):
        r = requests.get(f"{API}/shipments", headers=hdr(tokens["warehouse"]))
        assert r.status_code == 200 and isinstance(r.json(), list)


# ---------- SEED force ----------
class TestSeed:
    def test_seed_non_owner_forbidden(self, tokens):
        r = requests.post(f"{API}/seed?force=false", headers=hdr(tokens["sales"]))
        assert r.status_code == 403

    def test_seed_owner_no_force_idempotent(self, tokens):
        r = requests.post(f"{API}/seed?force=false", headers=hdr(tokens["owner"]))
        assert r.status_code == 200
        # if data exists, returns seeded=false; if empty (rare), true — both OK
        assert "seeded" in r.json()


# ---------- SSE ----------
class TestSSE:
    def test_missing_token(self):
        # No token: our endpoint calls user_from_token("") -> should 401
        r = requests.get(f"{API}/events/stream", timeout=5)
        assert r.status_code == 401

    def test_bad_token(self):
        r = requests.get(f"{API}/events/stream?token=badtoken", timeout=5)
        assert r.status_code == 401

    def test_valid_stream_and_mutation_push(self, tokens):
        """Open SSE stream, then create a purchase order on another connection,
        verify a factory_event line is received within a few seconds."""
        received = queue.Queue()

        def reader():
            try:
                with requests.get(f"{API}/events/stream?token={tokens['owner']}",
                                  stream=True, timeout=15) as resp:
                    assert resp.status_code == 200
                    assert "text/event-stream" in resp.headers.get("content-type", "")
                    buf = ""
                    for chunk in resp.iter_content(chunk_size=None, decode_unicode=True):
                        if chunk is None:
                            continue
                        buf += chunk
                        if "event: factory_event" in buf:
                            received.put(buf)
                            return
                        if len(buf) > 50000:
                            received.put("TIMEOUT_BUFFER")
                            return
            except Exception as e:
                received.put(f"ERR:{e}")

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        time.sleep(1.5)  # let stream connect

        # Trigger mutation
        r = requests.post(f"{API}/purchase-orders",
                          json={"supplier": "TEST_SSE_Sup", "item_description": "sse",
                                "quantity": 1, "unit": "kg", "unit_price": 1.0,
                                "payment_due_date": "2026-12-31"},
                          headers=hdr(tokens["purchasing"]))
        assert r.status_code == 200

        # wait for event
        try:
            data = received.get(timeout=8)
        except queue.Empty:
            pytest.fail("Did not receive factory_event within 8s of mutation")

        assert isinstance(data, str) and data.startswith("ERR:") is False, data
        assert "factory_event" in data, data
        # Basic shape check: after 'data: ' there should be JSON with 'kind'.
        # SSE data line ends at the next newline; use non-greedy up to newline.
        m = re.search(r"data: (\{.*)", data)
        assert m, "no data payload"
        # Take just the JSON portion up to the terminating newline
        line = m.group(1).split("\n", 1)[0]
        ev = json.loads(line)
        assert "kind" in ev

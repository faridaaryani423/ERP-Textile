"""Iteration 13 backend tests — Price Database, Customer Database, auto-add customer, outbound scan-only regression."""
import os
import time
import pytest
import requests
from pathlib import Path


def _load_url():
    env = Path("/app/frontend/.env").read_text()
    for line in env.splitlines():
        if line.startswith("REACT_APP_BACKEND_URL="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("REACT_APP_BACKEND_URL not set")


BASE_URL = _load_url().rstrip("/")
API = f"{BASE_URL}/api"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def owner_h():
    return {"Authorization": f"Bearer {_login('owner@twintextil.co.id', 'Owner@2026')}"}


@pytest.fixture(scope="module")
def sales_h():
    return {"Authorization": f"Bearer {_login('sales@twintextil.co.id', 'Demo@2026')}"}


@pytest.fixture(scope="module")
def wh_h():
    return {"Authorization": f"Bearer {_login('warehouse@twintextil.co.id', 'Demo@2026')}"}


# ------ Price Database ------
class TestPriceDB:
    def test_get_prices_shape(self, sales_h):
        r = requests.get(f"{API}/prices", headers=sales_h, timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) >= 1
        row = data[0]
        for k in ("item_code", "fabric_type", "color", "roll_count", "total_kg", "price_per_kg"):
            assert k in row, f"missing {k} in {row}"
        # at least one in-stock item
        assert any(r["roll_count"] > 0 for r in data)

    def test_put_price_updates_and_persists(self, sales_h):
        r = requests.get(f"{API}/prices", headers=sales_h, timeout=30)
        item = next(x for x in r.json() if x["roll_count"] > 0)
        code = item["item_code"]
        new_price = 87654.0
        u = requests.put(f"{API}/prices/{code}", headers=sales_h,
                         json={"price_per_kg": new_price}, timeout=30)
        assert u.status_code == 200, u.text
        got = u.json()
        assert got["item_code"] == code
        assert abs(got["price_per_kg"] - new_price) < 1e-6
        assert got.get("updated_at")
        # re-GET verifies persistence
        r2 = requests.get(f"{API}/prices", headers=sales_h, timeout=30)
        row2 = next(x for x in r2.json() if x["item_code"] == code)
        assert abs(row2["price_per_kg"] - new_price) < 1e-6

    def test_put_price_forbidden_for_warehouse(self, wh_h):
        r = requests.put(f"{API}/prices/FOO-BAR", headers=wh_h,
                         json={"price_per_kg": 100}, timeout=30)
        assert r.status_code == 403


# ------ Customer Database ------
class TestCustomerDB:
    def test_get_customers_shape(self, sales_h):
        r = requests.get(f"{API}/customers", headers=sales_h, timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) >= 1
        row = data[0]
        for k in ("name", "orders_count", "total_value", "total_paid", "outstanding",
                  "late_count", "pending_ship", "partial_ship", "complete_ship", "orders"):
            assert k in row
        assert isinstance(row["orders"], list)


# ------ Create SO auto-adds customer + price prefill ------
class TestCustomerAutoAdd:
    def test_new_customer_appears_after_order(self, sales_h):
        # pick an in-stock roll
        rr = requests.get(f"{API}/rolls?status=in_stock", headers=sales_h, timeout=30)
        assert rr.status_code == 200
        rolls = rr.json()
        assert len(rolls) >= 1
        roll = rolls[0]
        cust = f"TEST_Iter13_{int(time.time())}"
        # find price for that item
        pr = requests.get(f"{API}/prices", headers=sales_h, timeout=30).json()
        price_row = next((p for p in pr if p["item_code"] == roll["item_code"]), None)
        assert price_row is not None
        # create SO with a subset (partial kg) to keep roll useful
        use_kg = min(1.0, float(roll["weight_kg"]))
        body = {
            "customer": cust,
            "payment_due_date": "2026-12-31",
            "items": [{"roll_code": roll["roll_code"], "kg": use_kg, "unit_price": price_row["price_per_kg"] or 50000}],
        }
        c = requests.post(f"{API}/sales-orders", headers=sales_h, json=body, timeout=30)
        assert c.status_code in (200, 201), c.text
        so = c.json()
        assert so["customer"] == cust
        # customer DB should now include this new customer
        cdb = requests.get(f"{API}/customers", headers=sales_h, timeout=30).json()
        entry = next((x for x in cdb if x["name"] == cust), None)
        assert entry is not None, "new customer missing from /customers"
        assert entry["orders_count"] >= 1
        assert any(o["order_number"] == so["order_number"] for o in entry["orders"])


# ------ Outbound: shipment API still honors scan-only subsets ------
class TestOutboundPartialSend:
    def test_partial_send_by_roll_codes(self, sales_h, wh_h):
        # create a fresh SO by consuming N (>=2) whole rolls of same item so we can ship subset
        rr = requests.get(f"{API}/rolls?status=in_stock", headers=sales_h, timeout=30).json()
        # group by item_code
        by_item = {}
        for r in rr:
            by_item.setdefault(r["item_code"], []).append(r)
        pick = next((v for v in by_item.values() if len(v) >= 2), None)
        if not pick:
            pytest.skip("Need >=2 rolls of same item")
        chosen = pick[:2]
        pr = requests.get(f"{API}/prices", headers=sales_h, timeout=30).json()
        price = next((p["price_per_kg"] for p in pr if p["item_code"] == chosen[0]["item_code"]), 50000) or 50000
        body = {
            "customer": f"TEST_Iter13_Ship_{int(time.time())}",
            "payment_due_date": "2026-12-31",
            "items": [
                {"roll_code": chosen[0]["roll_code"], "kg": chosen[0]["weight_kg"], "unit_price": price},
                {"roll_code": chosen[1]["roll_code"], "kg": chosen[1]["weight_kg"], "unit_price": price},
            ],
        }
        c = requests.post(f"{API}/sales-orders", headers=sales_h, json=body, timeout=30)
        assert c.status_code in (200, 201), c.text
        so = c.json()
        # partial ship only chosen[0]
        s1 = requests.post(f"{API}/shipments", headers=wh_h,
                          json={"order_id": so["id"], "roll_codes": [chosen[0]["roll_code"]]}, timeout=30)
        assert s1.status_code in (200, 201), s1.text
        assert s1.json()["batch_number"] == 1
        # order should now be partial_send
        got = requests.get(f"{API}/sales-orders/{so['id']}", headers=sales_h, timeout=30).json()
        assert got.get("shipment_status") == "partial_send"
        # ship the remaining
        s2 = requests.post(f"{API}/shipments", headers=wh_h,
                          json={"order_id": so["id"], "roll_codes": [chosen[1]["roll_code"]]}, timeout=30)
        assert s2.status_code in (200, 201), s2.text
        assert s2.json()["batch_number"] == 2
        got2 = requests.get(f"{API}/sales-orders/{so['id']}", headers=sales_h, timeout=30).json()
        assert got2.get("shipment_status") == "complete"


# ------ Regression: partial-kg sale keeps roll in_stock ------
class TestRegressionPartialKg:
    def test_partial_kg_keeps_in_stock(self, sales_h):
        rr = requests.get(f"{API}/rolls?status=in_stock", headers=sales_h, timeout=30).json()
        # pick a roll with weight > 3
        roll = next((r for r in rr if r["weight_kg"] >= 3), None)
        if not roll:
            pytest.skip("no roll with weight >=3")
        before = float(roll["weight_kg"])
        body = {
            "customer": f"TEST_Iter13_Reg_{int(time.time())}",
            "payment_due_date": "2026-12-31",
            "items": [{"roll_code": roll["roll_code"], "kg": 1.0, "unit_price": 50000}],
        }
        c = requests.post(f"{API}/sales-orders", headers=sales_h, json=body, timeout=30)
        assert c.status_code in (200, 201), c.text
        after = requests.get(f"{API}/rolls/{roll['roll_code']}", headers=sales_h, timeout=30).json()
        assert after["status"] == "in_stock"
        assert abs(float(after["weight_kg"]) - (before - 1.0)) < 1e-6

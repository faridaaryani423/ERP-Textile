"""Iteration 7 — partial production progress, warehouse receive cap, custom item code scan, regression."""
import os, time, requests, pytest
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path("/app/frontend/.env"))
BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def tokens():
    return {
        "owner": _login("owner@textila.id", "Owner@2026"),
        "production": _login("production@textila.id", "Demo@2026"),
        "warehouse": _login("warehouse@textila.id", "Demo@2026"),
        "sales": _login("sales@textila.id", "Demo@2026"),
        "purchasing": _login("purchasing@textila.id", "Demo@2026"),
    }


def h(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


# -------------- Partial Production Progress ----------------
class TestProductionProgress:
    def test_partial_progress_then_complete(self, tokens):
        # create production: 20 rolls
        r = requests.post(f"{API}/productions",
                          json={"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 20,
                                "operator": "Line TEST"},
                          headers=h(tokens["production"]))
        assert r.status_code == 200, r.text
        prod = r.json()
        pid = prod["id"]
        assert prod["status"] == "active"

        # progress 5/20
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 5}, headers=h(tokens["production"]))
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "partial_complete"
        assert d["completed_rolls"] == 5
        # NOTE: PATCH /progress response does not echo back the `updates` array
        # (it's $push'd in Mongo but the in-memory `prod` doc returned is not
        # re-fetched). Verify persistence via GET /productions instead.
        r2 = requests.get(f"{API}/productions", headers=h(tokens["production"]))
        rec = next(p for p in r2.json() if p["id"] == pid)
        assert isinstance(rec.get("updates"), list) and len(rec["updates"]) == 1
        assert rec["updates"][0]["delta"] == 5 and rec["updates"][0]["from"] == 0 and rec["updates"][0]["to"] == 5

        # reject value <= current (5)
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 5}, headers=h(tokens["production"]))
        assert r.status_code == 400
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 3}, headers=h(tokens["production"]))
        assert r.status_code == 400

        # reject value > total (20)
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 25}, headers=h(tokens["production"]))
        assert r.status_code == 400

        # progress 12/20
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 12}, headers=h(tokens["production"]))
        assert r.status_code == 200
        d = r.json()
        assert d["completed_rolls"] == 12 and d["status"] == "partial_complete"

        # finalize at 20 -> status completed
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 20}, headers=h(tokens["production"]))
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "completed" and d["completed_rolls"] == 20

        # no more updates allowed
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 21}, headers=h(tokens["production"]))
        assert r.status_code == 400

        # GET persistence
        r = requests.get(f"{API}/productions", headers=h(tokens["production"]))
        rec = next(p for p in r.json() if p["id"] == pid)
        assert rec["status"] == "completed" and rec["completed_rolls"] == 20
        assert len(rec.get("updates", [])) == 3

        return pid


# -------------- Warehouse Receive Cap ----------------
class TestWarehouseCap:
    def test_receive_capped_to_completed(self, tokens):
        # Create production with custom code (Tencel+Sakura Pink -> TEN-SAK)
        r = requests.post(f"{API}/productions",
                          json={"fabric_type": "Tencel", "color": "Sakura Pink",
                                "quantity_rolls": 30, "operator": "Line TEST"},
                          headers=h(tokens["production"]))
        assert r.status_code == 200, r.text
        prod = r.json()
        assert prod["item_code"] == "TEN-SAK"
        pid = prod["id"]

        # partial completion: 10 of 30
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 10}, headers=h(tokens["production"]))
        assert r.status_code == 200

        # find the pending stock entry
        r = requests.get(f"{API}/warehouse/stock?status=pending", headers=h(tokens["warehouse"]))
        assert r.status_code == 200
        stock = next((s for s in r.json() if s.get("production_id") == pid), None)
        assert stock, "pending stock not created for partial completion"
        assert stock["quantity_rolls"] == 10  # cap reflects what's done
        sid = stock["id"]

        # try to receive 15 rolls — must fail because only 10 done
        r = requests.post(f"{API}/warehouse/{sid}/approve",
                          json={"item_code": "TEN-SAK", "received_qty": 15},
                          headers=h(tokens["warehouse"]))
        assert r.status_code == 400
        assert "remaining" in r.text.lower() or "cannot receive" in r.text.lower()

        # custom code SCAN must be accepted (this was the bug)
        r = requests.post(f"{API}/warehouse/{sid}/approve",
                          json={"item_code": "TEN-SAK", "received_qty": 6},
                          headers=h(tokens["warehouse"]))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["received_qty"] == 6
        assert body["status"] == "partial_received"

        # bump production to 30 (full)
        r = requests.patch(f"{API}/productions/{pid}/progress",
                           json={"rolls_completed": 30}, headers=h(tokens["production"]))
        assert r.status_code == 200

        # receive remaining 24 -> in_stock
        r = requests.post(f"{API}/warehouse/{sid}/approve",
                          json={"item_code": "TEN-SAK", "received_qty": 24},
                          headers=h(tokens["warehouse"]))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["received_qty"] == 30 and body["status"] == "in_stock"

    def test_custom_code_mismatch_rejected(self, tokens):
        r = requests.post(f"{API}/productions",
                          json={"fabric_type": "Synthetic", "color": "Putih Susu",
                                "quantity_rolls": 5, "operator": "Line TEST"},
                          headers=h(tokens["production"]))
        assert r.status_code == 200
        prod = r.json()
        assert prod["item_code"] == "SYN-PUT"
        pid = prod["id"]
        r = requests.patch(f"{API}/productions/{pid}/complete", headers=h(tokens["production"]))
        assert r.status_code == 200
        r = requests.get(f"{API}/warehouse/stock?status=pending", headers=h(tokens["warehouse"]))
        stock = next(s for s in r.json() if s.get("production_id") == pid)
        sid = stock["id"]

        # wrong code -> 400
        r = requests.post(f"{API}/warehouse/{sid}/approve",
                          json={"item_code": "WRONG-CODE", "received_qty": 5},
                          headers=h(tokens["warehouse"]))
        assert r.status_code == 400

        # correct custom code -> 200
        r = requests.post(f"{API}/warehouse/{sid}/approve",
                          json={"item_code": "SYN-PUT", "received_qty": 5},
                          headers=h(tokens["warehouse"]))
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_stock"


# -------------- Regression ----------------
class TestRegression:
    def test_all_logins(self):
        for email, pw in [("owner@textila.id", "Owner@2026"),
                          ("sales@textila.id", "Demo@2026"),
                          ("purchasing@textila.id", "Demo@2026"),
                          ("accounting@textila.id", "Demo@2026")]:
            tok = _login(email, pw)
            r = requests.get(f"{API}/auth/me", headers=h(tok))
            assert r.status_code == 200

    def test_multi_line_sales_order(self, tokens):
        payload = {
            "customer": "TEST_PT Regression",
            "items": [
                {"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 10, "unit_price": 250000},
                {"fabric_type": "Polyester", "color": "Navy Blue", "quantity_rolls": 5, "unit_price": 180000},
            ],
            "payment_due_date": "2026-12-31",
        }
        r = requests.post(f"{API}/sales-orders", json=payload, headers=h(tokens["sales"]))
        assert r.status_code == 200, r.text
        order = r.json()
        assert len(order["items"]) == 2
        assert order["total"] == 10 * 250000 + 5 * 180000
        oid = order["id"]

        # shipment (partial)
        ship = {"order_id": oid, "items": [{"item_code": order["items"][0]["item_code"], "quantity_rolls": 4}]}
        r = requests.post(f"{API}/shipments", json=ship, headers=h(tokens["warehouse"]))
        assert r.status_code == 200, r.text
        assert r.json()["surat_jalan_no"].startswith("SJ-")

        # payment
        r = requests.patch(f"{API}/sales-orders/{oid}/payment",
                           json={"amount_paid": 1_000_000}, headers=h(tokens["sales"]))
        assert r.status_code == 200
        assert r.json()["status"] == "partial"

    def test_accounting_endpoints(self, tokens):
        r = requests.get(f"{API}/accounting/receivables", headers=h(tokens["owner"]))
        assert r.status_code == 200
        body = r.json()
        assert "items" in body and "total_outstanding" in body and "count" in body
        r = requests.get(f"{API}/accounting/payables", headers=h(tokens["owner"]))
        assert r.status_code == 200
        body = r.json()
        assert "items" in body and "total_outstanding" in body

    def test_purchase_order_create_and_pay(self, tokens):
        r = requests.post(f"{API}/purchase-orders",
                          json={"supplier": "TEST_Supplier Reg", "item_description": "Test Yarn",
                                "quantity": 100, "unit": "kg", "unit_price": 10000,
                                "payment_due_date": "2026-12-31"},
                          headers=h(tokens["purchasing"]))
        assert r.status_code == 200, r.text
        po = r.json()
        r = requests.patch(f"{API}/purchase-orders/{po['id']}/payment",
                           json={"amount_paid": 500000}, headers=h(tokens["purchasing"]))
        assert r.status_code == 200
        assert r.json()["status"] == "partial"

"""Iteration 4 backend tests:
- Item-code catalog/lookup
- Production -> emits item_code, on complete creates pending stock with item_code
- Warehouse approve requires item_code+received_qty (validates mismatch, persists qty)
- Sales orders multi-line shape with shipment_status normalization
- Shipments: validation, surat_jalan_no auto-gen, over-ship rejection, shipment_status updates
- KPI/accounting still working
"""
import os, requests, pytest, re
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path("/app/frontend/.env"))
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"

OWNER = ("owner@textila.id", "Owner@2026")
SALES = ("sales@textila.id", "Demo@2026")
PROD = ("production@textila.id", "Demo@2026")
WH = ("warehouse@textila.id", "Demo@2026")


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login failed for {email}: {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def owner_token():
    return _login(*OWNER)


@pytest.fixture(scope="module")
def owner_headers(owner_token):
    return {"Authorization": f"Bearer {owner_token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module", autouse=True)
def reseed(owner_headers):
    r = requests.post(f"{API}/seed?force=true", headers=owner_headers)
    assert r.status_code == 200
    yield


# ------------------------- Item code catalog -------------------------
class TestItemCatalog:
    def test_catalog_returns_49(self, owner_headers):
        r = requests.get(f"{API}/items/catalog", headers=owner_headers)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        assert len(data) == 49
        codes = {x["item_code"] for x in data}
        assert "COT-IVO" in codes
        assert "POL-NVY" in codes
        for x in data:
            assert re.match(r"^[A-Z]{3}-[A-Z]{3}$", x["item_code"])

    def test_lookup_valid(self, owner_headers):
        r = requests.get(f"{API}/items/lookup/COT-IVO", headers=owner_headers)
        assert r.status_code == 200
        d = r.json()
        assert d["fabric_type"] == "Cotton"
        assert d["color"] == "Ivory White"
        assert "in_stock" in d
        assert isinstance(d["in_stock"], int)

    def test_lookup_unknown(self, owner_headers):
        r = requests.get(f"{API}/items/lookup/XYZ-ABC", headers=owner_headers)
        assert r.status_code == 404


# ------------------------- Production -------------------------
class TestProduction:
    def test_create_production_has_item_code(self, owner_headers):
        r = requests.post(f"{API}/productions", headers=owner_headers,
                          json={"fabric_type": "Polyester", "color": "Navy Blue", "quantity_rolls": 25})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["item_code"] == "POL-NVY"
        assert d["status"] == "active"
        # Check event was emitted with code
        r2 = requests.get(f"{API}/events?limit=10", headers=owner_headers)
        ev = r2.json()
        assert any("POL-NVY" in (e.get("message") or "") and e["kind"] == "production_started" for e in ev)

    def test_complete_production_creates_pending_stock(self, owner_headers):
        r = requests.post(f"{API}/productions", headers=owner_headers,
                          json={"fabric_type": "Cotton", "color": "Burgundy", "quantity_rolls": 33})
        pid = r.json()["id"]
        r2 = requests.patch(f"{API}/productions/{pid}/complete", headers=owner_headers)
        assert r2.status_code == 200
        # The corresponding stock row should have item_code COT-BRG, status pending, production_id linked
        stk_resp = requests.get(f"{API}/warehouse/stock?status=pending", headers=owner_headers)
        assert stk_resp.status_code == 200
        match = [s for s in stk_resp.json() if s.get("production_id") == pid]
        assert match, "Pending stock not created for completed production"
        s = match[0]
        assert s["item_code"] == "COT-BRG"
        assert s["status"] == "pending"

    def test_list_productions_has_received_status(self, owner_headers):
        r = requests.get(f"{API}/productions?status=completed", headers=owner_headers)
        assert r.status_code == 200
        items = r.json()
        # at least one completed production from seed should have received_status
        statuses = {it.get("received_status") for it in items}
        assert statuses & {"received", "awaiting_warehouse"}, f"got {statuses}"
        for it in items:
            assert "item_code" in it


# ------------------------- Warehouse approve -------------------------
class TestWarehouseApprove:
    @pytest.fixture
    def pending_stock(self, owner_headers):
        r = requests.post(f"{API}/productions", headers=owner_headers,
                          json={"fabric_type": "Linen", "color": "Mustard", "quantity_rolls": 40})
        pid = r.json()["id"]
        requests.patch(f"{API}/productions/{pid}/complete", headers=owner_headers)
        pend = requests.get(f"{API}/warehouse/stock?status=pending", headers=owner_headers).json()
        match = [s for s in pend if s.get("production_id") == pid][0]
        return match

    def test_wrong_code_rejected(self, owner_headers, pending_stock):
        r = requests.post(f"{API}/warehouse/{pending_stock['id']}/approve",
                          headers=owner_headers,
                          json={"item_code": "WRG-XXX", "received_qty": 10})
        assert r.status_code == 400
        assert "does not match" in r.json()["detail"]

    def test_correct_code_persists_received_qty(self, owner_headers, pending_stock):
        # received_qty differs from expected qty
        r = requests.post(f"{API}/warehouse/{pending_stock['id']}/approve",
                          headers=owner_headers,
                          json={"item_code": "LIN-MUS", "received_qty": 37})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "in_stock"
        assert d["received_qty"] == 37
        assert d["quantity_rolls"] == 37
        # Verify via GET
        stk = requests.get(f"{API}/warehouse/stock", headers=owner_headers).json()
        s = next(x for x in stk if x["id"] == pending_stock["id"])
        assert s["status"] == "in_stock"
        assert s["received_qty"] == 37
        # Production now shows received_status='received'
        prods = requests.get(f"{API}/productions?status=completed", headers=owner_headers).json()
        match = [p for p in prods if p["id"] == pending_stock["production_id"]]
        assert match[0]["received_status"] == "received"
        assert match[0]["received_qty"] == 37


# ------------------------- Sales Orders multi-line -------------------------
class TestSalesOrders:
    def test_create_multi_line(self, owner_headers):
        payload = {
            "customer": "TEST_PT Multiline",
            "payment_due_date": "2026-02-10",
            "items": [
                {"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 10, "unit_price": 200000},
                {"fabric_type": "Silk", "color": "Burgundy", "quantity_rolls": 5, "unit_price": 800000},
            ],
        }
        r = requests.post(f"{API}/sales-orders", headers=owner_headers, json=payload)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["total"] == round(10*200000 + 5*800000, 2)
        assert d["total_rolls"] == 15
        assert d["total_shipped"] == 0
        assert d["shipment_status"] == "pending"
        codes = [i["item_code"] for i in d["items"]]
        assert "COT-IVO" in codes and "SLK-BRG" in codes
        for i in d["items"]:
            assert i["shipped_rolls"] == 0
        return d

    def test_list_normalizes_legacy(self, owner_headers):
        r = requests.get(f"{API}/sales-orders", headers=owner_headers)
        assert r.status_code == 200
        for o in r.json():
            assert "items" in o
            assert "total_rolls" in o
            assert "shipment_status" in o
            assert o["shipment_status"] in ("pending", "partial_send", "complete")


# ------------------------- Shipments -------------------------
class TestShipments:
    @pytest.fixture(scope="class")
    def fresh_order(self, owner_headers):
        payload = {
            "customer": "TEST_Shipper Co",
            "payment_due_date": "2026-02-15",
            "items": [
                {"fabric_type": "Cotton", "color": "Navy Blue", "quantity_rolls": 8, "unit_price": 250000},
                {"fabric_type": "Rayon", "color": "Emerald Green", "quantity_rolls": 4, "unit_price": 300000},
            ],
        }
        r = requests.post(f"{API}/sales-orders", headers=owner_headers, json=payload)
        return r.json()

    def test_reject_unknown_item_code(self, owner_headers, fresh_order):
        r = requests.post(f"{API}/shipments", headers=owner_headers,
                          json={"order_id": fresh_order["id"],
                                "items": [{"item_code": "WOL-MUS", "quantity_rolls": 1}]})
        assert r.status_code == 400
        assert "not part of order" in r.json()["detail"]

    def test_reject_over_ship(self, owner_headers, fresh_order):
        r = requests.post(f"{API}/shipments", headers=owner_headers,
                          json={"order_id": fresh_order["id"],
                                "items": [{"item_code": "COT-NVY", "quantity_rolls": 99}]})
        assert r.status_code == 400
        d = r.json()["detail"]
        assert "Cannot ship" in d and "remaining" in d

    def test_partial_then_complete(self, owner_headers, fresh_order):
        oid = fresh_order["id"]
        on = fresh_order["order_number"]
        # Partial ship
        r1 = requests.post(f"{API}/shipments", headers=owner_headers,
                           json={"order_id": oid,
                                 "items": [{"item_code": "COT-NVY", "quantity_rolls": 5}]})
        assert r1.status_code == 200
        ship1 = r1.json()
        assert ship1["surat_jalan_no"] == f"SJ-{on}-01"
        assert ship1["batch_number"] == 1
        # Order now partial_send
        o = requests.get(f"{API}/sales-orders/{oid}", headers=owner_headers).json()
        assert o["shipment_status"] == "partial_send"
        assert o["total_shipped"] == 5
        # Final ship: remaining 3 of COT-NVY + 4 of RAY-EMR
        r2 = requests.post(f"{API}/shipments", headers=owner_headers,
                           json={"order_id": oid,
                                 "items": [{"item_code": "COT-NVY", "quantity_rolls": 3},
                                           {"item_code": "RAY-EMR", "quantity_rolls": 4}]})
        assert r2.status_code == 200
        ship2 = r2.json()
        assert ship2["surat_jalan_no"] == f"SJ-{on}-02"
        assert ship2["batch_number"] == 2
        # Order now complete
        o2 = requests.get(f"{API}/sales-orders/{oid}", headers=owner_headers).json()
        assert o2["shipment_status"] == "complete"
        assert o2["total_shipped"] == 12
        # Listing shipments
        ships = requests.get(f"{API}/shipments?order_id={oid}", headers=owner_headers).json()
        assert len(ships) == 2

    def test_list_all_shipments(self, owner_headers):
        r = requests.get(f"{API}/shipments", headers=owner_headers)
        assert r.status_code == 200
        assert isinstance(r.json(), list)


# ------------------------- KPI / Accounting -------------------------
class TestKpiAccounting:
    def test_kpi(self, owner_headers):
        r = requests.get(f"{API}/dashboard/kpi", headers=owner_headers)
        assert r.status_code == 200
        d = r.json()
        for key in ("today_revenue", "rolls_produced", "pending_stock", "active_production",
                    "in_stock_count", "pending_orders", "total_receivables", "total_payables"):
            assert key in d

    def test_receivables(self, owner_headers):
        r = requests.get(f"{API}/accounting/receivables", headers=owner_headers)
        assert r.status_code == 200
        d = r.json()
        assert "items" in d and "total_outstanding" in d and "count" in d
        for o in d["items"]:
            assert "items" in o and "total_rolls" in o and "shipment_status" in o
            assert float(o["amount_paid"]) < float(o["total"])

    def test_payables(self, owner_headers):
        r = requests.get(f"{API}/accounting/payables", headers=owner_headers)
        assert r.status_code == 200
        d = r.json()
        assert "items" in d and "total_outstanding" in d and "count" in d


# ------------------------- Role access -------------------------
class TestRoleAccess:
    def test_sales_can_create_shipment(self, owner_headers):
        sales_token = _login(*SALES)
        h = {"Authorization": f"Bearer {sales_token}", "Content-Type": "application/json"}
        # Create order as sales
        r = requests.post(f"{API}/sales-orders", headers=h,
                          json={"customer": "TEST_SalesUser",
                                "items": [{"fabric_type": "Wool", "color": "Charcoal",
                                           "quantity_rolls": 3, "unit_price": 500000}]})
        assert r.status_code == 200
        o = r.json()
        r2 = requests.post(f"{API}/shipments", headers=h,
                           json={"order_id": o["id"],
                                 "items": [{"item_code": "WOL-CHC", "quantity_rolls": 3}]})
        assert r2.status_code == 200
        assert r2.json()["surat_jalan_no"].startswith("SJ-")

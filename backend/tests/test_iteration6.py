"""Iteration 6 tests: RBAC matrix, custom fabric+color flow, atomic shipment race protection."""
import os
import requests
import pytest
import concurrent.futures

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://erp-textile-test.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

CREDS = {
    "owner":      ("owner@textila.id",      "Owner@2026"),
    "production": ("production@textila.id", "Demo@2026"),
    "warehouse":  ("warehouse@textila.id",  "Demo@2026"),
    "sales":      ("sales@textila.id",      "Demo@2026"),
    "purchasing": ("purchasing@textila.id", "Demo@2026"),
    "accounting": ("accounting@textila.id", "Demo@2026"),
}


@pytest.fixture(scope="module")
def tokens():
    out = {}
    for role, (email, pw) in CREDS.items():
        r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=15)
        assert r.status_code == 200, f"{role} login failed: {r.status_code} {r.text}"
        out[role] = r.json()["access_token"]
    return out


def hdr(tok):
    return {"Authorization": f"Bearer {tok}"}


# ---------- RBAC matrix on write endpoints ----------
class TestRBAC:
    def test_seed_owner_only(self, tokens):
        r = requests.post(f"{API}/seed", headers=hdr(tokens["production"]), timeout=15)
        assert r.status_code == 403
        r = requests.post(f"{API}/seed", headers=hdr(tokens["owner"]), timeout=30)
        assert r.status_code == 200

    def test_productions_rbac(self, tokens):
        body = {"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 5}
        r = requests.post(f"{API}/productions", headers=hdr(tokens["sales"]), json=body, timeout=15)
        assert r.status_code == 403
        r = requests.post(f"{API}/productions", headers=hdr(tokens["production"]), json=body, timeout=15)
        assert r.status_code == 200
        pid = r.json()["id"]
        # complete with sales -> 403, production -> 200
        r = requests.patch(f"{API}/productions/{pid}/complete", headers=hdr(tokens["sales"]), timeout=15)
        assert r.status_code == 403
        r = requests.patch(f"{API}/productions/{pid}/complete", headers=hdr(tokens["production"]), timeout=15)
        assert r.status_code == 200

    def test_warehouse_approve_rbac(self, tokens):
        # Create production + complete -> pending stock
        body = {"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 7}
        r = requests.post(f"{API}/productions", headers=hdr(tokens["production"]), json=body, timeout=15)
        pid = r.json()["id"]
        requests.patch(f"{API}/productions/{pid}/complete", headers=hdr(tokens["production"]), timeout=15)
        # find pending stock for this prod
        stocks = requests.get(f"{API}/warehouse/stock", headers=hdr(tokens["warehouse"]), timeout=15).json()
        target = next((s for s in stocks if s.get("production_id") == pid), None)
        assert target, "Stock for new production not found"
        payload = {"item_code": target["item_code"], "received_qty": 7}
        r = requests.post(f"{API}/warehouse/{target['id']}/approve", headers=hdr(tokens["sales"]), json=payload, timeout=15)
        assert r.status_code == 403
        r = requests.post(f"{API}/warehouse/{target['id']}/approve", headers=hdr(tokens["warehouse"]), json=payload, timeout=15)
        assert r.status_code == 200

    def test_sales_order_rbac(self, tokens):
        body = {"customer": "TEST_Cust", "items": [{"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 2, "unit_price": 100000}]}
        r = requests.post(f"{API}/sales-orders", headers=hdr(tokens["warehouse"]), json=body, timeout=15)
        assert r.status_code == 403
        r = requests.post(f"{API}/sales-orders", headers=hdr(tokens["sales"]), json=body, timeout=15)
        assert r.status_code == 200
        oid = r.json()["id"]
        r = requests.patch(f"{API}/sales-orders/{oid}/payment", headers=hdr(tokens["warehouse"]), json={"amount_paid": 1000}, timeout=15)
        assert r.status_code == 403
        r = requests.patch(f"{API}/sales-orders/{oid}/payment", headers=hdr(tokens["sales"]), json={"amount_paid": 1000}, timeout=15)
        assert r.status_code == 200

    def test_shipment_rbac(self, tokens):
        # need a fresh order with stock to ship; we just test 403/200 for create
        body = {"customer": "TEST_ShipRBAC", "items": [{"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 3, "unit_price": 100000}]}
        r = requests.post(f"{API}/sales-orders", headers=hdr(tokens["sales"]), json=body, timeout=15)
        assert r.status_code == 200
        oid = r.json()["id"]
        ship = {"order_id": oid, "items": [{"item_code": "COT-IVO", "quantity_rolls": 1}]}
        r = requests.post(f"{API}/shipments", headers=hdr(tokens["sales"]), json=ship, timeout=15)
        assert r.status_code == 403
        r = requests.post(f"{API}/shipments", headers=hdr(tokens["warehouse"]), json=ship, timeout=15)
        assert r.status_code == 200

    def test_purchase_order_rbac(self, tokens):
        body = {"supplier": "TEST_Sup", "item_description": "Yarn", "quantity": 10, "unit": "kg", "unit_price": 1000}
        r = requests.post(f"{API}/purchase-orders", headers=hdr(tokens["sales"]), json=body, timeout=15)
        assert r.status_code == 403
        r = requests.post(f"{API}/purchase-orders", headers=hdr(tokens["purchasing"]), json=body, timeout=15)
        assert r.status_code == 200
        poid = r.json()["id"]
        r = requests.patch(f"{API}/purchase-orders/{poid}/payment", headers=hdr(tokens["sales"]), json={"amount_paid": 100}, timeout=15)
        assert r.status_code == 403
        r = requests.patch(f"{API}/purchase-orders/{poid}/payment", headers=hdr(tokens["purchasing"]), json={"amount_paid": 100}, timeout=15)
        assert r.status_code == 200


# ---------- Read endpoints accessible to any authenticated user ----------
class TestReads:
    @pytest.mark.parametrize("path", [
        "/productions", "/warehouse/stock", "/sales-orders", "/purchase-orders",
        "/transactions", "/shipments", "/dashboard/kpi", "/events",
        "/items/catalog", "/items/types",
    ])
    def test_read_endpoints_accessible(self, tokens, path):
        # use accounting token (no write roles) to verify breadth
        r = requests.get(f"{API}{path}", headers=hdr(tokens["accounting"]), timeout=15)
        assert r.status_code == 200, f"{path} -> {r.status_code} {r.text[:200]}"

    def test_lookup_known_code(self, tokens):
        r = requests.get(f"{API}/items/lookup/COT-IVO", headers=hdr(tokens["accounting"]), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["fabric_type"] == "Cotton" and d["color"] == "Ivory White"
        assert "in_stock" in d


# ---------- Custom fabric+color (Tencel/Sakura Pink) ----------
class TestCustomFabricColor:
    def test_tencel_sakura_deterministic(self, tokens):
        body = {"fabric_type": "Tencel", "color": "Sakura Pink", "quantity_rolls": 4}
        r1 = requests.post(f"{API}/productions", headers=hdr(tokens["production"]), json=body, timeout=15)
        assert r1.status_code == 200
        assert r1.json()["item_code"] == "TEN-SAK"
        r2 = requests.post(f"{API}/productions", headers=hdr(tokens["production"]), json=body, timeout=15)
        assert r2.status_code == 200
        assert r2.json()["item_code"] == "TEN-SAK"

    def test_items_types_includes_custom(self, tokens):
        r = requests.get(f"{API}/items/types", headers=hdr(tokens["accounting"]), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "Tencel" in d["fabrics"]
        assert "Sakura Pink" in d["colors"]

    def test_lookup_custom_code(self, tokens):
        r = requests.get(f"{API}/items/lookup/TEN-SAK", headers=hdr(tokens["accounting"]), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["fabric_type"] == "Tencel"
        assert d["color"] == "Sakura Pink"
        assert d["in_stock"] == 0


# ---------- Atomic shipment race protection ----------
class TestShipmentRace:
    def test_concurrent_shipments_never_overship(self, tokens):
        # Create fresh SO with one line of 10 rolls
        body = {"customer": "TEST_Race", "items": [{"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 10, "unit_price": 100000}]}
        r = requests.post(f"{API}/sales-orders", headers=hdr(tokens["sales"]), json=body, timeout=15)
        assert r.status_code == 200
        oid = r.json()["id"]

        ship = {"order_id": oid, "items": [{"item_code": "COT-IVO", "quantity_rolls": 3}]}
        wh = hdr(tokens["warehouse"])

        def fire():
            return requests.post(f"{API}/shipments", headers=wh, json=ship, timeout=30)

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
            futures = [ex.submit(fire) for _ in range(5)]
            results = [f.result() for f in futures]

        statuses = [r.status_code for r in results]
        successes = sum(1 for s in statuses if s == 200)
        rejections = [r for r in results if r.status_code in (400, 409)]
        print(f"Race statuses: {statuses}")

        # NEVER overship: shipped_rolls must be <= 10
        sodoc = requests.get(f"{API}/sales-orders/{oid}", headers=hdr(tokens["sales"]), timeout=15).json()
        shipped = int(sodoc["items"][0]["shipped_rolls"])
        qty = int(sodoc["items"][0]["quantity_rolls"])
        assert shipped <= qty, f"Over-shipped! shipped={shipped} qty={qty}"
        # At least 1 succeeded and at least 1 rejected (race protection kicked in)
        assert successes >= 1
        assert len(rejections) >= 1, f"Expected at least one 400/409 rejection, got {statuses}"
        # Sanity check: rejection message mentions race/concurrent/remaining
        msgs = " ".join((r.text or "") for r in rejections).lower()
        assert any(k in msgs for k in ["race", "concurrent", "remaining"]), f"Unexpected reject msg: {msgs[:300]}"

    def test_single_overship_returns_400(self, tokens):
        body = {"customer": "TEST_Over", "items": [{"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 5, "unit_price": 100000}]}
        r = requests.post(f"{API}/sales-orders", headers=hdr(tokens["sales"]), json=body, timeout=15)
        oid = r.json()["id"]
        ship = {"order_id": oid, "items": [{"item_code": "COT-IVO", "quantity_rolls": 99}]}
        r = requests.post(f"{API}/shipments", headers=hdr(tokens["warehouse"]), json=ship, timeout=15)
        assert r.status_code == 400
        assert "remaining" in r.text.lower()


# ---------- Iter 1-5 smoke regression ----------
class TestRegression:
    def test_auth_me(self, tokens):
        r = requests.get(f"{API}/auth/me", headers=hdr(tokens["owner"]), timeout=15)
        assert r.status_code == 200
        assert r.json()["email"] == "owner@textila.id"

    def test_owner_can_list_users(self, tokens):
        r = requests.get(f"{API}/users", headers=hdr(tokens["owner"]), timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_non_owner_blocked_from_users(self, tokens):
        r = requests.get(f"{API}/users", headers=hdr(tokens["production"]), timeout=15)
        assert r.status_code == 403

    def test_dashboard_kpi_shape(self, tokens):
        r = requests.get(f"{API}/dashboard/kpi", headers=hdr(tokens["owner"]), timeout=15)
        assert r.status_code == 200
        d = r.json()
        for k in ["today_revenue", "rolls_produced", "pending_stock", "active_production",
                  "in_stock_count", "pending_orders", "total_receivables", "total_payables"]:
            assert k in d

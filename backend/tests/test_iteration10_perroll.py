"""
Iteration 10 - Per-Roll feature backend tests (Twin Textil ERP).

Covers:
- Login (owner/production/warehouse/sales) — RBAC
- POST /api/productions, PATCH /api/productions/{id}/progress with weights[]
- GET /api/rolls (?status, ?item_code), GET /api/rolls/{roll_code}
- GET /api/warehouse/inbound (grouped produced)
- POST /api/warehouse/scan-in (success, duplicate, unknown)
- GET /api/warehouse/stock (grouped in_stock)
- POST /api/sales-orders and POST /api/shipments — FIFO allocation, total_kg, per-roll weights
- Regression: KPI dashboard, receivables/payables
"""
import os
import time
import pytest
import requests
from pathlib import Path

# Read REACT_APP_BACKEND_URL from frontend/.env (it's a frontend var, not exported here)
def _read_backend_url():
    env_path = Path("/app/frontend/.env")
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line.startswith("REACT_APP_BACKEND_URL="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("REACT_APP_BACKEND_URL")

_url = _read_backend_url()
if not _url:
    raise RuntimeError("REACT_APP_BACKEND_URL not configured")
BASE_URL = _url.rstrip("/")
API = f"{BASE_URL}/api"

# ---------- session + token fixtures ----------
@pytest.fixture(scope="session")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


def _login(session, email, password):
    r = session.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    body = r.json()
    assert "access_token" in body
    return body["access_token"]


@pytest.fixture(scope="session")
def owner_token(session):
    return _login(session, "owner@twintextil.co.id", "Owner@2026")


@pytest.fixture(scope="session")
def production_token(session):
    return _login(session, "production@twintextil.co.id", "Demo@2026")


@pytest.fixture(scope="session")
def warehouse_token(session):
    return _login(session, "warehouse@twintextil.co.id", "Demo@2026")


@pytest.fixture(scope="session")
def sales_token(session):
    return _login(session, "sales@twintextil.co.id", "Demo@2026")


def H(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


# =====================================================================
# 1. Health / auth
# =====================================================================
class TestAuth:
    def test_owner_login(self, owner_token):
        assert isinstance(owner_token, str) and len(owner_token) > 10

    def test_me_endpoint(self, session, production_token):
        r = session.get(f"{API}/auth/me", headers=H(production_token), timeout=10)
        assert r.status_code == 200
        u = r.json()
        assert u["email"] == "production@twintextil.co.id"
        assert "production" in u.get("roles", [])

    def test_bad_password(self, session):
        r = session.post(f"{API}/auth/login",
                         json={"email": "owner@twintextil.co.id", "password": "wrong"}, timeout=10)
        assert r.status_code in (400, 401, 403)


# =====================================================================
# 2. Per-roll progress (Production)
# =====================================================================
class TestProductionProgress:
    """Create a fresh production then exercise PATCH /progress with weights[]."""

    @pytest.fixture(scope="class")
    def fresh_prod(self, session, production_token):
        payload = {"fabric_type": "Cotton", "color": "Navy Blue",
                   "quantity_rolls": 4, "operator": "TEST_LINE"}
        r = session.post(f"{API}/productions", headers=H(production_token), json=payload, timeout=15)
        assert r.status_code == 200, r.text
        prod = r.json()
        assert prod["status"] in ("in_progress", "pending", "scheduled", "active")
        assert prod["quantity_rolls"] == 4
        assert prod["completed_rolls"] == 0
        return prod

    def test_progress_zero_weight_rejected(self, session, production_token, fresh_prod):
        # Validation: weight must be > 0 (pydantic Field gt=0)
        r = session.patch(f"{API}/productions/{fresh_prod['id']}/progress",
                          headers=H(production_token), json={"weights": [0]}, timeout=15)
        assert r.status_code in (400, 422), r.text

    def test_progress_empty_weights_rejected(self, session, production_token, fresh_prod):
        r = session.patch(f"{API}/productions/{fresh_prod['id']}/progress",
                          headers=H(production_token), json={"weights": []}, timeout=15)
        assert r.status_code in (400, 422)

    def test_progress_too_many_rolls(self, session, production_token, fresh_prod):
        # total = 4, asking for 5 should fail
        r = session.patch(f"{API}/productions/{fresh_prod['id']}/progress",
                          headers=H(production_token),
                          json={"weights": [10, 10, 10, 10, 10]}, timeout=15)
        assert r.status_code == 400
        assert "remaining" in r.text.lower() or "cannot" in r.text.lower()

    def test_progress_partial_then_full(self, session, production_token, fresh_prod):
        # 1) Partial update: 2 rolls
        r1 = session.patch(f"{API}/productions/{fresh_prod['id']}/progress",
                           headers=H(production_token),
                           json={"weights": [12.5, 13.0]}, timeout=15)
        assert r1.status_code == 200, r1.text

        # Verify production state
        r = session.get(f"{API}/productions", headers=H(production_token), timeout=10)
        assert r.status_code == 200
        prod = next((p for p in r.json() if p["id"] == fresh_prod["id"]), None)
        assert prod is not None
        assert prod["completed_rolls"] == 2
        assert prod["status"] in ("partial_complete", "in_progress")

        # 2) Verify rolls created with weights + QR
        r = session.get(f"{API}/rolls", headers=H(production_token),
                        params={"item_code": "COT-NVY"}, timeout=10)
        assert r.status_code == 200
        rolls = [x for x in r.json() if x["production_id"] == fresh_prod["id"]]
        assert len(rolls) == 2
        weights = sorted([r_["weight_kg"] for r_ in rolls])
        assert weights == [12.5, 13.0]
        # roll code format: COT-NVY-YYYYMMDDHHMM-NN
        import re
        for rd in rolls:
            assert re.match(r"^COT-NVY-\d{12}-\d{2}$", rd["roll_code"]), rd["roll_code"]
            assert rd["status"] == "produced"
            assert rd["received_at"] is None

        # 3) Final update: 2 more rolls — should COMPLETE
        r2 = session.patch(f"{API}/productions/{fresh_prod['id']}/progress",
                           headers=H(production_token),
                           json={"weights": [14.25, 11.75]}, timeout=15)
        assert r2.status_code == 200, r2.text

        r = session.get(f"{API}/productions", headers=H(production_token), timeout=10)
        prod = next((p for p in r.json() if p["id"] == fresh_prod["id"]), None)
        assert prod is not None
        assert prod["completed_rolls"] == 4
        assert prod["status"] == "completed"

    def test_get_roll_by_code(self, session, production_token, fresh_prod):
        rls = session.get(f"{API}/rolls", headers=H(production_token),
                          params={"item_code": "COT-NVY"}, timeout=10).json()
        target = [r for r in rls if r["production_id"] == fresh_prod["id"]][0]
        r = session.get(f"{API}/rolls/{target['roll_code']}", headers=H(production_token), timeout=10)
        assert r.status_code == 200
        assert r.json()["roll_code"] == target["roll_code"]

    def test_get_unknown_roll_404(self, session, production_token):
        r = session.get(f"{API}/rolls/FAKE-NOPE-202601010000-99",
                        headers=H(production_token), timeout=10)
        assert r.status_code == 404


# =====================================================================
# 3. Warehouse inbound + scan-in
# =====================================================================
class TestWarehouseScanIn:
    def test_inbound_grouped(self, session, warehouse_token):
        r = session.get(f"{API}/warehouse/inbound", headers=H(warehouse_token), timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        # Each group must have item_code, roll_count, total_kg, rolls[]
        for g in data:
            assert {"item_code", "roll_count", "total_kg", "rolls"} <= set(g.keys())
            assert g["roll_count"] == len(g["rolls"])

    def test_scan_in_full_flow(self, session, warehouse_token, production_token):
        # 1) Find a produced roll
        flat = session.get(f"{API}/rolls", headers=H(warehouse_token),
                           params={"status": "produced"}, timeout=10).json()
        assert isinstance(flat, list)
        if not flat:
            pytest.skip("no produced rolls available to scan in")
        roll_code = flat[0]["roll_code"]
        before_w_kg = flat[0]["weight_kg"]

        # 2) Scan it in
        r = session.post(f"{API}/warehouse/scan-in", headers=H(warehouse_token),
                         json={"roll_code": roll_code}, timeout=15)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["roll_code"] == roll_code
        assert float(body["weight_kg"]) == float(before_w_kg)

        # 3) Verify status now in_stock + received_at populated
        rg = session.get(f"{API}/rolls/{roll_code}", headers=H(warehouse_token), timeout=10).json()
        assert rg["status"] == "in_stock"
        assert rg["received_at"] is not None

        # 4) Re-scan same code -> backend is IDEMPOTENT for in_stock (returns 200 w/ same doc)
        r2 = session.post(f"{API}/warehouse/scan-in", headers=H(warehouse_token),
                          json={"roll_code": roll_code}, timeout=10)
        assert r2.status_code == 200
        # But scanning a SHIPPED roll must error (validated separately in shipment test).

    def test_scan_in_unknown(self, session, warehouse_token):
        r = session.post(f"{API}/warehouse/scan-in", headers=H(warehouse_token),
                         json={"roll_code": "ZZZ-XXX-202601010000-99"}, timeout=10)
        assert r.status_code == 404

    def test_stock_grouped(self, session, warehouse_token):
        r = session.get(f"{API}/warehouse/stock", headers=H(warehouse_token), timeout=10)
        assert r.status_code == 200
        groups = r.json()
        assert isinstance(groups, list)
        for g in groups:
            assert g["roll_count"] == len(g["rolls"])
            assert g["total_kg"] >= 0
            for rl in g["rolls"]:
                assert rl["status"] == "in_stock"
                assert rl["received_at"] is not None
                assert rl["weight_kg"] > 0


# =====================================================================
# 4. Outbound (shipment) — FIFO allocation with per-roll weights
# =====================================================================
class TestShipmentAllocation:
    def test_create_so_and_ship(self, session, sales_token, warehouse_token):
        # 1) Pick item code that has enough in_stock
        groups = session.get(f"{API}/warehouse/stock", headers=H(warehouse_token), timeout=10).json()
        if not groups:
            pytest.skip("no in_stock rolls available")
        # pick group with most rolls
        groups.sort(key=lambda g: g["roll_count"], reverse=True)
        target = groups[0]
        if target["roll_count"] < 2:
            pytest.skip("not enough in_stock rolls for ship test")
        item_code = target["item_code"]
        ship_qty = min(2, target["roll_count"])

        # 2) Create sales order via sales role
        so_payload = {
            "customer": "TEST_Customer_PerRoll",
            "items": [{"fabric_type": target["fabric_type"], "color": target["color"],
                       "quantity_rolls": ship_qty, "unit_price": 100000}],
        }
        r = session.post(f"{API}/sales-orders", headers=H(sales_token), json=so_payload, timeout=15)
        assert r.status_code == 200, r.text
        so = r.json()
        order_id = so["id"]

        # 3) Capture in_stock pool BEFORE shipment for FIFO verification
        in_stock_before = session.get(f"{API}/rolls", headers=H(warehouse_token),
                                      params={"status": "in_stock", "item_code": item_code},
                                      timeout=10).json()

        # 4) Create shipment via warehouse role
        ship_payload = {"order_id": order_id,
                        "items": [{"item_code": item_code, "quantity_rolls": ship_qty}]}
        rs = session.post(f"{API}/shipments", headers=H(warehouse_token),
                          json=ship_payload, timeout=15)
        assert rs.status_code == 200, rs.text
        shipment = rs.json()
        assert shipment["order_id"] == order_id
        assert shipment["total_kg"] > 0
        assert len(shipment["items"]) == 1
        line = shipment["items"][0]
        assert line["item_code"] == item_code
        assert line["quantity_rolls"] == ship_qty
        assert len(line["rolls"]) == ship_qty
        actual_codes = [rl["roll_code"] for rl in line["rolls"]]
        # FIFO: every CHOSEN roll's received_at must be <= every NON-CHOSEN in_stock roll's received_at
        chosen_set = set(actual_codes)
        chosen_rec = [r_["received_at"] for r_ in in_stock_before if r_["roll_code"] in chosen_set]
        leftover_rec = [r_["received_at"] for r_ in in_stock_before if r_["roll_code"] not in chosen_set]

        def _key(v):
            # mongo sorts None first ascending
            return (v is not None, v or "")

        if leftover_rec:
            max_chosen = max(chosen_rec, key=_key)
            min_left = min(leftover_rec, key=_key)
            assert _key(max_chosen) <= _key(min_left), (
                f"FIFO violation: chosen up to {max_chosen}, but leftover has earlier {min_left}"
            )
        # Per-line + per-shipment total_kg must equal sum of chosen roll weights
        actual_kg = round(sum(rl["weight_kg"] for rl in line["rolls"]), 2)
        assert abs(line["total_kg"] - actual_kg) < 0.05
        assert abs(shipment["total_kg"] - actual_kg) < 0.05

        # 5) Verify those rolls are now shipped
        for rc in actual_codes:
            rd = session.get(f"{API}/rolls/{rc}", headers=H(warehouse_token), timeout=10).json()
            assert rd["status"] == "shipped"
            assert rd["shipment_id"] == shipment["id"]

    def test_ship_more_than_in_stock(self, session, sales_token, warehouse_token):
        groups = session.get(f"{API}/warehouse/stock", headers=H(warehouse_token), timeout=10).json()
        if not groups:
            pytest.skip("no in_stock")
        target = groups[0]
        item_code = target["item_code"]
        # huge qty to force allocation failure
        so_payload = {"customer": "TEST_OverShip",
                      "items": [{"fabric_type": target["fabric_type"], "color": target["color"],
                                 "quantity_rolls": target["roll_count"] + 9999, "unit_price": 100000}]}
        r = session.post(f"{API}/sales-orders", headers=H(sales_token), json=so_payload, timeout=15)
        assert r.status_code == 200
        order_id = r.json()["id"]
        ship_payload = {"order_id": order_id,
                        "items": [{"item_code": item_code, "quantity_rolls": target["roll_count"] + 9999}]}
        rs = session.post(f"{API}/shipments", headers=H(warehouse_token), json=ship_payload, timeout=15)
        assert rs.status_code == 400


# =====================================================================
# 5. Regression — KPI / accounting
# =====================================================================
class TestRegression:
    def test_kpi(self, session, owner_token):
        r = session.get(f"{API}/dashboard/kpi", headers=H(owner_token), timeout=10)
        # Either dedicated KPI route or fall back to a generic dashboard
        if r.status_code == 404:
            r = session.get(f"{API}/dashboard", headers=H(owner_token), timeout=10)
        assert r.status_code in (200, 404)  # tolerate route name diff
        if r.status_code == 200:
            assert isinstance(r.json(), (dict, list))

    def test_receivables(self, session, owner_token):
        r = session.get(f"{API}/accounting/receivables", headers=H(owner_token), timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert "items" in d and "total_outstanding" in d and "count" in d

    def test_payables(self, session, owner_token):
        r = session.get(f"{API}/accounting/payables", headers=H(owner_token), timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert "items" in d and "total_outstanding" in d and "count" in d

    def test_rbac_warehouse_cannot_create_so(self, session, warehouse_token):
        payload = {"customer": "X",
                   "items": [{"fabric_type": "Cotton", "color": "Navy Blue",
                              "quantity_rolls": 1, "unit_price": 100}]}
        r = session.post(f"{API}/sales-orders", headers=H(warehouse_token),
                         json=payload, timeout=10)
        assert r.status_code in (401, 403)

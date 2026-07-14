"""Iter15 — regression for the 2-stage kain/celupan production flow, warehouse 6 lanes,
scan-in type enforcement, shipments (kain->vendor, celupan->customer), dye jobs pricing/payment,
and payables including dye jobs. Uses public REACT_APP_BACKEND_URL from frontend/.env."""
import os, re, time, uuid
from pathlib import Path
import pytest, requests

def _load_backend_url():
    if os.environ.get("REACT_APP_BACKEND_URL"):
        return os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
    envp = Path("/app/frontend/.env")
    for line in envp.read_text().splitlines():
        if line.startswith("REACT_APP_BACKEND_URL="):
            return line.split("=", 1)[1].strip().strip('"').rstrip("/")
    raise RuntimeError("REACT_APP_BACKEND_URL not found")

BASE = _load_backend_url()

def _token(email, password):
    r = requests.post(f"{BASE}/api/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]

@pytest.fixture(scope="module")
def owner():
    return {"Authorization": f"Bearer {_token('owner@twintextil.co.id', 'Owner@2026')}"}

@pytest.fixture(scope="module")
def production():
    return {"Authorization": f"Bearer {_token('production@twintextil.co.id', 'Demo@2026')}"}

@pytest.fixture(scope="module")
def warehouse():
    return {"Authorization": f"Bearer {_token('warehouse@twintextil.co.id', 'Demo@2026')}"}

@pytest.fixture(scope="module")
def sales():
    return {"Authorization": f"Bearer {_token('sales@twintextil.co.id', 'Demo@2026')}"}

@pytest.fixture(scope="module")
def purchasing():
    return {"Authorization": f"Bearer {_token('purchasing@twintextil.co.id', 'Demo@2026')}"}

@pytest.fixture(scope="module", autouse=True)
def _reseed(owner):
    # Force-reseed so tests start from known state
    r = requests.post(f"{BASE}/api/seed?force=true", headers=owner, timeout=30)
    assert r.status_code == 200, r.text
    time.sleep(0.5)


# ---- 1) Item-code rules on POST /api/productions (kain) ----
class TestKainProduction:
    def test_240_dmc_mesin34(self, production):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "240", "operator": "DMC", "mesin": "34", "quantity_rolls": 3})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["item_code"] == "240-DMC-34"
        assert d["mesin"] == "34"
        assert d["production_type"] == "kain"

    def test_240_dmc_hitam_ignores_mesin(self, production):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "240", "operator": "DMC Hitam", "mesin": "36", "quantity_rolls": 2})
        assert r.status_code == 200
        d = r.json()
        assert d["item_code"] == "240-DMH"
        assert d["mesin"] in (None, "")

    def test_280_pull_pe(self, production):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "280", "operator": "Pull PE", "quantity_rolls": 2})
        assert r.status_code == 200
        assert r.json()["item_code"] == "280-PPE"

    def test_rib(self, production):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "RIB", "operator": "Rib Warna", "quantity_rolls": 2})
        assert r.status_code == 200
        assert r.json()["item_code"] == "RIB-RIB"

    def test_invalid_yarn_for_gramasi(self, production):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "280", "operator": "DMC", "quantity_rolls": 1})
        assert r.status_code == 400
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "RIB", "operator": "SUNSON", "quantity_rolls": 1})
        assert r.status_code == 400

    def test_rbac_sales_forbidden(self, sales):
        r = requests.post(f"{BASE}/api/productions", headers=sales,
            json={"fabric_type": "240", "operator": "DMC", "mesin": "34", "quantity_rolls": 1})
        assert r.status_code == 403


# ---- 2) Progress creates rolls with proper code + type ----
class TestProgressCreatesRolls:
    def test_progress_creates_kain_rolls(self, production):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "240", "operator": "SUNSON", "mesin": "36", "quantity_rolls": 2})
        pid = r.json()["id"]; code = r.json()["item_code"]
        assert code == "240-SUN-36"
        r = requests.patch(f"{BASE}/api/productions/{pid}/progress", headers=production,
            json={"weights": [23.5, 24.0]})
        assert r.status_code == 200, r.text
        prod = r.json()
        assert prod["status"] == "completed"
        assert prod["completed_rolls"] == 2
        rolls = requests.get(f"{BASE}/api/rolls?production_id={pid}", headers=production).json()
        assert len(rolls) == 2
        pat = re.compile(rf"^{re.escape(code)}-\d{{12}}-\d{{2}}$")
        for r_ in rolls:
            assert pat.match(r_["roll_code"]), r_["roll_code"]
            assert r_["type"] == "kain"
            assert r_["status"] == "produced"

    def test_progress_rejects_zero_weight(self, production):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "240", "operator": "DMC", "mesin": "34", "quantity_rolls": 2})
        pid = r.json()["id"]
        # pydantic gt=0 -> 422; endpoint also rejects w<=0 with 400 if it slips.
        r = requests.patch(f"{BASE}/api/productions/{pid}/progress", headers=production,
            json={"weights": [0]})
        assert r.status_code in (400, 422)


# ---- 3) Warehouse: scan-in with expected_type enforcement + 6 lanes ----
class TestWarehouseScanAndLanes:
    def test_scan_kain_into_kain_lane(self, production, warehouse):
        r = requests.post(f"{BASE}/api/productions", headers=production,
            json={"fabric_type": "240", "operator": "DMC", "mesin": "34", "quantity_rolls": 1})
        pid = r.json()["id"]
        requests.patch(f"{BASE}/api/productions/{pid}/progress", headers=production,
            json={"weights": [25.0]})
        rolls = requests.get(f"{BASE}/api/rolls?production_id={pid}", headers=production).json()
        rc = rolls[0]["roll_code"]
        # wrong lane -> 400
        r = requests.post(f"{BASE}/api/warehouse/scan-in", headers=warehouse,
            json={"roll_code": rc, "expected_type": "celupan"})
        assert r.status_code == 400
        # correct lane -> in_stock
        r = requests.post(f"{BASE}/api/warehouse/scan-in", headers=warehouse,
            json={"roll_code": rc, "expected_type": "kain"})
        assert r.status_code == 200
        assert r.json()["status"] == "in_stock"

    def test_six_lane_endpoints(self, owner):
        for t in ("kain", "celupan"):
            for lane in ("inbound", "stock", "outbound"):
                r = requests.get(f"{BASE}/api/warehouse/{lane}?type={t}", headers=owner)
                assert r.status_code == 200, f"{lane}/{t}: {r.text}"
                assert isinstance(r.json(), list)


# ---- 4) Celupan locks kain, insufficient blocks, dye job registered ----
class TestCelupan:
    def _seed_kain_stock(self, production, warehouse, gramasi, yarn, mesin, n):
        r = requests.post(f"{BASE}/api/productions", headers=production, json={
            "fabric_type": gramasi, "operator": yarn, "mesin": mesin, "quantity_rolls": n})
        pid = r.json()["id"]
        requests.patch(f"{BASE}/api/productions/{pid}/progress", headers=production,
            json={"weights": [24.0] * n})
        rolls = requests.get(f"{BASE}/api/rolls?production_id={pid}", headers=production).json()
        for r_ in rolls:
            rr = requests.post(f"{BASE}/api/warehouse/scan-in", headers=warehouse,
                json={"roll_code": r_["roll_code"], "expected_type": "kain"})
            assert rr.status_code == 200
        return [r_["roll_code"] for r_ in rolls]

    def test_celupan_locks_kain_and_creates_dye_job(self, production, warehouse, purchasing):
        codes = self._seed_kain_stock(production, warehouse, "240", "DMC", "34", 3)
        vendor = f"TEST_Vendor_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{BASE}/api/celupan", headers=production, json={
            "fabric_type": "240", "operator": "DMC", "color": "HITAM 516",
            "quantity_rolls": 2, "job_type": "Celupan", "vendor": vendor})
        assert r.status_code == 200, r.text
        cel = r.json()
        assert cel["item_code"] == "240-DMC-HTM5"
        assert cel["vendor"] == vendor
        assert len(cel["source_roll_codes"]) == 2
        # Verify the rolls celupan picked are reserved-for-this-celupan (celupan picks oldest first)
        for c in cel["source_roll_codes"]:
            rr = requests.get(f"{BASE}/api/rolls/{c}", headers=production).json()
            assert rr["status"] == "reserved"
            assert rr.get("reserved_for_type") == "celupan"
            assert rr.get("reserved_for_id") == cel["id"]
        # dye job registered
        djs = requests.get(f"{BASE}/api/dye-jobs", headers=purchasing).json()
        my = [j for j in djs if j["celupan_id"] == cel["id"]]
        assert len(my) == 1
        assert my[0]["vendor"] == vendor
        assert my[0]["price_per_kg"] == 0.0
        return cel, my[0], codes

    def test_celupan_insufficient_stock_400(self, production):
        r = requests.post(f"{BASE}/api/celupan", headers=production, json={
            "fabric_type": "240", "operator": "DMC", "color": "MAROON",
            "quantity_rolls": 9999, "job_type": "Celupan", "vendor": "PT Warna Jaya"})
        assert r.status_code == 400
        assert "tidak cukup" in r.text or "terkunci" in r.text


# ---- 5) Full flow: kain -> celupan -> outbound-kain (vendor) -> celupan progress -> outbound-celupan (customer) ----
class TestEndToEndFlow:
    def test_full_flow(self, production, warehouse, sales, purchasing):
        # 1. produce & receive 3 kain
        r = requests.post(f"{BASE}/api/productions", headers=production, json={
            "fabric_type": "240", "operator": "SUNSON", "mesin": "34", "quantity_rolls": 3})
        pid = r.json()["id"]
        requests.patch(f"{BASE}/api/productions/{pid}/progress", headers=production,
            json={"weights": [24.0, 24.5, 25.0]})
        rolls = requests.get(f"{BASE}/api/rolls?production_id={pid}", headers=production).json()
        for r_ in rolls:
            requests.post(f"{BASE}/api/warehouse/scan-in", headers=warehouse,
                json={"roll_code": r_["roll_code"], "expected_type": "kain"})

        # 2. Create celupan (locks 3 kain) with color MOCA 38
        vendor = f"TEST_E2E_Vendor_{uuid.uuid4().hex[:6]}"
        r = requests.post(f"{BASE}/api/celupan", headers=production, json={
            "fabric_type": "240", "operator": "SUNSON", "color": "MOCA 38",
            "quantity_rolls": 3, "job_type": "Celupan", "vendor": vendor})
        assert r.status_code == 200
        cel = r.json()
        cel_id = cel["id"]
        cel_code = cel["item_code"]  # 240-SUN-MOC38

        # 3. Outbound-kain shows this celupan group; ship it -> vendor
        ob = requests.get(f"{BASE}/api/warehouse/outbound?type=kain", headers=warehouse).json()
        my_group = [g for g in ob if g["target_id"] == cel_id]
        assert len(my_group) == 1
        assert my_group[0]["destination"] == vendor
        assert my_group[0]["roll_count"] == 3

        r = requests.post(f"{BASE}/api/shipments", headers=warehouse,
            json={"target_type": "celupan", "target_id": cel_id})
        assert r.status_code == 200, r.text
        ship = r.json()
        assert ship["destination"] == vendor
        assert ship["surat_jalan_no"].startswith("SJ-")
        # All 3 kain rolls now shipped
        for rc in cel["source_roll_codes"]:
            rr = requests.get(f"{BASE}/api/rolls/{rc}", headers=production).json()
            assert rr["status"] == "shipped"

        # 4. Celupan progress -> creates 3 celupan rolls
        r = requests.patch(f"{BASE}/api/productions/{cel_id}/progress", headers=production,
            json={"weights": [23.0, 23.5, 24.0]})
        assert r.status_code == 200
        cel_rolls = requests.get(f"{BASE}/api/rolls?production_id={cel_id}", headers=production).json()
        assert len(cel_rolls) == 3
        for r_ in cel_rolls:
            assert r_["type"] == "celupan"
            assert r_["color"] == "MOCA 38"
            assert r_["item_code"] == cel_code

        # Dye-job total_kg updated
        djs = requests.get(f"{BASE}/api/dye-jobs", headers=purchasing).json()
        job = [j for j in djs if j["celupan_id"] == cel_id][0]
        assert job["total_kg"] > 0

        # 5. Scan-in celupan rolls (verify type check: wrong lane fails)
        r = requests.post(f"{BASE}/api/warehouse/scan-in", headers=warehouse,
            json={"roll_code": cel_rolls[0]["roll_code"], "expected_type": "kain"})
        assert r.status_code == 400
        for r_ in cel_rolls:
            r2 = requests.post(f"{BASE}/api/warehouse/scan-in", headers=warehouse,
                json={"roll_code": r_["roll_code"], "expected_type": "celupan"})
            assert r2.status_code == 200
            assert r2.json()["status"] == "in_stock"

        # 6. Sales order reserves whole celupan rolls
        customer = f"TEST_Cust_{uuid.uuid4().hex[:6]}"
        items = [{"roll_code": r_["roll_code"], "kg": r_["weight_kg"], "unit_price": 70000.0}
                 for r_ in cel_rolls]
        r = requests.post(f"{BASE}/api/sales-orders", headers=sales,
            json={"customer": customer, "items": items})
        assert r.status_code == 200, r.text
        so = r.json()
        assert so["total"] == round(sum(r_["weight_kg"] * 70000 for r_ in cel_rolls), 2)
        assert so["total_rolls"] == 3
        # rolls are now reserved
        for r_ in cel_rolls:
            rr = requests.get(f"{BASE}/api/rolls/{r_['roll_code']}", headers=sales).json()
            assert rr["status"] == "reserved"
            assert rr["reserved_for_type"] == "sales"

        # 7. Outbound-celupan shows this SO -> customer
        ob = requests.get(f"{BASE}/api/warehouse/outbound?type=celupan", headers=warehouse).json()
        mine = [g for g in ob if g["target_id"] == so["id"]]
        assert len(mine) == 1
        assert mine[0]["destination"] == customer

        # 8. Ship celupan -> customer
        r = requests.post(f"{BASE}/api/shipments", headers=warehouse,
            json={"target_type": "sales", "target_id": so["id"]})
        assert r.status_code == 200
        for r_ in cel_rolls:
            rr = requests.get(f"{BASE}/api/rolls/{r_['roll_code']}", headers=sales).json()
            assert rr["status"] == "shipped"

        # 9. Purchasing: set dye price, then pay
        pr = requests.put(f"{BASE}/api/dye-jobs/{job['id']}/price", headers=purchasing,
            json={"price_per_kg": 7500.0})
        assert pr.status_code == 200
        updated = pr.json()
        assert updated["price_per_kg"] == 7500.0
        assert updated["total"] == round(updated["total_kg"] * 7500.0, 2)

        # Payables includes dye_job
        pay = requests.get(f"{BASE}/api/accounting/payables", headers=purchasing).json()
        assert any(x.get("kind") == "dye_job" and x.get("id") == job["id"] for x in pay["items"])

        pr = requests.patch(f"{BASE}/api/dye-jobs/{job['id']}/payment", headers=purchasing,
            json={"amount_paid": updated["total"]})
        assert pr.status_code == 200
        assert pr.json()["status"] == "paid"


# ---- 6) Sales rejects non-celupan rolls ----
class TestSalesRejectsKain:
    def test_kain_roll_cannot_be_sold(self, production, warehouse, sales):
        r = requests.post(f"{BASE}/api/productions", headers=production, json={
            "fabric_type": "RIB", "operator": "Rib Warna", "quantity_rolls": 1})
        pid = r.json()["id"]
        requests.patch(f"{BASE}/api/productions/{pid}/progress", headers=production,
            json={"weights": [22.0]})
        rolls = requests.get(f"{BASE}/api/rolls?production_id={pid}", headers=production).json()
        rc = rolls[0]["roll_code"]
        requests.post(f"{BASE}/api/warehouse/scan-in", headers=warehouse,
            json={"roll_code": rc, "expected_type": "kain"})
        r = requests.post(f"{BASE}/api/sales-orders", headers=sales, json={
            "customer": "TEST_ShouldFail", "items": [{"roll_code": rc, "kg": 22.0, "unit_price": 60000}]})
        assert r.status_code == 400
        assert "celupan" in r.text.lower()

"""
Iteration 12 — regression tests for:
 (A) PARTIAL SALE: selling < roll.weight_kg deducts weight, keeps status=in_stock,
     reduces warehouse group total_kg; scanning same roll again limits kg to remaining.
 (B) FULL SALE: selling full remaining weight sets weight_kg=0, status=sold,
     roll no longer appears in warehouse in-stock.
 (C) PARTIAL SEND on outbound: shipment payload {order_id, roll_codes:[subset]}
     ships only that subset; order becomes partial_send; a second batch completes it;
     surat_jalan numbering is per-batch (SJ-<on>-01, -02).
 (D) Partial-send validation: (i) roll not in PO -> 'bukan bagian dari PO';
     (ii) roll already shipped -> 'sudah dikirim'.
 (E) Regression: reseed via POST /api/seed?force=true (owner); accounting endpoints;
     dashboard KPIs.
"""
import os
import pytest
import requests


def _load_backend_url():
    v = os.environ.get("REACT_APP_BACKEND_URL")
    if v: return v
    fp = "/app/frontend/.env"
    if os.path.exists(fp):
        for line in open(fp):
            if line.startswith("REACT_APP_BACKEND_URL="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("REACT_APP_BACKEND_URL missing")


BASE = _load_backend_url().rstrip("/") + "/api"


def _login(email, password):
    r = requests.post(f"{BASE}/auth/login", json={"email": email, "password": password}, timeout=30)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture(scope="module")
def owner_token(): return _login("owner@twintextil.co.id", "Owner@2026")


@pytest.fixture(scope="module")
def sales_token(): return _login("sales@twintextil.co.id", "Demo@2026")


@pytest.fixture(scope="module")
def warehouse_token(): return _login("warehouse@twintextil.co.id", "Demo@2026")


@pytest.fixture(scope="module", autouse=True)
def reseed(owner_token):
    """Reseed once for a clean slate."""
    r = requests.post(f"{BASE}/seed?force=true", headers=_auth(owner_token), timeout=90)
    assert r.status_code == 200, r.text


def _in_stock_rolls(token, n=1):
    r = requests.get(f"{BASE}/rolls?status=in_stock", headers=_auth(token), timeout=30)
    assert r.status_code == 200
    return r.json()[:n] if n else r.json()


def _get_roll(token, code):
    r = requests.get(f"{BASE}/rolls/{code}", headers=_auth(token), timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def _group_kg(token, item_code):
    r = requests.get(f"{BASE}/warehouse/stock", headers=_auth(token), timeout=30)
    assert r.status_code == 200
    for g in r.json():
        if g["item_code"] == item_code: return float(g["total_kg"])
    return 0.0


# ---------------- (A) partial sale keeps roll in stock ----------------

def test_partial_sale_deducts_weight_keeps_in_stock(sales_token, warehouse_token):
    rolls = _in_stock_rolls(warehouse_token, 5)
    # pick a roll with weight >= 5kg so partial sale is meaningful
    roll = next(r for r in rolls if float(r["weight_kg"]) >= 5.0)
    rc, w0 = roll["roll_code"], float(roll["weight_kg"])
    ic = roll["item_code"]
    grp_kg_before = _group_kg(warehouse_token, ic)
    sell_kg = 1.4

    resp = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_Iter12_Partial",
        "items": [{"roll_code": rc, "kg": sell_kg, "unit_price": 50000}],
    }, timeout=30)
    assert resp.status_code == 200, resp.text
    order = resp.json()

    after = _get_roll(warehouse_token, rc)
    assert after["status"] == "in_stock", after
    assert abs(float(after["weight_kg"]) - (w0 - sell_kg)) < 0.01, (after["weight_kg"], w0, sell_kg)

    grp_kg_after = _group_kg(warehouse_token, ic)
    assert abs(grp_kg_before - grp_kg_after - sell_kg) < 0.05, (grp_kg_before, grp_kg_after, sell_kg)

    # persist for next test
    pytest.iter12_partial_roll = rc
    pytest.iter12_partial_remaining = round(w0 - sell_kg, 2)
    pytest.iter12_partial_order_id = order["id"]
    pytest.iter12_partial_order_number = order["order_number"]


def test_second_scan_defaults_to_reduced_remaining(sales_token, warehouse_token):
    rc = pytest.iter12_partial_roll
    remaining = pytest.iter12_partial_remaining
    # attempting to sell MORE than remaining should fail
    over = remaining + 0.5
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_Iter12_Over",
        "items": [{"roll_code": rc, "kg": over, "unit_price": 50000}],
    }, timeout=30)
    assert r.status_code == 400, r.text
    assert "melebihi" in r.text.lower() or "cukup" in r.text.lower()

    # selling exactly remaining should succeed and consume roll
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_Iter12_Consume",
        "items": [{"roll_code": rc, "kg": remaining, "unit_price": 50000}],
    }, timeout=30)
    assert r.status_code == 200, r.text
    after = _get_roll(warehouse_token, rc)
    assert after["status"] == "sold"
    assert float(after["weight_kg"]) == 0


# ---------------- (B) full sale consumes roll ----------------

def test_full_sale_consumes_roll(sales_token, warehouse_token):
    rolls = _in_stock_rolls(warehouse_token, 20)
    roll = rolls[0]
    rc, w = roll["roll_code"], float(roll["weight_kg"])
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_Iter12_Full",
        "items": [{"roll_code": rc, "kg": w, "unit_price": 60000}],
    }, timeout=30)
    assert r.status_code == 200, r.text
    after = _get_roll(warehouse_token, rc)
    assert after["status"] == "sold"
    assert float(after["weight_kg"]) == 0

    # warehouse in-stock should NOT list this roll anymore
    ws = requests.get(f"{BASE}/warehouse/stock", headers=_auth(warehouse_token), timeout=30).json()
    codes = {rl["roll_code"] for g in ws for rl in g["rolls"]}
    assert rc not in codes


# ---------------- (C) partial send outbound ----------------

def test_partial_send_ships_subset(sales_token, warehouse_token):
    # Create an order with 3 rolls
    rolls = _in_stock_rolls(warehouse_token, 20)
    picked = rolls[:3]
    payload = {
        "customer": "TEST_Iter12_Batches",
        "items": [{"roll_code": r["roll_code"], "kg": float(r["weight_kg"]), "unit_price": 55000} for r in picked],
    }
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json=payload, timeout=30)
    assert r.status_code == 200, r.text
    order = r.json()
    oid, on = order["id"], order["order_number"]

    # Ship batch 1: first 2 rolls
    codes_batch1 = [picked[0]["roll_code"], picked[1]["roll_code"]]
    r = requests.post(f"{BASE}/shipments", headers=_auth(warehouse_token),
                      json={"order_id": oid, "roll_codes": codes_batch1}, timeout=30)
    assert r.status_code == 200, r.text
    ship1 = r.json()
    assert ship1["surat_jalan_no"] == f"SJ-{on}-01"
    assert ship1["batch_number"] == 1
    # roll counts in shipment
    total_r = sum(len(l["rolls"]) for l in ship1["items"])
    assert total_r == 2

    # Order should now be partial_send
    o = requests.get(f"{BASE}/sales-orders/{oid}", headers=_auth(sales_token), timeout=30).json()
    assert o["shipment_status"] == "partial_send", o
    assert o["total_shipped"] == 2

    # Ship batch 2: last roll
    codes_batch2 = [picked[2]["roll_code"]]
    r = requests.post(f"{BASE}/shipments", headers=_auth(warehouse_token),
                      json={"order_id": oid, "roll_codes": codes_batch2}, timeout=30)
    assert r.status_code == 200, r.text
    ship2 = r.json()
    assert ship2["surat_jalan_no"] == f"SJ-{on}-02"
    assert ship2["batch_number"] == 2

    o = requests.get(f"{BASE}/sales-orders/{oid}", headers=_auth(sales_token), timeout=30).json()
    assert o["shipment_status"] == "complete"
    assert o["total_shipped"] == 3

    pytest.iter12_partial_send_oid = oid
    pytest.iter12_partial_send_on = on
    pytest.iter12_shipped_code = codes_batch2[0]


# ---------------- (D) partial-send validations ----------------

def test_partial_send_rejects_roll_not_in_po(sales_token, warehouse_token):
    # New order with 2 rolls
    rolls = _in_stock_rolls(warehouse_token, 20)
    picked = rolls[:2]
    outsider = rolls[5]["roll_code"]  # NOT in this order
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_Iter12_ValidPO",
        "items": [{"roll_code": p["roll_code"], "kg": float(p["weight_kg"]), "unit_price": 40000} for p in picked],
    }, timeout=30)
    assert r.status_code == 200, r.text
    oid = r.json()["id"]

    r = requests.post(f"{BASE}/shipments", headers=_auth(warehouse_token),
                      json={"order_id": oid, "roll_codes": [outsider]}, timeout=30)
    assert r.status_code == 400, r.text
    assert "bukan bagian dari po" in r.text.lower(), r.text


def test_partial_send_rejects_already_shipped(warehouse_token):
    oid = pytest.iter12_partial_send_oid
    already = pytest.iter12_shipped_code
    r = requests.post(f"{BASE}/shipments", headers=_auth(warehouse_token),
                      json={"order_id": oid, "roll_codes": [already]}, timeout=30)
    assert r.status_code == 400, r.text
    assert "sudah dikirim" in r.text.lower(), r.text


# ---------------- (E) regression ----------------

def test_accounting_receivables(owner_token):
    r = requests.get(f"{BASE}/accounting/receivables", headers=_auth(owner_token), timeout=30)
    assert r.status_code == 200
    j = r.json()
    assert "items" in j and "total_outstanding" in j


def test_accounting_payables(owner_token):
    r = requests.get(f"{BASE}/accounting/payables", headers=_auth(owner_token), timeout=30)
    assert r.status_code == 200
    j = r.json()
    assert "items" in j


def test_dashboard_kpis(owner_token):
    r = requests.get(f"{BASE}/dashboard/kpi", headers=_auth(owner_token), timeout=30)
    assert r.status_code == 200
    assert isinstance(r.json(), dict) and len(r.json()) > 0

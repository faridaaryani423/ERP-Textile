"""
Iteration 11 - Sales-by-Roll-Scan + One-Click Outbound
Covers:
 - POST /api/sales-orders takes roll_code + kg + unit_price (per kg)
 - kg must be <= roll.weight_kg
 - only in_stock rolls can be sold; duplicates rejected; unknown rolls rejected
 - Rolls are claimed: status becomes 'sold' with order_id, sold_kg, sold_at
 - Sold rolls disappear from warehouse in-stock
 - POST /api/shipments only needs {order_id} and ships ALL committed rolls
 - Shipment items include per-roll rolls[] with weight_kg and correct total_kg
 - Sales order normalization surfaces total_rolls, total_kg, shipment_status
"""
import os
import pytest
import requests

def _load_backend_url():
    v = os.environ.get("REACT_APP_BACKEND_URL")
    if v:
        return v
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


@pytest.fixture(scope="module")
def owner_token():
    return _login("owner@twintextil.co.id", "Owner@2026")


@pytest.fixture(scope="module")
def sales_token():
    return _login("sales@twintextil.co.id", "Demo@2026")


@pytest.fixture(scope="module")
def warehouse_token():
    return _login("warehouse@twintextil.co.id", "Demo@2026")


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _in_stock_rolls(token, n=2):
    r = requests.get(f"{BASE}/rolls?status=in_stock", headers=_auth(token), timeout=30)
    assert r.status_code == 200, r.text
    rolls = r.json()
    assert len(rolls) >= n, f"seed lacks in-stock rolls (need {n}, got {len(rolls)})"
    return rolls


# ---------------- happy-path sales order ----------------

def test_create_sales_order_with_roll_scan(sales_token, warehouse_token):
    rolls = _in_stock_rolls(warehouse_token, 2)
    r1, r2 = rolls[0], rolls[1]
    payload = {
        "customer": "TEST_Iter11_Customer",
        "items": [
            {"roll_code": r1["roll_code"], "kg": float(r1["weight_kg"]), "unit_price": 55000},
            {"roll_code": r2["roll_code"], "kg": round(float(r2["weight_kg"]) / 2, 2), "unit_price": 60000},
        ],
    }
    resp = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json=payload, timeout=30)
    assert resp.status_code == 200, resp.text
    order = resp.json()
    assert order["total_rolls"] == 2
    assert order["total_shipped"] == 0
    assert order["shipment_status"] == "pending"
    # totals: sum(kg * price) - use approx
    expected = round(payload["items"][0]["kg"] * 55000 + payload["items"][1]["kg"] * 60000, 2)
    assert abs(order["total"] - expected) < 0.5, (order["total"], expected)
    assert order["items"][0]["roll_code"] == r1["roll_code"]
    assert order["items"][0]["line_total"] == round(payload["items"][0]["kg"] * 55000, 2)

    # Verify rolls are now 'sold' with order_id
    for rc in [r1["roll_code"], r2["roll_code"]]:
        rr = requests.get(f"{BASE}/rolls/{rc}", headers=_auth(warehouse_token), timeout=30)
        assert rr.status_code == 200
        rj = rr.json()
        assert rj["status"] == "sold", rj
        assert rj.get("order_id") == order["id"]

    # Sold rolls should NOT appear in warehouse in-stock
    r = requests.get(f"{BASE}/warehouse/stock", headers=_auth(warehouse_token), timeout=30)
    assert r.status_code == 200
    codes_still_in_stock = {rl["roll_code"] for grp in r.json() for rl in grp["rolls"]}
    assert r1["roll_code"] not in codes_still_in_stock
    assert r2["roll_code"] not in codes_still_in_stock

    # Persist for downstream shipment test
    pytest.iter11_order_id = order["id"]
    pytest.iter11_order_number = order["order_number"]
    pytest.iter11_expected_total_kg = round(payload["items"][0]["kg"] + payload["items"][1]["kg"], 2)


# ---------------- validations ----------------

def test_reject_unknown_roll(sales_token):
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_bad", "items": [{"roll_code": "DOES-NOT-EXIST-999", "kg": 1, "unit_price": 100}]
    }, timeout=30)
    assert r.status_code in (400, 404), r.text
    assert "tidak dikenal" in r.text.lower() or "not" in r.text.lower()


def test_reject_over_weight(sales_token, warehouse_token):
    rolls = _in_stock_rolls(warehouse_token, 1)
    rc = rolls[0]["roll_code"]
    w = float(rolls[0]["weight_kg"])
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_over",
        "items": [{"roll_code": rc, "kg": w + 5, "unit_price": 1000}]
    }, timeout=30)
    assert r.status_code == 400, r.text
    assert "melebihi" in r.text.lower() or "exceed" in r.text.lower()


def test_reject_duplicate_scan(sales_token, warehouse_token):
    rolls = _in_stock_rolls(warehouse_token, 1)
    rc = rolls[0]["roll_code"]
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_dup",
        "items": [
            {"roll_code": rc, "kg": 1, "unit_price": 100},
            {"roll_code": rc, "kg": 1, "unit_price": 100},
        ]
    }, timeout=30)
    assert r.status_code == 400, r.text


def test_reject_already_sold_roll(sales_token):
    # The rolls consumed by test_create_sales_order_with_roll_scan are now 'sold'.
    # Trying to sell one again should fail with 400 status-not-in-stock.
    # Fetch first order's items list to grab a sold roll
    r = requests.get(f"{BASE}/sales-orders", headers=_auth(sales_token), timeout=30)
    assert r.status_code == 200
    sold_rc = None
    for o in r.json():
        if o.get("customer") == "TEST_Iter11_Customer":
            sold_rc = o["items"][0]["roll_code"]
            break
    assert sold_rc, "did not find previous test order"
    r = requests.post(f"{BASE}/sales-orders", headers=_auth(sales_token), json={
        "customer": "TEST_resale",
        "items": [{"roll_code": sold_rc, "kg": 1, "unit_price": 100}]
    }, timeout=30)
    assert r.status_code == 400, r.text
    assert "tidak tersedia" in r.text.lower() or "not" in r.text.lower()


# ---------------- one-click shipment ----------------

def test_one_click_shipment(warehouse_token, sales_token):
    order_id = pytest.iter11_order_id
    resp = requests.post(f"{BASE}/shipments", headers=_auth(warehouse_token), json={"order_id": order_id}, timeout=30)
    assert resp.status_code == 200, resp.text
    ship = resp.json()
    assert ship["order_id"] == order_id
    assert ship["surat_jalan_no"].startswith(f"SJ-{pytest.iter11_order_number}")
    assert abs(ship["total_kg"] - pytest.iter11_expected_total_kg) < 0.5
    # each item line has rolls[] with per-roll weight_kg
    total_roll_lines = 0
    for line in ship["items"]:
        assert "rolls" in line and isinstance(line["rolls"], list) and len(line["rolls"]) > 0
        for rl in line["rolls"]:
            assert "roll_code" in rl and "weight_kg" in rl
            total_roll_lines += 1
    assert total_roll_lines == 2

    # Order becomes shipment_status = complete
    r = requests.get(f"{BASE}/sales-orders/{order_id}", headers=_auth(sales_token), timeout=30)
    assert r.status_code == 200
    o = r.json()
    assert o["shipment_status"] == "complete", o
    assert o["total_shipped"] == 2


def test_second_shipment_rejected(warehouse_token):
    order_id = pytest.iter11_order_id
    r = requests.post(f"{BASE}/shipments", headers=_auth(warehouse_token), json={"order_id": order_id}, timeout=30)
    assert r.status_code == 400, r.text  # nothing left to ship


# ---------------- regression ----------------

def test_accounting_endpoints(owner_token):
    r1 = requests.get(f"{BASE}/accounting/receivables", headers=_auth(owner_token), timeout=30)
    r2 = requests.get(f"{BASE}/accounting/payables", headers=_auth(owner_token), timeout=30)
    assert r1.status_code == 200 and r2.status_code == 200
    assert "total_outstanding" in r1.json() and "items" in r1.json()


def test_owner_dashboard_kpis(owner_token):
    r = requests.get(f"{BASE}/dashboard/kpi", headers=_auth(owner_token), timeout=30)
    assert r.status_code == 200
    j = r.json()
    # loose check: at least one of these keys should exist
    assert isinstance(j, dict) and len(j) > 0

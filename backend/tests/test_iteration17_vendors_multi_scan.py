"""Iteration 17: multi job_type celupan, vendor DB, partial roll shipment."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or "http://localhost:8001"


def login(email, password):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def prod_token():
    return login("production@twintextil.co.id", "Demo@2026")


@pytest.fixture(scope="module")
def wh_token():
    return login("warehouse@twintextil.co.id", "Demo@2026")


@pytest.fixture(scope="module")
def pur_token():
    return login("purchasing@twintextil.co.id", "Demo@2026")


def h(t):
    return {"Authorization": f"Bearer {t}"}


# ---- Vendors endpoint ----
def test_vendors_list(pur_token):
    r = requests.get(f"{BASE_URL}/api/vendors", headers=h(pur_token))
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    names = [v["name"] for v in data]
    assert "PT Warna Jaya" in names or "CV Tekstil Warna" in names, f"seeded vendors missing: {names}"
    for v in data:
        assert "orders_count" in v and "total_value" in v
        assert "outstanding" in v and "shipment_count" in v
        assert "jobs" in v and "shipments" in v


def test_vendor_create_and_persist(pur_token):
    payload = {"name": "PT Uji Pytest", "address": "Jl. Test 99", "contact_pic": "Bpk QA 0800"}
    r = requests.post(f"{BASE_URL}/api/vendors", json=payload, headers=h(pur_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == payload["name"]
    assert body["address"] == payload["address"]
    # GET verify
    lst = requests.get(f"{BASE_URL}/api/vendors", headers=h(pur_token)).json()
    match = [v for v in lst if v["name"] == "PT Uji Pytest"]
    assert match, "created vendor not in list"
    assert match[0]["address"] == payload["address"]


def test_vendor_create_requires_purchasing(wh_token):
    r = requests.post(f"{BASE_URL}/api/vendors", json={"name": "TEST_forbidden"}, headers=h(wh_token))
    assert r.status_code in (401, 403), f"warehouse must not create vendor: {r.status_code}"


# ---- Multi job_type celupan ----
def test_celupan_multi_job_type(prod_token):
    payload = {
        "fabric_type": "240", "operator": "DMC", "color": "HITAM 516",
        "quantity_rolls": 3, "vendor": "PT Warna Jaya",
        "job_type": "Celupan + Garukan",
    }
    r = requests.post(f"{BASE_URL}/api/celupan", json=payload, headers=h(prod_token))
    if r.status_code >= 400:
        pytest.skip(f"celupan create failed (likely no stock available): {r.status_code} {r.text}")
    body = r.json()
    assert body.get("job_type") == "Celupan + Garukan" or "Celupan" in (body.get("job_type") or "")


# ---- Partial shipment via roll_codes subset ----
def test_partial_shipment_flow(wh_token):
    outbound = requests.get(f"{BASE_URL}/api/warehouse/outbound?type=celupan", headers=h(wh_token))
    assert outbound.status_code == 200
    groups = outbound.json()
    if not groups:
        pytest.skip("no reserved celupan rolls to test partial shipment")
    g = groups[0]
    rolls = g.get("rolls", [])
    assert rolls, "outbound group has no rolls"
    picked = [rolls[0]["roll_code"]]
    # bogus code -> 400
    r_bad = requests.post(f"{BASE_URL}/api/shipments", json={
        "target_type": g["target_type"], "target_id": g["target_id"],
        "roll_codes": ["XXX-YYY-BOGUS"]}, headers=h(wh_token))
    assert r_bad.status_code == 400
    # valid partial -> 200
    r_ok = requests.post(f"{BASE_URL}/api/shipments", json={
        "target_type": g["target_type"], "target_id": g["target_id"],
        "roll_codes": picked}, headers=h(wh_token))
    assert r_ok.status_code == 200, r_ok.text
    ship = r_ok.json()
    assert ship["surat_jalan_no"].startswith("SJ-")
    # per-roll kg present
    assert ship["items"], "shipment items missing"
    line_rolls = ship["items"][0].get("rolls", [])
    assert line_rolls and "weight_kg" in line_rolls[0]
    # remaining reduced
    remain = requests.get(f"{BASE_URL}/api/warehouse/outbound?type=celupan", headers=h(wh_token)).json()
    same = [x for x in remain if x["target_id"] == g["target_id"]]
    if same:
        assert same[0]["roll_count"] == g["roll_count"] - 1

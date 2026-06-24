"""Iteration 5 backend tests:
- Item codes are DETERMINISTIC per fabric+color across multiple production runs
- /api/items/catalog still returns the 49 fabric x color combos
- Spot-check iter-4 unchanged semantics (auth, item catalog, multi-line sales)
"""
import os, requests, pytest, re
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path("/app/frontend/.env"))
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"

OWNER = ("owner@textila.id", "Owner@2026")


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login failed for {email}: {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def owner_headers():
    tok = _login(*OWNER)
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module", autouse=True)
def reseed(owner_headers):
    r = requests.post(f"{API}/seed?force=true", headers=owner_headers)
    assert r.status_code == 200
    yield


class TestDeterministicItemCode:
    """Item codes are deterministic per fabric+color combination, not per production batch."""

    def test_same_fabric_color_same_code_two_runs(self, owner_headers):
        # Cotton + Ivory White -> COT-IVO (twice)
        r1 = requests.post(f"{API}/productions", headers=owner_headers,
                           json={"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 11})
        r2 = requests.post(f"{API}/productions", headers=owner_headers,
                           json={"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 22})
        assert r1.status_code == 200, r1.text
        assert r2.status_code == 200, r2.text
        d1, d2 = r1.json(), r2.json()
        assert d1["item_code"] == "COT-IVO"
        assert d2["item_code"] == "COT-IVO"
        # Both rows persisted with same code
        assert d1["id"] != d2["id"]
        assert d1["quantity_rolls"] == 11
        assert d2["quantity_rolls"] == 22

    def test_different_combos_different_codes(self, owner_headers):
        combos = [
            ("Polyester", "Navy Blue", "POL-NVY"),
            ("Rayon", "Emerald Green", "RAY-EMR"),
            ("Linen", "Charcoal", "LIN-CHC"),
            ("Silk", "Burgundy", "SLK-BRG"),
            ("Denim", "Indigo", "DEN-IDG"),
            ("Wool", "Mustard", "WOL-MUS"),
        ]
        for fabric, color, expected in combos:
            r = requests.post(f"{API}/productions", headers=owner_headers,
                              json={"fabric_type": fabric, "color": color, "quantity_rolls": 5})
            assert r.status_code == 200, r.text
            assert r.json()["item_code"] == expected, f"{fabric}+{color} expected {expected} got {r.json()['item_code']}"

    def test_lookup_matches_production_code(self, owner_headers):
        r = requests.post(f"{API}/productions", headers=owner_headers,
                          json={"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 3})
        code = r.json()["item_code"]
        lk = requests.get(f"{API}/items/lookup/{code}", headers=owner_headers)
        assert lk.status_code == 200
        d = lk.json()
        assert d["fabric_type"] == "Cotton"
        assert d["color"] == "Ivory White"


class TestItemCatalog:
    def test_catalog_49(self, owner_headers):
        r = requests.get(f"{API}/items/catalog", headers=owner_headers)
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 49
        for x in data:
            assert re.match(r"^[A-Z]{3}-[A-Z]{3}$", x["item_code"])
        assert "COT-IVO" in {x["item_code"] for x in data}


class TestIter4Regression:
    def test_kpi_endpoint(self, owner_headers):
        r = requests.get(f"{API}/dashboard/kpi", headers=owner_headers)
        assert r.status_code == 200

    def test_sales_orders_list_normalized(self, owner_headers):
        r = requests.get(f"{API}/sales-orders", headers=owner_headers)
        assert r.status_code == 200
        for o in r.json():
            assert "items" in o
            assert "shipment_status" in o
            assert o["shipment_status"] in ("pending", "partial_send", "complete")

    def test_warehouse_stock_endpoint(self, owner_headers):
        r = requests.get(f"{API}/warehouse/stock", headers=owner_headers)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

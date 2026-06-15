"""
Backend regression tests for Textile ERP.
Covers: seed idempotency, KPI, productions CRUD, warehouse flow,
sales -> transactions sync, events feed.
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if os.environ.get("REACT_APP_BACKEND_URL") else "https://erp-textile-hub.preview.emergentagent.com"
API = f"{BASE_URL}/api"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- Seed ----------
class TestSeed:
    def test_seed_creates_or_returns_existing(self, session):
        # First call (may seed or report exists)
        r = session.post(f"{API}/seed", timeout=30)
        assert r.status_code == 200
        data = r.json()
        assert "seeded" in data and "message" in data

    def test_seed_idempotent(self, session):
        r = session.post(f"{API}/seed", timeout=30)
        assert r.status_code == 200
        data = r.json()
        # Second call must report seeded=False
        assert data["seeded"] is False
        assert "already" in data["message"].lower()


# ---------- KPI ----------
class TestKPI:
    def test_kpi_has_all_fields(self, session):
        r = session.get(f"{API}/dashboard/kpi", timeout=15)
        assert r.status_code == 200
        d = r.json()
        for k in ["today_revenue", "rolls_produced", "pending_stock",
                  "active_production", "in_stock_count", "pending_orders"]:
            assert k in d, f"Missing KPI field: {k}"
        assert isinstance(d["today_revenue"], (int, float))
        assert isinstance(d["pending_stock"], int)


# ---------- Productions ----------
class TestProductions:
    def test_list_productions(self, session):
        r = session.get(f"{API}/productions", timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_create_complete_propagates_to_stock(self, session):
        # CREATE
        payload = {
            "fabric_type": "TEST_Cotton",
            "color": "TEST_Red",
            "quantity_rolls": 25,
            "operator": "Line T",
        }
        r = session.post(f"{API}/productions", json=payload, timeout=15)
        assert r.status_code == 200
        prod = r.json()
        assert prod["status"] == "active"
        assert prod["fabric_type"] == "TEST_Cotton"
        assert prod["quantity_rolls"] == 25
        prod_id = prod["id"]

        # Verify event was emitted
        ev = session.get(f"{API}/events?limit=10", timeout=15).json()
        assert any(e["kind"] == "production_started" and e.get("meta", {}).get("production_id") == prod_id for e in ev)

        # COMPLETE
        r2 = session.patch(f"{API}/productions/{prod_id}/complete", timeout=15)
        assert r2.status_code == 200
        completed = r2.json()
        assert completed["status"] == "completed"
        assert completed["completed_at"] is not None

        # Verify GET productions reflects status
        plist = session.get(f"{API}/productions?status=completed", timeout=15).json()
        assert any(p["id"] == prod_id for p in plist)

        # Verify stock got the pending entry referencing this production
        stock = session.get(f"{API}/warehouse/stock?status=pending", timeout=15).json()
        match = [s for s in stock if s.get("production_id") == prod_id]
        assert len(match) == 1
        stock_item = match[0]
        assert stock_item["status"] == "pending"
        assert stock_item["fabric_type"] == "TEST_Cotton"
        assert stock_item["quantity_rolls"] == 25

        # Verify completion event
        ev2 = session.get(f"{API}/events?limit=20", timeout=15).json()
        assert any(e["kind"] == "production_completed" and e.get("meta", {}).get("production_id") == prod_id for e in ev2)

        # APPROVE the stock -> in_stock + event
        r3 = session.post(f"{API}/warehouse/{stock_item['id']}/approve", timeout=15)
        assert r3.status_code == 200
        approved = r3.json()
        assert approved["status"] == "in_stock"
        assert approved["approved_at"] is not None

        # Verify GET reflects
        in_stock = session.get(f"{API}/warehouse/stock?status=in_stock", timeout=15).json()
        assert any(s["id"] == stock_item["id"] for s in in_stock)

        # Verify warehouse_approved event
        ev3 = session.get(f"{API}/events?limit=30", timeout=15).json()
        assert any(e["kind"] == "warehouse_approved" and e.get("meta", {}).get("stock_id") == stock_item["id"] for e in ev3)

    def test_complete_nonexistent_returns_404(self, session):
        r = session.patch(f"{API}/productions/does-not-exist/complete", timeout=15)
        assert r.status_code == 404


# ---------- Warehouse ----------
class TestWarehouse:
    def test_list_stock(self, session):
        r = session.get(f"{API}/warehouse/stock", timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_approve_nonexistent_returns_404(self, session):
        r = session.post(f"{API}/warehouse/missing-id/approve", timeout=15)
        assert r.status_code == 404


# ---------- Sales ----------
class TestSales:
    def test_create_sales_order_creates_revenue_txn(self, session):
        # snapshot existing orders
        prev_orders = session.get(f"{API}/sales-orders", timeout=15).json()
        prev_count = len(prev_orders)

        payload = {
            "customer": "TEST_Customer_Sync",
            "fabric_type": "Cotton",
            "color": "Black",
            "quantity_rolls": 10,
            "unit_price": 150000.0,
        }
        r = session.post(f"{API}/sales-orders", json=payload, timeout=15)
        assert r.status_code == 200
        order = r.json()
        assert order["total"] == 1500000.0
        assert order["customer"] == "TEST_Customer_Sync"
        assert order["status"] == "pending"
        # order_number monotonic
        assert order["order_number"].startswith("SO-")

        # Verify in list
        cur_orders = session.get(f"{API}/sales-orders", timeout=15).json()
        assert len(cur_orders) == prev_count + 1
        assert any(o["id"] == order["id"] for o in cur_orders)

        # Verify revenue transaction created
        txns = session.get(f"{API}/transactions", timeout=15).json()
        match = [t for t in txns if t.get("ref") == order["order_number"]]
        assert len(match) == 1
        assert match[0]["type"] == "revenue"
        assert match[0]["amount"] == 1500000.0

        # Verify event
        events = session.get(f"{API}/events?limit=20", timeout=15).json()
        assert any(e["kind"] == "sales_order_created" and e.get("meta", {}).get("order_id") == order["id"] for e in events)

    def test_order_number_monotonic(self, session):
        payload = {
            "customer": "TEST_Customer_B",
            "fabric_type": "Silk",
            "color": "Gold",
            "quantity_rolls": 5,
            "unit_price": 200000.0,
        }
        r1 = session.post(f"{API}/sales-orders", json=payload, timeout=15).json()
        r2 = session.post(f"{API}/sales-orders", json=payload, timeout=15).json()
        n1 = int(r1["order_number"].split("-")[1])
        n2 = int(r2["order_number"].split("-")[1])
        assert n2 > n1


# ---------- Events ----------
class TestEvents:
    def test_events_sorted_desc(self, session):
        r = session.get(f"{API}/events?limit=20", timeout=15)
        assert r.status_code == 200
        evs = r.json()
        assert isinstance(evs, list) and len(evs) >= 1
        # Confirm desc by created_at
        for i in range(len(evs) - 1):
            assert evs[i]["created_at"] >= evs[i + 1]["created_at"]
        # required fields
        for e in evs[:3]:
            for k in ["id", "kind", "message", "meta", "created_at"]:
                assert k in e

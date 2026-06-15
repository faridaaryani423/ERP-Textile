"""
Iteration 3 backend tests: multi-role users, purchasing, payment flows, accounting.
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"

OWNER = ("owner@textila.id", "Owner@2026")
SUP = ("supervisor@textila.id", "Demo@2026")
PUR = ("purchasing@textila.id", "Demo@2026")
SALES = ("sales@textila.id", "Demo@2026")
ACCT = ("accounting@textila.id", "Demo@2026")


def _login(email, pwd):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pwd}, timeout=15)
    assert r.status_code == 200, f"login failed for {email}: {r.text}"
    return r.json()["access_token"], r.json()["user"]


def _hdr(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def owner_tok():
    return _login(*OWNER)


@pytest.fixture(scope="module")
def force_seed(owner_tok):
    tok, _ = owner_tok
    # Force-seed to ensure new schema with payment_due_date / purchase_orders.
    r = requests.post(f"{API}/seed?force=true", headers=_hdr(tok), timeout=30)
    assert r.status_code == 200
    return r.json()


# ---------- 1. Roles array in login + me ----------
class TestRolesArray:
    def test_login_returns_roles_array(self):
        _, user = _login(*OWNER)
        assert isinstance(user.get("roles"), list)
        assert "owner" in user["roles"]
        assert "role" not in user  # legacy field stripped

    def test_supervisor_multi_role(self):
        _, user = _login(*SUP)
        assert set(user["roles"]) == {"production", "warehouse"}

    def test_purchasing_user_has_role(self):
        _, user = _login(*PUR)
        assert user["roles"] == ["purchasing"]


# ---------- 2. User CRUD with roles array ----------
class TestUserRoles:
    def test_create_user_with_multiple_roles(self, owner_tok):
        tok, _ = owner_tok
        email = f"TEST_multi_{uuid.uuid4().hex[:6]}@textila.id"
        payload = {"email": email, "password": "Tester@2026", "name": "TEST Multi",
                   "roles": ["sales", "accounting"]}
        r = requests.post(f"{API}/users", json=payload, headers=_hdr(tok), timeout=15)
        assert r.status_code == 200, r.text
        u = r.json()
        assert set(u["roles"]) == {"sales", "accounting"}
        uid = u["id"]

        # PATCH roles
        r2 = requests.patch(f"{API}/users/{uid}", json={"roles": ["purchasing"]},
                            headers=_hdr(tok), timeout=15)
        assert r2.status_code == 200 and r2.json()["roles"] == ["purchasing"]

        # Empty roles -> 400 (Pydantic min_length=1)
        r3 = requests.patch(f"{API}/users/{uid}", json={"roles": []},
                            headers=_hdr(tok), timeout=15)
        assert r3.status_code in (400, 422)

        # Cleanup
        requests.delete(f"{API}/users/{uid}", headers=_hdr(tok), timeout=15)

    def test_create_requires_non_empty_roles(self, owner_tok):
        tok, _ = owner_tok
        r = requests.post(f"{API}/users",
                          json={"email": f"TEST_{uuid.uuid4().hex[:6]}@x.id",
                                "password": "Test@2026", "name": "x", "roles": []},
                          headers=_hdr(tok), timeout=15)
        assert r.status_code in (400, 422)

    def test_owner_delete_rules_with_roles_array(self, owner_tok):
        tok, primary = owner_tok
        # Create 2nd owner
        em = f"TEST_owner2_{uuid.uuid4().hex[:6]}@textila.id"
        r = requests.post(f"{API}/users",
                          json={"email": em, "password": "Owner2@2026",
                                "name": "TEST Owner 2", "roles": ["owner"]},
                          headers=_hdr(tok), timeout=15)
        assert r.status_code == 200, r.text
        nid = r.json()["id"]
        tok2, _ = _login(em, "Owner2@2026")

        # Primary cannot delete other owner -> 403
        rdel = requests.delete(f"{API}/users/{nid}", headers=_hdr(tok), timeout=15)
        assert rdel.status_code == 403

        # Primary cannot demote other owner -> 403
        rdem = requests.patch(f"{API}/users/{nid}", json={"roles": ["sales"]},
                              headers=_hdr(tok), timeout=15)
        assert rdem.status_code == 403

        # Self-demote OK (another owner exists)
        rself = requests.patch(f"{API}/users/{nid}", json={"roles": ["sales"]},
                               headers=_hdr(tok2), timeout=15)
        assert rself.status_code == 200
        assert rself.json()["roles"] == ["sales"]

        requests.delete(f"{API}/users/{nid}", headers=_hdr(tok), timeout=15)

        # Last-owner self-demote blocked
        rlast = requests.patch(f"{API}/users/{primary['id']}", json={"roles": ["sales"]},
                               headers=_hdr(tok), timeout=15)
        assert rlast.status_code == 400


# ---------- 3. Sales orders + payment ----------
class TestSalesPayment:
    def test_create_with_deadline_and_pay_partial_then_full(self, owner_tok, force_seed):
        tok, _ = owner_tok
        body = {"customer": "TEST_Cust", "fabric_type": "Cotton", "color": "Red",
                "quantity_rolls": 4, "unit_price": 100000.0,
                "payment_due_date": "2026-12-31"}
        r = requests.post(f"{API}/sales-orders", json=body, headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        so = r.json()
        assert so["total"] == 400000.0 and so["amount_paid"] == 0
        assert so["payment_due_date"] == "2026-12-31"
        assert so["status"] == "pending"
        oid = so["id"]

        # Partial pay
        r2 = requests.patch(f"{API}/sales-orders/{oid}/payment",
                            json={"amount_paid": 150000.0}, headers=_hdr(tok), timeout=15)
        assert r2.status_code == 200
        assert r2.json()["status"] == "partial"
        assert r2.json()["amount_paid"] == 150000.0

        # Full pay (cumulative)
        r3 = requests.patch(f"{API}/sales-orders/{oid}/payment",
                            json={"amount_paid": 400000.0}, headers=_hdr(tok), timeout=15)
        assert r3.status_code == 200 and r3.json()["status"] == "paid"

        # Two revenue transactions delta-recorded
        txns = requests.get(f"{API}/transactions", headers=_hdr(tok), timeout=15).json()
        deltas = [t["amount"] for t in txns if t["ref"] == so["order_number"] and t["type"] == "revenue"]
        # expecting 150000 + 250000 delta
        assert 150000.0 in deltas and 250000.0 in deltas


# ---------- 4. Purchase orders + payment ----------
class TestPurchasePayment:
    def test_create_po_and_pay(self, owner_tok, force_seed):
        tok, _ = owner_tok
        r = requests.get(f"{API}/purchase-orders", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)
        assert len(r.json()) >= 4  # seeded

        body = {"supplier": "TEST Supplier", "item_description": "TEST Yarn",
                "quantity": 100, "unit": "kg", "unit_price": 10000.0,
                "payment_due_date": "2026-12-31"}
        r2 = requests.post(f"{API}/purchase-orders", json=body, headers=_hdr(tok), timeout=15)
        assert r2.status_code == 200, r2.text
        po = r2.json()
        assert po["total"] == 1000000.0 and po["amount_paid"] == 0.0
        assert po["po_number"].startswith("PO-")
        assert po["status"] == "pending"
        pid = po["id"]

        # Partial then full
        rp1 = requests.patch(f"{API}/purchase-orders/{pid}/payment",
                             json={"amount_paid": 300000.0}, headers=_hdr(tok), timeout=15)
        assert rp1.status_code == 200 and rp1.json()["status"] == "partial"

        rp2 = requests.patch(f"{API}/purchase-orders/{pid}/payment",
                             json={"amount_paid": 1000000.0}, headers=_hdr(tok), timeout=15)
        assert rp2.status_code == 200 and rp2.json()["status"] == "paid"

        # Expense transactions recorded
        txns = requests.get(f"{API}/transactions", headers=_hdr(tok), timeout=15).json()
        exps = [t for t in txns if t["ref"] == po["po_number"] and t["type"] == "expense"]
        assert len(exps) >= 2

    def test_purchasing_role_can_access_po(self):
        tok, _ = _login(*PUR)
        r = requests.get(f"{API}/purchase-orders", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200


# ---------- 5. Accounting receivables / payables ----------
class TestAccounting:
    def test_receivables_shape(self, owner_tok, force_seed):
        tok, _ = owner_tok
        r = requests.get(f"{API}/accounting/receivables", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert set(d.keys()) >= {"items", "total_outstanding", "count"}
        assert isinstance(d["items"], list)
        assert d["count"] == len(d["items"])
        # all items must have amount_paid < total
        for it in d["items"]:
            assert it["amount_paid"] < it["total"]

    def test_payables_shape(self, owner_tok, force_seed):
        tok, _ = owner_tok
        r = requests.get(f"{API}/accounting/payables", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert set(d.keys()) >= {"items", "total_outstanding", "count"}
        for it in d["items"]:
            assert it["amount_paid"] < it["total"]

    def test_kpi_includes_receivables_payables(self, owner_tok):
        tok, _ = owner_tok
        r = requests.get(f"{API}/dashboard/kpi", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        kpi = r.json()
        assert "total_receivables" in kpi and "total_payables" in kpi
        assert isinstance(kpi["total_receivables"], (int, float))

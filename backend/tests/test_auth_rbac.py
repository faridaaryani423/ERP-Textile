"""
Backend tests for Iteration 2 — JWT auth + Owner-only User Administration RBAC.
All ERP endpoints now require a valid Bearer token (verified here).
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/")
API = f"{BASE_URL}/api"

OWNER = ("owner@textila.id", "Owner@2026")
PROD = ("production@textila.id", "Demo@2026")
WH = ("warehouse@textila.id", "Demo@2026")
SALES = ("sales@textila.id", "Demo@2026")
ACCT = ("accounting@textila.id", "Demo@2026")


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    d = r.json()
    assert "access_token" in d and d["user"]["email"] == email
    return d["access_token"], d["user"]


def _hdr(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def tokens():
    return {
        "owner": _login(*OWNER),
        "production": _login(*PROD),
        "warehouse": _login(*WH),
        "sales": _login(*SALES),
        "accounting": _login(*ACCT),
    }


# ---------- 1. Login ----------
class TestLogin:
    def test_login_success(self):
        tok, user = _login(*OWNER)
        assert user["role"] == "owner"
        assert "password_hash" not in user
        assert "_id" not in user

    def test_login_invalid(self):
        r = requests.post(f"{API}/auth/login", json={"email": OWNER[0], "password": "wrong"}, timeout=15)
        assert r.status_code == 401

    def test_me_with_token(self, tokens):
        tok, _ = tokens["owner"]
        r = requests.get(f"{API}/auth/me", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        assert r.json()["email"] == OWNER[0]

    def test_me_without_token(self):
        r = requests.get(f"{API}/auth/me", timeout=15)
        assert r.status_code == 401

    def test_me_invalid_token(self):
        r = requests.get(f"{API}/auth/me", headers={"Authorization": "Bearer not-a-jwt"}, timeout=15)
        assert r.status_code == 401


# ---------- 2. Users list / owner-only ----------
class TestUsersListRBAC:
    def test_owner_can_list_users(self, tokens):
        tok, _ = tokens["owner"]
        r = requests.get(f"{API}/users", headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        users = r.json()
        assert isinstance(users, list) and len(users) >= 5
        emails = {u["email"] for u in users}
        for em in [OWNER[0], PROD[0], WH[0], SALES[0], ACCT[0]]:
            assert em in emails

    @pytest.mark.parametrize("role", ["production", "warehouse", "sales", "accounting"])
    def test_non_owner_cannot_list_users(self, tokens, role):
        tok, _ = tokens[role]
        r = requests.get(f"{API}/users", headers=_hdr(tok), timeout=15)
        assert r.status_code == 403

    def test_users_no_token(self):
        r = requests.get(f"{API}/users", timeout=15)
        assert r.status_code == 401


# ---------- 3. User CRUD (owner only) ----------
class TestUserCRUD:
    def test_create_then_get_then_delete(self, tokens):
        tok, _ = tokens["owner"]
        email = f"test_{uuid.uuid4().hex[:8]}@textila.id"
        payload = {"email": email, "password": "Tester@2026", "name": "TEST User", "role": "sales"}
        r = requests.post(f"{API}/users", json=payload, headers=_hdr(tok), timeout=15)
        assert r.status_code == 200
        u = r.json()
        assert u["email"] == email and u["role"] == "sales" and u["name"] == "TEST User"
        assert "password_hash" not in u and "_id" not in u
        uid = u["id"]

        # GET list contains it
        lst = requests.get(f"{API}/users", headers=_hdr(tok), timeout=15).json()
        assert any(x["id"] == uid for x in lst)

        # Duplicate email -> 409
        r2 = requests.post(f"{API}/users", json=payload, headers=_hdr(tok), timeout=15)
        assert r2.status_code == 409

        # PATCH name + role
        r3 = requests.patch(f"{API}/users/{uid}", json={"name": "TEST Updated", "role": "warehouse"},
                            headers=_hdr(tok), timeout=15)
        assert r3.status_code == 200
        assert r3.json()["name"] == "TEST Updated"
        assert r3.json()["role"] == "warehouse"

        # PATCH password and verify by logging in
        r4 = requests.patch(f"{API}/users/{uid}", json={"password": "Newpass@2026"},
                            headers=_hdr(tok), timeout=15)
        assert r4.status_code == 200
        new_login = requests.post(f"{API}/auth/login",
                                  json={"email": email, "password": "Newpass@2026"}, timeout=15)
        assert new_login.status_code == 200

        # DELETE (non-owner row, by owner) -> 200
        r5 = requests.delete(f"{API}/users/{uid}", headers=_hdr(tok), timeout=15)
        assert r5.status_code == 200
        assert r5.json()["deleted_id"] == uid

        # Confirm deletion
        lst2 = requests.get(f"{API}/users", headers=_hdr(tok), timeout=15).json()
        assert not any(x["id"] == uid for x in lst2)

    def test_non_owner_cannot_create_user(self, tokens):
        tok, _ = tokens["sales"]
        r = requests.post(f"{API}/users",
                          json={"email": "should_not@x.id", "password": "Xxxx@2026",
                                "name": "X", "role": "sales"},
                          headers=_hdr(tok), timeout=15)
        assert r.status_code == 403


# ---------- 4. Owner-delete custom rules ----------
class TestOwnerDeleteRules:
    def test_other_owner_cannot_delete_owner_and_self_delete_works(self, tokens):
        primary_tok, primary_user = tokens["owner"]
        # Create a SECOND owner
        new_email = f"owner2_{uuid.uuid4().hex[:8]}@textila.id"
        new_pwd = "Owner2@2026"
        r = requests.post(f"{API}/users",
                          json={"email": new_email, "password": new_pwd,
                                "name": "TEST Owner 2", "role": "owner"},
                          headers=_hdr(primary_tok), timeout=15)
        assert r.status_code == 200, r.text
        new_owner = r.json()
        new_owner_id = new_owner["id"]

        # Login as new owner
        tok2, user2 = _login(new_email, new_pwd)

        # Primary owner tries to delete new owner -> 403
        r_forbid = requests.delete(f"{API}/users/{new_owner_id}",
                                   headers=_hdr(primary_tok), timeout=15)
        assert r_forbid.status_code == 403
        assert "owner themselves" in r_forbid.json().get("detail", "").lower()

        # New owner tries to delete primary owner -> 403
        r_forbid2 = requests.delete(f"{API}/users/{primary_user['id']}",
                                    headers=_hdr(tok2), timeout=15)
        assert r_forbid2.status_code == 403

        # New owner deletes self -> 200, self_deleted=True
        r_self = requests.delete(f"{API}/users/{new_owner_id}",
                                 headers=_hdr(tok2), timeout=15)
        assert r_self.status_code == 200
        assert r_self.json().get("self_deleted") is True

        # Now only primary owner remains; primary owner deleting self -> 400 last-owner block
        r_last = requests.delete(f"{API}/users/{primary_user['id']}",
                                 headers=_hdr(primary_tok), timeout=15)
        assert r_last.status_code == 400
        assert "last" in r_last.json().get("detail", "").lower()

    def test_demote_owner_rules(self, tokens):
        primary_tok, primary_user = tokens["owner"]
        # Create a second owner
        new_email = f"owner_demo_{uuid.uuid4().hex[:8]}@textila.id"
        r = requests.post(f"{API}/users",
                          json={"email": new_email, "password": "Owner2@2026",
                                "name": "TEST Owner Demo", "role": "owner"},
                          headers=_hdr(primary_tok), timeout=15)
        assert r.status_code == 200
        new_id = r.json()["id"]

        # Primary owner tries to demote the OTHER owner -> 403
        r_bad = requests.patch(f"{API}/users/{new_id}", json={"role": "sales"},
                               headers=_hdr(primary_tok), timeout=15)
        assert r_bad.status_code == 403

        tok2, _ = _login(new_email, "Owner2@2026")
        # Other owner demotes themselves -> 200 (another owner exists)
        r_ok = requests.patch(f"{API}/users/{new_id}", json={"role": "sales"},
                              headers=_hdr(tok2), timeout=15)
        assert r_ok.status_code == 200
        assert r_ok.json()["role"] == "sales"

        # Cleanup: delete the demoted user (now non-owner -> deletable by primary owner)
        requests.delete(f"{API}/users/{new_id}", headers=_hdr(primary_tok), timeout=15)

        # Primary owner cannot self-demote (last owner) -> 400
        r_last = requests.patch(f"{API}/users/{primary_user['id']}", json={"role": "sales"},
                                headers=_hdr(primary_tok), timeout=15)
        assert r_last.status_code == 400


# ---------- 5. Protected ERP endpoints ----------
class TestProtectedERP:
    @pytest.mark.parametrize("path,method", [
        ("/productions", "GET"),
        ("/warehouse/stock", "GET"),
        ("/sales-orders", "GET"),
        ("/transactions", "GET"),
        ("/events", "GET"),
        ("/dashboard/kpi", "GET"),
    ])
    def test_requires_auth(self, path, method):
        r = requests.request(method, f"{API}{path}", timeout=15)
        assert r.status_code == 401, f"{path} should be 401 without token, got {r.status_code}"

    def test_erp_flows_with_auth(self, tokens):
        tok, _ = tokens["owner"]
        h = _hdr(tok)

        # KPI
        r = requests.get(f"{API}/dashboard/kpi", headers=h, timeout=15)
        assert r.status_code == 200
        for k in ["today_revenue", "rolls_produced", "pending_stock",
                  "active_production", "in_stock_count", "pending_orders"]:
            assert k in r.json()

        # Production create+complete
        p = requests.post(f"{API}/productions", headers=h, timeout=15,
                          json={"fabric_type": "TEST_Auth", "color": "TEST_Blue",
                                "quantity_rolls": 5, "operator": "Line T"}).json()
        pid = p["id"]
        r2 = requests.patch(f"{API}/productions/{pid}/complete", headers=h, timeout=15)
        assert r2.status_code == 200

        # Stock auto-created -> approve
        stock = requests.get(f"{API}/warehouse/stock?status=pending",
                             headers=h, timeout=15).json()
        match = [s for s in stock if s.get("production_id") == pid]
        assert match, "expected pending stock after completion"
        sid = match[0]["id"]
        r3 = requests.post(f"{API}/warehouse/{sid}/approve", headers=h, timeout=15)
        assert r3.status_code == 200 and r3.json()["status"] == "in_stock"

        # Sales order -> revenue txn
        so = requests.post(f"{API}/sales-orders", headers=h, timeout=15,
                           json={"customer": "TEST_Auth_Cust", "fabric_type": "Cotton",
                                 "color": "Red", "quantity_rolls": 3,
                                 "unit_price": 100000.0}).json()
        assert so["total"] == 300000.0
        txns = requests.get(f"{API}/transactions", headers=h, timeout=15).json()
        assert any(t["ref"] == so["order_number"] and t["type"] == "revenue" for t in txns)

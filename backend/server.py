from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import bcrypt
import jwt
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Literal
import uuid
from datetime import datetime, timezone, timedelta


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")

JWT_ALGORITHM = "HS256"
JWT_TTL_HOURS = 24

ALL_ROLES = ["owner", "production", "warehouse", "purchasing", "sales", "accounting"]
RoleType = Literal["owner", "production", "warehouse", "purchasing", "sales", "accounting"]


# =====================================================================
# Helpers
# =====================================================================
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_id() -> str:
    return str(uuid.uuid4())


def clean(doc):
    if doc and "_id" in doc:
        doc.pop("_id", None)
    return doc


def public_user(u: dict) -> dict:
    if not u:
        return u
    u.pop("_id", None)
    u.pop("password_hash", None)
    u.pop("role", None)  # legacy single-role field
    if "roles" not in u:
        u["roles"] = []
    return u


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def create_access_token(user_id: str, email: str, roles: List[str]) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "roles": roles,
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_TTL_HOURS),
    }
    return jwt.encode(payload, jwt_secret(), algorithm=JWT_ALGORITHM)


async def add_event(kind: str, message: str, meta: Optional[dict] = None):
    event = {
        "id": make_id(),
        "kind": kind,
        "message": message,
        "meta": meta or {},
        "created_at": now_iso(),
    }
    await db.factory_events.insert_one(event.copy())
    return clean(event)


# =====================================================================
# Auth dependency
# =====================================================================
async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = auth_header[7:]
    try:
        payload = jwt.decode(token, jwt_secret(), algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        # Normalize: ensure roles is a list
        if "roles" not in user:
            user["roles"] = [user.get("role", "owner")] if user.get("role") else []
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def require_owner(user: dict = Depends(get_current_user)) -> dict:
    if "owner" not in (user.get("roles") or []):
        raise HTTPException(status_code=403, detail="Owner role required")
    return user


def has_role(user: dict, *roles: str) -> bool:
    user_roles = set(user.get("roles") or [])
    return bool(user_roles.intersection(roles))


# =====================================================================
# Models
# =====================================================================
class LoginPayload(BaseModel):
    email: EmailStr
    password: str


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str
    roles: List[RoleType] = Field(min_length=1)


class UserUpdate(BaseModel):
    name: Optional[str] = None
    roles: Optional[List[RoleType]] = None
    password: Optional[str] = Field(default=None, min_length=6)


class UserPublic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: EmailStr
    name: str
    roles: List[str]
    created_at: str


class ProductionCreate(BaseModel):
    fabric_type: str
    color: str
    quantity_rolls: int
    operator: Optional[str] = "Line A"


class ProductionItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    fabric_type: str
    color: str
    quantity_rolls: int
    operator: str
    status: Literal["active", "completed"]
    created_at: str
    completed_at: Optional[str] = None


class StockItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    production_id: Optional[str] = None
    fabric_type: str
    color: str
    quantity_rolls: int
    status: Literal["pending", "in_stock"]
    created_at: str
    approved_at: Optional[str] = None


class SalesOrderCreate(BaseModel):
    customer: str
    fabric_type: str
    color: str
    quantity_rolls: int
    unit_price: float
    payment_due_date: Optional[str] = None  # YYYY-MM-DD


class PaymentUpdate(BaseModel):
    amount_paid: float = Field(ge=0)


class SalesOrder(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    order_number: str
    customer: str
    fabric_type: str
    color: str
    quantity_rolls: int
    unit_price: float
    total: float
    amount_paid: float = 0
    payment_due_date: Optional[str] = None
    status: Literal["pending", "partial", "paid"]
    created_at: str


class PurchaseOrderCreate(BaseModel):
    supplier: str
    item_description: str
    quantity: float = Field(gt=0)
    unit: Optional[str] = "kg"
    unit_price: float = Field(gt=0)
    payment_due_date: Optional[str] = None


class PurchaseOrder(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    po_number: str
    supplier: str
    item_description: str
    quantity: float
    unit: str
    unit_price: float
    total: float
    amount_paid: float
    payment_due_date: Optional[str] = None
    status: Literal["pending", "partial", "paid"]
    created_at: str


class Transaction(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    ref: str
    description: str
    type: Literal["revenue", "expense"]
    amount: float
    created_at: str


class FactoryEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    kind: str
    message: str
    meta: dict = {}
    created_at: str


def derive_status(amount_paid: float, total: float) -> str:
    if amount_paid >= total: return "paid"
    if amount_paid > 0: return "partial"
    return "pending"


# =====================================================================
# Auth endpoints
# =====================================================================
@api_router.post("/auth/login")
async def login(payload: LoginPayload):
    email = payload.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    roles = user.get("roles") or [user.get("role", "owner")]
    token = create_access_token(user["id"], user["email"], roles)
    return {"access_token": token, "token_type": "bearer", "user": public_user(dict(user))}


@api_router.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@api_router.post("/auth/logout")
async def logout(user: dict = Depends(get_current_user)):
    return {"ok": True}


# =====================================================================
# User Administration (Owner only)
# =====================================================================
@api_router.get("/users", response_model=List[UserPublic])
async def list_users(_owner: dict = Depends(require_owner)):
    docs = await db.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", 1).to_list(500)
    for d in docs:
        if "roles" not in d:
            d["roles"] = [d.get("role", "owner")] if d.get("role") else []
        d.pop("role", None)
    return docs


@api_router.post("/users", response_model=UserPublic)
async def create_user(payload: UserCreate, _owner: dict = Depends(require_owner)):
    email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=409, detail="Email already exists")
    roles = list(dict.fromkeys(payload.roles))  # dedupe, preserve order
    if not roles:
        raise HTTPException(status_code=400, detail="At least one role is required")
    doc = {
        "id": make_id(),
        "email": email,
        "name": payload.name.strip(),
        "roles": roles,
        "password_hash": hash_password(payload.password),
        "created_at": now_iso(),
    }
    await db.users.insert_one(doc.copy())
    return public_user(doc)


@api_router.patch("/users/{user_id}", response_model=UserPublic)
async def update_user(user_id: str, payload: UserUpdate, owner: dict = Depends(require_owner)):
    target = await db.users.find_one({"id": user_id})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target_roles = target.get("roles") or [target.get("role", "owner")]

    updates = {}
    unsets = {}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.password:
        updates["password_hash"] = hash_password(payload.password)

    if payload.roles is not None:
        new_roles = list(dict.fromkeys(payload.roles))
        if not new_roles:
            raise HTTPException(status_code=400, detail="At least one role is required")
        target_is_owner = "owner" in target_roles
        new_is_owner = "owner" in new_roles
        # Removing the owner role from someone else is forbidden — only self may demote
        if target_is_owner and not new_is_owner:
            if owner["id"] != target["id"]:
                raise HTTPException(status_code=403, detail="Only the owner themselves can remove their own owner role")
            other_owners = await db.users.count_documents({"roles": "owner", "id": {"$ne": target["id"]}})
            if other_owners == 0:
                raise HTTPException(status_code=400, detail="Cannot demote the last remaining owner")
        updates["roles"] = new_roles
        unsets["role"] = ""  # drop legacy

    if not updates and not unsets:
        return public_user(dict(target))

    op = {}
    if updates: op["$set"] = updates
    if unsets: op["$unset"] = unsets
    await db.users.update_one({"id": user_id}, op)
    fresh = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    if "roles" not in fresh:
        fresh["roles"] = [fresh.get("role", "owner")]
    fresh.pop("role", None)
    return fresh


@api_router.delete("/users/{user_id}")
async def delete_user(user_id: str, owner: dict = Depends(require_owner)):
    target = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target_roles = target.get("roles") or [target.get("role", "owner")]
    is_owner_user = "owner" in target_roles

    # Rule: an owner user can ONLY be deleted by themselves
    if is_owner_user and owner["id"] != target["id"]:
        raise HTTPException(
            status_code=403,
            detail="Owner accounts can only be deleted by the owner themselves",
        )
    if is_owner_user:
        other_owners = await db.users.count_documents({"roles": "owner", "id": {"$ne": user_id}})
        if other_owners == 0:
            raise HTTPException(status_code=400, detail="Cannot delete the last remaining owner")

    await db.users.delete_one({"id": user_id})
    return {"ok": True, "deleted_id": user_id, "self_deleted": owner["id"] == user_id}


# =====================================================================
# Productions
# =====================================================================
@api_router.get("/productions", response_model=List[ProductionItem])
async def list_productions(status: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if status:
        q["status"] = status
    docs = await db.productions.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.post("/productions", response_model=ProductionItem)
async def create_production(payload: ProductionCreate, _u: dict = Depends(get_current_user)):
    item = {
        "id": make_id(),
        "fabric_type": payload.fabric_type,
        "color": payload.color,
        "quantity_rolls": int(payload.quantity_rolls),
        "operator": payload.operator or "Line A",
        "status": "active",
        "created_at": now_iso(),
        "completed_at": None,
    }
    await db.productions.insert_one(item.copy())
    await add_event(
        "production_started",
        f"Production started: {item['quantity_rolls']} rolls of {item['color']} {item['fabric_type']}",
        {"production_id": item["id"]},
    )
    return clean(item)


@api_router.patch("/productions/{prod_id}/complete", response_model=ProductionItem)
async def complete_production(prod_id: str, _u: dict = Depends(get_current_user)):
    prod = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    if not prod:
        raise HTTPException(404, "Production not found")
    if prod["status"] == "completed":
        return prod
    completed_at = now_iso()
    await db.productions.update_one(
        {"id": prod_id},
        {"$set": {"status": "completed", "completed_at": completed_at}},
    )
    stock = {
        "id": make_id(),
        "production_id": prod_id,
        "fabric_type": prod["fabric_type"],
        "color": prod["color"],
        "quantity_rolls": prod["quantity_rolls"],
        "status": "pending",
        "created_at": completed_at,
        "approved_at": None,
    }
    await db.stock.insert_one(stock.copy())
    await add_event(
        "production_completed",
        f"Production completed {prod['quantity_rolls']} rolls of {prod['color']} {prod['fabric_type']}",
        {"production_id": prod_id, "stock_id": stock["id"]},
    )
    prod["status"] = "completed"
    prod["completed_at"] = completed_at
    return clean(prod)


# =====================================================================
# Warehouse
# =====================================================================
@api_router.get("/warehouse/stock", response_model=List[StockItem])
async def list_stock(status: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if status:
        q["status"] = status
    docs = await db.stock.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.post("/warehouse/{stock_id}/approve", response_model=StockItem)
async def approve_stock(stock_id: str, _u: dict = Depends(get_current_user)):
    item = await db.stock.find_one({"id": stock_id}, {"_id": 0})
    if not item:
        raise HTTPException(404, "Stock item not found")
    if item["status"] == "in_stock":
        return item
    approved_at = now_iso()
    await db.stock.update_one(
        {"id": stock_id},
        {"$set": {"status": "in_stock", "approved_at": approved_at}},
    )
    await add_event(
        "warehouse_approved",
        f"Warehouse accepted {item['quantity_rolls']} rolls of {item['color']} {item['fabric_type']}",
        {"stock_id": stock_id},
    )
    item["status"] = "in_stock"
    item["approved_at"] = approved_at
    return clean(item)


# =====================================================================
# Sales
# =====================================================================
@api_router.get("/sales-orders", response_model=List[SalesOrder])
async def list_sales_orders(_u: dict = Depends(get_current_user)):
    docs = await db.sales_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    # Backfill new fields for legacy docs
    for d in docs:
        d.setdefault("amount_paid", d.get("total", 0) if d.get("status") in ("fulfilled", "paid") else 0)
        d.setdefault("payment_due_date", None)
        if d.get("status") == "fulfilled":
            d["status"] = "paid"
        if d.get("status") not in ("pending", "partial", "paid"):
            d["status"] = derive_status(d["amount_paid"], d["total"])
    return docs


@api_router.post("/sales-orders", response_model=SalesOrder)
async def create_sales_order(payload: SalesOrderCreate, _u: dict = Depends(get_current_user)):
    count = await db.sales_orders.count_documents({})
    order_number = f"SO-{1000 + count + 1}"
    total = round(payload.unit_price * payload.quantity_rolls, 2)
    order = {
        "id": make_id(),
        "order_number": order_number,
        "customer": payload.customer,
        "fabric_type": payload.fabric_type,
        "color": payload.color,
        "quantity_rolls": int(payload.quantity_rolls),
        "unit_price": float(payload.unit_price),
        "total": total,
        "amount_paid": 0.0,
        "payment_due_date": payload.payment_due_date,
        "status": "pending",
        "created_at": now_iso(),
    }
    await db.sales_orders.insert_one(order.copy())
    await add_event(
        "sales_order_created",
        f"New sales order {order_number} from {payload.customer} — Rp {total:,.0f}",
        {"order_id": order["id"]},
    )
    return clean(order)


@api_router.patch("/sales-orders/{order_id}/payment", response_model=SalesOrder)
async def update_sales_payment(order_id: str, payload: PaymentUpdate, _u: dict = Depends(get_current_user)):
    order = await db.sales_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(404, "Sales order not found")
    amount_paid = min(float(payload.amount_paid), float(order["total"]))
    prev_paid = float(order.get("amount_paid", 0))
    delta = round(amount_paid - prev_paid, 2)
    status = derive_status(amount_paid, order["total"])
    await db.sales_orders.update_one(
        {"id": order_id},
        {"$set": {"amount_paid": amount_paid, "status": status}},
    )
    if delta > 0:
        # Record an incoming revenue transaction for the payment received
        await db.transactions.insert_one({
            "id": make_id(),
            "ref": order["order_number"],
            "description": f"Payment received from {order['customer']}",
            "type": "revenue",
            "amount": delta,
            "created_at": now_iso(),
        })
        await add_event(
            "sales_payment_received",
            f"Payment received {order['order_number']} — Rp {delta:,.0f}",
            {"order_id": order_id, "amount": delta},
        )
    order["amount_paid"] = amount_paid
    order["status"] = status
    return clean(order)


# =====================================================================
# Purchasing
# =====================================================================
@api_router.get("/purchase-orders", response_model=List[PurchaseOrder])
async def list_purchase_orders(_u: dict = Depends(get_current_user)):
    docs = await db.purchase_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.post("/purchase-orders", response_model=PurchaseOrder)
async def create_purchase_order(payload: PurchaseOrderCreate, _u: dict = Depends(get_current_user)):
    count = await db.purchase_orders.count_documents({})
    po_number = f"PO-{2000 + count + 1}"
    total = round(payload.unit_price * payload.quantity, 2)
    po = {
        "id": make_id(),
        "po_number": po_number,
        "supplier": payload.supplier.strip(),
        "item_description": payload.item_description.strip(),
        "quantity": float(payload.quantity),
        "unit": payload.unit or "kg",
        "unit_price": float(payload.unit_price),
        "total": total,
        "amount_paid": 0.0,
        "payment_due_date": payload.payment_due_date,
        "status": "pending",
        "created_at": now_iso(),
    }
    await db.purchase_orders.insert_one(po.copy())
    await add_event(
        "purchase_order_created",
        f"PO {po_number} raised to {po['supplier']} — Rp {total:,.0f}",
        {"po_id": po["id"]},
    )
    return clean(po)


@api_router.patch("/purchase-orders/{po_id}/payment", response_model=PurchaseOrder)
async def update_purchase_payment(po_id: str, payload: PaymentUpdate, _u: dict = Depends(get_current_user)):
    po = await db.purchase_orders.find_one({"id": po_id}, {"_id": 0})
    if not po:
        raise HTTPException(404, "Purchase order not found")
    amount_paid = min(float(payload.amount_paid), float(po["total"]))
    prev_paid = float(po.get("amount_paid", 0))
    delta = round(amount_paid - prev_paid, 2)
    status = derive_status(amount_paid, po["total"])
    await db.purchase_orders.update_one(
        {"id": po_id},
        {"$set": {"amount_paid": amount_paid, "status": status}},
    )
    if delta > 0:
        await db.transactions.insert_one({
            "id": make_id(),
            "ref": po["po_number"],
            "description": f"Payment to supplier {po['supplier']}",
            "type": "expense",
            "amount": delta,
            "created_at": now_iso(),
        })
        await add_event(
            "purchase_payment_sent",
            f"Payment sent to {po['supplier']} {po['po_number']} — Rp {delta:,.0f}",
            {"po_id": po_id, "amount": delta},
        )
    po["amount_paid"] = amount_paid
    po["status"] = status
    return clean(po)


# =====================================================================
# Accounting
# =====================================================================
@api_router.get("/transactions", response_model=List[Transaction])
async def list_transactions(_u: dict = Depends(get_current_user)):
    docs = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.get("/accounting/receivables")
async def receivables(_u: dict = Depends(get_current_user)):
    """Pending payments FROM clients — marked as 'debt' (piutang) per user terminology."""
    orders = await db.sales_orders.find(
        {"$expr": {"$lt": ["$amount_paid", "$total"]}},
        {"_id": 0},
    ).sort("payment_due_date", 1).to_list(500)
    total_outstanding = sum(float(o["total"]) - float(o.get("amount_paid", 0)) for o in orders)
    return {"items": orders, "total_outstanding": round(total_outstanding, 2), "count": len(orders)}


@api_router.get("/accounting/payables")
async def payables(_u: dict = Depends(get_current_user)):
    """Pending payments TO suppliers — marked as 'credit' (hutang) per user terminology."""
    pos = await db.purchase_orders.find(
        {"$expr": {"$lt": ["$amount_paid", "$total"]}},
        {"_id": 0},
    ).sort("payment_due_date", 1).to_list(500)
    total_outstanding = sum(float(p["total"]) - float(p.get("amount_paid", 0)) for p in pos)
    return {"items": pos, "total_outstanding": round(total_outstanding, 2), "count": len(pos)}


# =====================================================================
# Events
# =====================================================================
@api_router.get("/events", response_model=List[FactoryEvent])
async def list_events(limit: int = 30, _u: dict = Depends(get_current_user)):
    docs = await db.factory_events.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return docs


# =====================================================================
# KPI Dashboard
# =====================================================================
@api_router.get("/dashboard/kpi")
async def get_kpi(_u: dict = Depends(get_current_user)):
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    revenue_cursor = db.transactions.find(
        {"type": "revenue", "created_at": {"$gte": today_start}},
        {"_id": 0, "amount": 1},
    )
    today_revenue = 0.0
    async for t in revenue_cursor:
        today_revenue += float(t.get("amount", 0))

    prod_cursor = db.productions.find(
        {"status": "completed", "completed_at": {"$gte": today_start}},
        {"_id": 0, "quantity_rolls": 1},
    )
    rolls_produced = 0
    async for p in prod_cursor:
        rolls_produced += int(p.get("quantity_rolls", 0))

    pending_stock = await db.stock.count_documents({"status": "pending"})
    active_production = await db.productions.count_documents({"status": "active"})
    in_stock_count = await db.stock.count_documents({"status": "in_stock"})
    pending_orders = await db.sales_orders.count_documents({"status": {"$in": ["pending", "partial"]}})

    # Receivables / Payables totals
    total_receivables = 0.0
    async for o in db.sales_orders.find({"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0, "total": 1, "amount_paid": 1}):
        total_receivables += float(o["total"]) - float(o.get("amount_paid", 0))
    total_payables = 0.0
    async for p in db.purchase_orders.find({"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0, "total": 1, "amount_paid": 1}):
        total_payables += float(p["total"]) - float(p.get("amount_paid", 0))

    return {
        "today_revenue": today_revenue,
        "rolls_produced": rolls_produced,
        "pending_stock": pending_stock,
        "active_production": active_production,
        "in_stock_count": in_stock_count,
        "pending_orders": pending_orders,
        "total_receivables": round(total_receivables, 2),
        "total_payables": round(total_payables, 2),
    }


# =====================================================================
# Seed (idempotent)
# =====================================================================
@api_router.post("/seed")
async def seed(force: bool = False):
    existing = await db.productions.count_documents({})
    if existing > 0 and not force:
        return {"seeded": False, "message": "Data already present"}

    if force:
        await db.productions.delete_many({})
        await db.stock.delete_many({})
        await db.sales_orders.delete_many({})
        await db.transactions.delete_many({})
        await db.factory_events.delete_many({})
        await db.purchase_orders.delete_many({})

    base_time = datetime.now(timezone.utc) - timedelta(hours=6)
    today = datetime.now(timezone.utc).date()

    actives = [
        {"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 80, "operator": "Line A"},
        {"fabric_type": "Polyester", "color": "Navy Blue", "quantity_rolls": 120, "operator": "Line B"},
        {"fabric_type": "Rayon", "color": "Emerald Green", "quantity_rolls": 65, "operator": "Line C"},
    ]
    for i, a in enumerate(actives):
        t = (base_time + timedelta(minutes=15 * i)).isoformat()
        doc = {"id": make_id(), **a, "status": "active", "created_at": t, "completed_at": None}
        await db.productions.insert_one(doc.copy())
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "production_started",
            "message": f"Production started: {a['quantity_rolls']} rolls of {a['color']} {a['fabric_type']}",
            "meta": {"production_id": doc["id"]}, "created_at": t,
        })

    completed = [
        {"fabric_type": "Linen", "color": "Charcoal", "quantity_rolls": 50, "operator": "Line A"},
        {"fabric_type": "Denim", "color": "Indigo", "quantity_rolls": 95, "operator": "Line B"},
    ]
    for i, c in enumerate(completed):
        t1 = (base_time + timedelta(hours=1, minutes=10 * i)).isoformat()
        t2 = (base_time + timedelta(hours=3, minutes=10 * i)).isoformat()
        pid = make_id()
        await db.productions.insert_one({"id": pid, **c, "status": "completed", "created_at": t1, "completed_at": t2})
        sid = make_id()
        await db.stock.insert_one({
            "id": sid, "production_id": pid, "fabric_type": c["fabric_type"], "color": c["color"],
            "quantity_rolls": c["quantity_rolls"], "status": "pending", "created_at": t2, "approved_at": None,
        })
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "production_completed",
            "message": f"Production completed {c['quantity_rolls']} rolls of {c['color']} {c['fabric_type']}",
            "meta": {"production_id": pid, "stock_id": sid}, "created_at": t2,
        })

    in_stocks = [
        {"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 200},
        {"fabric_type": "Silk", "color": "Burgundy", "quantity_rolls": 40},
        {"fabric_type": "Polyester", "color": "Navy Blue", "quantity_rolls": 150},
    ]
    for i, s in enumerate(in_stocks):
        t = (base_time + timedelta(hours=2, minutes=20 * i)).isoformat()
        await db.stock.insert_one({
            "id": make_id(), "production_id": None, **s, "status": "in_stock",
            "created_at": t, "approved_at": t,
        })

    # Sales orders with varied payment status + deadlines
    customers = [
        ("PT Bumi Tekstil",  "Cotton",    "Ivory White",    30, 250000.0,  7,  1.0),  # fully paid
        ("CV Sandang Jaya",  "Polyester", "Navy Blue",      50, 180000.0,  3,  0.4),  # partial, due soon
        ("Toko Kain Sari",   "Silk",      "Burgundy",       12, 850000.0, -2,  0.0),  # LATE
        ("PT Mode Indah",    "Rayon",     "Emerald Green",  25, 220000.0, 14,  0.0),  # pending, on time
    ]
    for i, (cust, ft, col, qty, price, days_offset, paid_ratio) in enumerate(customers):
        t = (base_time + timedelta(hours=4, minutes=15 * i)).isoformat()
        total = qty * price
        amount_paid = round(total * paid_ratio, 2)
        order_no = f"SO-{1001 + i}"
        oid = make_id()
        due = (today + timedelta(days=days_offset)).isoformat()
        await db.sales_orders.insert_one({
            "id": oid, "order_number": order_no, "customer": cust,
            "fabric_type": ft, "color": col, "quantity_rolls": qty,
            "unit_price": price, "total": total,
            "amount_paid": amount_paid,
            "payment_due_date": due,
            "status": derive_status(amount_paid, total),
            "created_at": t,
        })
        if amount_paid > 0:
            await db.transactions.insert_one({
                "id": make_id(), "ref": order_no,
                "description": f"Payment received from {cust}",
                "type": "revenue", "amount": amount_paid, "created_at": t,
            })
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "sales_order_created",
            "message": f"New sales order {order_no} from {cust} — Rp {total:,.0f}",
            "meta": {"order_id": oid}, "created_at": t,
        })

    # Purchase orders (purchasing dept procuring raw materials)
    suppliers = [
        ("PT Serat Nusantara",  "Raw cotton bales",     500.0, "kg", 35000.0, 10,  0.0),  # pending
        ("CV Benang Mas",       "Polyester yarn",       800.0, "kg", 28000.0,  4,  0.5),  # partial, due soon
        ("UD Pewarna Tekstil",  "Reactive dyes (mix)",   80.0, "kg", 180000.0, -3, 0.2),  # LATE
        ("PT Kimia Sandang",    "Sodium hydroxide",     250.0, "kg", 22000.0, 21,  1.0),  # paid
    ]
    for i, (sup, item, qty, unit, price, days_offset, paid_ratio) in enumerate(suppliers):
        t = (base_time - timedelta(hours=6, minutes=20 * i)).isoformat()
        total = qty * price
        amount_paid = round(total * paid_ratio, 2)
        po_no = f"PO-{2001 + i}"
        due = (today + timedelta(days=days_offset)).isoformat()
        pid = make_id()
        await db.purchase_orders.insert_one({
            "id": pid, "po_number": po_no, "supplier": sup,
            "item_description": item, "quantity": qty, "unit": unit,
            "unit_price": price, "total": total, "amount_paid": amount_paid,
            "payment_due_date": due, "status": derive_status(amount_paid, total),
            "created_at": t,
        })
        if amount_paid > 0:
            await db.transactions.insert_one({
                "id": make_id(), "ref": po_no,
                "description": f"Payment to supplier {sup}",
                "type": "expense", "amount": amount_paid, "created_at": t,
            })
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "purchase_order_created",
            "message": f"PO {po_no} raised to {sup} — Rp {total:,.0f}",
            "meta": {"po_id": pid}, "created_at": t,
        })

    return {"seeded": True, "message": "Seed data inserted"}


@api_router.get("/")
async def root():
    return {"service": "Textile ERP API", "status": "ok"}


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# =====================================================================
# Startup: indexes + seed default users + role migration
# =====================================================================
@app.on_event("startup")
async def startup():
    try:
        await db.users.create_index("email", unique=True)
    except Exception as e:
        logger.warning(f"index create: {e}")

    # Migrate legacy single-role users to roles array
    legacy_cursor = db.users.find({"roles": {"$exists": False}})
    async for u in legacy_cursor:
        await db.users.update_one(
            {"_id": u["_id"]},
            {"$set": {"roles": [u.get("role", "owner")]}, "$unset": {"role": ""}},
        )

    admin_email = os.environ.get("ADMIN_EMAIL", "owner@textila.id").lower().strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "Owner@2026")
    admin_name = os.environ.get("ADMIN_NAME", "Andini Pratama")

    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        await db.users.insert_one({
            "id": make_id(),
            "email": admin_email,
            "name": admin_name,
            "roles": ["owner"],
            "password_hash": hash_password(admin_password),
            "created_at": now_iso(),
        })
        logger.info(f"Seeded default owner: {admin_email}")
    else:
        if not verify_password(admin_password, existing.get("password_hash", "")):
            await db.users.update_one(
                {"email": admin_email},
                {"$set": {"password_hash": hash_password(admin_password)}},
            )
            logger.info("Updated default owner password to match .env")

    sample_users = [
        {"email": "production@textila.id", "name": "Budi Santoso",   "roles": ["production"],              "password": "Demo@2026"},
        {"email": "warehouse@textila.id",  "name": "Siti Rahma",     "roles": ["warehouse"],               "password": "Demo@2026"},
        {"email": "purchasing@textila.id", "name": "Dewi Lestari",   "roles": ["purchasing"],              "password": "Demo@2026"},
        {"email": "sales@textila.id",      "name": "Rizky Wijaya",   "roles": ["sales"],                   "password": "Demo@2026"},
        {"email": "accounting@textila.id", "name": "Putri Indah",    "roles": ["accounting"],              "password": "Demo@2026"},
        {"email": "supervisor@textila.id", "name": "Joko Supervisor","roles": ["production", "warehouse"], "password": "Demo@2026"},
    ]
    for su in sample_users:
        if await db.users.find_one({"email": su["email"]}) is None:
            await db.users.insert_one({
                "id": make_id(),
                "email": su["email"],
                "name": su["name"],
                "roles": su["roles"],
                "password_hash": hash_password(su["password"]),
                "created_at": now_iso(),
            })


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

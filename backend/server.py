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
ROLES_LIST = ["owner", "production", "warehouse", "sales", "accounting"]


# =====================================================================
# Helpers
# =====================================================================
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_id() -> str:
    return str(uuid.uuid4())


def clean(doc: Optional[dict]) -> Optional[dict]:
    if doc and "_id" in doc:
        doc.pop("_id", None)
    return doc


def public_user(u: dict) -> dict:
    """Strip password_hash + _id from a user document."""
    if not u:
        return u
    u.pop("_id", None)
    u.pop("password_hash", None)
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


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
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
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def require_owner(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner role required")
    return user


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
    role: Literal["owner", "production", "warehouse", "sales", "accounting"]


class UserUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[Literal["owner", "production", "warehouse", "sales", "accounting"]] = None
    password: Optional[str] = Field(default=None, min_length=6)


class UserPublic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: EmailStr
    name: str
    role: str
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
    status: Literal["pending", "fulfilled"]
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


# =====================================================================
# Auth endpoints
# =====================================================================
@api_router.post("/auth/login")
async def login(payload: LoginPayload):
    email = payload.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user["id"], user["email"], user["role"])
    return {"access_token": token, "token_type": "bearer", "user": public_user(dict(user))}


@api_router.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@api_router.post("/auth/logout")
async def logout(user: dict = Depends(get_current_user)):
    # Stateless JWT; client just drops the token.
    return {"ok": True}


# =====================================================================
# User Administration (Owner only)
# =====================================================================
@api_router.get("/users", response_model=List[UserPublic])
async def list_users(_owner: dict = Depends(require_owner)):
    docs = await db.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", 1).to_list(500)
    return docs


@api_router.post("/users", response_model=UserPublic)
async def create_user(payload: UserCreate, _owner: dict = Depends(require_owner)):
    email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=409, detail="Email already exists")
    doc = {
        "id": make_id(),
        "email": email,
        "name": payload.name.strip(),
        "role": payload.role,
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

    updates = {}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.password:
        updates["password_hash"] = hash_password(payload.password)
    if payload.role and payload.role != target["role"]:
        # Demoting an owner to non-owner: only allowed by the same user on itself,
        # and only if there's still at least one other owner left.
        if target["role"] == "owner":
            if owner["id"] != target["id"]:
                raise HTTPException(status_code=403, detail="Only the owner themselves can change an owner's role")
            other_owners = await db.users.count_documents({"role": "owner", "id": {"$ne": target["id"]}})
            if other_owners == 0:
                raise HTTPException(status_code=400, detail="Cannot demote the last remaining owner")
        updates["role"] = payload.role

    if not updates:
        return public_user(dict(target))

    await db.users.update_one({"id": user_id}, {"$set": updates})
    fresh = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    return fresh


@api_router.delete("/users/{user_id}")
async def delete_user(user_id: str, owner: dict = Depends(require_owner)):
    target = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    # Rule: an owner can only be deleted by themselves
    if target["role"] == "owner" and owner["id"] != target["id"]:
        raise HTTPException(
            status_code=403,
            detail="Owner accounts can only be deleted by the owner themselves",
        )
    # Safety: never delete the last remaining owner
    if target["role"] == "owner":
        other_owners = await db.users.count_documents({"role": "owner", "id": {"$ne": user_id}})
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
        "status": "pending",
        "created_at": now_iso(),
    }
    await db.sales_orders.insert_one(order.copy())
    txn = {
        "id": make_id(),
        "ref": order_number,
        "description": f"Sales order to {payload.customer}",
        "type": "revenue",
        "amount": total,
        "created_at": order["created_at"],
    }
    await db.transactions.insert_one(txn.copy())
    await add_event(
        "sales_order_created",
        f"New sales order {order_number} from {payload.customer} — Rp {total:,.0f}",
        {"order_id": order["id"]},
    )
    return clean(order)


# =====================================================================
# Accounting
# =====================================================================
@api_router.get("/transactions", response_model=List[Transaction])
async def list_transactions(_u: dict = Depends(get_current_user)):
    docs = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


# =====================================================================
# Events feed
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
    pending_orders = await db.sales_orders.count_documents({"status": "pending"})

    return {
        "today_revenue": today_revenue,
        "rolls_produced": rolls_produced,
        "pending_stock": pending_stock,
        "active_production": active_production,
        "in_stock_count": in_stock_count,
        "pending_orders": pending_orders,
    }


# =====================================================================
# Seed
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

    base_time = datetime.now(timezone.utc) - timedelta(hours=6)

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
            "id": make_id(),
            "kind": "production_started",
            "message": f"Production started: {a['quantity_rolls']} rolls of {a['color']} {a['fabric_type']}",
            "meta": {"production_id": doc["id"]},
            "created_at": t,
        })

    completed = [
        {"fabric_type": "Linen", "color": "Charcoal", "quantity_rolls": 50, "operator": "Line A"},
        {"fabric_type": "Denim", "color": "Indigo", "quantity_rolls": 95, "operator": "Line B"},
    ]
    for i, c in enumerate(completed):
        t1 = (base_time + timedelta(hours=1, minutes=10 * i)).isoformat()
        t2 = (base_time + timedelta(hours=3, minutes=10 * i)).isoformat()
        pid = make_id()
        await db.productions.insert_one({
            "id": pid, **c, "status": "completed", "created_at": t1, "completed_at": t2,
        })
        sid = make_id()
        await db.stock.insert_one({
            "id": sid, "production_id": pid,
            "fabric_type": c["fabric_type"], "color": c["color"],
            "quantity_rolls": c["quantity_rolls"], "status": "pending",
            "created_at": t2, "approved_at": None,
        })
        await db.factory_events.insert_one({
            "id": make_id(),
            "kind": "production_completed",
            "message": f"Production completed {c['quantity_rolls']} rolls of {c['color']} {c['fabric_type']}",
            "meta": {"production_id": pid, "stock_id": sid},
            "created_at": t2,
        })

    in_stocks = [
        {"fabric_type": "Cotton", "color": "Ivory White", "quantity_rolls": 200},
        {"fabric_type": "Silk", "color": "Burgundy", "quantity_rolls": 40},
        {"fabric_type": "Polyester", "color": "Navy Blue", "quantity_rolls": 150},
    ]
    for i, s in enumerate(in_stocks):
        t = (base_time + timedelta(hours=2, minutes=20 * i)).isoformat()
        await db.stock.insert_one({
            "id": make_id(), "production_id": None,
            **s, "status": "in_stock",
            "created_at": t, "approved_at": t,
        })

    customers = [
        ("PT Bumi Tekstil", "Cotton", "Ivory White", 30, 250000.0),
        ("CV Sandang Jaya", "Polyester", "Navy Blue", 50, 180000.0),
        ("Toko Kain Sari", "Silk", "Burgundy", 12, 850000.0),
    ]
    for i, (cust, ft, col, qty, price) in enumerate(customers):
        t = (base_time + timedelta(hours=4, minutes=15 * i)).isoformat()
        total = qty * price
        order_no = f"SO-{1001 + i}"
        oid = make_id()
        await db.sales_orders.insert_one({
            "id": oid, "order_number": order_no, "customer": cust,
            "fabric_type": ft, "color": col, "quantity_rolls": qty,
            "unit_price": price, "total": total,
            "status": "fulfilled" if i == 0 else "pending",
            "created_at": t,
        })
        await db.transactions.insert_one({
            "id": make_id(), "ref": order_no,
            "description": f"Sales order to {cust}",
            "type": "revenue", "amount": total, "created_at": t,
        })
        await db.factory_events.insert_one({
            "id": make_id(),
            "kind": "sales_order_created",
            "message": f"New sales order {order_no} from {cust} — Rp {total:,.0f}",
            "meta": {"order_id": oid},
            "created_at": t,
        })

    await db.transactions.insert_one({
        "id": make_id(), "ref": "EXP-001",
        "description": "Raw cotton procurement",
        "type": "expense", "amount": 4500000.0,
        "created_at": (base_time + timedelta(hours=5)).isoformat(),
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
# Startup: seed default owner + indexes
# =====================================================================
@app.on_event("startup")
async def startup():
    try:
        await db.users.create_index("email", unique=True)
    except Exception as e:
        logger.warning(f"index create: {e}")

    admin_email = os.environ.get("ADMIN_EMAIL", "owner@textila.id").lower().strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "Owner@2026")
    admin_name = os.environ.get("ADMIN_NAME", "Andini Pratama")

    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        await db.users.insert_one({
            "id": make_id(),
            "email": admin_email,
            "name": admin_name,
            "role": "owner",
            "password_hash": hash_password(admin_password),
            "created_at": now_iso(),
        })
        logger.info(f"Seeded default owner: {admin_email}")
    else:
        # Keep password in sync with .env so the dev/test creds always work
        if not verify_password(admin_password, existing.get("password_hash", "")):
            await db.users.update_one(
                {"email": admin_email},
                {"$set": {"password_hash": hash_password(admin_password)}},
            )
            logger.info("Updated default owner password to match .env")

    # Optional sample non-owner users for the role demo
    sample_users = [
        {"email": "production@textila.id", "name": "Budi Santoso",  "role": "production",  "password": "Demo@2026"},
        {"email": "warehouse@textila.id",  "name": "Siti Rahma",    "role": "warehouse",   "password": "Demo@2026"},
        {"email": "sales@textila.id",      "name": "Rizky Wijaya",  "role": "sales",       "password": "Demo@2026"},
        {"email": "accounting@textila.id", "name": "Putri Indah",   "role": "accounting",  "password": "Demo@2026"},
    ]
    for su in sample_users:
        if await db.users.find_one({"email": su["email"]}) is None:
            await db.users.insert_one({
                "id": make_id(),
                "email": su["email"],
                "name": su["name"],
                "role": su["role"],
                "password_hash": hash_password(su["password"]),
                "created_at": now_iso(),
            })


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

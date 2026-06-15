from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Literal
import uuid
from datetime import datetime, timezone, timedelta


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()
api_router = APIRouter(prefix="/api")


# =====================================================================
# Helpers
# =====================================================================
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_id() -> str:
    return str(uuid.uuid4())


def clean(doc: dict) -> dict:
    """Strip Mongo _id."""
    if doc and "_id" in doc:
        doc.pop("_id", None)
    return doc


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
# Models
# =====================================================================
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
# Productions
# =====================================================================
@api_router.get("/productions", response_model=List[ProductionItem])
async def list_productions(status: Optional[str] = None):
    q = {}
    if status:
        q["status"] = status
    docs = await db.productions.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.post("/productions", response_model=ProductionItem)
async def create_production(payload: ProductionCreate):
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
async def complete_production(prod_id: str):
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
    # Add to warehouse pending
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
async def list_stock(status: Optional[str] = None):
    q = {}
    if status:
        q["status"] = status
    docs = await db.stock.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.post("/warehouse/{stock_id}/approve", response_model=StockItem)
async def approve_stock(stock_id: str):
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
async def list_sales_orders():
    docs = await db.sales_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.post("/sales-orders", response_model=SalesOrder)
async def create_sales_order(payload: SalesOrderCreate):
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
    # Create revenue transaction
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
async def list_transactions():
    docs = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


# =====================================================================
# Events feed
# =====================================================================
@api_router.get("/events", response_model=List[FactoryEvent])
async def list_events(limit: int = 30):
    docs = await db.factory_events.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return docs


# =====================================================================
# KPI Dashboard
# =====================================================================
@api_router.get("/dashboard/kpi")
async def get_kpi():
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    # Today revenue
    revenue_cursor = db.transactions.find(
        {"type": "revenue", "created_at": {"$gte": today_start}},
        {"_id": 0, "amount": 1},
    )
    today_revenue = 0.0
    async for t in revenue_cursor:
        today_revenue += float(t.get("amount", 0))

    # Rolls produced today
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
SEED_FABRICS = [
    ("Cotton", "Ivory White"),
    ("Polyester", "Navy Blue"),
    ("Rayon", "Emerald Green"),
    ("Linen", "Charcoal"),
    ("Silk", "Burgundy"),
    ("Denim", "Indigo"),
]


@api_router.post("/seed")
async def seed(force: bool = False):
    """Idempotent seed. If data exists and force=False, return existing counts."""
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

    # Active productions (3)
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

    # Completed productions (2) with pending stock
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

    # Already in-stock items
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

    # Sales orders + transactions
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

    # An expense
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


# Include the router in the main app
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


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

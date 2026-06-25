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
# Item Code Catalog
# =====================================================================
FABRIC_CODES = {
    "Cotton":    "COT", "Polyester": "POL", "Rayon":  "RAY",
    "Linen":     "LIN", "Silk":      "SLK", "Denim":  "DEN", "Wool": "WOL",
}
COLOR_CODES = {
    "Ivory White":    "IVO", "Navy Blue": "NVY", "Emerald Green": "EMR",
    "Charcoal":       "CHC", "Burgundy":  "BRG", "Indigo":        "IDG",
    "Mustard":        "MUS",
}
FABRIC_BY_CODE = {v: k for k, v in FABRIC_CODES.items()}
COLOR_BY_CODE = {v: k for k, v in COLOR_CODES.items()}


def make_item_code(fabric_type: str, color: str) -> str:
    f = (fabric_type or "").strip()
    c = (color or "").strip()
    if len(f) < 3:
        raise HTTPException(status_code=400, detail="fabric_type must be at least 3 characters")
    if len(c) < 3:
        raise HTTPException(status_code=400, detail="color must be at least 3 characters")
    fc = FABRIC_CODES.get(f, f[:3].upper())
    cc = COLOR_CODES.get(c, c.replace(" ", "")[:3].upper())
    return f"{fc}-{cc}"


def decode_item_code(code: str) -> Optional[dict]:
    if not code or "-" not in code:
        return None
    parts = code.upper().split("-")
    if len(parts) != 2:
        return None
    f = FABRIC_BY_CODE.get(parts[0])
    c = COLOR_BY_CODE.get(parts[1])
    if not f or not c:
        return None
    return {"item_code": code.upper(), "fabric_type": f, "color": c}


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
    u.pop("_id", None); u.pop("password_hash", None); u.pop("role", None)
    if "roles" not in u: u["roles"] = []
    return u

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(plain: str, hashed: str) -> bool:
    try: return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception: return False

def jwt_secret() -> str: return os.environ["JWT_SECRET"]

def create_access_token(user_id: str, email: str, roles: List[str]) -> str:
    payload = {"sub": user_id, "email": email, "roles": roles, "type": "access",
               "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_TTL_HOURS)}
    return jwt.encode(payload, jwt_secret(), algorithm=JWT_ALGORITHM)

async def add_event(kind: str, message: str, meta: Optional[dict] = None):
    event = {"id": make_id(), "kind": kind, "message": message, "meta": meta or {}, "created_at": now_iso()}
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


def require_roles(*allowed: str):
    """FastAPI dependency factory: allow if user has ANY of the listed roles.
    Owner is always allowed (super-role)."""
    allowed_set = set(allowed) | {"owner"}
    async def dep(user: dict = Depends(get_current_user)) -> dict:
        user_roles = set(user.get("roles") or [])
        if not user_roles.intersection(allowed_set):
            raise HTTPException(
                status_code=403,
                detail=f"Required role: {' or '.join(sorted(allowed_set))}",
            )
        return user
    return dep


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
    id: str; email: EmailStr; name: str; roles: List[str]; created_at: str

class ProductionCreate(BaseModel):
    fabric_type: str; color: str; quantity_rolls: int
    operator: Optional[str] = "Line A"

class StockApprove(BaseModel):
    item_code: str
    received_qty: int = Field(gt=0)


class ProductionProgress(BaseModel):
    rolls_completed: int = Field(gt=0)  # absolute cumulative count of rolls done so far

class SalesOrderLine(BaseModel):
    item_code: Optional[str] = None
    fabric_type: str
    color: str
    quantity_rolls: int = Field(gt=0)
    unit_price: float = Field(gt=0)

class SalesOrderCreate(BaseModel):
    customer: str
    items: List[SalesOrderLine] = Field(min_length=1)
    payment_due_date: Optional[str] = None

class PaymentUpdate(BaseModel):
    amount_paid: float = Field(ge=0)

class PurchaseOrderCreate(BaseModel):
    supplier: str
    item_description: str
    quantity: float = Field(gt=0)
    unit: Optional[str] = "kg"
    unit_price: float = Field(gt=0)
    payment_due_date: Optional[str] = None

class ShipmentLine(BaseModel):
    item_code: str
    quantity_rolls: int = Field(gt=0)

class ShipmentCreate(BaseModel):
    order_id: str
    items: List[ShipmentLine] = Field(min_length=1)


def derive_status(amount_paid: float, total: float) -> str:
    if amount_paid >= total: return "paid"
    if amount_paid > 0: return "partial"
    return "pending"


def normalize_sales_order(doc: dict) -> dict:
    """Normalize legacy single-line sales orders to multi-line shape."""
    if not doc: return doc
    if "_id" in doc: doc.pop("_id", None)
    # Build items array if missing
    if "items" not in doc or not doc.get("items"):
        item = {
            "item_code": make_item_code(doc.get("fabric_type", "Cotton"), doc.get("color", "Ivory White")),
            "fabric_type": doc.get("fabric_type", "Cotton"),
            "color": doc.get("color", "Ivory White"),
            "quantity_rolls": int(doc.get("quantity_rolls", 0)),
            "unit_price": float(doc.get("unit_price", 0)),
            "shipped_rolls": 0,
        }
        doc["items"] = [item]
    else:
        for it in doc["items"]:
            it.setdefault("item_code", make_item_code(it.get("fabric_type", "Cotton"), it.get("color", "Ivory White")))
            it.setdefault("shipped_rolls", 0)
    # Compute totals
    total_qty = sum(int(it["quantity_rolls"]) for it in doc["items"])
    total_shipped = sum(int(it.get("shipped_rolls", 0)) for it in doc["items"])
    doc["total_rolls"] = total_qty
    doc["total_shipped"] = total_shipped
    # Derive shipment status
    if total_shipped >= total_qty and total_qty > 0:
        doc["shipment_status"] = "complete"
    elif total_shipped > 0:
        doc["shipment_status"] = "partial_send"
    else:
        doc["shipment_status"] = "pending"
    # Backfill payment fields
    doc.setdefault("amount_paid", doc.get("total", 0) if doc.get("status") in ("fulfilled", "paid") else 0)
    doc.setdefault("payment_due_date", None)
    if doc.get("status") == "fulfilled": doc["status"] = "paid"
    if doc.get("status") not in ("pending", "partial", "paid"):
        doc["status"] = derive_status(doc.get("amount_paid", 0), doc.get("total", 0))
    return doc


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
async def me(user: dict = Depends(get_current_user)): return user

@api_router.post("/auth/logout")
async def logout(user: dict = Depends(get_current_user)): return {"ok": True}


# =====================================================================
# Users (Owner only)
# =====================================================================
@api_router.get("/users")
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
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="Email already exists")
    roles = list(dict.fromkeys(payload.roles))
    if not roles: raise HTTPException(status_code=400, detail="At least one role required")
    doc = {"id": make_id(), "email": email, "name": payload.name.strip(), "roles": roles,
           "password_hash": hash_password(payload.password), "created_at": now_iso()}
    await db.users.insert_one(doc.copy())
    return public_user(doc)

@api_router.patch("/users/{user_id}", response_model=UserPublic)
async def update_user(user_id: str, payload: UserUpdate, owner: dict = Depends(require_owner)):
    target = await db.users.find_one({"id": user_id})
    if not target: raise HTTPException(404, "User not found")
    target_roles = target.get("roles") or [target.get("role", "owner")]
    updates = {}; unsets = {}
    if payload.name is not None: updates["name"] = payload.name.strip()
    if payload.password: updates["password_hash"] = hash_password(payload.password)
    if payload.roles is not None:
        new_roles = list(dict.fromkeys(payload.roles))
        if not new_roles: raise HTTPException(400, "At least one role required")
        if "owner" in target_roles and "owner" not in new_roles:
            if owner["id"] != target["id"]:
                raise HTTPException(403, "Only the owner themselves can remove their own owner role")
            other_owners = await db.users.count_documents({"roles": "owner", "id": {"$ne": target["id"]}})
            if other_owners == 0:
                raise HTTPException(400, "Cannot demote the last remaining owner")
        updates["roles"] = new_roles
        unsets["role"] = ""
    if not updates and not unsets: return public_user(dict(target))
    op = {}
    if updates: op["$set"] = updates
    if unsets: op["$unset"] = unsets
    await db.users.update_one({"id": user_id}, op)
    fresh = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    if "roles" not in fresh: fresh["roles"] = [fresh.get("role", "owner")]
    fresh.pop("role", None)
    return fresh

@api_router.delete("/users/{user_id}")
async def delete_user(user_id: str, owner: dict = Depends(require_owner)):
    target = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not target: raise HTTPException(404, "User not found")
    target_roles = target.get("roles") or [target.get("role", "owner")]
    is_owner = "owner" in target_roles
    if is_owner and owner["id"] != target["id"]:
        raise HTTPException(403, "Owner accounts can only be deleted by the owner themselves")
    if is_owner:
        others = await db.users.count_documents({"roles": "owner", "id": {"$ne": user_id}})
        if others == 0: raise HTTPException(400, "Cannot delete the last remaining owner")
    await db.users.delete_one({"id": user_id})
    return {"ok": True, "deleted_id": user_id, "self_deleted": owner["id"] == user_id}


# =====================================================================
# Item Code lookup
# =====================================================================
@api_router.get("/items/catalog")
async def item_catalog(_u: dict = Depends(get_current_user)):
    """Full catalog of valid fabric+color combinations as item codes."""
    catalog = []
    for f, fc in FABRIC_CODES.items():
        for c, cc in COLOR_CODES.items():
            catalog.append({"item_code": f"{fc}-{cc}", "fabric_type": f, "color": c})
    return catalog

@api_router.get("/items/lookup/{code}")
async def item_lookup(code: str, _u: dict = Depends(get_current_user)):
    info = decode_item_code(code)
    if not info:
        # Custom item codes (registered via productions/stock) — return their stored fabric+color
        s = await db.stock.find_one({"item_code": code.upper()}, {"_id": 0, "fabric_type": 1, "color": 1, "item_code": 1})
        if not s:
            p = await db.productions.find_one({"item_code": code.upper()}, {"_id": 0, "fabric_type": 1, "color": 1, "item_code": 1})
            if not p:
                raise HTTPException(404, f"Unknown item code: {code}")
            info = {"item_code": code.upper(), "fabric_type": p["fabric_type"], "color": p["color"]}
        else:
            info = {"item_code": code.upper(), "fabric_type": s["fabric_type"], "color": s["color"]}
    # Add live stock total for this code
    in_stock = 0
    async for s in db.stock.find({"item_code": info["item_code"], "status": "in_stock"}, {"_id": 0, "received_qty": 1, "quantity_rolls": 1}):
        in_stock += int(s.get("received_qty") or s.get("quantity_rolls") or 0)
    info["in_stock"] = in_stock
    return info


@api_router.get("/items/types")
async def item_types(_u: dict = Depends(get_current_user)):
    """Return union of built-in fabric/color names and any custom values
    already used in productions or stock. Used by the Production form for
    free-text input with autocomplete."""
    fabrics = set(FABRIC_CODES.keys())
    colors = set(COLOR_CODES.keys())
    async for p in db.productions.find({}, {"_id": 0, "fabric_type": 1, "color": 1}):
        if p.get("fabric_type"): fabrics.add(p["fabric_type"])
        if p.get("color"): colors.add(p["color"])
    async for s in db.stock.find({}, {"_id": 0, "fabric_type": 1, "color": 1}):
        if s.get("fabric_type"): fabrics.add(s["fabric_type"])
        if s.get("color"): colors.add(s["color"])
    return {"fabrics": sorted(fabrics), "colors": sorted(colors)}


# =====================================================================
# Productions
# =====================================================================
async def attach_received(prod: dict) -> dict:
    """Attach received-by-warehouse info to a production doc."""
    if not prod: return prod
    stk = await db.stock.find_one({"production_id": prod["id"]}, {"_id": 0})
    if stk and stk.get("status") == "in_stock":
        prod["received_qty"] = int(stk.get("received_qty") or stk.get("quantity_rolls") or 0)
        prod["received_at"] = stk.get("approved_at")
        prod["received_status"] = "received"
    elif stk and stk.get("status") == "pending":
        prod["received_qty"] = None
        prod["received_status"] = "awaiting_warehouse"
    else:
        prod["received_qty"] = None
        prod["received_status"] = None
    return prod


@api_router.get("/productions")
async def list_productions(status: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if status: q["status"] = status
    docs = await db.productions.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        d.setdefault("item_code", make_item_code(d.get("fabric_type", "Cotton"), d.get("color", "Ivory White")))
        await attach_received(d)
    return docs


@api_router.post("/productions")
async def create_production(payload: ProductionCreate, _u: dict = Depends(require_roles("production"))):
    item_code = make_item_code(payload.fabric_type, payload.color)
    item = {
        "id": make_id(),
        "item_code": item_code,
        "fabric_type": payload.fabric_type,
        "color": payload.color,
        "quantity_rolls": int(payload.quantity_rolls),
        "operator": payload.operator or "Line A",
        "status": "active",
        "created_at": now_iso(),
        "completed_at": None,
    }
    await db.productions.insert_one(item.copy())
    await add_event("production_started",
        f"Production started: {item['quantity_rolls']} rolls of {payload.color} {payload.fabric_type} [{item_code}]",
        {"production_id": item["id"], "item_code": item_code})
    return clean(item)


@api_router.patch("/productions/{prod_id}/complete")
async def complete_production(prod_id: str, _u: dict = Depends(require_roles("production"))):
    prod = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    if not prod: raise HTTPException(404, "Production not found")
    if prod["status"] == "completed": return prod
    completed_at = now_iso()
    item_code = prod.get("item_code") or make_item_code(prod["fabric_type"], prod["color"])
    total_qty = int(prod["quantity_rolls"])
    await db.productions.update_one({"id": prod_id},
        {"$set": {"status": "completed", "completed_at": completed_at,
                  "item_code": item_code, "completed_rolls": total_qty,
                  "last_progress_at": completed_at}})
    # Create or update single stock entry tied to this production
    existing = await db.stock.find_one({"production_id": prod_id}, {"_id": 0})
    if existing:
        await db.stock.update_one({"id": existing["id"]},
            {"$set": {"quantity_rolls": total_qty, "production_done": True,
                      "item_code": item_code}})
    else:
        await db.stock.insert_one({
            "id": make_id(), "production_id": prod_id, "item_code": item_code,
            "fabric_type": prod["fabric_type"], "color": prod["color"],
            "quantity_rolls": total_qty, "received_qty": 0,
            "status": "pending", "production_done": True,
            "created_at": completed_at, "approved_at": None,
        })
    await add_event("production_completed",
        f"Production completed {total_qty} rolls of {prod['color']} {prod['fabric_type']} [{item_code}]",
        {"production_id": prod_id, "item_code": item_code})
    prod["status"] = "completed"; prod["completed_at"] = completed_at
    prod["item_code"] = item_code; prod["completed_rolls"] = total_qty
    return clean(prod)


@api_router.patch("/productions/{prod_id}/progress")
async def update_production_progress(prod_id: str, payload: ProductionProgress, _u: dict = Depends(require_roles("production"))):
    """Update partial progress on a production batch. rolls_completed is the
    new ABSOLUTE cumulative completed count (must be > prev and <= total)."""
    prod = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    if not prod: raise HTTPException(404, "Production not found")
    if prod.get("status") == "completed":
        raise HTTPException(400, "Production already complete; no further updates allowed")
    total = int(prod["quantity_rolls"])
    new_total = int(payload.rolls_completed)
    prev = int(prod.get("completed_rolls", 0))
    if new_total <= prev:
        raise HTTPException(400, f"rolls_completed must be greater than current {prev}")
    if new_total > total:
        raise HTTPException(400, f"rolls_completed cannot exceed total quantity {total}")
    ts = now_iso()
    update_entry = {"at": ts, "from": prev, "to": new_total, "delta": new_total - prev}
    is_full = new_total >= total
    new_status = "completed" if is_full else "partial_complete"
    item_code = prod.get("item_code") or make_item_code(prod["fabric_type"], prod["color"])
    set_fields = {"completed_rolls": new_total, "status": new_status,
                  "last_progress_at": ts, "item_code": item_code}
    if is_full:
        set_fields["completed_at"] = ts
    await db.productions.update_one({"id": prod_id},
        {"$set": set_fields, "$push": {"updates": update_entry}})
    # Create / extend single pending stock entry whose qty grows with completion
    existing = await db.stock.find_one({"production_id": prod_id}, {"_id": 0})
    if existing:
        await db.stock.update_one({"id": existing["id"]},
            {"$set": {"quantity_rolls": new_total, "item_code": item_code,
                      "production_done": is_full}})
    else:
        await db.stock.insert_one({
            "id": make_id(), "production_id": prod_id, "item_code": item_code,
            "fabric_type": prod["fabric_type"], "color": prod["color"],
            "quantity_rolls": new_total, "received_qty": 0,
            "status": "pending", "production_done": is_full,
            "created_at": ts, "approved_at": None,
        })
    await add_event("production_progress" if not is_full else "production_completed",
        f"{'Completed' if is_full else 'Progress update'}: {update_entry['delta']} rolls of "
        f"{prod['color']} {prod['fabric_type']} [{item_code}] ({new_total}/{total})",
        {"production_id": prod_id, "item_code": item_code,
         "delta": update_entry["delta"], "cumulative": new_total})
    fresh = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    return fresh


# =====================================================================
# Warehouse Inbound (now requires scan + qty)
# =====================================================================
@api_router.get("/warehouse/stock")
async def list_stock(status: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if status: q["status"] = status
    docs = await db.stock.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        d.setdefault("item_code", make_item_code(d.get("fabric_type", "Cotton"), d.get("color", "Ivory White")))
        d.setdefault("received_qty", d.get("quantity_rolls") if d.get("status") == "in_stock" else None)
    return docs


@api_router.post("/warehouse/{stock_id}/approve")
async def approve_stock(stock_id: str, payload: StockApprove, _u: dict = Depends(require_roles("warehouse"))):
    item = await db.stock.find_one({"id": stock_id}, {"_id": 0})
    if not item: raise HTTPException(404, "Stock item not found")
    if item["status"] == "in_stock": return item
    expected_code = item.get("item_code") or make_item_code(item["fabric_type"], item["color"])
    if payload.item_code.upper() != expected_code.upper():
        raise HTTPException(400, f"Scanned code {payload.item_code} does not match expected {expected_code}")
    # Rolling cap: cannot receive more than what production has currently completed
    already_received = int(item.get("received_qty") or 0)
    cap = int(item.get("quantity_rolls", 0))
    new_received_total = already_received + int(payload.received_qty)
    if new_received_total > cap:
        remaining = max(0, cap - already_received)
        raise HTTPException(
            400,
            f"Cannot receive {payload.received_qty}; only {remaining} remaining "
            f"(production completed {cap}, already received {already_received})"
        )
    approved_at = now_iso()
    fully_received = new_received_total >= cap and item.get("production_done", True)
    await db.stock.update_one({"id": stock_id},
        {"$set": {
            "status": "in_stock" if fully_received else "partial_received",
            "approved_at": approved_at,
            "received_qty": new_received_total,
            "item_code": expected_code,
        }})
    await add_event("warehouse_approved",
        f"Warehouse received {payload.received_qty} rolls of {item['color']} {item['fabric_type']} [{expected_code}]"
        f" ({'COMPLETE' if fully_received else f'{new_received_total}/{cap}'})",
        {"stock_id": stock_id, "item_code": expected_code, "received_qty": int(payload.received_qty),
         "cumulative": new_received_total})
    item["status"] = "in_stock" if fully_received else "partial_received"
    item["approved_at"] = approved_at
    item["received_qty"] = new_received_total
    item["item_code"] = expected_code
    return clean(item)


# =====================================================================
# Sales Orders (multi-line)
# =====================================================================
@api_router.get("/sales-orders")
async def list_sales_orders(_u: dict = Depends(get_current_user)):
    docs = await db.sales_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [normalize_sales_order(d) for d in docs]


@api_router.get("/sales-orders/{order_id}")
async def get_sales_order(order_id: str, _u: dict = Depends(get_current_user)):
    doc = await db.sales_orders.find_one({"id": order_id}, {"_id": 0})
    if not doc: raise HTTPException(404, "Sales order not found")
    return normalize_sales_order(doc)


@api_router.post("/sales-orders")
async def create_sales_order(payload: SalesOrderCreate, _u: dict = Depends(require_roles("sales"))):
    count = await db.sales_orders.count_documents({})
    order_number = f"SO-{1000 + count + 1}"
    items = []
    total = 0.0
    for li in payload.items:
        code = li.item_code or make_item_code(li.fabric_type, li.color)
        line_total = round(li.unit_price * li.quantity_rolls, 2)
        items.append({
            "item_code": code,
            "fabric_type": li.fabric_type,
            "color": li.color,
            "quantity_rolls": int(li.quantity_rolls),
            "unit_price": float(li.unit_price),
            "shipped_rolls": 0,
        })
        total += line_total
    total = round(total, 2)
    order = {
        "id": make_id(), "order_number": order_number, "customer": payload.customer,
        "items": items,
        "total": total, "amount_paid": 0.0,
        "payment_due_date": payload.payment_due_date,
        "status": "pending",
        "created_at": now_iso(),
    }
    await db.sales_orders.insert_one(order.copy())
    await add_event("sales_order_created",
        f"New sales order {order_number} from {payload.customer} — Rp {total:,.0f} ({len(items)} line(s))",
        {"order_id": order["id"]})
    return normalize_sales_order(order)


@api_router.patch("/sales-orders/{order_id}/payment")
async def update_sales_payment(order_id: str, payload: PaymentUpdate, _u: dict = Depends(require_roles("sales"))):
    order = await db.sales_orders.find_one({"id": order_id}, {"_id": 0})
    if not order: raise HTTPException(404, "Sales order not found")
    order = normalize_sales_order(order)
    amount_paid = min(float(payload.amount_paid), float(order["total"]))
    prev_paid = float(order.get("amount_paid", 0))
    delta = round(amount_paid - prev_paid, 2)
    status = derive_status(amount_paid, order["total"])
    await db.sales_orders.update_one({"id": order_id},
        {"$set": {"amount_paid": amount_paid, "status": status}})
    if delta > 0:
        await db.transactions.insert_one({
            "id": make_id(), "ref": order["order_number"],
            "description": f"Payment received from {order['customer']}",
            "type": "revenue", "amount": delta, "created_at": now_iso(),
        })
        await add_event("sales_payment_received",
            f"Payment received {order['order_number']} — Rp {delta:,.0f}",
            {"order_id": order_id, "amount": delta})
    order["amount_paid"] = amount_paid; order["status"] = status
    return order


# =====================================================================
# Shipments / Surat Jalan
# =====================================================================
@api_router.get("/shipments")
async def list_shipments(order_id: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if order_id: q["order_id"] = order_id
    docs = await db.shipments.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@api_router.post("/shipments")
async def create_shipment(payload: ShipmentCreate, _u: dict = Depends(require_roles("warehouse"))):
    order = await db.sales_orders.find_one({"id": payload.order_id}, {"_id": 0})
    if not order: raise HTTPException(404, "Sales order not found")
    order = normalize_sales_order(order)

    # Validate each line in shipment against the order's remaining quantities
    items_by_code = {it["item_code"]: it for it in order["items"]}
    shipment_lines = []
    for sl in payload.items:
        code = sl.item_code.upper()
        target = items_by_code.get(code)
        if not target:
            raise HTTPException(400, f"Item code {code} is not part of order {order['order_number']}")
        remaining = int(target["quantity_rolls"]) - int(target.get("shipped_rolls", 0))
        if int(sl.quantity_rolls) > remaining:
            raise HTTPException(400,
                f"Cannot ship {sl.quantity_rolls} of {code}; only {remaining} remaining on this PO")
        shipment_lines.append({
            "item_code": code,
            "fabric_type": target["fabric_type"],
            "color": target["color"],
            "quantity_rolls": int(sl.quantity_rolls),
        })

    # Determine batch number (count existing shipments for this PO)
    batch_number = await db.shipments.count_documents({"order_id": payload.order_id}) + 1
    surat_jalan_no = f"SJ-{order['order_number']}-{batch_number:02d}"
    shipment = {
        "id": make_id(),
        "order_id": payload.order_id,
        "order_number": order["order_number"],
        "customer": order["customer"],
        "batch_number": batch_number,
        "surat_jalan_no": surat_jalan_no,
        "items": shipment_lines,
        "created_at": now_iso(),
    }
    await db.shipments.insert_one(shipment.copy())

    # Atomic $inc per line — safe under concurrent shipments on the same PO
    for sl in shipment_lines:
        result = await db.sales_orders.update_one(
            {"id": payload.order_id, "items.item_code": sl["item_code"]},
            {"$inc": {"items.$[el].shipped_rolls": int(sl["quantity_rolls"])}},
            array_filters=[{"el.item_code": sl["item_code"]}],
        )
        if result.modified_count != 1:
            # Should not happen because we validated before insert; defensive cleanup.
            await db.shipments.delete_one({"id": shipment["id"]})
            raise HTTPException(409, f"Concurrent update on {sl['item_code']}; please retry")

    # Re-verify no line was over-shipped due to a race window
    fresh = await db.sales_orders.find_one({"id": payload.order_id}, {"_id": 0, "items": 1})
    for it in (fresh or {}).get("items", []):
        if int(it.get("shipped_rolls", 0)) > int(it.get("quantity_rolls", 0)):
            # Roll back our increments
            for sl in shipment_lines:
                await db.sales_orders.update_one(
                    {"id": payload.order_id, "items.item_code": sl["item_code"]},
                    {"$inc": {"items.$[el].shipped_rolls": -int(sl["quantity_rolls"])}},
                    array_filters=[{"el.item_code": sl["item_code"]}],
                )
            await db.shipments.delete_one({"id": shipment["id"]})
            raise HTTPException(409, f"Race detected: {it['item_code']} would exceed PO qty; retry")

    await add_event("shipment_created",
        f"Shipment {surat_jalan_no} dispatched to {order['customer']} ({sum(s['quantity_rolls'] for s in shipment_lines)} rolls)",
        {"order_id": payload.order_id, "shipment_id": shipment["id"], "batch": batch_number})

    return clean(shipment)


# =====================================================================
# Purchasing
# =====================================================================
class PurchaseOrder(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str; po_number: str; supplier: str; item_description: str
    quantity: float; unit: str; unit_price: float; total: float
    amount_paid: float; payment_due_date: Optional[str] = None
    status: Literal["pending", "partial", "paid"]; created_at: str

@api_router.get("/purchase-orders", response_model=List[PurchaseOrder])
async def list_purchase_orders(_u: dict = Depends(get_current_user)):
    docs = await db.purchase_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs

@api_router.post("/purchase-orders", response_model=PurchaseOrder)
async def create_purchase_order(payload: PurchaseOrderCreate, _u: dict = Depends(require_roles("purchasing"))):
    count = await db.purchase_orders.count_documents({})
    po_number = f"PO-{2000 + count + 1}"
    total = round(payload.unit_price * payload.quantity, 2)
    po = {"id": make_id(), "po_number": po_number, "supplier": payload.supplier.strip(),
          "item_description": payload.item_description.strip(),
          "quantity": float(payload.quantity), "unit": payload.unit or "kg",
          "unit_price": float(payload.unit_price), "total": total, "amount_paid": 0.0,
          "payment_due_date": payload.payment_due_date, "status": "pending",
          "created_at": now_iso()}
    await db.purchase_orders.insert_one(po.copy())
    await add_event("purchase_order_created",
        f"PO {po_number} raised to {po['supplier']} — Rp {total:,.0f}",
        {"po_id": po["id"]})
    return clean(po)

@api_router.patch("/purchase-orders/{po_id}/payment", response_model=PurchaseOrder)
async def update_purchase_payment(po_id: str, payload: PaymentUpdate, _u: dict = Depends(require_roles("purchasing"))):
    po = await db.purchase_orders.find_one({"id": po_id}, {"_id": 0})
    if not po: raise HTTPException(404, "Purchase order not found")
    amount_paid = min(float(payload.amount_paid), float(po["total"]))
    prev_paid = float(po.get("amount_paid", 0))
    delta = round(amount_paid - prev_paid, 2)
    status = derive_status(amount_paid, po["total"])
    await db.purchase_orders.update_one({"id": po_id},
        {"$set": {"amount_paid": amount_paid, "status": status}})
    if delta > 0:
        await db.transactions.insert_one({"id": make_id(), "ref": po["po_number"],
            "description": f"Payment to supplier {po['supplier']}",
            "type": "expense", "amount": delta, "created_at": now_iso()})
        await add_event("purchase_payment_sent",
            f"Payment sent to {po['supplier']} {po['po_number']} — Rp {delta:,.0f}",
            {"po_id": po_id, "amount": delta})
    po["amount_paid"] = amount_paid; po["status"] = status
    return clean(po)


# =====================================================================
# Accounting
# =====================================================================
@api_router.get("/transactions")
async def list_transactions(_u: dict = Depends(get_current_user)):
    docs = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs

@api_router.get("/accounting/receivables")
async def receivables(_u: dict = Depends(get_current_user)):
    orders = await db.sales_orders.find(
        {"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0}
    ).sort("payment_due_date", 1).to_list(500)
    orders = [normalize_sales_order(o) for o in orders]
    total = sum(float(o["total"]) - float(o.get("amount_paid", 0)) for o in orders)
    return {"items": orders, "total_outstanding": round(total, 2), "count": len(orders)}

@api_router.get("/accounting/payables")
async def payables(_u: dict = Depends(get_current_user)):
    pos = await db.purchase_orders.find(
        {"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0}
    ).sort("payment_due_date", 1).to_list(500)
    total = sum(float(p["total"]) - float(p.get("amount_paid", 0)) for p in pos)
    return {"items": pos, "total_outstanding": round(total, 2), "count": len(pos)}


# =====================================================================
# Events
# =====================================================================
@api_router.get("/events")
async def list_events(limit: int = 30, _u: dict = Depends(get_current_user)):
    docs = await db.factory_events.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return docs


# =====================================================================
# KPI Dashboard
# =====================================================================
@api_router.get("/dashboard/kpi")
async def get_kpi(_u: dict = Depends(get_current_user)):
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    today_revenue = 0.0
    async for t in db.transactions.find({"type": "revenue", "created_at": {"$gte": today_start}},
                                         {"_id": 0, "amount": 1}):
        today_revenue += float(t.get("amount", 0))
    rolls_produced = 0
    async for p in db.productions.find({"status": "completed", "completed_at": {"$gte": today_start}},
                                        {"_id": 0, "quantity_rolls": 1}):
        rolls_produced += int(p.get("quantity_rolls", 0))
    pending_stock = await db.stock.count_documents({"status": "pending"})
    active_production = await db.productions.count_documents({"status": "active"})
    in_stock_count = await db.stock.count_documents({"status": "in_stock"})
    pending_orders = await db.sales_orders.count_documents({"status": {"$in": ["pending", "partial"]}})
    total_receivables = 0.0
    async for o in db.sales_orders.find({"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0, "total": 1, "amount_paid": 1}):
        total_receivables += float(o["total"]) - float(o.get("amount_paid", 0))
    total_payables = 0.0
    async for p in db.purchase_orders.find({"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0, "total": 1, "amount_paid": 1}):
        total_payables += float(p["total"]) - float(p.get("amount_paid", 0))
    return {
        "today_revenue": today_revenue, "rolls_produced": rolls_produced,
        "pending_stock": pending_stock, "active_production": active_production,
        "in_stock_count": in_stock_count, "pending_orders": pending_orders,
        "total_receivables": round(total_receivables, 2),
        "total_payables": round(total_payables, 2),
    }


# =====================================================================
# Seed
# =====================================================================
@api_router.post("/seed")
async def seed(force: bool = False, _o: dict = Depends(require_owner)):
    existing = await db.productions.count_documents({})
    if existing > 0 and not force:
        return {"seeded": False, "message": "Data already present"}
    if force:
        await db.productions.delete_many({}); await db.stock.delete_many({})
        await db.sales_orders.delete_many({}); await db.transactions.delete_many({})
        await db.factory_events.delete_many({}); await db.purchase_orders.delete_many({})
        await db.shipments.delete_many({})

    base_time = datetime.now(timezone.utc) - timedelta(hours=6)
    today = datetime.now(timezone.utc).date()

    actives = [
        {"fabric_type": "Cotton",    "color": "Ivory White",    "quantity_rolls": 80,  "operator": "Line A"},
        {"fabric_type": "Polyester", "color": "Navy Blue",      "quantity_rolls": 120, "operator": "Line B"},
        {"fabric_type": "Rayon",     "color": "Emerald Green",  "quantity_rolls": 65,  "operator": "Line C"},
    ]
    for i, a in enumerate(actives):
        t = (base_time + timedelta(minutes=15 * i)).isoformat()
        doc = {"id": make_id(), **a,
               "item_code": make_item_code(a["fabric_type"], a["color"]),
               "status": "active", "created_at": t, "completed_at": None}
        await db.productions.insert_one(doc.copy())
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "production_started",
            "message": f"Production started: {a['quantity_rolls']} rolls of {a['color']} {a['fabric_type']} [{doc['item_code']}]",
            "meta": {"production_id": doc["id"], "item_code": doc["item_code"]}, "created_at": t,
        })

    completed = [
        # (fabric, color, qty, line, received_or_pending)
        ("Linen", "Charcoal", 50, "Line A", "received", 48),  # received with 2 missing
        ("Denim", "Indigo",   95, "Line B", "pending",  None),
        ("Cotton","Navy Blue",60, "Line A", "received", 60),
    ]
    for i, (f, col, qty, line, recv, rqty) in enumerate(completed):
        t1 = (base_time + timedelta(hours=1, minutes=10 * i)).isoformat()
        t2 = (base_time + timedelta(hours=3, minutes=10 * i)).isoformat()
        pid = make_id()
        code = make_item_code(f, col)
        await db.productions.insert_one({
            "id": pid, "fabric_type": f, "color": col, "quantity_rolls": qty,
            "operator": line, "item_code": code,
            "status": "completed", "created_at": t1, "completed_at": t2,
        })
        sid = make_id()
        stock = {
            "id": sid, "production_id": pid, "item_code": code,
            "fabric_type": f, "color": col,
            "quantity_rolls": rqty if recv == "received" else qty,
            "received_qty": rqty if recv == "received" else None,
            "status": "in_stock" if recv == "received" else "pending",
            "created_at": t2,
            "approved_at": t2 if recv == "received" else None,
        }
        await db.stock.insert_one(stock)
        if recv == "received":
            await db.factory_events.insert_one({
                "id": make_id(), "kind": "warehouse_approved",
                "message": f"Warehouse received {rqty} rolls of {col} {f} [{code}]",
                "meta": {"stock_id": sid, "item_code": code}, "created_at": t2,
            })

    # Standalone in-stock items (no production trace)
    in_stocks = [
        ("Cotton", "Ivory White", 200), ("Silk", "Burgundy", 40),
        ("Polyester", "Navy Blue", 150), ("Cotton", "Navy Blue", 80),
    ]
    for i, (f, c, q) in enumerate(in_stocks):
        t = (base_time + timedelta(hours=2, minutes=20 * i)).isoformat()
        code = make_item_code(f, c)
        await db.stock.insert_one({
            "id": make_id(), "production_id": None, "item_code": code,
            "fabric_type": f, "color": c, "quantity_rolls": q, "received_qty": q,
            "status": "in_stock", "created_at": t, "approved_at": t,
        })

    # Multi-line sales orders
    # (customer, items: [(fabric, color, qty, price)], days_until_due, payment_ratio, shipment_state)
    customers = [
        ("PT Bumi Tekstil",  [("Cotton", "Ivory White", 30, 250000.0),
                              ("Cotton", "Navy Blue",   20, 250000.0)],  7,  1.0, "complete"),
        ("CV Sandang Jaya",  [("Polyester", "Navy Blue", 50, 180000.0)], 3,  0.4, "partial"),
        ("Toko Kain Sari",   [("Silk", "Burgundy", 12, 850000.0)],       -2, 0.0, "pending"),
        ("PT Mode Indah",    [("Rayon", "Emerald Green", 15, 220000.0),
                              ("Linen", "Charcoal",      10, 380000.0),
                              ("Cotton","Ivory White",   25, 250000.0)], 14, 0.0, "pending"),
    ]
    for i, (cust, item_specs, days, paid_ratio, ship_state) in enumerate(customers):
        t = (base_time + timedelta(hours=4, minutes=15 * i)).isoformat()
        items = []
        total = 0.0
        for f, c, qty, price in item_specs:
            shipped = 0
            if ship_state == "complete": shipped = qty
            elif ship_state == "partial" and qty > 1: shipped = qty // 3  # ~33% shipped
            items.append({
                "item_code": make_item_code(f, c), "fabric_type": f, "color": c,
                "quantity_rolls": qty, "unit_price": price, "shipped_rolls": shipped,
            })
            total += qty * price
        total = round(total, 2)
        amount_paid = round(total * paid_ratio, 2)
        order_no = f"SO-{1001 + i}"
        oid = make_id()
        due = (today + timedelta(days=days)).isoformat()
        await db.sales_orders.insert_one({
            "id": oid, "order_number": order_no, "customer": cust,
            "items": items, "total": total, "amount_paid": amount_paid,
            "payment_due_date": due, "status": derive_status(amount_paid, total),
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
        # Create matching shipments for partial/complete
        if ship_state == "complete":
            ship_lines = [{"item_code": it["item_code"], "fabric_type": it["fabric_type"],
                           "color": it["color"], "quantity_rolls": it["quantity_rolls"]} for it in items]
            await db.shipments.insert_one({
                "id": make_id(), "order_id": oid, "order_number": order_no, "customer": cust,
                "batch_number": 1, "surat_jalan_no": f"SJ-{order_no}-01",
                "items": ship_lines, "created_at": t,
            })
        elif ship_state == "partial":
            ship_lines = [{"item_code": it["item_code"], "fabric_type": it["fabric_type"],
                           "color": it["color"], "quantity_rolls": it["shipped_rolls"]} for it in items if it["shipped_rolls"] > 0]
            if ship_lines:
                await db.shipments.insert_one({
                    "id": make_id(), "order_id": oid, "order_number": order_no, "customer": cust,
                    "batch_number": 1, "surat_jalan_no": f"SJ-{order_no}-01",
                    "items": ship_lines, "created_at": t,
                })

    # Purchase orders
    suppliers = [
        ("PT Serat Nusantara", "Raw cotton bales",   500.0, "kg", 35000.0,  10,  0.0),
        ("CV Benang Mas",      "Polyester yarn",     800.0, "kg", 28000.0,   4,  0.5),
        ("UD Pewarna Tekstil", "Reactive dyes",       80.0, "kg", 180000.0, -3,  0.2),
        ("PT Kimia Sandang",   "Sodium hydroxide",   250.0, "kg", 22000.0,  21,  1.0),
    ]
    for i, (sup, item, qty, unit, price, days, ratio) in enumerate(suppliers):
        t = (base_time - timedelta(hours=6, minutes=20 * i)).isoformat()
        total = qty * price; paid = round(total * ratio, 2)
        po_no = f"PO-{2001 + i}"; due = (today + timedelta(days=days)).isoformat()
        pid = make_id()
        await db.purchase_orders.insert_one({
            "id": pid, "po_number": po_no, "supplier": sup,
            "item_description": item, "quantity": qty, "unit": unit, "unit_price": price,
            "total": total, "amount_paid": paid, "payment_due_date": due,
            "status": derive_status(paid, total), "created_at": t,
        })
        if paid > 0:
            await db.transactions.insert_one({
                "id": make_id(), "ref": po_no, "description": f"Payment to supplier {sup}",
                "type": "expense", "amount": paid, "created_at": t,
            })
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "purchase_order_created",
            "message": f"PO {po_no} raised to {sup} — Rp {total:,.0f}",
            "meta": {"po_id": pid}, "created_at": t,
        })

    return {"seeded": True, "message": "Seed data inserted"}


@api_router.get("/")
async def root(): return {"service": "Textile ERP API", "status": "ok"}


app.include_router(api_router)
app.add_middleware(CORSMiddleware, allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"], allow_headers=["*"])
logging.basicConfig(level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def startup():
    try:
        await db.users.create_index("email", unique=True)
    except Exception as e:
        logger.warning(f"index create: {e}")

    legacy_cursor = db.users.find({"roles": {"$exists": False}})
    async for u in legacy_cursor:
        await db.users.update_one({"_id": u["_id"]},
            {"$set": {"roles": [u.get("role", "owner")]}, "$unset": {"role": ""}})

    # Rebrand migration: textila.id -> twintextil.co.id (keep password/roles, avoid dupes)
    async for u in db.users.find({"email": {"$regex": "@textila\\.id$"}}, {"_id": 1, "email": 1}):
        new_email = u["email"].replace("@textila.id", "@twintextil.co.id")
        if await db.users.find_one({"email": new_email}):
            await db.users.delete_one({"_id": u["_id"]})
        else:
            await db.users.update_one({"_id": u["_id"]}, {"$set": {"email": new_email}})

    # Backfill item_code on legacy productions/stock
    async for p in db.productions.find({"item_code": {"$exists": False}}, {"_id": 1, "fabric_type": 1, "color": 1}):
        code = make_item_code(p.get("fabric_type", "Cotton"), p.get("color", "Ivory White"))
        await db.productions.update_one({"_id": p["_id"]}, {"$set": {"item_code": code}})
    async for s in db.stock.find({"item_code": {"$exists": False}}, {"_id": 1, "fabric_type": 1, "color": 1}):
        code = make_item_code(s.get("fabric_type", "Cotton"), s.get("color", "Ivory White"))
        await db.stock.update_one({"_id": s["_id"]}, {"$set": {"item_code": code}})

    admin_email = os.environ.get("ADMIN_EMAIL", "owner@twintextil.co.id").lower().strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "Owner@2026")
    admin_name = os.environ.get("ADMIN_NAME", "Andini Pratama")

    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        await db.users.insert_one({"id": make_id(), "email": admin_email, "name": admin_name,
            "roles": ["owner"], "password_hash": hash_password(admin_password), "created_at": now_iso()})
    else:
        if not verify_password(admin_password, existing.get("password_hash", "")):
            await db.users.update_one({"email": admin_email},
                {"$set": {"password_hash": hash_password(admin_password)}})

    sample = [
        {"email": "production@twintextil.co.id", "name": "Budi Santoso",   "roles": ["production"],              "password": "Demo@2026"},
        {"email": "warehouse@twintextil.co.id",  "name": "Siti Rahma",     "roles": ["warehouse"],               "password": "Demo@2026"},
        {"email": "purchasing@twintextil.co.id", "name": "Dewi Lestari",   "roles": ["purchasing"],              "password": "Demo@2026"},
        {"email": "sales@twintextil.co.id",      "name": "Rizky Wijaya",   "roles": ["sales"],                   "password": "Demo@2026"},
        {"email": "accounting@twintextil.co.id", "name": "Putri Indah",    "roles": ["accounting"],              "password": "Demo@2026"},
        {"email": "supervisor@twintextil.co.id", "name": "Joko Supervisor","roles": ["production", "warehouse"], "password": "Demo@2026"},
    ]
    for su in sample:
        existing = await db.users.find_one({"email": su["email"]})
        if existing is None:
            await db.users.insert_one({"id": make_id(), "email": su["email"], "name": su["name"],
                "roles": su["roles"], "password_hash": hash_password(su["password"]), "created_at": now_iso()})
        else:
            # Repair drifted password / role hash so demo creds always work after force-seed
            if not verify_password(su["password"], existing.get("password_hash", "")):
                await db.users.update_one(
                    {"email": su["email"]},
                    {"$set": {"password_hash": hash_password(su["password"])}},
                )
            if existing.get("roles") != su["roles"]:
                await db.users.update_one(
                    {"email": su["email"]},
                    {"$set": {"roles": su["roles"]}},
                )


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

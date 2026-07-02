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
    "HITAM 516": "HTM5", "MOCA 38": "MOC38", "MAROON": "MRN", "NEVY": "NEV",
    "H. BOTOL": "HBTL", "UNGU MD": "UNGMD", "KUBUS": "KBS", "PUTIH 138": "PTH13",
    "CREAM": "CRM", "PINK DUSTY 15": "PKD15", "ARMY": "ARM", "KUNING": "KNG",
    "PINK BABY": "PKB", "MERAH CABE": "MRC", "DENIM NEW": "DNW", "LAZIO": "LZO",
    "HIJAU MINT": "HJM", "H. MINT NEW": "HMNW", "CREAM NEW74": "CRN74", "TARO": "TRO",
    "COKLAT KOPI": "CKK", "MERAH BATA": "MRB", "MAROON NEW": "MRNW", "ABU DENIM 40": "ABD40",
    "BEIGIE 105": "BG105", "OLIVE": "OLV", "BURGUNDY 59": "BUR59", "POLRI 24": "PLR24",
    "BIRU PERSIB": "BRP", "OLIVE NEW": "OLVN", "DARK GREY": "DKG", "FANTA": "FNT",
    "NEVY TUA": "NVTU",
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


def make_roll_code(item_code: str, produced_at: datetime, roll_number: int) -> str:
    """Per-roll QR code: FABRIC-COLOR-YYYYMMDDHHMM-NN (e.g. COT-NVY-202606251030-03)."""
    ts = produced_at.strftime("%Y%m%d%H%M")
    return f"{item_code}-{ts}-{roll_number:02d}"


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
    operator: Optional[str] = "Sunson"

class StockApprove(BaseModel):
    item_code: str
    received_qty: int = Field(gt=0)


class RollWeight(BaseModel):
    weight_kg: float = Field(gt=0)


class ProductionProgress(BaseModel):
    # One weight (kg) per NEW roll completed in this update. Count = delta.
    weights: List[float] = Field(min_length=1)


class ScanInPayload(BaseModel):
    roll_code: str

class SalesItemScan(BaseModel):
    roll_code: str
    kg: float = Field(gt=0)          # sold kg (<= roll weight)
    unit_price: float = Field(gt=0)  # price per kg

class SalesOrderCreate(BaseModel):
    customer: str
    items: List[SalesItemScan] = Field(min_length=1)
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

class ShipmentCreate(BaseModel):
    order_id: str
    roll_codes: Optional[List[str]] = None  # None/empty = ship all unshipped

class PriceUpsert(BaseModel):
    price_per_kg: float = Field(ge=0)


def derive_status(amount_paid: float, total: float) -> str:
    if amount_paid >= total: return "paid"
    if amount_paid > 0: return "partial"
    return "pending"


def normalize_sales_order(doc: dict) -> dict:
    """Normalize roll-based sales orders (each item = one scanned roll sold by kg)."""
    if not doc: return doc
    if "_id" in doc: doc.pop("_id", None)
    for it in doc.get("items", []):
        it.setdefault("shipped", False)
        it.setdefault("kg", 0.0)
        it.setdefault("line_total", round(float(it.get("kg", 0)) * float(it.get("unit_price", 0)), 2))
    items = doc.get("items", [])
    doc["total_rolls"] = len(items)
    doc["total_shipped"] = sum(1 for it in items if it.get("shipped"))
    doc["total_kg"] = round(sum(float(it.get("kg", 0)) for it in items), 2)
    if doc["total_shipped"] >= doc["total_rolls"] and doc["total_rolls"] > 0:
        doc["shipment_status"] = "complete"
    elif doc["total_shipped"] > 0:
        doc["shipment_status"] = "partial_send"
    else:
        doc["shipment_status"] = "pending"
    doc.setdefault("amount_paid", 0.0)
    doc.setdefault("payment_due_date", None)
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
    """Attach roll-level reception info to a production doc."""
    if not prod:
        return prod
    rolls = await db.rolls.find({"production_id": prod["id"]}, {"_id": 0}).to_list(2000)
    received = [r for r in rolls if r.get("status") in ("in_stock", "shipped")]
    prod["roll_count"] = len(rolls)
    prod["received_count"] = len(received)
    prod["total_kg"] = round(sum(float(r.get("weight_kg", 0)) for r in rolls), 2)
    prod["received_kg"] = round(sum(float(r.get("weight_kg", 0)) for r in received), 2)
    completed = int(prod.get("completed_rolls", 0))
    if prod.get("status") == "completed" and len(received) >= len(rolls) and len(rolls) > 0:
        prod["received_status"] = "received"
    elif len(received) > 0:
        prod["received_status"] = "partial"
    elif completed > 0:
        prod["received_status"] = "awaiting_warehouse"
    else:
        prod["received_status"] = None
    last = received and max(received, key=lambda r: r.get("received_at") or "")
    prod["received_at"] = last.get("received_at") if last else None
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
        "completed_rolls": 0,
        "operator": payload.operator or "Line A",
        "status": "active",
        "created_at": now_iso(),
        "completed_at": None,
        "updates": [],
    }
    await db.productions.insert_one(item.copy())
    await add_event("production_started",
        f"Production started: {item['quantity_rolls']} rolls of {payload.color} {payload.fabric_type} [{item_code}]",
        {"production_id": item["id"], "item_code": item_code})
    return clean(item)


@api_router.patch("/productions/{prod_id}/complete")
async def complete_production(prod_id: str, _u: dict = Depends(require_roles("production"))):
    """Legacy guard: completion now happens via /progress with per-roll weights."""
    prod = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    if not prod: raise HTTPException(404, "Production not found")
    if prod.get("status") == "completed": return prod
    if int(prod.get("completed_rolls", 0)) < int(prod["quantity_rolls"]):
        raise HTTPException(400, "Use the progress endpoint with per-roll weights to complete production")
    await db.productions.update_one({"id": prod_id},
        {"$set": {"status": "completed", "completed_at": now_iso()}})
    prod["status"] = "completed"
    return clean(prod)


@api_router.patch("/productions/{prod_id}/progress")
async def update_production_progress(prod_id: str, payload: ProductionProgress, _u: dict = Depends(require_roles("production"))):
    """Record NEW completed rolls (one weight per roll). Creates individual roll
    docs with unique QR codes; production status becomes partial_complete or completed."""
    prod = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    if not prod: raise HTTPException(404, "Production not found")
    if prod.get("status") == "completed":
        raise HTTPException(400, "Production already complete; no further updates allowed")
    total = int(prod["quantity_rolls"])
    prev = int(prod.get("completed_rolls", 0))
    weights = [round(float(w), 2) for w in payload.weights]
    if any(w <= 0 for w in weights):
        raise HTTPException(400, "Each roll weight must be greater than 0")
    delta = len(weights)
    new_total = prev + delta
    if new_total > total:
        raise HTTPException(400, f"Cannot add {delta} rolls; only {total - prev} remaining of {total}")
    now_dt = datetime.now(timezone.utc)
    ts = now_dt.isoformat()
    item_code = prod.get("item_code") or make_item_code(prod["fabric_type"], prod["color"])
    created_codes = []
    for i, w in enumerate(weights):
        rn = prev + 1 + i
        rc = make_roll_code(item_code, now_dt, rn)
        await db.rolls.insert_one({
            "id": make_id(), "roll_code": rc, "production_id": prod_id,
            "item_code": item_code, "fabric_type": prod["fabric_type"], "color": prod["color"],
            "weight_kg": w, "roll_number": rn, "status": "produced",
            "produced_at": ts, "received_at": None,
            "shipped_at": None, "shipment_id": None, "order_id": None,
        })
        created_codes.append(rc)
    batch_kg = round(sum(weights), 2)
    update_entry = {"at": ts, "from": prev, "to": new_total, "delta": delta,
                    "total_kg": batch_kg, "roll_codes": created_codes}
    is_full = new_total >= total
    set_fields = {"completed_rolls": new_total, "status": "completed" if is_full else "partial_complete",
                  "last_progress_at": ts, "item_code": item_code}
    if is_full:
        set_fields["completed_at"] = ts
    await db.productions.update_one({"id": prod_id},
        {"$set": set_fields, "$push": {"updates": update_entry}})
    await add_event("production_progress" if not is_full else "production_completed",
        f"{'Completed' if is_full else 'Progress'}: {delta} roll(s) {batch_kg}kg of "
        f"{prod['color']} {prod['fabric_type']} [{item_code}] ({new_total}/{total})",
        {"production_id": prod_id, "item_code": item_code, "delta": delta, "cumulative": new_total})
    fresh = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    return fresh


# =====================================================================
# Rolls + Warehouse Inbound (scan roll QR one-by-one)
# =====================================================================
@api_router.get("/rolls")
async def list_rolls(status: Optional[str] = None, item_code: Optional[str] = None,
                     production_id: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if status: q["status"] = status
    if item_code: q["item_code"] = item_code.upper()
    if production_id: q["production_id"] = production_id
    docs = await db.rolls.find(q, {"_id": 0}).sort("produced_at", -1).to_list(3000)
    return docs


@api_router.get("/rolls/{roll_code}")
async def get_roll(roll_code: str, _u: dict = Depends(get_current_user)):
    r = await db.rolls.find_one({"roll_code": roll_code.strip().upper()}, {"_id": 0})
    if not r: raise HTTPException(404, f"Unknown roll code: {roll_code}")
    return r


def _group_rolls(rolls: List[dict]) -> List[dict]:
    """Group a flat roll list by item_code with totals + nested rolls."""
    groups = {}
    for r in rolls:
        g = groups.setdefault(r["item_code"], {
            "item_code": r["item_code"], "fabric_type": r["fabric_type"],
            "color": r["color"], "roll_count": 0, "total_kg": 0.0, "rolls": [],
        })
        g["roll_count"] += 1
        g["total_kg"] = round(g["total_kg"] + float(r.get("weight_kg", 0)), 2)
        g["rolls"].append(r)
    return sorted(groups.values(), key=lambda x: x["item_code"])


@api_router.get("/warehouse/stock")
async def warehouse_stock(_u: dict = Depends(get_current_user)):
    """In-stock rolls grouped by item code (fabric+color)."""
    rolls = await db.rolls.find({"status": "in_stock"}, {"_id": 0}).sort("received_at", -1).to_list(3000)
    return _group_rolls(rolls)


@api_router.get("/warehouse/inbound")
async def warehouse_inbound(_u: dict = Depends(get_current_user)):
    """Produced rolls still awaiting warehouse scan-in, grouped by item code."""
    rolls = await db.rolls.find({"status": "produced"}, {"_id": 0}).sort("produced_at", -1).to_list(3000)
    return _group_rolls(rolls)


@api_router.post("/warehouse/scan-in")
async def scan_in_roll(payload: ScanInPayload, _u: dict = Depends(require_roles("warehouse"))):
    rc = payload.roll_code.strip().upper()
    roll = await db.rolls.find_one({"roll_code": rc}, {"_id": 0})
    if not roll:
        raise HTTPException(404, f"Unknown roll code: {rc}")
    if roll["status"] == "in_stock":
        return roll
    if roll["status"] == "shipped":
        raise HTTPException(400, f"Roll {rc} has already been shipped")
    ts = now_iso()
    await db.rolls.update_one({"roll_code": rc}, {"$set": {"status": "in_stock", "received_at": ts}})
    await add_event("warehouse_received_roll",
        f"Warehouse received roll {rc} — {roll['weight_kg']} kg of {roll['color']} {roll['fabric_type']}",
        {"roll_code": rc, "item_code": roll["item_code"], "weight_kg": roll["weight_kg"]})
    roll["status"] = "in_stock"; roll["received_at"] = ts
    return clean(roll)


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
    if not payload.customer.strip():
        raise HTTPException(400, "Customer name required")
    seen = set()
    validated = []  # (roll_doc, kg, unit_price)
    for li in payload.items:
        rc = li.roll_code.strip().upper()
        if rc in seen:
            raise HTTPException(400, f"Roll {rc} discan lebih dari sekali")
        seen.add(rc)
        roll = await db.rolls.find_one({"roll_code": rc}, {"_id": 0})
        if not roll:
            raise HTTPException(404, f"Roll {rc} tidak dikenal")
        if roll["status"] != "in_stock":
            raise HTTPException(400, f"Roll {rc} tidak tersedia (status: {roll['status']})")
        if li.kg > float(roll["weight_kg"]) + 1e-6:
            raise HTTPException(400, f"Roll {rc}: kg ({li.kg}) melebihi berat roll ({roll['weight_kg']} kg)")
        validated.append((roll, round(li.kg, 2), round(li.unit_price, 2)))

    oid = make_id()
    ts = now_iso()
    claimed = []  # (roll_code, kg, consumed)
    try:
        for roll, kg, price in validated:
            rc = roll["roll_code"]
            # Atomically deduct sold kg from remaining roll weight (partial sale allowed)
            res = await db.rolls.update_one(
                {"roll_code": rc, "status": "in_stock", "weight_kg": {"$gte": round(kg - 1e-6, 2)}},
                {"$inc": {"weight_kg": -kg}})
            if res.modified_count != 1:
                raise HTTPException(400, f"Roll {rc}: stok tidak cukup / tidak tersedia")
            after = await db.rolls.find_one({"roll_code": rc}, {"_id": 0, "weight_kg": 1})
            consumed = float(after["weight_kg"]) <= 0.001
            if consumed:
                await db.rolls.update_one({"roll_code": rc},
                    {"$set": {"weight_kg": 0, "status": "sold", "sold_at": ts}})
            claimed.append((rc, kg, consumed))
    except Exception:
        for rc, kg, consumed in claimed:
            restore = {"$inc": {"weight_kg": kg}}
            if consumed:
                restore["$set"] = {"status": "in_stock"}
                restore["$unset"] = {"sold_at": ""}
            await db.rolls.update_one({"roll_code": rc}, restore)
        raise

    items = []
    total = 0.0
    for roll, kg, price in validated:
        line_total = round(kg * price, 2)
        total += line_total
        items.append({
            "roll_code": roll["roll_code"], "item_code": roll["item_code"],
            "fabric_type": roll["fabric_type"], "color": roll["color"],
            "roll_weight_kg": float(roll["weight_kg"]), "kg": kg,
            "unit_price": price, "line_total": line_total, "shipped": False,
        })
    total = round(total, 2)
    count = await db.sales_orders.count_documents({})
    order_number = f"SO-{1000 + count + 1}"
    order = {
        "id": oid, "order_number": order_number, "customer": payload.customer,
        "items": items, "total": total, "amount_paid": 0.0,
        "payment_due_date": payload.payment_due_date, "status": "pending", "created_at": ts,
    }
    await db.sales_orders.insert_one(order.copy())
    await db.customers.update_one(
        {"name": payload.customer.strip()},
        {"$setOnInsert": {"id": make_id(), "name": payload.customer.strip(), "created_at": ts},
         "$set": {"last_order_at": ts}}, upsert=True)
    await add_event("sales_order_created",
        f"New sales order {order_number} from {payload.customer} — "
        f"{len(items)} roll · {round(sum(i['kg'] for i in items),2)} kg · Rp {total:,.0f}",
        {"order_id": oid})
    return normalize_sales_order(order)


# =====================================================================
# Price Database (recommended price per kg by fabric+color / item code)
# =====================================================================
@api_router.get("/prices")
async def list_prices(_u: dict = Depends(get_current_user)):
    """Merge in-stock item codes with saved prices so Sales sees every sellable item."""
    saved = {p["item_code"]: p for p in await db.prices.find({}, {"_id": 0}).to_list(1000)}
    rolls = await db.rolls.find({"status": "in_stock"}, {"_id": 0}).to_list(5000)
    groups = {}
    for r in rolls:
        g = groups.setdefault(r["item_code"], {"item_code": r["item_code"], "fabric_type": r["fabric_type"],
            "color": r["color"], "roll_count": 0, "total_kg": 0.0})
        g["roll_count"] += 1
        g["total_kg"] = round(g["total_kg"] + float(r.get("weight_kg", 0)), 2)
    # union of in-stock items + saved price items
    codes = set(groups) | set(saved)
    out = []
    for code in codes:
        g = groups.get(code)
        s = saved.get(code)
        out.append({
            "item_code": code,
            "fabric_type": (g or s)["fabric_type"],
            "color": (g or s)["color"],
            "roll_count": g["roll_count"] if g else 0,
            "total_kg": g["total_kg"] if g else 0.0,
            "price_per_kg": float(s["price_per_kg"]) if s else 0.0,
            "updated_at": s.get("updated_at") if s else None,
        })
    return sorted(out, key=lambda x: x["item_code"])


@api_router.put("/prices/{item_code}")
async def upsert_price(item_code: str, payload: PriceUpsert, _u: dict = Depends(require_roles("sales"))):
    code = item_code.strip().upper()
    dec = decode_item_code(code)
    sample = await db.rolls.find_one({"item_code": code}, {"_id": 0})
    fabric = (dec or {}).get("fabric_type") or (sample or {}).get("fabric_type") or ""
    color = (dec or {}).get("color") or (sample or {}).get("color") or ""
    ts = now_iso()
    await db.prices.update_one({"item_code": code},
        {"$set": {"price_per_kg": round(float(payload.price_per_kg), 2), "updated_at": ts,
                  "fabric_type": fabric, "color": color},
         "$setOnInsert": {"id": make_id(), "item_code": code}}, upsert=True)
    doc = await db.prices.find_one({"item_code": code}, {"_id": 0})
    return doc


# =====================================================================
# Customer Database (aggregated purchase history from sales orders)
# =====================================================================
@api_router.get("/customers")
async def list_customers(_u: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).date().isoformat()
    orders = await db.sales_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
    by_cust = {}
    for o in orders:
        o = normalize_sales_order(o)
        c = by_cust.setdefault(o["customer"], {
            "name": o["customer"], "orders_count": 0, "total_value": 0.0, "total_paid": 0.0,
            "outstanding": 0.0, "late_count": 0, "pending_ship": 0, "partial_ship": 0,
            "complete_ship": 0, "last_order_at": o.get("created_at"), "orders": [],
        })
        c["orders_count"] += 1
        c["total_value"] = round(c["total_value"] + float(o.get("total", 0)), 2)
        c["total_paid"] = round(c["total_paid"] + float(o.get("amount_paid", 0)), 2)
        outstanding = max(0.0, float(o.get("total", 0)) - float(o.get("amount_paid", 0)))
        c["outstanding"] = round(c["outstanding"] + outstanding, 2)
        is_late = outstanding > 0 and o.get("payment_due_date") and o["payment_due_date"] < today
        if is_late: c["late_count"] += 1
        c[{"pending": "pending_ship", "partial_send": "partial_ship", "complete": "complete_ship"}
          .get(o.get("shipment_status", "pending"), "pending_ship")] += 1
        c["orders"].append({
            "order_number": o["order_number"], "total": o.get("total", 0),
            "amount_paid": o.get("amount_paid", 0), "outstanding": outstanding,
            "payment_status": o.get("status"), "shipment_status": o.get("shipment_status"),
            "payment_due_date": o.get("payment_due_date"), "is_late": bool(is_late),
            "total_rolls": o.get("total_rolls", 0), "total_kg": o.get("total_kg", 0),
            "created_at": o.get("created_at"),
        })
    # include customers with no orders yet (from customers collection)
    for cdoc in await db.customers.find({}, {"_id": 0}).to_list(1000):
        by_cust.setdefault(cdoc["name"], {
            "name": cdoc["name"], "orders_count": 0, "total_value": 0.0, "total_paid": 0.0,
            "outstanding": 0.0, "late_count": 0, "pending_ship": 0, "partial_ship": 0,
            "complete_ship": 0, "last_order_at": cdoc.get("created_at"), "orders": [],
        })
    return sorted(by_cust.values(), key=lambda x: (x.get("last_order_at") or ""), reverse=True)


@api_router.get("/analytics/sales")
async def sales_analytics(_u: dict = Depends(get_current_user)):
    orders = await db.sales_orders.find({}, {"_id": 0}).to_list(3000)
    now = datetime.now(timezone.utc)
    # last 6 months buckets
    months = []
    for i in range(5, -1, -1):
        m = (now.replace(day=1) - timedelta(days=1))
        y, mm = now.year, now.month - i
        while mm <= 0:
            mm += 12; y -= 1
        months.append((y, mm))
    month_key = {f"{y}-{mm:02d}": {"month": datetime(y, mm, 1).strftime("%b %Y"), "kg": 0.0, "revenue": 0.0}
                 for (y, mm) in months}
    prod_kg, prod_rev, cust_val = {}, {}, {}
    total_kg = total_rev = total_out = 0.0
    for o in orders:
        o = normalize_sales_order(o)
        created = o.get("created_at", "")[:7]  # YYYY-MM
        if created in month_key:
            month_key[created]["kg"] = round(month_key[created]["kg"] + float(o.get("total_kg", 0)), 2)
            month_key[created]["revenue"] = round(month_key[created]["revenue"] + float(o.get("total", 0)), 2)
        total_kg += float(o.get("total_kg", 0))
        total_rev += float(o.get("total", 0))
        total_out += max(0.0, float(o.get("total", 0)) - float(o.get("amount_paid", 0)))
        cust_val[o["customer"]] = round(cust_val.get(o["customer"], 0) + float(o.get("total", 0)), 2)
        for it in o.get("items", []):
            code = it.get("item_code", "?")
            label = f"{it.get('color','')} {it.get('fabric_type','')} ({code})".strip()
            prod_kg[label] = round(prod_kg.get(label, 0) + float(it.get("kg", 0)), 2)
            prod_rev[label] = round(prod_rev.get(label, 0) + float(it.get("line_total", 0)), 2)
    top_customers = sorted([{"name": k, "value": v} for k, v in cust_val.items()], key=lambda x: x["value"], reverse=True)[:5]
    top_products = sorted([{"name": k, "kg": prod_kg[k], "revenue": prod_rev.get(k, 0)} for k in prod_kg],
                          key=lambda x: x["kg"], reverse=True)[:6]
    return {
        "monthly": [month_key[f"{y}-{mm:02d}"] for (y, mm) in months],
        "top_customers": top_customers,
        "top_products": top_products,
        "summary": {"orders": len(orders), "total_kg": round(total_kg, 2),
                    "revenue": round(total_rev, 2), "outstanding": round(total_out, 2)},
    }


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

    items = order.get("items", [])
    by_code = {it["roll_code"]: it for it in items}
    unshipped = [it for it in items if not it.get("shipped")]
    if not unshipped:
        raise HTTPException(400, "Semua roll pada order ini sudah dikirim")

    # Partial send: only ship the scanned roll_codes (validated against this PO).
    if payload.roll_codes:
        selected = []
        for c in payload.roll_codes:
            code = c.strip().upper()
            it = by_code.get(code)
            if not it:
                raise HTTPException(400, f"Roll {code} bukan bagian dari PO {order['order_number']}")
            if it.get("shipped"):
                raise HTTPException(400, f"Roll {code} sudah dikirim")
            selected.append(it)
        if not selected:
            raise HTTPException(400, "Tidak ada roll dipilih untuk dikirim")
    else:
        selected = unshipped

    groups = {}
    for it in selected:
        kg = float(it.get("kg", 0))
        g = groups.setdefault(it["item_code"], {
            "item_code": it["item_code"], "fabric_type": it["fabric_type"],
            "color": it["color"], "quantity_rolls": 0, "total_kg": 0.0, "rolls": [],
        })
        g["quantity_rolls"] += 1
        g["total_kg"] = round(g["total_kg"] + kg, 2)
        g["rolls"].append({"roll_code": it["roll_code"], "weight_kg": round(kg, 2)})
    shipment_lines = list(groups.values())

    batch_number = await db.shipments.count_documents({"order_id": payload.order_id}) + 1
    surat_jalan_no = f"SJ-{order['order_number']}-{batch_number:02d}"
    total_kg = round(sum(l["total_kg"] for l in shipment_lines), 2)
    ts = now_iso()
    shipment = {
        "id": make_id(), "order_id": payload.order_id, "order_number": order["order_number"],
        "customer": order["customer"], "batch_number": batch_number,
        "surat_jalan_no": surat_jalan_no, "items": shipment_lines,
        "total_kg": total_kg, "created_at": ts,
    }
    await db.shipments.insert_one(shipment.copy())

    codes = [it["roll_code"] for it in selected]
    for rc in codes:
        await db.rolls.update_one({"roll_code": rc, "status": {"$ne": "in_stock"}},
            {"$set": {"status": "shipped", "shipped_at": ts, "shipment_id": shipment["id"]}})
    await db.sales_orders.update_one({"id": payload.order_id},
        {"$set": {"items.$[el].shipped": True}},
        array_filters=[{"el.roll_code": {"$in": codes}}])

    await add_event("shipment_created",
        f"Shipment {surat_jalan_no} to {order['customer']} "
        f"({len(selected)} rolls · {total_kg} kg)",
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
    rolls_produced = await db.rolls.count_documents({"produced_at": {"$gte": today_start}})
    pending_stock = await db.rolls.count_documents({"status": "produced"})
    active_production = await db.productions.count_documents({"status": {"$in": ["active", "partial_complete"]}})
    in_stock_count = await db.rolls.count_documents({"status": "in_stock"})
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
        for coll in ("productions", "stock", "rolls", "sales_orders", "prices", "customers",
                     "transactions", "factory_events", "purchase_orders", "shipments"):
            await db[coll].delete_many({})

    base_time = datetime.now(timezone.utc) - timedelta(hours=6)
    today = datetime.now(timezone.utc).date()

    def wkg(n: int) -> float:
        return round(22.0 + (n % 7) * 1.35, 2)

    async def make_rolls(production_id, item_code, fabric, color, count,
                         produced_dt, status, received_dt=None, start_n=1):
        for k in range(count):
            rn = start_n + k
            rc = make_roll_code(item_code, produced_dt + timedelta(seconds=rn), rn)
            await db.rolls.insert_one({
                "id": make_id(), "roll_code": rc, "production_id": production_id,
                "item_code": item_code, "fabric_type": fabric, "color": color,
                "weight_kg": wkg(rn + count), "roll_number": rn, "status": status,
                "produced_at": (produced_dt + timedelta(seconds=rn)).isoformat(),
                "received_at": received_dt.isoformat() if received_dt else None,
                "shipped_at": None, "shipment_id": None, "order_id": None,
            })

    # ---- Productions (active / partial / completed) with per-roll stock ----
    # (fabric, color, qty, yarn, status, produced_count, received_count)
    prods = [
        ("Polyester", "NEVY",         120, "Sunson",   "active",           0,  0),
        ("Cotton",    "PUTIH 138",     80, "DMC",      "partial_complete", 10, 0),
        ("Rayon",     "HIJAU MINT",    65, "SuperBTX", "partial_complete", 20, 12),
        ("Linen",     "DARK GREY",     50, "Unico",    "completed",        50, 48),
        ("Denim",     "BIRU PERSIB",   30, "Jawa",     "completed",        30, 0),
        ("Cotton",    "NEVY",          40, "Sunson",   "completed",        40, 40),
    ]
    for i, (f, col, qty, line, st, made, recv) in enumerate(prods):
        t1 = (base_time + timedelta(minutes=15 * i))
        t2 = (base_time + timedelta(hours=2, minutes=10 * i))
        pid = make_id()
        code = make_item_code(f, col)
        updates = []
        if made > 0:
            updates = [{"at": t1.isoformat(), "from": 0, "to": made, "delta": made,
                        "total_kg": round(sum(wkg(n + made) for n in range(1, made + 1)), 2)}]
        await db.productions.insert_one({
            "id": pid, "fabric_type": f, "color": col, "quantity_rolls": qty,
            "completed_rolls": made, "operator": line, "item_code": code,
            "status": st, "created_at": t1.isoformat(),
            "completed_at": t2.isoformat() if st == "completed" else None,
            "last_progress_at": t1.isoformat() if made else None, "updates": updates,
        })
        if recv > 0:
            await make_rolls(pid, code, f, col, recv, t1, "in_stock", received_dt=t2, start_n=1)
        if made - recv > 0:
            await make_rolls(pid, code, f, col, made - recv, t1, "produced", start_n=recv + 1)
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "production_started",
            "message": f"Production started: {qty} rolls of {col} {f} [{code}]",
            "meta": {"production_id": pid, "item_code": code}, "created_at": t1.isoformat(),
        })

    # ---- Standalone in-stock rolls (no production trace) ----
    in_stocks = [("Cotton", "PUTIH 138", 60), ("Silk", "MAROON", 20),
                 ("Polyester", "NEVY", 80), ("Cotton", "NEVY", 30)]
    for i, (f, c, q) in enumerate(in_stocks):
        t = (base_time + timedelta(hours=1, minutes=20 * i))
        await make_rolls(None, make_item_code(f, c), f, c, q, t, "in_stock", received_dt=t, start_n=1)

    # ---- Seed recommended prices per kg (by item code) ----
    seed_prices = [
        ("Cotton", "PUTIH 138", 65000.0), ("Cotton", "NEVY", 68000.0),
        ("Polyester", "NEVY", 55000.0), ("Silk", "MAROON", 120000.0),
        ("Rayon", "HIJAU MINT", 72000.0), ("Linen", "DARK GREY", 90000.0),
    ]
    for f, c, p in seed_prices:
        await db.prices.insert_one({
            "id": make_id(), "item_code": make_item_code(f, c), "fabric_type": f, "color": c,
            "price_per_kg": p, "updated_at": (base_time + timedelta(hours=1)).isoformat()})

    # ---- Helper: claim N in-stock rolls into an order (full roll sold => consumed) ----
    async def claim_rolls(item_code, n, t):
        avail = await db.rolls.find({"item_code": item_code, "status": "in_stock"},
                                    {"_id": 0}).sort("received_at", 1).to_list(3000)
        chosen = avail[:n]
        out = []
        for r in chosen:
            # sell the whole roll weight -> weight 0, status sold
            await db.rolls.update_one({"roll_code": r["roll_code"]},
                {"$set": {"weight_kg": 0, "status": "sold", "sold_at": t}})
            out.append(r)  # r still holds original weight for the order item
        return out

    # ---- Helper: ship selected order items (by roll_code); default = all ----
    async def seed_ship_order(order_id, order_no, cust, t, codes=None):
        order = await db.sales_orders.find_one({"id": order_id}, {"_id": 0})
        items = [it for it in order.get("items", []) if not it.get("shipped")]
        if codes is not None:
            items = [it for it in items if it["roll_code"] in codes]
        if not items: return
        sid = make_id()
        groups = {}
        for it in items:
            kg = float(it.get("kg", 0))
            g = groups.setdefault(it["item_code"], {"item_code": it["item_code"], "fabric_type": it["fabric_type"],
                "color": it["color"], "quantity_rolls": 0, "total_kg": 0.0, "rolls": []})
            g["quantity_rolls"] += 1
            g["total_kg"] = round(g["total_kg"] + kg, 2)
            g["rolls"].append({"roll_code": it["roll_code"], "weight_kg": round(kg, 2)})
        lines = list(groups.values())
        batch = await db.shipments.count_documents({"order_id": order_id}) + 1
        await db.shipments.insert_one({
            "id": sid, "order_id": order_id, "order_number": order_no, "customer": cust,
            "batch_number": batch, "surat_jalan_no": f"SJ-{order_no}-{batch:02d}", "items": lines,
            "total_kg": round(sum(l["total_kg"] for l in lines), 2), "created_at": t})
        ship_codes = [it["roll_code"] for it in items]
        for rc in ship_codes:
            await db.rolls.update_one({"roll_code": rc, "status": {"$ne": "in_stock"}},
                {"$set": {"status": "shipped", "shipped_at": t, "shipment_id": sid}})
        await db.sales_orders.update_one({"id": order_id},
            {"$set": {"items.$[el].shipped": True}}, array_filters=[{"el.roll_code": {"$in": ship_codes}}])

    # ---- Sales orders (roll-scan, priced per kg) ----
    # (customer, [(item_code, roll_count, price_per_kg)], days_due, paid_ratio, ship_mode)
    # ship_mode: "full" | "partial" | None
    sales = [
        ("PT Bumi Tekstil", [("COT-IVO", 8, 65000.0), ("COT-NVY", 5, 65000.0)],  7,  1.0, "full"),
        ("CV Sandang Jaya", [("POL-NVY", 10, 55000.0)],                            3,  0.4, "partial"),
        ("Toko Kain Sari",  [("SLK-BRG", 4, 120000.0)],                           -2,  0.0, None),
        ("PT Mode Indah",   [("RAY-EMR", 5, 72000.0), ("LIN-CHC", 6, 90000.0)],  14,  0.0, None),
    ]
    for i, (cust, specs, days, paid_ratio, ship_mode) in enumerate(sales):
        t = (base_time + timedelta(hours=4, minutes=15 * i)).isoformat()
        order_no = f"SO-{1001 + i}"; oid = make_id()
        items, total = [], 0.0
        for code, cnt, price in specs:
            rolls = await claim_rolls(code, cnt, t)
            for r in rolls:
                kg = float(r["weight_kg"])
                line_total = round(kg * price, 2)
                total += line_total
                items.append({"roll_code": r["roll_code"], "item_code": code,
                              "fabric_type": r["fabric_type"], "color": r["color"],
                              "roll_weight_kg": kg, "kg": kg, "unit_price": price,
                              "line_total": line_total, "shipped": False})
        total = round(total, 2)
        amount_paid = round(total * paid_ratio, 2)
        due = (today + timedelta(days=days)).isoformat()
        await db.sales_orders.insert_one({
            "id": oid, "order_number": order_no, "customer": cust, "items": items,
            "total": total, "amount_paid": amount_paid, "payment_due_date": due,
            "status": derive_status(amount_paid, total), "created_at": t})
        await db.customers.update_one({"name": cust},
            {"$setOnInsert": {"id": make_id(), "name": cust, "created_at": t},
             "$set": {"last_order_at": t}}, upsert=True)
        if amount_paid > 0:
            await db.transactions.insert_one({
                "id": make_id(), "ref": order_no, "description": f"Payment received from {cust}",
                "type": "revenue", "amount": amount_paid, "created_at": t})
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "sales_order_created",
            "message": f"New sales order {order_no} from {cust} — {len(items)} roll · Rp {total:,.0f}",
            "meta": {"order_id": oid}, "created_at": t})
        if ship_mode == "full":
            await seed_ship_order(oid, order_no, cust, t)
        elif ship_mode == "partial":
            half = [it["roll_code"] for it in items[:max(1, len(items) // 3)]]
            await seed_ship_order(oid, order_no, cust, t, codes=half)

    # ---- Purchase orders ----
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
            "id": pid, "po_number": po_no, "supplier": sup, "item_description": item,
            "quantity": qty, "unit": unit, "unit_price": price, "total": total,
            "amount_paid": paid, "payment_due_date": due,
            "status": derive_status(paid, total), "created_at": t})
        if paid > 0:
            await db.transactions.insert_one({
                "id": make_id(), "ref": po_no, "description": f"Payment to supplier {sup}",
                "type": "expense", "amount": paid, "created_at": t})
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "purchase_order_created",
            "message": f"PO {po_no} raised to {sup} — Rp {total:,.0f}",
            "meta": {"po_id": pid}, "created_at": t})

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

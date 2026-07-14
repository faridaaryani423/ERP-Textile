"""Shared foundation: config, DB, item-code catalog, helpers, auth, realtime broadcaster."""
import os
import uuid
import json
import asyncio
import bcrypt
import jwt
from pathlib import Path
from typing import List, Optional, Literal
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
from fastapi import HTTPException, Depends, Request
from motor.motor_asyncio import AsyncIOMotorClient

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

JWT_ALGORITHM = "HS256"
JWT_TTL_HOURS = 24

ALL_ROLES = ["owner", "production", "warehouse", "purchasing", "sales", "accounting"]
RoleType = Literal["owner", "production", "warehouse", "purchasing", "sales", "accounting"]


# =====================================================================
# Item Code Catalog
# =====================================================================
FABRIC_CODES = {
    "240": "240", "280": "280", "RIB": "RIB",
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

# Yarn type -> 3-letter code (part of the item code)
YARN_CODES = {
    "DMC": "DMC", "SUNSON": "SUN", "DMC Hitam": "DMH", "Pull PE": "PPE", "Rib Warna": "RIB",
}
YARN_BY_CODE = {v: k for k, v in YARN_CODES.items()}

# Grammage -> allowed yarn types (business rule)
GRAMMAGE_YARNS = {
    "240": ["DMC", "SUNSON", "DMC Hitam"],
    "280": ["Pull PE"],
    "RIB": ["Rib Warna"],
}
# Yarns for which the machine (mesin) selection is disabled
YARN_NO_MESIN = {"DMC Hitam", "Pull PE", "Rib Warna"}
MESIN_OPTIONS = ["34", "36"]


def make_kain_code(gramasi: str, yarn: str, mesin: str = None) -> str:
    """Kain (raw fabric) code: GRAMASI-YARN[-MESIN] (no color)."""
    g = (gramasi or "").strip(); y = (yarn or "").strip(); m = (mesin or "").strip()
    gc = FABRIC_CODES.get(g, g[:3].upper())
    yc = YARN_CODES.get(y, y[:3].upper())
    return f"{gc}-{yc}-{m}" if m else f"{gc}-{yc}"


def make_item_code(gramasi: str, yarn: str, color: str) -> str:
    g = (gramasi or "").strip()
    y = (yarn or "").strip()
    c = (color or "").strip()
    if len(g) < 3:
        raise HTTPException(status_code=400, detail="gramasi must be at least 3 characters")
    if len(c) < 3:
        raise HTTPException(status_code=400, detail="color must be at least 3 characters")
    gc = FABRIC_CODES.get(g, g[:3].upper())
    yc = YARN_CODES.get(y, y[:3].upper()) if y else ""
    cc = COLOR_CODES.get(c, c.replace(" ", "")[:3].upper())
    return f"{gc}-{yc}-{cc}" if yc else f"{gc}-{cc}"


def decode_item_code(code: str) -> Optional[dict]:
    if not code or "-" not in code:
        return None
    parts = code.upper().split("-")
    if len(parts) == 3:
        g = FABRIC_BY_CODE.get(parts[0])
        y = YARN_BY_CODE.get(parts[1])
        if parts[2] in COLOR_BY_CODE:
            c = COLOR_BY_CODE.get(parts[2])
            if g and c:
                return {"item_code": code.upper(), "fabric_type": g, "yarn": y, "color": c, "kind": "celupan"}
        if g and y:
            return {"item_code": code.upper(), "fabric_type": g, "yarn": y, "mesin": parts[2], "kind": "kain"}
        return None
    if len(parts) == 2:
        g = FABRIC_BY_CODE.get(parts[0])
        y = YARN_BY_CODE.get(parts[1])
        if g and y:
            return {"item_code": code.upper(), "fabric_type": g, "yarn": y, "kind": "kain"}
        c = COLOR_BY_CODE.get(parts[1])
        if g and c:
            return {"item_code": code.upper(), "fabric_type": g, "color": c}
        return None
    return None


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


# =====================================================================
# Realtime broadcaster (Server-Sent Events)
# =====================================================================
_subscribers: "set[asyncio.Queue]" = set()

def subscribe() -> "asyncio.Queue":
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.add(q)
    return q

def unsubscribe(q: "asyncio.Queue") -> None:
    _subscribers.discard(q)

async def publish_event(event: dict) -> None:
    for q in list(_subscribers):
        try:
            q.put_nowait(event)
        except Exception:
            pass


async def add_event(kind: str, message: str, meta: Optional[dict] = None):
    event = {"id": make_id(), "kind": kind, "message": message, "meta": meta or {}, "created_at": now_iso()}
    await db.factory_events.insert_one(event.copy())
    await publish_event({"id": event["id"], "kind": kind, "message": message,
                         "meta": meta or {}, "created_at": event["created_at"]})
    return clean(event)


# =====================================================================
# Auth dependencies
# =====================================================================
async def _load_user_from_payload(payload: dict) -> dict:
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if "roles" not in user:
        user["roles"] = [user.get("role", "owner")] if user.get("role") else []
    return user


async def user_from_token(token: str) -> dict:
    """Decode a raw JWT string and load the user (used by SSE query-param auth)."""
    try:
        payload = jwt.decode(token, jwt_secret(), algorithms=[JWT_ALGORITHM])
        return await _load_user_from_payload(payload)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def get_current_user(request: Request) -> dict:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await user_from_token(auth_header[7:])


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
# Sales-order domain helpers
# =====================================================================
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

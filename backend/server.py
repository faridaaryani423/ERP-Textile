import os
import logging

from fastapi import FastAPI, APIRouter, Depends
from starlette.middleware.cors import CORSMiddleware

from core import (db, make_id, now_iso, make_item_code, hash_password, verify_password,
                  get_current_user)
from routers import (auth, users, items, production, warehouse, sales, purchasing,
                     accounting, realtime, seed, vendors)

app = FastAPI(title="Textile ERP API")
api_router = APIRouter(prefix="/api")

# Domain routers (all mounted under /api)
for module in (auth, users, items, production, warehouse, sales, purchasing,
               accounting, realtime, seed, vendors):
    api_router.include_router(module.router)


@api_router.get("/")
async def root():
    return {"service": "Textile ERP API", "status": "ok"}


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
    async for p in db.productions.find({"item_code": {"$exists": False}}, {"_id": 1, "fabric_type": 1, "color": 1, "operator": 1}):
        code = make_item_code(p.get("fabric_type", "280"), p.get("operator", "Sunson"), p.get("color", "HITAM 516"))
        await db.productions.update_one({"_id": p["_id"]}, {"$set": {"item_code": code}})
    async for s in db.stock.find({"item_code": {"$exists": False}}, {"_id": 1, "fabric_type": 1, "color": 1, "operator": 1}):
        code = make_item_code(s.get("fabric_type", "280"), s.get("operator", "Sunson"), s.get("color", "HITAM 516"))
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
    from core import client
    client.close()

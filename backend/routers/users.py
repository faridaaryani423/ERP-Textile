from fastapi import APIRouter, Depends, HTTPException
from typing import List

from core import db, make_id, now_iso, hash_password, public_user, require_owner
from models import UserCreate, UserUpdate, UserPublic

router = APIRouter()


@router.get("/users")
async def list_users(_owner: dict = Depends(require_owner)):
    docs = await db.users.find({}, {"_id": 0, "password_hash": 0}).sort("created_at", 1).to_list(500)
    for d in docs:
        if "roles" not in d:
            d["roles"] = [d.get("role", "owner")] if d.get("role") else []
        d.pop("role", None)
    return docs


@router.post("/users", response_model=UserPublic)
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


@router.patch("/users/{user_id}", response_model=UserPublic)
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


@router.delete("/users/{user_id}")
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

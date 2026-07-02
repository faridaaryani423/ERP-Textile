from fastapi import APIRouter, Depends, HTTPException

from core import db, verify_password, create_access_token, public_user, get_current_user
from models import LoginPayload

router = APIRouter()


@router.post("/auth/login")
async def login(payload: LoginPayload):
    email = payload.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    roles = user.get("roles") or [user.get("role", "owner")]
    token = create_access_token(user["id"], user["email"], roles)
    return {"access_token": token, "token_type": "bearer", "user": public_user(dict(user))}


@router.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@router.post("/auth/logout")
async def logout(user: dict = Depends(get_current_user)):
    return {"ok": True}

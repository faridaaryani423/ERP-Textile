from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from datetime import datetime, timezone

from core import (db, make_id, now_iso, make_item_code, make_roll_code, add_event,
                  clean, get_current_user, require_roles)
from models import ProductionCreate, ProductionProgress

router = APIRouter()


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


@router.get("/productions")
async def list_productions(status: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if status: q["status"] = status
    docs = await db.productions.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        d.setdefault("item_code", make_item_code(d.get("fabric_type", "280"), d.get("operator", "Sunson"), d.get("color", "HITAM 516")))
        await attach_received(d)
    return docs


@router.post("/productions")
async def create_production(payload: ProductionCreate, _u: dict = Depends(require_roles("production"))):
    item_code = make_item_code(payload.fabric_type, payload.operator, payload.color)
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


@router.patch("/productions/{prod_id}/complete")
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


@router.patch("/productions/{prod_id}/progress")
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
    item_code = prod.get("item_code") or make_item_code(prod["fabric_type"], prod.get("operator", "Sunson"), prod["color"])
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

from fastapi import APIRouter, Depends, HTTPException
from typing import Optional
from datetime import datetime, timezone

from core import (db, make_id, now_iso, make_item_code, make_kain_code, make_roll_code,
                  add_event, clean, GRAMMAGE_YARNS, YARN_NO_MESIN, MESIN_OPTIONS,
                  get_current_user, require_roles)
from models import ProductionCreate, CelupanCreate, ProductionProgress

router = APIRouter()


def _validate_yarn_mesin(gramasi, yarn, mesin):
    allowed = GRAMMAGE_YARNS.get(gramasi)
    if allowed is None:
        raise HTTPException(400, f"Gramasi tidak valid: {gramasi}")
    if yarn not in allowed:
        raise HTTPException(400, f"Jenis benang '{yarn}' tidak diperbolehkan untuk gramasi {gramasi}")
    if yarn in YARN_NO_MESIN:
        return None  # mesin disabled -> ignored
    if mesin and mesin not in MESIN_OPTIONS:
        raise HTTPException(400, f"Mesin tidak valid: {mesin}")
    return mesin


async def attach_received(prod: dict) -> dict:
    if not prod:
        return prod
    rolls = await db.rolls.find({"production_id": prod["id"]}, {"_id": 0}).to_list(2000)
    received = [r for r in rolls if r.get("status") in ("in_stock", "reserved", "shipped", "sold")]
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
async def list_productions(type: str = "kain", status: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {"production_type": type}
    if status: q["status"] = status
    docs = await db.productions.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    for d in docs:
        d.setdefault("item_code", make_kain_code(d.get("fabric_type", "240"), d.get("operator", "DMC"), d.get("mesin")))
        await attach_received(d)
    return docs


@router.post("/productions")
async def create_production(payload: ProductionCreate, _u: dict = Depends(require_roles("production"))):
    """Produksi Kain — raw fabric, no color."""
    mesin = _validate_yarn_mesin(payload.fabric_type, payload.operator, payload.mesin)
    item_code = make_kain_code(payload.fabric_type, payload.operator, mesin)
    item = {
        "id": make_id(), "production_type": "kain", "item_code": item_code,
        "fabric_type": payload.fabric_type, "operator": payload.operator, "mesin": mesin,
        "color": None, "quantity_rolls": int(payload.quantity_rolls), "completed_rolls": 0,
        "status": "active", "created_at": now_iso(), "completed_at": None, "updates": [],
    }
    await db.productions.insert_one(item.copy())
    await add_event("production_started",
        f"Produksi Kain: {item['quantity_rolls']} roll {payload.operator} {payload.fabric_type}gsm"
        + (f" mesin {mesin}" if mesin else "") + f" [{item_code}]",
        {"production_id": item["id"], "item_code": item_code})
    return clean(item)


@router.post("/celupan")
async def create_celupan(payload: CelupanCreate, _u: dict = Depends(require_roles("production"))):
    """Produksi Celupan — locks matching kain stock rolls (by gramasi+yarn) and
    registers a dyeing work order under the chosen vendor in Purchasing."""
    _validate_yarn_mesin(payload.fabric_type, payload.operator, None)
    tokens = [t.strip() for t in (payload.job_type or "").replace("+", ",").split(",") if t.strip()]
    if not tokens or any(t not in ("Celupan", "Garukan") for t in tokens):
        raise HTTPException(400, "Jenis pekerjaan harus Celupan dan/atau Garukan")
    job_type = " + ".join(dict.fromkeys(tokens))  # dedupe, keep order
    kain_code_prefix = make_kain_code(payload.fabric_type, payload.operator)  # GRAM-YARN
    n = int(payload.quantity_rolls)
    # Match available in-stock kain rolls by gramasi+yarn (item_code starts with GRAM-YARN)
    avail = await db.rolls.find(
        {"type": "kain", "status": "in_stock",
         "item_code": {"$regex": f"^{kain_code_prefix}"}},
        {"_id": 0}).sort("received_at", 1).to_list(5000)
    if len(avail) < n:
        raise HTTPException(400,
            f"Stok kain {kain_code_prefix} tidak cukup / terkunci. Tersedia {len(avail)}, dibutuhkan {n}")
    chosen = avail[:n]
    oid = make_id()
    ts = now_iso()
    item_code = make_item_code(payload.fabric_type, payload.operator, payload.color)
    reserved_codes = [r["roll_code"] for r in chosen]
    # Lock the kain rolls (qty stays; reduced only at warehouse scan-out).
    # Filter on status:in_stock so concurrent celupan/sales can't double-reserve.
    res = await db.rolls.update_many(
        {"roll_code": {"$in": reserved_codes}, "status": "in_stock"},
        {"$set": {"status": "reserved", "reserved_for_type": "celupan",
                  "reserved_for_id": oid, "reserved_at": ts}})
    if res.modified_count != n:
        # A concurrent process grabbed some of these rolls — release and retry.
        await db.rolls.update_many({"reserved_for_id": oid, "status": "reserved"},
            {"$set": {"status": "in_stock"},
             "$unset": {"reserved_for_type": "", "reserved_for_id": "", "reserved_at": ""}})
        raise HTTPException(409, "Stok kain sedang dipakai proses lain, silakan coba lagi")
    celupan = {
        "id": oid, "production_type": "celupan", "item_code": item_code,
        "fabric_type": payload.fabric_type, "operator": payload.operator, "color": payload.color,
        "job_type": job_type, "vendor": payload.vendor.strip(),
        "source_kain_code": kain_code_prefix, "source_roll_codes": reserved_codes,
        "quantity_rolls": n, "completed_rolls": 0, "status": "active",
        "created_at": ts, "completed_at": None, "updates": [],
    }
    await db.productions.insert_one(celupan.copy())
    # Register dyeing work order in Purchasing (kg accrues as rolls complete)
    count = await db.dye_jobs.count_documents({})
    job_no = f"DJ-{3000 + count + 1}"
    await db.dye_jobs.insert_one({
        "id": make_id(), "job_number": job_no, "celupan_id": oid, "vendor": payload.vendor.strip(),
        "job_type": job_type, "item_code": item_code, "color": payload.color,
        "fabric_type": payload.fabric_type, "operator": payload.operator,
        "quantity_rolls": n, "total_kg": 0.0, "price_per_kg": 0.0, "total": 0.0,
        "amount_paid": 0.0, "status": "pending", "created_at": ts, "payment_due_date": None,
    })
    await db.vendors.update_one({"name": payload.vendor.strip()},
        {"$setOnInsert": {"id": make_id(), "name": payload.vendor.strip(),
                          "address": "", "contact_pic": "", "created_at": ts},
         "$set": {"last_order_at": ts}}, upsert=True)
    await add_event("celupan_started",
        f"Produksi Celupan: {n} roll {payload.color} {payload.operator} {payload.fabric_type}gsm "
        f"→ {job_type} @ {payload.vendor} [{item_code}] · {n} roll kain dikunci",
        {"celupan_id": oid, "item_code": item_code, "vendor": payload.vendor})
    return clean(celupan)


@router.patch("/productions/{prod_id}/progress")
async def update_progress(prod_id: str, payload: ProductionProgress, _u: dict = Depends(require_roles("production"))):
    """Record NEW completed rolls (one weight per roll) for kain OR celupan."""
    prod = await db.productions.find_one({"id": prod_id}, {"_id": 0})
    if not prod: raise HTTPException(404, "Production not found")
    if prod.get("status") == "completed":
        raise HTTPException(400, "Produksi sudah selesai")
    total = int(prod["quantity_rolls"])
    prev = int(prod.get("completed_rolls", 0))
    weights = [round(float(w), 2) for w in payload.weights]
    if any(w <= 0 for w in weights):
        raise HTTPException(400, "Berat tiap roll harus lebih dari 0")
    delta = len(weights)
    new_total = prev + delta
    if new_total > total:
        raise HTTPException(400, f"Tidak bisa menambah {delta} roll; sisa {total - prev} dari {total}")
    now_dt = datetime.now(timezone.utc)
    ts = now_dt.isoformat()
    is_celupan = prod.get("production_type") == "celupan"
    item_code = prod.get("item_code")
    created_codes = []
    for i, w in enumerate(weights):
        rn = prev + 1 + i
        rc = make_roll_code(item_code, now_dt, rn)
        await db.rolls.insert_one({
            "id": make_id(), "roll_code": rc, "production_id": prod_id,
            "type": "celupan" if is_celupan else "kain", "item_code": item_code,
            "fabric_type": prod["fabric_type"], "operator": prod.get("operator"),
            "mesin": prod.get("mesin"), "color": prod.get("color"),
            "weight_kg": w, "roll_number": rn, "status": "produced",
            "produced_at": ts, "received_at": None, "shipped_at": None,
            "shipment_id": None, "order_id": None,
        })
        created_codes.append(rc)
    batch_kg = round(sum(weights), 2)
    is_full = new_total >= total
    set_fields = {"completed_rolls": new_total,
                  "status": "completed" if is_full else "partial_complete",
                  "last_progress_at": ts, "item_code": item_code}
    if is_full: set_fields["completed_at"] = ts
    await db.productions.update_one({"id": prod_id},
        {"$set": set_fields, "$push": {"updates": {"at": ts, "from": prev, "to": new_total,
                                                    "delta": delta, "total_kg": batch_kg,
                                                    "roll_codes": created_codes}}})
    # Keep the linked dye job kg in sync for celupan
    if is_celupan:
        total_kg = round(sum(float(r.get("weight_kg", 0)) for r in
                             await db.rolls.find({"production_id": prod_id}, {"_id": 0, "weight_kg": 1}).to_list(5000)), 2)
        job = await db.dye_jobs.find_one({"celupan_id": prod_id}, {"_id": 0})
        if job:
            new_job_total = round(total_kg * float(job.get("price_per_kg", 0)), 2)
            status = "paid" if job.get("amount_paid", 0) >= new_job_total and new_job_total > 0 else \
                     ("partial" if job.get("amount_paid", 0) > 0 else "pending")
            await db.dye_jobs.update_one({"celupan_id": prod_id},
                {"$set": {"total_kg": total_kg, "total": new_job_total, "status": status}})
    label = "Celupan" if is_celupan else "Kain"
    await add_event("production_progress" if not is_full else "production_completed",
        f"{label} {'selesai' if is_full else 'progress'}: {delta} roll {batch_kg}kg [{item_code}] ({new_total}/{total})",
        {"production_id": prod_id, "item_code": item_code, "delta": delta})
    return await db.productions.find_one({"id": prod_id}, {"_id": 0})

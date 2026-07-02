from fastapi import APIRouter, Depends, HTTPException
from typing import Optional, List

from core import db, make_id, now_iso, add_event, clean, get_current_user, require_roles
from models import ScanInPayload, ShipmentCreate

router = APIRouter()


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


@router.get("/rolls")
async def list_rolls(status: Optional[str] = None, item_code: Optional[str] = None,
                     production_id: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if status: q["status"] = status
    if item_code: q["item_code"] = item_code.upper()
    if production_id: q["production_id"] = production_id
    docs = await db.rolls.find(q, {"_id": 0}).sort("produced_at", -1).to_list(3000)
    return docs


@router.get("/rolls/{roll_code}")
async def get_roll(roll_code: str, _u: dict = Depends(get_current_user)):
    r = await db.rolls.find_one({"roll_code": roll_code.strip().upper()}, {"_id": 0})
    if not r: raise HTTPException(404, f"Unknown roll code: {roll_code}")
    return r


@router.get("/warehouse/stock")
async def warehouse_stock(_u: dict = Depends(get_current_user)):
    """In-stock rolls grouped by item code (fabric+color)."""
    rolls = await db.rolls.find({"status": "in_stock"}, {"_id": 0}).sort("received_at", -1).to_list(3000)
    return _group_rolls(rolls)


@router.get("/warehouse/inbound")
async def warehouse_inbound(_u: dict = Depends(get_current_user)):
    """Produced rolls still awaiting warehouse scan-in, grouped by item code."""
    rolls = await db.rolls.find({"status": "produced"}, {"_id": 0}).sort("produced_at", -1).to_list(3000)
    return _group_rolls(rolls)


@router.post("/warehouse/scan-in")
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


# ---- Shipments / Surat Jalan ----
@router.get("/shipments")
async def list_shipments(order_id: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if order_id: q["order_id"] = order_id
    docs = await db.shipments.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@router.post("/shipments")
async def create_shipment(payload: ShipmentCreate, _u: dict = Depends(require_roles("warehouse"))):
    order = await db.sales_orders.find_one({"id": payload.order_id}, {"_id": 0})
    if not order: raise HTTPException(404, "Sales order not found")

    items = order.get("items", [])
    by_code = {it["roll_code"]: it for it in items}
    unshipped = [it for it in items if not it.get("shipped")]
    if not unshipped:
        raise HTTPException(400, "Semua roll pada order ini sudah dikirim")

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

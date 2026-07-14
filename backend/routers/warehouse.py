from fastapi import APIRouter, Depends, HTTPException
from typing import Optional, List

from core import db, make_id, now_iso, add_event, clean, get_current_user, require_roles
from models import ScanInPayload, ShipmentCreate

router = APIRouter()


def _group_rolls(rolls: List[dict]) -> List[dict]:
    groups = {}
    for r in rolls:
        g = groups.setdefault(r["item_code"], {
            "item_code": r["item_code"], "fabric_type": r["fabric_type"],
            "color": r.get("color"), "operator": r.get("operator"), "mesin": r.get("mesin"),
            "roll_count": 0, "total_kg": 0.0, "reserved_count": 0, "rolls": [],
        })
        g["roll_count"] += 1
        g["total_kg"] = round(g["total_kg"] + float(r.get("weight_kg", 0)), 2)
        if r.get("status") == "reserved":
            g["reserved_count"] += 1
        g["rolls"].append(r)
    return sorted(groups.values(), key=lambda x: x["item_code"])


@router.get("/rolls")
async def list_rolls(status: Optional[str] = None, item_code: Optional[str] = None,
                     type: Optional[str] = None, production_id: Optional[str] = None,
                     _u: dict = Depends(get_current_user)):
    q = {}
    if status: q["status"] = status
    if item_code: q["item_code"] = item_code.upper()
    if type: q["type"] = type
    if production_id: q["production_id"] = production_id
    return await db.rolls.find(q, {"_id": 0}).sort("produced_at", -1).to_list(3000)


@router.get("/rolls/{roll_code}")
async def get_roll(roll_code: str, _u: dict = Depends(get_current_user)):
    r = await db.rolls.find_one({"roll_code": roll_code.strip().upper()}, {"_id": 0})
    if not r: raise HTTPException(404, f"Kode roll tidak dikenal: {roll_code}")
    return r


@router.get("/warehouse/inbound")
async def warehouse_inbound(type: str = "kain", _u: dict = Depends(get_current_user)):
    rolls = await db.rolls.find({"status": "produced", "type": type}, {"_id": 0}).sort("produced_at", -1).to_list(3000)
    return _group_rolls(rolls)


async def _annotate_locks(rolls: List[dict]):
    """Attach a human-readable `locked_by` label to each reserved roll so
    warehouse operators know which process (Celupan job / Sales order) holds it."""
    cel_ids = {r.get("reserved_for_id") for r in rolls
               if r.get("status") == "reserved" and r.get("reserved_for_type") == "celupan" and r.get("reserved_for_id")}
    so_ids = {r.get("reserved_for_id") for r in rolls
              if r.get("status") == "reserved" and r.get("reserved_for_type") == "sales" and r.get("reserved_for_id")}
    cel_map, so_map = {}, {}
    if cel_ids:
        for c in await db.productions.find({"id": {"$in": list(cel_ids)}}, {"_id": 0}).to_list(2000):
            cel_map[c["id"]] = c
    if so_ids:
        for o in await db.sales_orders.find({"id": {"$in": list(so_ids)}}, {"_id": 0}).to_list(2000):
            so_map[o["id"]] = o
    for r in rolls:
        if r.get("status") != "reserved":
            continue
        t, tid = r.get("reserved_for_type"), r.get("reserved_for_id")
        if t == "celupan":
            c = cel_map.get(tid)
            r["locked_by"] = {"kind": "celupan", "ref": c.get("item_code") if c else tid,
                              "dest": c.get("vendor") if c else "?", "dest_label": "Vendor"}
        elif t == "sales":
            o = so_map.get(tid)
            r["locked_by"] = {"kind": "sales", "ref": o.get("order_number") if o else tid,
                              "dest": o.get("customer") if o else "?", "dest_label": "Customer"}


@router.get("/warehouse/stock")
async def warehouse_stock(type: str = "kain", _u: dict = Depends(get_current_user)):
    """In-stock + reserved (locked) rolls grouped by item code. Reserved rolls
    still count as physical stock (qty reduces only on scan-out)."""
    rolls = await db.rolls.find({"status": {"$in": ["in_stock", "reserved"]}, "type": type},
                                {"_id": 0}).sort("received_at", -1).to_list(3000)
    await _annotate_locks(rolls)
    return _group_rolls(rolls)


@router.post("/warehouse/scan-in")
async def scan_in_roll(payload: ScanInPayload, _u: dict = Depends(require_roles("warehouse"))):
    rc = payload.roll_code.strip().upper()
    roll = await db.rolls.find_one({"roll_code": rc}, {"_id": 0})
    if not roll:
        raise HTTPException(404, f"Kode roll tidak dikenal: {rc}")
    if payload.expected_type and roll.get("type") != payload.expected_type:
        raise HTTPException(400,
            f"Roll {rc} bertipe {roll.get('type')}, tidak bisa discan di jalur {payload.expected_type}")
    if roll["status"] in ("in_stock", "reserved"):
        return roll
    if roll["status"] in ("shipped", "sold"):
        raise HTTPException(400, f"Roll {rc} sudah keluar (status {roll['status']})")
    ts = now_iso()
    await db.rolls.update_one({"roll_code": rc}, {"$set": {"status": "in_stock", "received_at": ts}})
    await add_event("warehouse_received_roll",
        f"Gudang terima roll {rc} — {roll['weight_kg']} kg ({roll.get('type')})",
        {"roll_code": rc, "item_code": roll["item_code"], "type": roll.get("type")})
    roll["status"] = "in_stock"; roll["received_at"] = ts
    return clean(roll)


# ---- Outbound: reserved rolls grouped by their target (celupan->vendor / sales->customer) ----
@router.get("/warehouse/outbound")
async def warehouse_outbound(type: str = "kain", _u: dict = Depends(get_current_user)):
    """type=kain  -> reserved KAIN rolls grouped by celupan job (destination = vendor)
       type=celupan -> reserved CELUPAN rolls grouped by sales order (destination = customer)"""
    reserved_for = "celupan" if type == "kain" else "sales"
    rolls = await db.rolls.find({"type": type, "status": "reserved", "reserved_for_type": reserved_for},
                                {"_id": 0}).to_list(5000)
    groups = {}
    for r in rolls:
        tid = r.get("reserved_for_id")
        g = groups.setdefault(tid, {"target_type": reserved_for, "target_id": tid,
                                    "rolls": [], "total_kg": 0.0})
        g["rolls"].append(r)
        g["total_kg"] = round(g["total_kg"] + float(r.get("weight_kg", 0)), 2)
    out = []
    for tid, g in groups.items():
        if reserved_for == "celupan":
            cel = await db.productions.find_one({"id": tid}, {"_id": 0})
            g["destination"] = cel.get("vendor") if cel else "?"
            g["ref"] = cel.get("item_code") if cel else "?"
            g["label"] = f"Celupan {cel.get('color')} {cel.get('operator')} {cel.get('fabric_type')}gsm" if cel else tid
        else:
            order = await db.sales_orders.find_one({"id": tid}, {"_id": 0})
            g["destination"] = order.get("customer") if order else "?"
            g["ref"] = order.get("order_number") if order else "?"
            g["label"] = f"SO {order.get('order_number')}" if order else tid
        g["roll_count"] = len(g["rolls"])
        out.append(g)
    return sorted(out, key=lambda x: x.get("ref") or "")


@router.get("/shipments")
async def list_shipments(target_id: Optional[str] = None, type: Optional[str] = None, _u: dict = Depends(get_current_user)):
    q = {}
    if target_id: q["target_id"] = target_id
    if type: q["shipment_type"] = type
    return await db.shipments.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)


@router.post("/shipments")
async def create_shipment(payload: ShipmentCreate, _u: dict = Depends(require_roles("warehouse"))):
    """Scan-out reserved rolls to their destination. Reduces stock (reserved -> shipped)."""
    if payload.target_type == "celupan":
        target = await db.productions.find_one({"id": payload.target_id}, {"_id": 0})
        if not target: raise HTTPException(404, "Produksi celupan tidak ditemukan")
        destination = target.get("vendor"); ref = target.get("item_code"); roll_type = "kain"
        dest_label = "Vendor"
    elif payload.target_type == "sales":
        target = await db.sales_orders.find_one({"id": payload.target_id}, {"_id": 0})
        if not target: raise HTTPException(404, "Sales order tidak ditemukan")
        destination = target.get("customer"); ref = target.get("order_number"); roll_type = "celupan"
        dest_label = "Customer"
    else:
        raise HTTPException(400, "target_type harus 'celupan' atau 'sales'")

    reserved = await db.rolls.find(
        {"type": roll_type, "status": "reserved", "reserved_for_type": payload.target_type,
         "reserved_for_id": payload.target_id}, {"_id": 0}).to_list(5000)
    if not reserved:
        raise HTTPException(400, "Tidak ada roll terkunci untuk dikirim pada target ini")
    by_code = {r["roll_code"]: r for r in reserved}
    if payload.roll_codes:
        selected = []
        for c in payload.roll_codes:
            code = c.strip().upper()
            if code not in by_code:
                raise HTTPException(400, f"Roll {code} bukan bagian dari kiriman ini / belum terkunci")
            selected.append(by_code[code])
    else:
        selected = reserved

    ts = now_iso()
    groups = {}
    for r in selected:
        g = groups.setdefault(r["item_code"], {"item_code": r["item_code"], "fabric_type": r["fabric_type"],
            "color": r.get("color"), "operator": r.get("operator"), "mesin": r.get("mesin"),
            "quantity_rolls": 0, "total_kg": 0.0, "rolls": []})
        g["quantity_rolls"] += 1
        g["total_kg"] = round(g["total_kg"] + float(r.get("weight_kg", 0)), 2)
        g["rolls"].append({"roll_code": r["roll_code"], "weight_kg": round(float(r.get("weight_kg", 0)), 2)})
    lines = list(groups.values())
    total_kg = round(sum(l["total_kg"] for l in lines), 2)
    batch = await db.shipments.count_documents({"target_id": payload.target_id}) + 1
    sj_no = f"SJ-{ref}-{batch:02d}"
    shipment = {
        "id": make_id(), "shipment_type": payload.target_type, "target_id": payload.target_id,
        "ref": ref, "surat_jalan_no": sj_no, "destination_label": dest_label, "destination": destination,
        "customer": destination, "order_number": ref, "batch_number": batch,
        "items": lines, "total_kg": total_kg, "created_at": ts,
    }
    await db.shipments.insert_one(shipment.copy())
    codes = [r["roll_code"] for r in selected]
    await db.rolls.update_many({"roll_code": {"$in": codes}},
        {"$set": {"status": "shipped", "shipped_at": ts, "shipment_id": shipment["id"]}})
    # Mark shipped flag on sales order items
    if payload.target_type == "sales":
        await db.sales_orders.update_one({"id": payload.target_id},
            {"$set": {"items.$[el].shipped": True}}, array_filters=[{"el.roll_code": {"$in": codes}}])
    await add_event("shipment_created",
        f"Kirim {sj_no} → {dest_label} {destination} ({len(selected)} roll · {total_kg} kg)",
        {"target_id": payload.target_id, "shipment_id": shipment["id"]})
    return clean(shipment)

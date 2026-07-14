from fastapi import APIRouter, Depends, HTTPException

from core import db, make_id, now_iso, get_current_user, require_roles
from models import VendorCreate

router = APIRouter()


def _blank(name: str, address: str = "", contact_pic: str = "", created_at=None) -> dict:
    return {
        "name": name, "address": address, "contact_pic": contact_pic, "created_at": created_at,
        "orders_count": 0, "total_value": 0.0, "total_paid": 0.0, "outstanding": 0.0,
        "shipment_count": 0, "jobs": [], "shipments": [],
    }


@router.get("/vendors")
async def list_vendors(_u: dict = Depends(get_current_user)):
    """Vendor directory + aggregated dyeing work-order history (paid/outstanding)
    and delivery-note (surat jalan) records for kain shipped to each vendor."""
    by_name = {}
    for v in await db.vendors.find({}, {"_id": 0}).to_list(2000):
        by_name[v["name"]] = _blank(v["name"], v.get("address", ""), v.get("contact_pic", ""), v.get("created_at"))

    def ensure(name):
        if name not in by_name:
            by_name[name] = _blank(name)
        return by_name[name]

    # Dyeing work orders = our "orders" to the vendor
    for j in await db.dye_jobs.find({}, {"_id": 0}).sort("created_at", -1).to_list(3000):
        vname = j.get("vendor")
        if not vname:
            continue
        v = ensure(vname)
        total = float(j.get("total", 0)); paid = float(j.get("amount_paid", 0))
        outstanding = max(0.0, round(total - paid, 2))
        v["orders_count"] += 1
        v["total_value"] = round(v["total_value"] + total, 2)
        v["total_paid"] = round(v["total_paid"] + paid, 2)
        v["outstanding"] = round(v["outstanding"] + outstanding, 2)
        v["jobs"].append({
            "job_number": j.get("job_number"), "item_code": j.get("item_code"),
            "color": j.get("color"), "job_type": j.get("job_type"),
            "quantity_rolls": j.get("quantity_rolls", 0), "total_kg": j.get("total_kg", 0),
            "total": total, "amount_paid": paid, "outstanding": outstanding,
            "status": j.get("status"), "created_at": j.get("created_at"),
        })

    # Kain shipments (outbound kain -> vendor) carry the surat jalan records
    for s in await db.shipments.find({"shipment_type": "celupan"}, {"_id": 0}).sort("created_at", -1).to_list(3000):
        vname = s.get("destination")
        if not vname:
            continue
        v = ensure(vname)
        roll_count = sum(int(l.get("quantity_rolls", 0)) for l in s.get("items", []))
        v["shipment_count"] += 1
        v["shipments"].append({
            "surat_jalan_no": s.get("surat_jalan_no"), "ref": s.get("ref"),
            "roll_count": roll_count, "total_kg": s.get("total_kg", 0),
            "created_at": s.get("created_at"),
        })

    return sorted(by_name.values(), key=lambda x: (x.get("last_order_at") or x.get("created_at") or ""), reverse=True)


@router.post("/vendors")
async def create_vendor(payload: VendorCreate, _u: dict = Depends(require_roles("purchasing"))):
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(400, "Nama vendor wajib diisi")
    ts = now_iso()
    existing = await db.vendors.find_one({"name": name}, {"_id": 0})
    if existing:
        await db.vendors.update_one({"name": name},
            {"$set": {"address": (payload.address or "").strip(),
                      "contact_pic": (payload.contact_pic or "").strip()}})
    else:
        await db.vendors.insert_one({
            "id": make_id(), "name": name, "address": (payload.address or "").strip(),
            "contact_pic": (payload.contact_pic or "").strip(), "created_at": ts})
    return await db.vendors.find_one({"name": name}, {"_id": 0})

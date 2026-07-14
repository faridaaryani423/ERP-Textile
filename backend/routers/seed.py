from fastapi import APIRouter, Depends
from datetime import datetime, timezone, timedelta

from core import (db, make_id, make_kain_code, make_item_code, make_roll_code,
                  derive_status, require_owner)

router = APIRouter()


@router.post("/seed")
async def seed(force: bool = False, _o: dict = Depends(require_owner)):
    existing = await db.productions.count_documents({})
    if existing > 0 and not force:
        return {"seeded": False, "message": "Data already present"}
    if force:
        for coll in ("productions", "stock", "rolls", "sales_orders", "prices", "customers",
                     "transactions", "factory_events", "purchase_orders", "shipments", "dye_jobs",
                     "vendors", "payments"):
            await db[coll].delete_many({})

    base = datetime.now(timezone.utc) - timedelta(hours=6)
    today = datetime.now(timezone.utc).date()

    def wkg(n):
        return round(22.0 + (n % 7) * 1.35, 2)

    async def add_rolls(pid, code, rtype, fabric, yarn, mesin, color, count, dt, status,
                        received_dt=None, start=1, reserved_for=None, reserved_id=None):
        codes = []
        for k in range(count):
            n = start + k
            rc = make_roll_code(code, dt + timedelta(seconds=n), n)
            await db.rolls.insert_one({
                "id": make_id(), "roll_code": rc, "production_id": pid, "type": rtype,
                "item_code": code, "fabric_type": fabric, "operator": yarn, "mesin": mesin,
                "color": color, "weight_kg": wkg(n + count), "roll_number": n, "status": status,
                "produced_at": (dt + timedelta(seconds=n)).isoformat(),
                "received_at": received_dt.isoformat() if received_dt else None,
                "shipped_at": None, "shipment_id": None, "order_id": None,
                "reserved_for_type": reserved_for, "reserved_for_id": reserved_id,
            })
            codes.append(rc)
        return codes

    # ---- KAIN productions (completed, rolls in stock) ----
    # (gramasi, yarn, mesin, qty, produced, received)
    kain = [
        ("240", "DMC", "34", 40, 40, 40),
        ("240", "SUNSON", "36", 30, 30, 30),
        ("240", "DMC Hitam", None, 20, 20, 20),
        ("280", "Pull PE", None, 25, 25, 25),
        ("RIB", "Rib Warna", None, 15, 15, 15),
        ("240", "DMC", "36", 18, 10, 0),  # partial, awaiting warehouse
    ]
    for i, (g, y, m, qty, made, recv) in enumerate(kain):
        t1 = base + timedelta(minutes=12 * i)
        t2 = base + timedelta(hours=2, minutes=8 * i)
        pid = make_id()
        code = make_kain_code(g, y, m)
        st = "completed" if made >= qty else ("partial_complete" if made > 0 else "active")
        await db.productions.insert_one({
            "id": pid, "production_type": "kain", "item_code": code, "fabric_type": g,
            "operator": y, "mesin": m, "color": None, "quantity_rolls": qty,
            "completed_rolls": made, "status": st, "created_at": t1.isoformat(),
            "completed_at": t2.isoformat() if st == "completed" else None,
            "last_progress_at": t1.isoformat() if made else None, "updates": [],
        })
        if recv > 0:
            await add_rolls(pid, code, "kain", g, y, m, None, recv, t1, "in_stock", received_dt=t2, start=1)
        if made - recv > 0:
            await add_rolls(pid, code, "kain", g, y, m, None, made - recv, t1, "produced", start=recv + 1)
        await db.factory_events.insert_one({"id": make_id(), "kind": "production_started",
            "message": f"Produksi Kain: {qty} roll {y} {g}gsm [{code}]",
            "meta": {"production_id": pid, "item_code": code}, "created_at": t1.isoformat()})

    # ---- CELUPAN production: locks kain (240-DMC), produces dyed rolls, creates dye job ----
    async def make_celupan(g, y, color, job_type, vendor, n, output_status, price, paid_ratio, idx):
        t = (base + timedelta(hours=3, minutes=20 * idx))
        oid = make_id()
        item_code = make_item_code(g, y, color)
        prefix = make_kain_code(g, y)
        avail = await db.rolls.find({"type": "kain", "status": "in_stock",
                                     "item_code": {"$regex": f"^{prefix}"}}, {"_id": 0}).sort("received_at", 1).to_list(500)
        chosen_docs = avail[:n]
        chosen = [r["roll_code"] for r in chosen_docs]
        # send kain to vendor (shipped) via a surat-jalan record — physical handoff
        await db.rolls.update_many({"roll_code": {"$in": chosen}},
            {"$set": {"status": "shipped", "shipped_at": t.isoformat()}})
        if chosen_docs:
            _lines = {}
            for r in chosen_docs:
                gl = _lines.setdefault(r["item_code"], {"item_code": r["item_code"], "fabric_type": r["fabric_type"],
                    "color": r.get("color"), "operator": r.get("operator"), "mesin": r.get("mesin"),
                    "quantity_rolls": 0, "total_kg": 0.0, "rolls": []})
                gl["quantity_rolls"] += 1
                gl["total_kg"] = round(gl["total_kg"] + float(r.get("weight_kg", 0)), 2)
                gl["rolls"].append({"roll_code": r["roll_code"], "weight_kg": round(float(r.get("weight_kg", 0)), 2)})
            _line_list = list(_lines.values())
            _ship_kg = round(sum(l["total_kg"] for l in _line_list), 2)
            await db.shipments.insert_one({"id": make_id(), "shipment_type": "celupan", "target_id": oid,
                "ref": item_code, "surat_jalan_no": f"SJ-{item_code}-01", "destination_label": "Vendor",
                "destination": vendor, "customer": vendor, "order_number": item_code, "batch_number": 1,
                "items": _line_list, "total_kg": _ship_kg, "created_at": t.isoformat()})
        await db.productions.insert_one({
            "id": oid, "production_type": "celupan", "item_code": item_code, "fabric_type": g,
            "operator": y, "color": color, "job_type": job_type, "vendor": vendor,
            "source_kain_code": prefix, "source_roll_codes": chosen, "quantity_rolls": n,
            "completed_rolls": n, "status": "completed", "created_at": t.isoformat(),
            "completed_at": t.isoformat(), "last_progress_at": t.isoformat(), "updates": [],
        })
        # dyed output rolls
        recv_dt = t + timedelta(hours=1)
        await add_rolls(oid, item_code, "celupan", g, y, None, color, n, t, output_status,
                        received_dt=recv_dt if output_status == "in_stock" else None, start=1)
        total_kg = round(sum(wkg(k + n) for k in range(1, n + 1)), 2)
        total = round(total_kg * price, 2)
        paid = round(total * paid_ratio, 2)
        count = await db.dye_jobs.count_documents({})
        await db.dye_jobs.insert_one({
            "id": make_id(), "job_number": f"DJ-{3001 + count}", "celupan_id": oid, "vendor": vendor,
            "job_type": job_type, "item_code": item_code, "color": color, "fabric_type": g, "operator": y,
            "quantity_rolls": n, "total_kg": total_kg, "price_per_kg": price, "total": total,
            "amount_paid": paid, "status": derive_status(paid, total) if total > 0 else "pending",
            "created_at": t.isoformat(), "payment_due_date": (today + timedelta(days=14)).isoformat()})
        if paid > 0:
            await db.transactions.insert_one({"id": make_id(), "ref": f"DJ-{3001 + count}",
                "description": f"Bayar {job_type} ke {vendor}", "type": "expense",
                "amount": paid, "created_at": t.isoformat()})
        await db.customers.update_one({"name": vendor}, {"$setOnInsert": {"id": make_id(),
            "name": vendor, "created_at": t.isoformat()}, "$set": {"last_order_at": t.isoformat()}}, upsert=True)
        await db.vendors.update_one({"name": vendor}, {"$setOnInsert": {"id": make_id(),
            "name": vendor, "address": "", "contact_pic": "", "created_at": t.isoformat()},
            "$set": {"last_order_at": t.isoformat()}}, upsert=True)
        return oid, item_code

    cid1, code1 = await make_celupan("240", "DMC", "HITAM 516", "Celupan", "PT Warna Jaya", 15, "in_stock", 8000.0, 0.5, 0)
    cid2, code2 = await make_celupan("240", "SUNSON", "NEVY", "Garukan", "CV Tekstil Warna", 12, "in_stock", 6500.0, 0.0, 1)
    # active celupan (dyed rolls not yet returned to warehouse -> produced)
    cid3, code3 = await make_celupan("280", "Pull PE", "MAROON", "Celupan", "PT Warna Jaya", 10, "produced", 0.0, 0.0, 2)

    # ---- Vendor directory details (address + contact PIC) ----
    for vname, addr, pic in [
        ("PT Warna Jaya", "Jl. Industri Raya No. 12, Bandung", "Bpk. Hendra · 0812-3456-7890"),
        ("CV Tekstil Warna", "Jl. Cibaduyut No. 45, Bandung", "Ibu Ratna · 0813-9876-5432"),
    ]:
        await db.vendors.update_one({"name": vname},
            {"$set": {"address": addr, "contact_pic": pic}}, upsert=False)

    # ---- Prices for celupan items ----
    for g, y, c, p in [("240", "DMC", "HITAM 516", 65000.0), ("240", "SUNSON", "NEVY", 68000.0)]:
        await db.prices.insert_one({"id": make_id(), "item_code": make_item_code(g, y, c),
            "fabric_type": g, "color": c, "price_per_kg": p,
            "updated_at": (base + timedelta(hours=4)).isoformat()})

    # ---- Sales order: reserve some in-stock CELUPAN rolls ----
    async def make_sale(customer, item_code, n, price, days, paid_ratio, idx):
        t = (base + timedelta(hours=5, minutes=15 * idx)).isoformat()
        avail = await db.rolls.find({"type": "celupan", "status": "in_stock", "item_code": item_code},
                                    {"_id": 0}).sort("received_at", 1).to_list(500)
        chosen = avail[:n]
        if not chosen: return
        oid = make_id()
        codes = [r["roll_code"] for r in chosen]
        await db.rolls.update_many({"roll_code": {"$in": codes}},
            {"$set": {"status": "reserved", "reserved_for_type": "sales", "reserved_for_id": oid, "reserved_at": t}})
        items, total = [], 0.0
        for r in chosen:
            kg = round(float(r["weight_kg"]), 2); lt = round(kg * price, 2); total += lt
            items.append({"roll_code": r["roll_code"], "item_code": item_code, "fabric_type": r["fabric_type"],
                "color": r.get("color"), "operator": r.get("operator"), "roll_weight_kg": kg, "kg": kg,
                "unit_price": price, "line_total": lt, "shipped": False})
        total = round(total, 2); paid = round(total * paid_ratio, 2)
        cnt = await db.sales_orders.count_documents({})
        await db.sales_orders.insert_one({"id": oid, "order_number": f"SO-{1001 + cnt}", "customer": customer,
            "items": items, "total": total, "amount_paid": paid,
            "payment_due_date": (today + timedelta(days=days)).isoformat(),
            "status": derive_status(paid, total), "created_at": t})
        await db.customers.update_one({"name": customer}, {"$setOnInsert": {"id": make_id(),
            "name": customer, "created_at": t}, "$set": {"last_order_at": t}}, upsert=True)
        if paid > 0:
            await db.transactions.insert_one({"id": make_id(), "ref": f"SO-{1001 + cnt}",
                "description": f"Pembayaran dari {customer}", "type": "revenue", "amount": paid, "created_at": t})
            pcount = await db.payments.count_documents({})
            await db.payments.insert_one({"id": make_id(), "receipt_number": f"RCP-{5001 + pcount}",
                "order_id": oid, "order_number": f"SO-{1001 + cnt}", "customer": customer,
                "amount": paid, "cumulative_paid": paid, "total": total,
                "outstanding": round(total - paid, 2), "status": derive_status(paid, total), "created_at": t})

    await make_sale("PT Bumi Tekstil", code1, 6, 65000.0, 7, 1.0, 0)
    await make_sale("CV Sandang Jaya", code2, 4, 68000.0, 5, 0.0, 1)

    # ---- Purchase orders (raw materials) ----
    suppliers = [
        ("PT Serat Nusantara", "Benang DMC", 500.0, "kg", 35000.0, 10, 0.0),
        ("CV Benang Mas", "Benang Sunson", 800.0, "kg", 28000.0, 4, 0.5),
        ("UD Pewarna Tekstil", "Pewarna reaktif", 80.0, "kg", 180000.0, -3, 0.2),
    ]
    for i, (sup, item, qty, unit, price, days, ratio) in enumerate(suppliers):
        t = (base - timedelta(hours=6, minutes=20 * i)).isoformat()
        total = qty * price; paid = round(total * ratio, 2)
        po_no = f"PO-{2001 + i}"; pid = make_id()
        await db.purchase_orders.insert_one({"id": pid, "po_number": po_no, "supplier": sup,
            "item_description": item, "quantity": qty, "unit": unit, "unit_price": price, "total": total,
            "amount_paid": paid, "payment_due_date": (today + timedelta(days=days)).isoformat(),
            "status": derive_status(paid, total), "created_at": t})
        if paid > 0:
            await db.transactions.insert_one({"id": make_id(), "ref": po_no,
                "description": f"Bayar supplier {sup}", "type": "expense", "amount": paid, "created_at": t})

    return {"seeded": True, "message": "Seed data inserted"}

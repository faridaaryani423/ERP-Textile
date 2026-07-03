from fastapi import APIRouter, Depends
from datetime import datetime, timezone, timedelta

from core import db, make_id, make_item_code, make_roll_code, derive_status, require_owner

router = APIRouter()


@router.post("/seed")
async def seed(force: bool = False, _o: dict = Depends(require_owner)):
    existing = await db.productions.count_documents({})
    if existing > 0 and not force:
        return {"seeded": False, "message": "Data already present"}
    if force:
        for coll in ("productions", "stock", "rolls", "sales_orders", "prices", "customers",
                     "transactions", "factory_events", "purchase_orders", "shipments"):
            await db[coll].delete_many({})

    base_time = datetime.now(timezone.utc) - timedelta(hours=6)
    today = datetime.now(timezone.utc).date()

    def wkg(n: int) -> float:
        return round(22.0 + (n % 7) * 1.35, 2)

    async def make_rolls(production_id, item_code, fabric, color, count,
                         produced_dt, status, received_dt=None, start_n=1):
        for k in range(count):
            rn = start_n + k
            rc = make_roll_code(item_code, produced_dt + timedelta(seconds=rn), rn)
            await db.rolls.insert_one({
                "id": make_id(), "roll_code": rc, "production_id": production_id,
                "item_code": item_code, "fabric_type": fabric, "color": color,
                "weight_kg": wkg(rn + count), "roll_number": rn, "status": status,
                "produced_at": (produced_dt + timedelta(seconds=rn)).isoformat(),
                "received_at": received_dt.isoformat() if received_dt else None,
                "shipped_at": None, "shipment_id": None, "order_id": None,
            })

    # ---- Productions (active / partial / completed) with per-roll stock ----
    # (gramasi, color, qty, yarn, status, produced_count, received_count)
    prods = [
        ("280", "NEVY",         120, "Sunson",   "active",           0,  0),
        ("230", "PUTIH 138",     80, "DMC",      "partial_complete", 10, 0),
        ("200", "HIJAU MINT",    65, "SuperBTX", "partial_complete", 20, 12),
        ("280", "DARK GREY",     50, "Unico",    "completed",        50, 48),
        ("230", "BIRU PERSIB",   30, "Jawa",     "completed",        30, 0),
        ("200", "NEVY",          40, "Sunson",   "completed",        40, 40),
    ]
    for i, (f, col, qty, line, st, made, recv) in enumerate(prods):
        t1 = (base_time + timedelta(minutes=15 * i))
        t2 = (base_time + timedelta(hours=2, minutes=10 * i))
        pid = make_id()
        code = make_item_code(f, line, col)
        updates = []
        if made > 0:
            updates = [{"at": t1.isoformat(), "from": 0, "to": made, "delta": made,
                        "total_kg": round(sum(wkg(n + made) for n in range(1, made + 1)), 2)}]
        await db.productions.insert_one({
            "id": pid, "fabric_type": f, "color": col, "quantity_rolls": qty,
            "completed_rolls": made, "operator": line, "item_code": code,
            "status": st, "created_at": t1.isoformat(),
            "completed_at": t2.isoformat() if st == "completed" else None,
            "last_progress_at": t1.isoformat() if made else None, "updates": updates,
        })
        if recv > 0:
            await make_rolls(pid, code, f, col, recv, t1, "in_stock", received_dt=t2, start_n=1)
        if made - recv > 0:
            await make_rolls(pid, code, f, col, made - recv, t1, "produced", start_n=recv + 1)
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "production_started",
            "message": f"Production started: {qty} rolls of {col} {f} [{code}]",
            "meta": {"production_id": pid, "item_code": code}, "created_at": t1.isoformat(),
        })

    # ---- Standalone in-stock rolls (no production trace) ----
    # (gramasi, color, yarn, qty)
    in_stocks = [("230", "PUTIH 138", "DMC", 60), ("280", "MAROON", "Sunson", 20),
                 ("280", "NEVY", "Sunson", 80), ("200", "NEVY", "Sunson", 30)]
    for i, (f, c, y, q) in enumerate(in_stocks):
        t = (base_time + timedelta(hours=1, minutes=20 * i))
        await make_rolls(None, make_item_code(f, y, c), f, c, q, t, "in_stock", received_dt=t, start_n=1)

    # ---- Seed recommended prices per kg (by item code) ----
    # (gramasi, color, yarn, price)
    seed_prices = [
        ("230", "PUTIH 138", "DMC", 65000.0), ("200", "NEVY", "Sunson", 68000.0),
        ("280", "NEVY", "Sunson", 55000.0), ("280", "MAROON", "Sunson", 120000.0),
        ("200", "HIJAU MINT", "SuperBTX", 72000.0), ("280", "DARK GREY", "Unico", 90000.0),
    ]
    for f, c, y, p in seed_prices:
        await db.prices.insert_one({
            "id": make_id(), "item_code": make_item_code(f, y, c), "fabric_type": f, "color": c,
            "price_per_kg": p, "updated_at": (base_time + timedelta(hours=1)).isoformat()})

    # ---- Helper: claim N in-stock rolls into an order (full roll sold => consumed) ----
    async def claim_rolls(item_code, n, t):
        avail = await db.rolls.find({"item_code": item_code, "status": "in_stock"},
                                    {"_id": 0}).sort("received_at", 1).to_list(3000)
        chosen = avail[:n]
        out = []
        for r in chosen:
            await db.rolls.update_one({"roll_code": r["roll_code"]},
                {"$set": {"weight_kg": 0, "status": "sold", "sold_at": t}})
            out.append(r)  # r still holds original weight for the order item
        return out

    # ---- Helper: ship selected order items (by roll_code); default = all ----
    async def seed_ship_order(order_id, order_no, cust, t, codes=None):
        order = await db.sales_orders.find_one({"id": order_id}, {"_id": 0})
        items = [it for it in order.get("items", []) if not it.get("shipped")]
        if codes is not None:
            items = [it for it in items if it["roll_code"] in codes]
        if not items: return
        sid = make_id()
        groups = {}
        for it in items:
            kg = float(it.get("kg", 0))
            g = groups.setdefault(it["item_code"], {"item_code": it["item_code"], "fabric_type": it["fabric_type"],
                "color": it["color"], "quantity_rolls": 0, "total_kg": 0.0, "rolls": []})
            g["quantity_rolls"] += 1
            g["total_kg"] = round(g["total_kg"] + kg, 2)
            g["rolls"].append({"roll_code": it["roll_code"], "weight_kg": round(kg, 2)})
        lines = list(groups.values())
        batch = await db.shipments.count_documents({"order_id": order_id}) + 1
        await db.shipments.insert_one({
            "id": sid, "order_id": order_id, "order_number": order_no, "customer": cust,
            "batch_number": batch, "surat_jalan_no": f"SJ-{order_no}-{batch:02d}", "items": lines,
            "total_kg": round(sum(l["total_kg"] for l in lines), 2), "created_at": t})
        ship_codes = [it["roll_code"] for it in items]
        for rc in ship_codes:
            await db.rolls.update_one({"roll_code": rc, "status": {"$ne": "in_stock"}},
                {"$set": {"status": "shipped", "shipped_at": t, "shipment_id": sid}})
        await db.sales_orders.update_one({"id": order_id},
            {"$set": {"items.$[el].shipped": True}}, array_filters=[{"el.roll_code": {"$in": ship_codes}}])

    # ---- Sales orders (roll-scan, priced per kg) ----
    # (customer, [(item_code, roll_count, price_per_kg)], days_due, paid_ratio, ship_mode)
    sales = [
        ("PT Bumi Tekstil", [("230-DMC-PTH13", 8, 65000.0), ("200-SUN-NEV", 5, 65000.0)],  7,  1.0, "full"),
        ("CV Sandang Jaya", [("280-SUN-NEV", 10, 55000.0)],                            3,  0.4, "partial"),
        ("Toko Kain Sari",  [("280-SUN-MRN", 4, 120000.0)],                           -2,  0.0, None),
        ("PT Mode Indah",   [("200-SBX-HJM", 5, 72000.0), ("280-UNI-DKG", 6, 90000.0)],  14,  0.0, None),
    ]
    for i, (cust, specs, days, paid_ratio, ship_mode) in enumerate(sales):
        t = (base_time + timedelta(hours=4, minutes=15 * i)).isoformat()
        order_no = f"SO-{1001 + i}"; oid = make_id()
        items, total = [], 0.0
        for code, cnt, price in specs:
            rolls = await claim_rolls(code, cnt, t)
            for r in rolls:
                kg = float(r["weight_kg"])
                line_total = round(kg * price, 2)
                total += line_total
                items.append({"roll_code": r["roll_code"], "item_code": code,
                              "fabric_type": r["fabric_type"], "color": r["color"],
                              "roll_weight_kg": kg, "kg": kg, "unit_price": price,
                              "line_total": line_total, "shipped": False})
        total = round(total, 2)
        amount_paid = round(total * paid_ratio, 2)
        due = (today + timedelta(days=days)).isoformat()
        await db.sales_orders.insert_one({
            "id": oid, "order_number": order_no, "customer": cust, "items": items,
            "total": total, "amount_paid": amount_paid, "payment_due_date": due,
            "status": derive_status(amount_paid, total), "created_at": t})
        await db.customers.update_one({"name": cust},
            {"$setOnInsert": {"id": make_id(), "name": cust, "created_at": t},
             "$set": {"last_order_at": t}}, upsert=True)
        if amount_paid > 0:
            await db.transactions.insert_one({
                "id": make_id(), "ref": order_no, "description": f"Payment received from {cust}",
                "type": "revenue", "amount": amount_paid, "created_at": t})
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "sales_order_created",
            "message": f"New sales order {order_no} from {cust} — {len(items)} roll · Rp {total:,.0f}",
            "meta": {"order_id": oid}, "created_at": t})
        if ship_mode == "full":
            await seed_ship_order(oid, order_no, cust, t)
        elif ship_mode == "partial":
            half = [it["roll_code"] for it in items[:max(1, len(items) // 3)]]
            await seed_ship_order(oid, order_no, cust, t, codes=half)

    # ---- Purchase orders ----
    suppliers = [
        ("PT Serat Nusantara", "Raw cotton bales",   500.0, "kg", 35000.0,  10,  0.0),
        ("CV Benang Mas",      "Polyester yarn",     800.0, "kg", 28000.0,   4,  0.5),
        ("UD Pewarna Tekstil", "Reactive dyes",       80.0, "kg", 180000.0, -3,  0.2),
        ("PT Kimia Sandang",   "Sodium hydroxide",   250.0, "kg", 22000.0,  21,  1.0),
    ]
    for i, (sup, item, qty, unit, price, days, ratio) in enumerate(suppliers):
        t = (base_time - timedelta(hours=6, minutes=20 * i)).isoformat()
        total = qty * price; paid = round(total * ratio, 2)
        po_no = f"PO-{2001 + i}"; due = (today + timedelta(days=days)).isoformat()
        pid = make_id()
        await db.purchase_orders.insert_one({
            "id": pid, "po_number": po_no, "supplier": sup, "item_description": item,
            "quantity": qty, "unit": unit, "unit_price": price, "total": total,
            "amount_paid": paid, "payment_due_date": due,
            "status": derive_status(paid, total), "created_at": t})
        if paid > 0:
            await db.transactions.insert_one({
                "id": make_id(), "ref": po_no, "description": f"Payment to supplier {sup}",
                "type": "expense", "amount": paid, "created_at": t})
        await db.factory_events.insert_one({
            "id": make_id(), "kind": "purchase_order_created",
            "message": f"PO {po_no} raised to {sup} — Rp {total:,.0f}",
            "meta": {"po_id": pid}, "created_at": t})

    return {"seeded": True, "message": "Seed data inserted"}

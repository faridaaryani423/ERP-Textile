from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime, timezone, timedelta

from core import (db, make_id, now_iso, add_event, decode_item_code, derive_status,
                  normalize_sales_order, get_current_user, require_roles)
from models import SalesOrderCreate, PaymentUpdate, PriceUpsert

router = APIRouter()


@router.get("/sales-orders")
async def list_sales_orders(_u: dict = Depends(get_current_user)):
    docs = await db.sales_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [normalize_sales_order(d) for d in docs]


@router.get("/sales-orders/{order_id}")
async def get_sales_order(order_id: str, _u: dict = Depends(get_current_user)):
    doc = await db.sales_orders.find_one({"id": order_id}, {"_id": 0})
    if not doc: raise HTTPException(404, "Sales order not found")
    return normalize_sales_order(doc)


@router.post("/sales-orders")
async def create_sales_order(payload: SalesOrderCreate, _u: dict = Depends(require_roles("sales"))):
    if not payload.customer.strip():
        raise HTTPException(400, "Customer name required")
    seen = set()
    validated = []  # (roll_doc, kg, unit_price)
    for li in payload.items:
        rc = li.roll_code.strip().upper()
        if rc in seen:
            raise HTTPException(400, f"Roll {rc} discan lebih dari sekali")
        seen.add(rc)
        roll = await db.rolls.find_one({"roll_code": rc}, {"_id": 0})
        if not roll:
            raise HTTPException(404, f"Roll {rc} tidak dikenal")
        if roll["status"] != "in_stock":
            raise HTTPException(400, f"Roll {rc} tidak tersedia (status: {roll['status']})")
        if li.kg > float(roll["weight_kg"]) + 1e-6:
            raise HTTPException(400, f"Roll {rc}: kg ({li.kg}) melebihi berat roll ({roll['weight_kg']} kg)")
        validated.append((roll, round(li.kg, 2), round(li.unit_price, 2)))

    oid = make_id()
    ts = now_iso()
    claimed = []  # (roll_code, kg, consumed)
    try:
        for roll, kg, price in validated:
            rc = roll["roll_code"]
            res = await db.rolls.update_one(
                {"roll_code": rc, "status": "in_stock", "weight_kg": {"$gte": round(kg - 1e-6, 2)}},
                {"$inc": {"weight_kg": -kg}})
            if res.modified_count != 1:
                raise HTTPException(400, f"Roll {rc}: stok tidak cukup / tidak tersedia")
            after = await db.rolls.find_one({"roll_code": rc}, {"_id": 0, "weight_kg": 1})
            consumed = float(after["weight_kg"]) <= 0.001
            if consumed:
                await db.rolls.update_one({"roll_code": rc},
                    {"$set": {"weight_kg": 0, "status": "sold", "sold_at": ts}})
            claimed.append((rc, kg, consumed))
    except Exception:
        for rc, kg, consumed in claimed:
            restore = {"$inc": {"weight_kg": kg}}
            if consumed:
                restore["$set"] = {"status": "in_stock"}
                restore["$unset"] = {"sold_at": ""}
            await db.rolls.update_one({"roll_code": rc}, restore)
        raise

    items = []
    total = 0.0
    for roll, kg, price in validated:
        line_total = round(kg * price, 2)
        total += line_total
        items.append({
            "roll_code": roll["roll_code"], "item_code": roll["item_code"],
            "fabric_type": roll["fabric_type"], "color": roll["color"],
            "roll_weight_kg": float(roll["weight_kg"]), "kg": kg,
            "unit_price": price, "line_total": line_total, "shipped": False,
        })
    total = round(total, 2)
    count = await db.sales_orders.count_documents({})
    order_number = f"SO-{1000 + count + 1}"
    order = {
        "id": oid, "order_number": order_number, "customer": payload.customer,
        "items": items, "total": total, "amount_paid": 0.0,
        "payment_due_date": payload.payment_due_date, "status": "pending", "created_at": ts,
    }
    await db.sales_orders.insert_one(order.copy())
    await db.customers.update_one(
        {"name": payload.customer.strip()},
        {"$setOnInsert": {"id": make_id(), "name": payload.customer.strip(), "created_at": ts},
         "$set": {"last_order_at": ts}}, upsert=True)
    await add_event("sales_order_created",
        f"New sales order {order_number} from {payload.customer} — "
        f"{len(items)} roll · {round(sum(i['kg'] for i in items),2)} kg · Rp {total:,.0f}",
        {"order_id": oid})
    return normalize_sales_order(order)


@router.patch("/sales-orders/{order_id}/payment")
async def update_sales_payment(order_id: str, payload: PaymentUpdate, _u: dict = Depends(require_roles("sales"))):
    order = await db.sales_orders.find_one({"id": order_id}, {"_id": 0})
    if not order: raise HTTPException(404, "Sales order not found")
    order = normalize_sales_order(order)
    amount_paid = min(float(payload.amount_paid), float(order["total"]))
    prev_paid = float(order.get("amount_paid", 0))
    delta = round(amount_paid - prev_paid, 2)
    status = derive_status(amount_paid, order["total"])
    await db.sales_orders.update_one({"id": order_id},
        {"$set": {"amount_paid": amount_paid, "status": status}})
    if delta > 0:
        await db.transactions.insert_one({
            "id": make_id(), "ref": order["order_number"],
            "description": f"Payment received from {order['customer']}",
            "type": "revenue", "amount": delta, "created_at": now_iso(),
        })
        await add_event("sales_payment_received",
            f"Payment received {order['order_number']} — Rp {delta:,.0f}",
            {"order_id": order_id, "amount": delta})
    order["amount_paid"] = amount_paid; order["status"] = status
    return order


# ---- Price Database (recommended price per kg by item code) ----
@router.get("/prices")
async def list_prices(_u: dict = Depends(get_current_user)):
    """Merge in-stock item codes with saved prices so Sales sees every sellable item."""
    saved = {p["item_code"]: p for p in await db.prices.find({}, {"_id": 0}).to_list(1000)}
    rolls = await db.rolls.find({"status": "in_stock"}, {"_id": 0}).to_list(5000)
    groups = {}
    for r in rolls:
        g = groups.setdefault(r["item_code"], {"item_code": r["item_code"], "fabric_type": r["fabric_type"],
            "color": r["color"], "roll_count": 0, "total_kg": 0.0})
        g["roll_count"] += 1
        g["total_kg"] = round(g["total_kg"] + float(r.get("weight_kg", 0)), 2)
    codes = set(groups) | set(saved)
    out = []
    for code in codes:
        g = groups.get(code)
        s = saved.get(code)
        out.append({
            "item_code": code,
            "fabric_type": (g or s)["fabric_type"],
            "color": (g or s)["color"],
            "roll_count": g["roll_count"] if g else 0,
            "total_kg": g["total_kg"] if g else 0.0,
            "price_per_kg": float(s["price_per_kg"]) if s else 0.0,
            "updated_at": s.get("updated_at") if s else None,
        })
    return sorted(out, key=lambda x: x["item_code"])


@router.put("/prices/{item_code}")
async def upsert_price(item_code: str, payload: PriceUpsert, _u: dict = Depends(require_roles("sales"))):
    code = item_code.strip().upper()
    dec = decode_item_code(code)
    sample = await db.rolls.find_one({"item_code": code}, {"_id": 0})
    fabric = (dec or {}).get("fabric_type") or (sample or {}).get("fabric_type") or ""
    color = (dec or {}).get("color") or (sample or {}).get("color") or ""
    ts = now_iso()
    await db.prices.update_one({"item_code": code},
        {"$set": {"price_per_kg": round(float(payload.price_per_kg), 2), "updated_at": ts,
                  "fabric_type": fabric, "color": color},
         "$setOnInsert": {"id": make_id(), "item_code": code}}, upsert=True)
    doc = await db.prices.find_one({"item_code": code}, {"_id": 0})
    return doc


# ---- Customer Database (aggregated purchase history from sales orders) ----
@router.get("/customers")
async def list_customers(_u: dict = Depends(get_current_user)):
    today = datetime.now(timezone.utc).date().isoformat()
    orders = await db.sales_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(2000)
    by_cust = {}
    for o in orders:
        o = normalize_sales_order(o)
        c = by_cust.setdefault(o["customer"], {
            "name": o["customer"], "orders_count": 0, "total_value": 0.0, "total_paid": 0.0,
            "outstanding": 0.0, "late_count": 0, "pending_ship": 0, "partial_ship": 0,
            "complete_ship": 0, "last_order_at": o.get("created_at"), "orders": [],
        })
        c["orders_count"] += 1
        c["total_value"] = round(c["total_value"] + float(o.get("total", 0)), 2)
        c["total_paid"] = round(c["total_paid"] + float(o.get("amount_paid", 0)), 2)
        outstanding = max(0.0, float(o.get("total", 0)) - float(o.get("amount_paid", 0)))
        c["outstanding"] = round(c["outstanding"] + outstanding, 2)
        is_late = outstanding > 0 and o.get("payment_due_date") and o["payment_due_date"] < today
        if is_late: c["late_count"] += 1
        c[{"pending": "pending_ship", "partial_send": "partial_ship", "complete": "complete_ship"}
          .get(o.get("shipment_status", "pending"), "pending_ship")] += 1
        c["orders"].append({
            "order_number": o["order_number"], "total": o.get("total", 0),
            "amount_paid": o.get("amount_paid", 0), "outstanding": outstanding,
            "payment_status": o.get("status"), "shipment_status": o.get("shipment_status"),
            "payment_due_date": o.get("payment_due_date"), "is_late": bool(is_late),
            "total_rolls": o.get("total_rolls", 0), "total_kg": o.get("total_kg", 0),
            "created_at": o.get("created_at"),
        })
    for cdoc in await db.customers.find({}, {"_id": 0}).to_list(1000):
        by_cust.setdefault(cdoc["name"], {
            "name": cdoc["name"], "orders_count": 0, "total_value": 0.0, "total_paid": 0.0,
            "outstanding": 0.0, "late_count": 0, "pending_ship": 0, "partial_ship": 0,
            "complete_ship": 0, "last_order_at": cdoc.get("created_at"), "orders": [],
        })
    return sorted(by_cust.values(), key=lambda x: (x.get("last_order_at") or ""), reverse=True)


@router.get("/analytics/sales")
async def sales_analytics(_u: dict = Depends(get_current_user)):
    orders = await db.sales_orders.find({}, {"_id": 0}).to_list(3000)
    now = datetime.now(timezone.utc)
    months = []
    for i in range(5, -1, -1):
        y, mm = now.year, now.month - i
        while mm <= 0:
            mm += 12; y -= 1
        months.append((y, mm))
    month_key = {f"{y}-{mm:02d}": {"month": datetime(y, mm, 1).strftime("%b %Y"), "kg": 0.0, "revenue": 0.0}
                 for (y, mm) in months}
    prod_kg, prod_rev, cust_val = {}, {}, {}
    total_kg = total_rev = total_out = 0.0
    for o in orders:
        o = normalize_sales_order(o)
        created = o.get("created_at", "")[:7]  # YYYY-MM
        if created in month_key:
            month_key[created]["kg"] = round(month_key[created]["kg"] + float(o.get("total_kg", 0)), 2)
            month_key[created]["revenue"] = round(month_key[created]["revenue"] + float(o.get("total", 0)), 2)
        total_kg += float(o.get("total_kg", 0))
        total_rev += float(o.get("total", 0))
        total_out += max(0.0, float(o.get("total", 0)) - float(o.get("amount_paid", 0)))
        cust_val[o["customer"]] = round(cust_val.get(o["customer"], 0) + float(o.get("total", 0)), 2)
        for it in o.get("items", []):
            code = it.get("item_code", "?")
            label = f"{it.get('color','')} {it.get('fabric_type','')} ({code})".strip()
            prod_kg[label] = round(prod_kg.get(label, 0) + float(it.get("kg", 0)), 2)
            prod_rev[label] = round(prod_rev.get(label, 0) + float(it.get("line_total", 0)), 2)
    top_customers = sorted([{"name": k, "value": v} for k, v in cust_val.items()], key=lambda x: x["value"], reverse=True)[:5]
    top_products = sorted([{"name": k, "kg": prod_kg[k], "revenue": prod_rev.get(k, 0)} for k in prod_kg],
                          key=lambda x: x["kg"], reverse=True)[:6]
    return {
        "monthly": [month_key[f"{y}-{mm:02d}"] for (y, mm) in months],
        "top_customers": top_customers,
        "top_products": top_products,
        "summary": {"orders": len(orders), "total_kg": round(total_kg, 2),
                    "revenue": round(total_rev, 2), "outstanding": round(total_out, 2)},
    }

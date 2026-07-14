from fastapi import APIRouter, Depends
from datetime import datetime, timezone

from core import db, normalize_sales_order, get_current_user

router = APIRouter()


@router.get("/transactions")
async def list_transactions(_u: dict = Depends(get_current_user)):
    docs = await db.transactions.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@router.get("/accounting/receivables")
async def receivables(_u: dict = Depends(get_current_user)):
    orders = await db.sales_orders.find(
        {"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0}
    ).sort("payment_due_date", 1).to_list(500)
    orders = [normalize_sales_order(o) for o in orders]
    total = sum(float(o["total"]) - float(o.get("amount_paid", 0)) for o in orders)
    return {"items": orders, "total_outstanding": round(total, 2), "count": len(orders)}


@router.get("/accounting/payables")
async def payables(_u: dict = Depends(get_current_user)):
    pos = await db.purchase_orders.find(
        {"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0}
    ).sort("payment_due_date", 1).to_list(500)
    for p in pos:
        p["kind"] = "purchase"
    jobs = await db.dye_jobs.find(
        {"$expr": {"$lt": ["$amount_paid", "$total"]}, "total": {"$gt": 0}}, {"_id": 0}
    ).to_list(500)
    for j in jobs:
        j["kind"] = "dye_job"
        j.setdefault("supplier", j.get("vendor"))
        j.setdefault("po_number", j.get("job_number"))
        j.setdefault("item_description", f"{j.get('job_type')} {j.get('color')} {j.get('item_code')}")
    items = pos + jobs
    total = sum(float(x["total"]) - float(x.get("amount_paid", 0)) for x in items)
    return {"items": items, "total_outstanding": round(total, 2), "count": len(items)}


@router.get("/events")
async def list_events(limit: int = 30, _u: dict = Depends(get_current_user)):
    docs = await db.factory_events.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return docs


@router.get("/dashboard/kpi")
async def get_kpi(_u: dict = Depends(get_current_user)):
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    today_revenue = 0.0
    async for t in db.transactions.find({"type": "revenue", "created_at": {"$gte": today_start}},
                                         {"_id": 0, "amount": 1}):
        today_revenue += float(t.get("amount", 0))
    rolls_produced = await db.rolls.count_documents({"produced_at": {"$gte": today_start}})
    pending_stock = await db.rolls.count_documents({"status": "produced"})
    active_production = await db.productions.count_documents({"status": {"$in": ["active", "partial_complete"]}})
    in_stock_count = await db.rolls.count_documents({"status": "in_stock"})
    pending_orders = await db.sales_orders.count_documents({"status": {"$in": ["pending", "partial"]}})
    total_receivables = 0.0
    async for o in db.sales_orders.find({"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0, "total": 1, "amount_paid": 1}):
        total_receivables += float(o["total"]) - float(o.get("amount_paid", 0))
    total_payables = 0.0
    async for p in db.purchase_orders.find({"$expr": {"$lt": ["$amount_paid", "$total"]}}, {"_id": 0, "total": 1, "amount_paid": 1}):
        total_payables += float(p["total"]) - float(p.get("amount_paid", 0))
    return {
        "today_revenue": today_revenue, "rolls_produced": rolls_produced,
        "pending_stock": pending_stock, "active_production": active_production,
        "in_stock_count": in_stock_count, "pending_orders": pending_orders,
        "total_receivables": round(total_receivables, 2),
        "total_payables": round(total_payables, 2),
    }

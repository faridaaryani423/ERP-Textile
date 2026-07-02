from fastapi import APIRouter, Depends, HTTPException
from typing import List

from core import db, make_id, now_iso, add_event, clean, derive_status, get_current_user, require_roles
from models import PurchaseOrderCreate, PaymentUpdate, PurchaseOrder

router = APIRouter()


@router.get("/purchase-orders", response_model=List[PurchaseOrder])
async def list_purchase_orders(_u: dict = Depends(get_current_user)):
    docs = await db.purchase_orders.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return docs


@router.post("/purchase-orders", response_model=PurchaseOrder)
async def create_purchase_order(payload: PurchaseOrderCreate, _u: dict = Depends(require_roles("purchasing"))):
    count = await db.purchase_orders.count_documents({})
    po_number = f"PO-{2000 + count + 1}"
    total = round(payload.unit_price * payload.quantity, 2)
    po = {"id": make_id(), "po_number": po_number, "supplier": payload.supplier.strip(),
          "item_description": payload.item_description.strip(),
          "quantity": float(payload.quantity), "unit": payload.unit or "kg",
          "unit_price": float(payload.unit_price), "total": total, "amount_paid": 0.0,
          "payment_due_date": payload.payment_due_date, "status": "pending",
          "created_at": now_iso()}
    await db.purchase_orders.insert_one(po.copy())
    await add_event("purchase_order_created",
        f"PO {po_number} raised to {po['supplier']} — Rp {total:,.0f}",
        {"po_id": po["id"]})
    return clean(po)


@router.patch("/purchase-orders/{po_id}/payment", response_model=PurchaseOrder)
async def update_purchase_payment(po_id: str, payload: PaymentUpdate, _u: dict = Depends(require_roles("purchasing"))):
    po = await db.purchase_orders.find_one({"id": po_id}, {"_id": 0})
    if not po: raise HTTPException(404, "Purchase order not found")
    amount_paid = min(float(payload.amount_paid), float(po["total"]))
    prev_paid = float(po.get("amount_paid", 0))
    delta = round(amount_paid - prev_paid, 2)
    status = derive_status(amount_paid, po["total"])
    await db.purchase_orders.update_one({"id": po_id},
        {"$set": {"amount_paid": amount_paid, "status": status}})
    if delta > 0:
        await db.transactions.insert_one({"id": make_id(), "ref": po["po_number"],
            "description": f"Payment to supplier {po['supplier']}",
            "type": "expense", "amount": delta, "created_at": now_iso()})
        await add_event("purchase_payment_sent",
            f"Payment sent to {po['supplier']} {po['po_number']} — Rp {delta:,.0f}",
            {"po_id": po_id, "amount": delta})
    po["amount_paid"] = amount_paid; po["status"] = status
    return clean(po)

from fastapi import APIRouter, Depends, HTTPException

from core import (db, FABRIC_CODES, COLOR_CODES, YARN_CODES, decode_item_code, get_current_user)

router = APIRouter()


@router.get("/items/catalog")
async def item_catalog(_u: dict = Depends(get_current_user)):
    """Full catalog of valid gramasi+yarn+color combinations as item codes."""
    catalog = []
    for g, gc in FABRIC_CODES.items():
        for y, yc in YARN_CODES.items():
            for c, cc in COLOR_CODES.items():
                catalog.append({"item_code": f"{gc}-{yc}-{cc}", "fabric_type": g, "yarn": y, "color": c})
    return catalog


@router.get("/items/lookup/{code}")
async def item_lookup(code: str, _u: dict = Depends(get_current_user)):
    info = decode_item_code(code)
    if not info:
        s = await db.stock.find_one({"item_code": code.upper()}, {"_id": 0, "fabric_type": 1, "color": 1, "item_code": 1})
        if not s:
            p = await db.productions.find_one({"item_code": code.upper()}, {"_id": 0, "fabric_type": 1, "color": 1, "item_code": 1})
            if not p:
                raise HTTPException(404, f"Unknown item code: {code}")
            info = {"item_code": code.upper(), "fabric_type": p["fabric_type"], "color": p["color"]}
        else:
            info = {"item_code": code.upper(), "fabric_type": s["fabric_type"], "color": s["color"]}
    in_stock = 0
    async for s in db.stock.find({"item_code": info["item_code"], "status": "in_stock"}, {"_id": 0, "received_qty": 1, "quantity_rolls": 1}):
        in_stock += int(s.get("received_qty") or s.get("quantity_rolls") or 0)
    info["in_stock"] = in_stock
    return info


@router.get("/items/types")
async def item_types(_u: dict = Depends(get_current_user)):
    """Union of built-in fabric/color names and any custom values used in
    productions or stock. Powers the Production form autocomplete."""
    fabrics = set(FABRIC_CODES.keys())
    colors = set(COLOR_CODES.keys())
    async for p in db.productions.find({}, {"_id": 0, "fabric_type": 1, "color": 1}):
        if p.get("fabric_type"): fabrics.add(p["fabric_type"])
        if p.get("color"): colors.add(p["color"])
    async for s in db.stock.find({}, {"_id": 0, "fabric_type": 1, "color": 1}):
        if s.get("fabric_type"): fabrics.add(s["fabric_type"])
        if s.get("color"): colors.add(s["color"])
    return {"fabrics": sorted(fabrics), "colors": sorted(colors)}

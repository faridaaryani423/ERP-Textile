"""Pydantic request/response models."""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, ConfigDict, EmailStr

from core import RoleType


class LoginPayload(BaseModel):
    email: EmailStr
    password: str

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    name: str
    roles: List[RoleType] = Field(min_length=1)

class UserUpdate(BaseModel):
    name: Optional[str] = None
    roles: Optional[List[RoleType]] = None
    password: Optional[str] = Field(default=None, min_length=6)

class UserPublic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str; email: EmailStr; name: str; roles: List[str]; created_at: str

class ProductionCreate(BaseModel):
    fabric_type: str          # gramasi (240/280/RIB)
    operator: str             # jenis benang
    mesin: Optional[str] = None
    quantity_rolls: int

class CelupanCreate(BaseModel):
    fabric_type: str          # gramasi
    operator: str             # jenis benang
    color: str                # warna kain
    quantity_rolls: int = Field(gt=0)
    job_type: str             # "Celupan" | "Garukan"
    vendor: str

class VendorCreate(BaseModel):
    name: str
    address: Optional[str] = None
    contact_pic: Optional[str] = None

class DyeJobPrice(BaseModel):
    price_per_kg: float = Field(ge=0)

class StockApprove(BaseModel):
    item_code: str
    received_qty: int = Field(gt=0)

class RollWeight(BaseModel):
    weight_kg: float = Field(gt=0)

class ProductionProgress(BaseModel):
    # One weight (kg) per NEW roll completed in this update. Count = delta.
    weights: List[float] = Field(min_length=1)

class ScanInPayload(BaseModel):
    roll_code: str
    expected_type: Optional[str] = None   # "kain" | "celupan"

class SalesItemScan(BaseModel):
    roll_code: str
    kg: float = Field(gt=0)          # sold kg (<= roll weight)
    unit_price: float = Field(gt=0)  # price per kg

class SalesOrderCreate(BaseModel):
    customer: str
    items: List[SalesItemScan] = Field(min_length=1)
    payment_due_date: Optional[str] = None

class PaymentUpdate(BaseModel):
    amount_paid: float = Field(ge=0)

class PurchaseOrderCreate(BaseModel):
    supplier: str
    item_description: str
    quantity: float = Field(gt=0)
    unit: Optional[str] = "kg"
    unit_price: float = Field(gt=0)
    payment_due_date: Optional[str] = None

class ShipmentCreate(BaseModel):
    target_type: str                        # "celupan" (kain->vendor) | "sales" (celupan->customer)
    target_id: str
    roll_codes: Optional[List[str]] = None  # None/empty = ship all reserved rolls for the target

class PriceUpsert(BaseModel):
    price_per_kg: float = Field(ge=0)

class PurchaseOrder(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str; po_number: str; supplier: str; item_description: str
    quantity: float; unit: str; unit_price: float; total: float
    amount_paid: float; payment_due_date: Optional[str] = None
    status: Literal["pending", "partial", "paid"]; created_at: str

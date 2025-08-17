from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, model_validator
from datetime import datetime

# Auth
class TokenOut(BaseModel):
    token: str

class LoginIn(BaseModel):
    phone: str
    name: str | None = None

# Lots
class LotOut(BaseModel):
    id: str
    name: str
    capacity: int
    available: int
    price_per_hour: float
    coords: dict

# Sessions
class SessionCreate(BaseModel):
    lot_id: str
    plate: Optional[str] = None
    photo_url: Optional[str] = None

    @model_validator(mode="after")
    def _one_of(self):
        if not (self.plate and self.plate.strip()) and not self.photo_url:
            raise ValueError("Provide plate or photo_url")
        return self

class PaymentOut(BaseModel):
    status: str
    amount_cents: int
    currency: str
    payment_url: str | None = None
    reference: str | None = None

class SessionOut(BaseModel):
    id: str
    lot_id: str
    lot_name: str | None = None
    plate: str
    started_at: datetime
    ended_at: datetime | None = None
    status: str
    amount_cents: int | None = None
    currency: str
    payment: PaymentOut
    receipt_pdf_url: str | None = None

class PaymentLinkOut(BaseModel):
    payment_url: str

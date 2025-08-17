from __future__ import annotations
from datetime import datetime
import uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import String, Integer, Float, Boolean, ForeignKey, DateTime, Text
from app.db import Base

def gen_id() -> str:
    return str(uuid.uuid4())

class Driver(Base):
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    push_token: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    sessions: Mapped[list[ParkingSession]] = relationship(back_populates="driver")

class ParkingLot(Base):
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    name: Mapped[str] = mapped_column(String(128))
    lat: Mapped[float] = mapped_column(Float)
    lng: Mapped[float] = mapped_column(Float)
    capacity: Mapped[int] = mapped_column(Integer, default=0)
    price_per_hour: Mapped[float] = mapped_column(Float, default=0.0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    sessions: Mapped[list[ParkingSession]] = relationship(back_populates="lot")

class ParkingSession(Base):
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    lot_id: Mapped[str] = mapped_column(ForeignKey("parkinglot.id"), index=True)
    driver_id: Mapped[str | None] = mapped_column(ForeignKey("driver.id"), nullable=True, index=True)
    plate: Mapped[str] = mapped_column(String(32), index=True)

    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | completed

    amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="RWF")
    payment_status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | paid | failed
    receipt_pdf_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    lot: Mapped[ParkingLot] = relationship(back_populates="sessions")
    driver: Mapped["Driver"] = relationship(back_populates="sessions")
    payments: Mapped[list["Payment"]] = relationship(back_populates="session")

class Payment(Base):
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("parkingsession.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="mock")  # momo|airtel|mock|...
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|paid|failed
    amount_cents: Mapped[int] = mapped_column(Integer, default=0)
    reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    session: Mapped[ParkingSession] = relationship(back_populates="payments")

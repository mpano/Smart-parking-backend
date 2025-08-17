# app/routers/sessions.py
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.db import get_session as get_db
from app.models import ParkingSession, ParkingLot, Payment, Driver
from app.schemas import SessionCreate, SessionOut, PaymentLinkOut, PaymentOut
from app.deps import get_current_driver
from app.config import settings
from app.services.plates import extract_plate_from_url
import re
import math

router = APIRouter(prefix="/sessions", tags=["sessions"])

# --- Time helpers -------------------------------------------------------------

def utc_now() -> datetime:
    """Always return an aware UTC datetime."""
    return datetime.now(tz=timezone.utc)

def as_aware_utc(dt: datetime) -> datetime:
    """Coerce a naive or non-UTC datetime to UTC-aware."""
    if dt.tzinfo is None:
        # Stored as naive UTC (e.g., datetime.utcnow) -> mark as UTC
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

# --- Utils -------------------------------------------------------------------

def fake_lpr_from_url(url: str) -> str | None:
    m = re.search(r'([A-Z]{2,3}\d{3,4}[A-Z])', url.upper())
    return m.group(1) if m else None

async def lot_or_404(db: AsyncSession, lot_id: str) -> ParkingLot:
    res = await db.execute(select(ParkingLot).where(ParkingLot.id == lot_id))
    lot = res.scalar_one_or_none()
    if not lot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lot not found")
    return lot

def estimate_amount_cents(ps: ParkingSession, lot: ParkingLot, now: datetime | None = None) -> int:
    now_utc = as_aware_utc(now or utc_now())
    start_utc = as_aware_utc(ps.started_at)
    dur_minutes = max((now_utc - start_utc).total_seconds() / 60.0, 1)
    blocks = math.ceil(dur_minutes / 15.0)  # bill in 15-min blocks
    hours = blocks * 15.0 / 60.0
    amount = round(hours * lot.price_per_hour, 2)
    return int(amount * 100)

def to_out(ps: ParkingSession, lot_name: str | None = None) -> SessionOut:
    pay = PaymentOut(
        status=ps.payment_status,
        amount_cents=ps.amount_cents or 0,
        currency=ps.currency,
        reference=None,
        payment_url=None,
    )
    return SessionOut(
        id=ps.id,
        lot_id=ps.lot_id,
        lot_name=lot_name,
        plate=ps.plate,
        started_at=ps.started_at,
        ended_at=ps.ended_at,
        status=ps.status,
        amount_cents=ps.amount_cents,
        currency=ps.currency,
        payment=pay,
        receipt_pdf_url=ps.receipt_pdf_url,
    )

# --- Routes ------------------------------------------------------------------

@router.post("", response_model=SessionOut)
async def create_session(
    body: SessionCreate,
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    print("Received payload:", body.dict())
    lot = await lot_or_404(db, body.lot_id)

    plate = (body.plate or "").strip().upper()
    provider_used = None
    if not plate and body.photo_url:
        plate, provider_used = await extract_plate_from_url(body.photo_url)

    if not plate:
        raise HTTPException(status_code=400, detail="Could not read plate. Provide plate or a clearer photo.")

    ps = ParkingSession(
        lot_id=lot.id,
        driver_id=driver.id,
        plate=plate,
        status="active",
        currency=settings.DEFAULT_CURRENCY,
        payment_status="pending",
    )
    db.add(ps)
    await db.commit()
    await db.refresh(ps)

    if provider_used:
        print(f"[LPR] provider={provider_used} plate={plate} lot={lot.name}")

    return to_out(ps, lot.name)


@router.get("/active", response_model=SessionOut | None)
async def get_active(
    plate: str,
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    q = select(ParkingSession).where(ParkingSession.plate == plate.upper(), ParkingSession.ended_at.is_(None))
    res = await db.execute(q)
    ps = res.scalar_one_or_none()
    if not ps:
        return None
    lot_res = await db.execute(select(ParkingLot.name).where(ParkingLot.id == ps.lot_id))
    lot_name = lot_res.scalar_one_or_none()
    return to_out(ps, lot_name)

# Keep this BEFORE /{session_id}
@router.get("/history", response_model=list[SessionOut])
async def history(
    limit: int = 20,
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    q = (
        select(ParkingSession)
        .where(ParkingSession.driver_id == driver.id)
        .order_by(ParkingSession.started_at.desc())
        .limit(limit)
    )
    res = await db.execute(q)
    items = res.scalars().all()

    out = []
    for ps in items:
        lot_res = await db.execute(select(ParkingLot.name).where(ParkingLot.id == ps.lot_id))
        lot_name = lot_res.scalar_one_or_none()
        out.append(to_out(ps, lot_name))
    return out

@router.get("/{session_id}", response_model=SessionOut)
async def get_session_by_id(
    session_id: UUID,
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ParkingSession).where(ParkingSession.id == str(session_id)))
    ps = res.scalar_one_or_none()
    if not ps:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    lot_res = await db.execute(select(ParkingLot.name).where(ParkingLot.id == ps.lot_id))
    lot_name = lot_res.scalar_one_or_none()
    return to_out(ps, lot_name)

@router.post("/{session_id}/pay", response_model=PaymentLinkOut)
async def get_payment_link(
    session_id: UUID,
    request: Request,
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ParkingSession).where(ParkingSession.id == str(session_id)))
    ps = res.scalar_one_or_none()
    if not ps:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    lot_res = await db.execute(select(ParkingLot).where(ParkingLot.id == ps.lot_id))
    lot = lot_res.scalar_one()

    # Estimate charge (handles naive/aware)
    ps.amount_cents = estimate_amount_cents(ps, lot)
    await db.commit()

    # Create a mock payment row
    pay = Payment(session_id=str(session_id), provider="mock", status="pending", amount_cents=ps.amount_cents)
    db.add(pay)
    await db.commit()

    base = str(request.base_url).rstrip("/")  # e.g., http://localhost:8000
    url = f"{base}/paymock?session_id={session_id}"
    return {"payment_url": url}

@router.post("/{session_id}/exit", response_model=SessionOut)
async def exit_session(
    session_id: UUID,
    driver: Driver = Depends(get_current_driver),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ParkingSession).where(ParkingSession.id == str(session_id)))
    ps = res.scalar_one_or_none()
    if not ps:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if ps.ended_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Session already ended")

    lot_res = await db.execute(select(ParkingLot).where(ParkingLot.id == ps.lot_id))
    lot = lot_res.scalar_one()

    # 👇 Use naive UTC for TIMESTAMP WITHOUT TIME ZONE columns
    now_naive = datetime.utcnow()
    ps.ended_at = now_naive
    ps.status = "completed"

    # estimate_amount_cents() can take naive or aware — it normalizes internally
    ps.amount_cents = estimate_amount_cents(ps, lot, now=now_naive)

    await db.commit()
    await db.refresh(ps)
    return to_out(ps, lot.name)

# helper to fetch session+lot
async def _get_ps_and_lot(db: AsyncSession, session_id: str):
    res = await db.execute(select(ParkingSession).where(ParkingSession.id == str(session_id)))
    ps = res.scalar_one_or_none()
    if not ps:
        return None, None
    lot_res = await db.execute(select(ParkingLot).where(ParkingLot.id == ps.lot_id))
    lot = lot_res.scalar_one()
    return ps, lot

@router.websocket("/ws/sessions/{session_id}")
async def session_live_ws(websocket: WebSocket, session_id: str, db: AsyncSession = Depends(get_db)):
    """
    Sends: {"type":"tick","amount_cents":int,"currency":str,"status":str,"updated_at":iso}
    every ~3s while the session is active. Closes when the session ends.
    """
    await websocket.accept()
    try:
        while True:
            ps, lot = await _get_ps_and_lot(db, session_id)
            if not ps:
                await websocket.send_json({"type": "error", "code": 404, "message": "Session not found"})
                await websocket.close(code=4404)
                return

            now = datetime.utcnow()  # 👈 naive UTC (matches TIMESTAMP WITHOUT TIME ZONE)
            live_cents = estimate_amount_cents(ps, lot, now=now)

            await websocket.send_json({
                "type": "tick",
                "amount_cents": live_cents,
                "currency": ps.currency,
                "status": ps.status,
                "updated_at": now.isoformat() + "Z",
            })

            # If session already ended, stop after sending final amount
            if ps.ended_at:
                await websocket.close(code=1000)
                return

            await asyncio.sleep(3)  # tick rate
    except WebSocketDisconnect:
        # client closed – just exit
        return
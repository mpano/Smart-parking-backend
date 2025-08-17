# app/routers/paymock.py
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timezone
from uuid import UUID
from app.db import get_session
from app.models import ParkingSession, ParkingLot, Payment

router = APIRouter(tags=["mock-pay"])

HTML_BASE = """
<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>Mock Checkout</title>
    <style>
      body {{ font-family: -apple-system, Inter, Segoe UI, Roboto, sans-serif; background:#0a0f1f; color:#e5e7eb; margin:0; }}
      .wrap {{ max-width:560px; margin:0 auto; padding:24px; }}
      .card {{ background:#0b1126; border:1px solid rgba(255,255,255,0.08); border-radius:16px; padding:16px; }}
      .row {{ display:flex; justify-content:space-between; align-items:center; margin:8px 0; }}
      .btn {{ display:inline-block; padding:12px 16px; border-radius:12px; text-align:center; text-decoration:none; font-weight:700; }}
      .primary {{ background:#3155ff; color:white; }}
      .ghost {{ background:rgba(255,255,255,0.1); color:#e5e7eb; border:1px solid rgba(255,255,255,0.15); }}
    </style>
  </head>
  <body>
    <div class="wrap">
      <h2>Mock Payment</h2>
      <div class="card">
        <div class="row"><div>Session</div><div><code>{session_id}</code></div></div>
        <div class="row"><div>Plate</div><div>{plate}</div></div>
        <div class="row"><div>Lot</div><div>{lot_name}</div></div>
        <div class="row"><div>Amount</div><div><strong>{amount}</strong> {currency}</div></div>
        <div class="row" style="gap:12px;">
          <a class="btn primary" href="/paymock/success?session_id={session_id}">Pay</a>
          <a class="btn ghost" href="/paymock/fail?session_id={session_id}">Fail</a>
        </div>
      </div>
    </div>
  </body>
</html>
"""

def success_html(session_id: str) -> str:
    # Post a message to RN WebView and deep link. Both paths are attempted.
    return f"""
<!doctype html>
<html><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Paid</title>
<script>
  function done(){{
    try {{
      window.ReactNativeWebView && window.ReactNativeWebView.postMessage(JSON.stringify({{status:'paid', session_id:'{session_id}'}}));
    }} catch(e) {{}}
    setTimeout(function(){{
      window.location.href = 'smartparking://paid?session_id={session_id}';
    }}, 300);
  }}
  window.onload = done;
</script>
</head>
<body style="background:#0a0f1f;color:#e5e7eb;font-family: -apple-system, Inter, Segoe UI, Roboto, sans-serif;">
  <div style="max-width:560px;margin:40px auto;padding:16px">
    <h2>Payment successful</h2>
    <p>You can close this window.</p>
  </div>
</body></html>
"""

@router.get("/paymock", response_class=HTMLResponse)
async def paymock_page(session_id: UUID, db: AsyncSession = Depends(get_session)):
    res = await db.execute(select(ParkingSession).where(ParkingSession.id == str(session_id)))
    ps = res.scalar_one_or_none()
    if not ps:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    lot_res = await db.execute(select(ParkingLot).where(ParkingLot.id == ps.lot_id))
    lot = lot_res.scalar_one()
    amount = (ps.amount_cents or 0) / 100
    html = HTML_BASE.format(
        session_id=session_id, plate=ps.plate, lot_name=lot.name,
        amount=f"{amount:.2f}", currency=ps.currency
    )
    return HTMLResponse(content=html)

@router.get("/paymock/success", response_class=HTMLResponse)
async def paymock_success(session_id: UUID, db: AsyncSession = Depends(get_session)):
    res = await db.execute(select(ParkingSession).where(ParkingSession.id == str(session_id)))
    ps = res.scalar_one_or_none()
    if not ps:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    # Mark latest payment as paid and session payment_status=paid
    pay_res = await db.execute(
        select(Payment).where(Payment.session_id == str(session_id)).order_by(Payment.created_at.desc())
    )
    pay = pay_res.scalar_one_or_none()
    if pay:
        pay.status = "paid"
    ps.payment_status = "paid"

    await db.commit()
    return HTMLResponse(content=success_html(str(session_id)))

@router.get("/paymock/fail", response_class=HTMLResponse)
async def paymock_fail(session_id: UUID, db: AsyncSession = Depends(get_session)):
    res = await db.execute(select(ParkingSession).where(ParkingSession.id == str(session_id)))
    ps = res.scalar_one_or_none()
    if not ps:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    pay_res = await db.execute(
        select(Payment).where(Payment.session_id == str(session_id)).order_by(Payment.created_at.desc())
    )
    pay = pay_res.scalar_one_or_none()
    if pay:
        pay.status = "failed"
    ps.payment_status = "failed"
    await db.commit()

    return HTMLResponse("<h3>Payment failed</h3>", status_code=200)

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db import get_session
from app.models import Driver
from app.schemas import LoginIn, TokenOut
from app.auth import create_access_token

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, session: AsyncSession = Depends(get_session)):
    # MVP: create/find by phone, no OTP
    result = await session.execute(select(Driver).where(Driver.phone == body.phone))
    driver = result.scalar_one_or_none()
    if not driver:
        driver = Driver(phone=body.phone, name=body.name or None)
        session.add(driver)
        await session.commit()
        await session.refresh(driver)
    token = create_access_token(driver.id)
    return {"token": token}

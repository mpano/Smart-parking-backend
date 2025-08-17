import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.db import engine, Base, async_session_maker
from app.routers import auth as auth_router
from app.routers import lots as lots_router
from app.routers import sessions as sessions_router
from app.routers import upload as upload_router
from app.routers import paymock as paymock_router

app = FastAPI(title="Smart Parking Companion API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount uploads
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")

# Routers
app.include_router(auth_router.router)
app.include_router(lots_router.router)
app.include_router(sessions_router.router)
app.include_router(upload_router.router)
app.include_router(paymock_router.router)

@app.on_event("startup")
async def on_startup():
    # Create tables (MVP; replace with Alembic in prod)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Seed sample lots if empty
    async with async_session_maker() as session:
        from sqlalchemy import select
        from app.models import ParkingLot
        res = await session.execute(select(ParkingLot))
        if res.scalars().first() is None:
            session.add_all([
                ParkingLot(name="Kigali CBD Lot A", lat=-1.9441, lng=30.0619, capacity=120, price_per_hour=500),
                ParkingLot(name="Kigali Heights Basement", lat=-1.9536, lng=30.0925, capacity=300, price_per_hour=800),
            ])
            await session.commit()

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

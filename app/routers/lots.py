from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from math import radians, sin, cos, sqrt, atan2
from app.db import get_session
from app.models import ParkingLot
from app.schemas import LotOut
from typing import List

router = APIRouter(prefix="/lots", tags=["lots"])

def haversine(lat1, lon1, lat2, lon2):
    # Earth radius km
    R = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c

@router.get("", response_model=List[LotOut])
async def list_lots(lat: float | None = None, lng: float | None = None, radius_km: float = 5.0, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(ParkingLot).where(ParkingLot.active == True))
    lots = result.scalars().all()
    items = []
    for lot in lots:
        if lat is not None and lng is not None:
            dist = haversine(lat, lng, lot.lat, lot.lng)
            if dist > radius_km:
                continue
        available = max(lot.capacity - sum(1 for _ in []), 0)  # Placeholder; compute from active sessions if needed
        items.append({
            "id": lot.id,
            "name": lot.name,
            "capacity": lot.capacity,
            "available": available,  # TODO: compute from active sessions
            "price_per_hour": lot.price_per_hour,
            "coords": {"lat": lot.lat, "lng": lot.lng},
        })
    return items

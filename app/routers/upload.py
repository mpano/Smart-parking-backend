import os, uuid
from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from app.config import settings
from app.deps import get_current_driver
from app.models import Driver

router = APIRouter(prefix="/upload", tags=["upload"])

@router.post("")
async def upload(file: UploadFile = File(...), driver: Driver = Depends(get_current_driver)):
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    ext = os.path.splitext(file.filename or "")[1] or ".jpg"
    name = f"{uuid.uuid4().hex}{ext}"
    dest = os.path.join(settings.UPLOAD_DIR, name)
    try:
        with open(dest, "wb") as f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
    finally:
        await file.close()
    url = f"{settings.BASE_URL}/uploads/{name}"
    return {"file_url": url}

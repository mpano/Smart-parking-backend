# Smart Parking Companion — FastAPI Backend (MVP)

## Quickstart (dev / SQLite)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
Open http://localhost:8000/docs

## Switch to Postgres
In `.env`, set:
```env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/smart_parking
```

## Endpoints
- `POST /auth/login` -> { token }
- `GET /lots?lat=&lng=&radius_km=`
- `POST /sessions` { lot_id, plate?, photo_url? } -> session
- `GET /sessions/active?plate=`
- `GET /sessions/{id}`
- `POST /sessions/{id}/pay` -> { payment_url }
- `POST /sessions/{id}/exit` -> session (completed + amount)
- `GET /sessions/history?limit=`
- `POST /upload` (multipart file) -> { file_url }

## Notes
- File uploads are saved to `UPLOAD_DIR` (env) and served under `/uploads/*`.
- Plate OCR is stubbed; replace `fake_lpr_from_url` with your YOLOv5+OCR logic.
- Auth is phone-only JWT for MVP; plug in Keycloak later if needed.
- Tables auto-create on startup for MVP (no Alembic, keep it simple).

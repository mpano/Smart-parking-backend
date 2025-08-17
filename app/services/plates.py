# app/services/plates.py
from __future__ import annotations
import re, io, base64
from typing import Optional, Tuple
import httpx

from app.config import settings

# ---------- Normalizer (Rwanda pattern) ----------
def _norm_candidate(raw: str) -> Optional[str]:
    """
    Normalize OCR text to Rwanda format: R[A-Z]{2} \d{3} [A-Z]
    Fixes misreads: 8↔B, 0↔O/D, 1↔I, 5↔S, 2↔Z, 6↔G, 7↔T.
    Returns 'RAD 788 D' or None.
    """
    if not raw:
        return None
    s = re.sub(r"[^A-Z0-9]", "", raw.upper())

    # Find core shape R??###?
    m = re.search(r"R[A-Z0-9]{2}\d{3}[A-Z0-9]", s)
    if not m:
        # fallback: try at least starting with R??
        m = re.search(r"R[A-Z0-9]{2}", s)
        if not m:
            return None
        start = m.start()
        s = s[start:start+7]
    else:
        s = m.group(0)

    if len(s) != 7:  # R + 2 + 3 + 1
        return None

    def L(ch: str) -> str:  # force letters
        return {"0":"O","D":"O","1":"I","2":"Z","5":"S","6":"G","7":"T","8":"B"}.get(ch, ch)
    def N(ch: str) -> str:  # force digits
        return {"O":"0","D":"0","I":"1","Z":"2","S":"5","B":"8","G":"6","T":"7"}.get(ch, ch)

    a,b,c,d,e,f,g = list(s)
    if a != "R":
        return None
    b, c = L(b), L(c)
    d, e, f = N(d), N(e), N(f)
    g = L(g)

    out = f"R{b}{c} {d}{e}{f} {g}"
    return out if re.fullmatch(r"R[A-Z]{2}\s\d{3}\s[A-Z]", out) else None

async def _download_bytes(url: str) -> bytes:
    async with httpx.AsyncClient(timeout=25) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.content

# ---------- Tesseract (offline, free) ----------
async def _try_tesseract(img_bytes: bytes) -> Optional[str]:
    try:
        import numpy as np, cv2, pytesseract  # type: ignore
    except Exception:
        return None

    arr = np.frombuffer(img_bytes, np.uint8)
    im = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if im is None:
        return None

    # heuristic: find rectangular bright/dark regions ~plate-like
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 11, 17, 17)
    edges = cv2.Canny(gray, 60, 180)
    edges = cv2.dilate(edges, None, iterations=1)

    cnts, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidate = None
    best_score = 0.0
    h_img, w_img = gray.shape[:2]

    for c in cnts:
        x,y,w,h = cv2.boundingRect(c)
        area = w*h
        if area < 1000 or w/h < 2.0 or w/h > 6.0:
            continue
        # prefer central-ish, decent size
        score = area / (w_img*h_img)
        if score > best_score:
            best_score = score
            candidate = (x,y,w,h)

    crops = []
    if candidate:
        x,y,w,h = candidate
        pad = int(0.15*max(w,h))
        x0, y0 = max(0, x-pad), max(0, y-pad)
        x1, y1 = min(w_img, x+w+pad), min(h_img, y+h+pad)
        crops.append(gray[y0:y1, x0:x1])
    # also try whole image as fallback
    crops.append(gray)

    for cimg in crops:
        # normalize & threshold
        cimg = cv2.resize(cimg, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        thr = cv2.adaptiveThreshold(cimg, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                    cv2.THRESH_BINARY, 31, 7)
        config = "--oem 1 --psm 7 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        text = pytesseract.image_to_string(thr, config=config)
        plate = _norm_candidate(text)
        if plate:
            return plate
    return None

# ---------- OCR.space (free tier) ----------
async def _try_ocr_space(img_bytes: bytes) -> Optional[str]:
    # Uses demo key if none set, suitable for low-volume testing
    key = (getattr(settings, "OCR_SPACE_API_KEY", None) or "helloworld").strip()
    data = {"language": "eng", "OCREngine": "2"}
    files = {"file": ("upload.jpg", img_bytes, "image/jpeg")}
    async with httpx.AsyncClient(timeout=35) as client:
        r = await client.post("https://api.ocr.space/parse/image",
                              data={"apikey": key, **data}, files=files)
        if r.status_code != 200:
            return None
        js = r.json()
    try:
        text = js["ParsedResults"][0]["ParsedText"]
    except Exception:
        return None
    return _norm_candidate(text)

# ---------- Public API ----------
async def extract_plate_from_url(photo_url: str) -> tuple[Optional[str], str]:
    img = await _download_bytes(photo_url)

    plate = await _try_tesseract(img)
    if plate:
        return plate, "tesseract"

    plate = await _try_ocr_space(img)
    if plate:
        return plate, "ocrspace"

    return None, "none"

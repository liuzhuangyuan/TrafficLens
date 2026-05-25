from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Any

import cv2
import hyperlpr3 as lpr3
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "web_static"

app = FastAPI()
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_catcher = lpr3.LicensePlateCatcher()


def ensure_bgr3(image):
    if image is None:
        return None
    if len(image.shape) == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    return image


def decode_image_bytes(data: bytes):
    if not data:
        return None
    arr = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    return ensure_bgr3(image)


def to_jsonable(result: Any):
    out = []
    for item in result or []:
        plate = str(item[0]) if len(item) > 0 else ""
        conf = float(item[1]) if len(item) > 1 else 0.0
        ptype = int(item[2]) if len(item) > 2 else 0
        box = item[3] if len(item) > 3 else None
        if box is not None:
            box = [int(x) for x in box]
        out.append({"plate": plate, "confidence": conf, "type": ptype, "box": box})
    return out


@app.get("/")
def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=500, detail="index.html not found")
    return FileResponse(str(index_file))


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/recognize")
async def recognize(image: UploadFile = File(...)):
    data = await image.read()
    frame = decode_image_bytes(data)
    if frame is None or len(frame.shape) != 3:
        raise HTTPException(status_code=400, detail="Invalid image")
    t0 = time.perf_counter()
    result = _catcher(frame)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    return JSONResponse({"results": to_jsonable(result), "time_ms": round(dt_ms, 2)})


@app.post("/api/recognize_video")
async def recognize_video(
    video: UploadFile = File(...),
    every_n: int = Form(5),
    max_frames: int = Form(0),
    max_seconds: float = Form(0.0),
):
    if every_n < 1:
        raise HTTPException(status_code=400, detail="every_n must be >= 1")
    if max_frames < 0:
        raise HTTPException(status_code=400, detail="max_frames must be >= 0")
    if max_seconds < 0:
        raise HTTPException(status_code=400, detail="max_seconds must be >= 0")

    suffix = Path(video.filename or "").suffix or ".mp4"
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as f:
            tmp_path = f.name
            data = await video.read()
            f.write(data)

        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Invalid video")

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        t0 = time.perf_counter()
        frame_i = 0
        sampled = 0
        recognized = 0
        best = {}
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame_i += 1
            if (frame_i - 1) % every_n != 0:
                continue
            sampled += 1

            frame = ensure_bgr3(frame)
            if frame is None or len(frame.shape) != 3:
                continue

            res = _catcher(frame)
            items = to_jsonable(res)
            if items:
                recognized += 1
            for it in items:
                plate = it.get("plate") or ""
                if not plate:
                    continue
                prev = best.get(plate)
                if prev is None or float(it.get("confidence") or 0.0) > float(prev.get("confidence") or 0.0):
                    t_s = None
                    if fps > 0:
                        t_s = round((frame_i - 1) / fps, 3)
                    best[plate] = {**it, "frame_index": frame_i, "time_s": t_s}

            if max_frames and frame_i >= max_frames:
                break
            if max_seconds and fps > 0 and ((frame_i - 1) / fps) >= max_seconds:
                break

        cap.release()
        dt_ms = (time.perf_counter() - t0) * 1000.0
        results = sorted(best.values(), key=lambda x: float(x.get("confidence") or 0.0), reverse=True)
        return JSONResponse(
            {
                "results": results,
                "meta": {
                    "fps": fps,
                    "total_frames": total,
                    "read_frames": frame_i,
                    "sampled_frames": sampled,
                    "recognized_frames": recognized,
                    "time_ms": round(dt_ms, 2),
                },
            }
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("web_app:app", host="127.0.0.1", port=8000, reload=False)

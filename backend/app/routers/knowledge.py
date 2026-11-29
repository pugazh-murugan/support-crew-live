from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.config import get_settings
from app.rag import store
from app.rag.ingest import ALLOWED_EXT, extract_text, ingest_document
from app.security import require_admin

router = APIRouter(prefix="/api", tags=["knowledge"])


@router.post("/upload", dependencies=[Depends(require_admin)])
async def upload(files: list[UploadFile] = File(...)) -> dict:
    s = get_settings()
    results = []
    for f in files:
        name = Path(f.filename or "").name
        ext = Path(name).suffix.lower()
        if ext not in ALLOWED_EXT:
            results.append({"file": name, "ok": False, "error": f"Unsupported type {ext or '(none)'}"})
            continue
        data = await f.read(s.max_upload_bytes + 1)
        if len(data) > s.max_upload_bytes:
            results.append({"file": name, "ok": False, "error": "File exceeds 10 MB limit"})
            continue
        try:
            text = await asyncio.to_thread(extract_text, name, data)
            if not text.strip():
                results.append({"file": name, "ok": False, "error": "No extractable text"})
                continue
            (s.uploads_dir / name).write_bytes(data)
            n = await asyncio.to_thread(
                ingest_document, source=name, source_type="upload", text=text
            )
            results.append({"file": name, "ok": True, "chunks": n})
        except Exception as e:
            results.append({"file": name, "ok": False, "error": str(e)[:200]})
    return {"results": results}


@router.post("/scrape", dependencies=[Depends(require_admin)])
async def scrape() -> dict:
    from app.rag.scraper import crawl_portal

    try:
        pages = await asyncio.to_thread(crawl_portal)
    except Exception as e:
        raise HTTPException(502, f"Portal crawl failed: {str(e)[:200]}")
    total, failed = 0, 0
    for p in pages:
        try:
            total += await asyncio.to_thread(
                ingest_document, source=p.url, source_type="portal", text=f"{p.title}\n{p.text}", url=p.url
            )
        except Exception:
            failed += 1
    return {"pages": len(pages), "chunks": total, "failed": failed}


@router.get("/kb/stats")
async def kb_stats() -> dict:
    return await asyncio.to_thread(store.stats)

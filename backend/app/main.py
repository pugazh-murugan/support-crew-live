from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import chat, knowledge
from app.security import admin_protected, require_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()  # also creates the data dirs
    logging.basicConfig(level=s.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("support-crew")
    if s.is_production and not s.admin_api_key:
        log.warning("APP_ENV=production but ADMIN_API_KEY is empty: upload/scrape endpoints are disabled")
    if not s.openai_api_key:
        log.warning("OPENAI_API_KEY is not set: questions will fail until it is configured")
    yield


_prod = get_settings().is_production
app = FastAPI(
    title="support-crew-live",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if _prod else "/docs",
    redoc_url=None,
    openapi_url=None if _prod else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(knowledge.router)


@app.get("/api/health")
async def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "openai_configured": bool(s.openai_api_key),
        "env": s.app_env,
        "admin_protected": admin_protected(),
        "serpapi_configured": bool(s.serpapi_api_key),
        "sheets_configured": bool(s.google_service_account_json and s.google_sheet_id),
    }


@app.get("/api/serpapi/status", dependencies=[Depends(require_admin)])
async def serpapi_status() -> dict:
    """Checks the SerpAPI key in backend/.env against SerpAPI's free account endpoint
    (no search credit used). Never returns the key."""
    key = get_settings().serpapi_api_key
    if not key:
        return {"configured": False, "valid": False, "detail": "SERPAPI_API_KEY is empty in backend/.env"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get("https://serpapi.com/account.json", params={"api_key": key})
        body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    except Exception as e:
        return {"configured": True, "valid": False, "detail": str(e).replace(key, "***")[:200]}
    if resp.status_code != 200 or body.get("error"):
        detail = str(body.get("error") or f"HTTP {resp.status_code}").replace(key, "***")
        return {"configured": True, "valid": False, "key_length": len(key), "detail": detail[:200]}
    return {
        "configured": True,
        "valid": True,
        "plan": body.get("plan_name"),
        "searches_left": body.get("total_searches_left"),
    }

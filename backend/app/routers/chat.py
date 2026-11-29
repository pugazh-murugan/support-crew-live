from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.crew.crew import run_support_crew
from app.config import get_settings
from app.events import bus
from app.security import rate_limit_ask

router = APIRouter(prefix="/api", tags=["chat"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)


class AskResponse(BaseModel):
    run_id: str


_tasks: set[asyncio.Task] = set()


@router.post("/ask", response_model=AskResponse, dependencies=[Depends(rate_limit_ask)])
async def ask(req: AskRequest) -> AskResponse:
    if len(_tasks) >= get_settings().max_concurrent_runs:
        raise HTTPException(429, "The crew is busy with other questions. Please try again in a moment.", headers={"Retry-After": "10"})
    run_id = uuid.uuid4().hex[:12]
    bus.bind_loop(asyncio.get_running_loop())
    bus.prune()
    bus.create(run_id)

    async def _run() -> None:
        await asyncio.to_thread(run_support_crew, run_id, req.question.strip())

    task = asyncio.create_task(_run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return AskResponse(run_id=run_id)


@router.get("/stream/{run_id}")
async def stream(run_id: str) -> StreamingResponse:
    if not bus.exists(run_id):
        raise HTTPException(404, "Unknown run_id")
    return StreamingResponse(
        bus.stream(run_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )

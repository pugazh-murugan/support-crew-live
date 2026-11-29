"""Event bus: per-run history list + asyncio.Event wake-up, written from the crew thread."""
from __future__ import annotations

import asyncio
import time
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

EventType = Literal[
    "run_started",
    "agent_started",
    "tool_called",
    "tool_result",
    "agent_finished",
    "handoff",
    "run_finished",
    "error",
]
AgentName = Literal["assistant", "search", "entry"]

TERMINAL = {"run_finished", "error"}


class RunEvent(BaseModel):
    run_id: str
    ts: float = Field(default_factory=time.time)
    type: EventType
    agent: Optional[AgentName] = None
    message: str = ""
    data: Optional[dict[str, Any]] = None

    def to_sse(self) -> str:
        return f"data: {self.model_dump_json()}\n\n"


class _Run:
    def __init__(self) -> None:
        self.history: list[RunEvent] = []
        self.wake = asyncio.Event()
        self.done = False


class EventBus:
    def __init__(self) -> None:
        self._runs: dict[str, _Run] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def create(self, run_id: str) -> None:
        self._runs[run_id] = _Run()

    def exists(self, run_id: str) -> bool:
        return run_id in self._runs

    def emit(self, event: RunEvent) -> None:
        """Thread-safe: callable from the crew worker thread."""
        run = self._runs.get(event.run_id)
        if run is None:
            return
        run.history.append(event)
        if event.type in TERMINAL:
            run.done = True
        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(run.wake.set)
        else:
            run.wake.set()

    async def stream(self, run_id: str):
        """Yield SSE strings from the beginning, so late subscribers never miss events."""
        run = self._runs[run_id]
        idx = 0
        while True:
            while idx < len(run.history):
                ev = run.history[idx]
                idx += 1
                yield ev.to_sse()
                if ev.type in TERMINAL:
                    return
            run.wake.clear()
            if idx < len(run.history):
                continue
            try:
                await asyncio.wait_for(run.wake.wait(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keepalive\n\n"

    def forget(self, run_id: str) -> None:
        self._runs.pop(run_id, None)

    def prune(self, keep: int = 50) -> None:
        finished = [rid for rid, r in self._runs.items() if r.done]
        for rid in finished[:-keep] if len(finished) > keep else []:
            self._runs.pop(rid, None)


bus = EventBus()


def make_emitter(run_id: str):
    def emit(
        type: EventType,
        agent: AgentName | None = None,
        message: str = "",
        data: dict | None = None,
    ) -> None:
        bus.emit(RunEvent(run_id=run_id, type=type, agent=agent, message=message, data=data))

    return emit

"""Builds and runs the 3-agent crew, emitting live events. `run_support_crew` is blocking:
call it from a worker thread (asyncio.to_thread)."""
from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.crew.tasks import build_tasks, decide_final, entry_description, parse_json
from app.crew.tools.logging_tools import LogInput, write_sheet_row, write_text_log
from app.events import make_emitter


def _preview(text: str, n: int = 160) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


def run_support_crew(run_id: str, question: str) -> dict[str, Any]:
    from crewai import Crew, Process

    from app.crew.agents import build_agents

    s = get_settings()
    emit = make_emitter(run_id)
    state: dict[str, Any] = {"assistant": {}, "search": {}, "final": "", "produced_by": "none", "saved": None, "portal_pages": [], "search_error": ""}

    emit("run_started", None, "Run started", {"question": question})

    if not s.openai_api_key:
        emit("error", None, "OPENAI_API_KEY is not set on the server")
        return {"ok": False, "error": "OPENAI_API_KEY is not set"}

    def tool_event(type_, agent, message, data=None):
        if type_ == "tool_result" and agent == "entry":
            state["saved"] = data
        if type_ == "tool_result" and agent == "search" and data:
            state["portal_pages"].extend(data.get("pages_read") or [])
            state["search_error"] = str(data.get("error") or "")
        emit(type_, agent, message, data)

    try:
        agents = build_agents(tool_event)

        def on_assistant(out) -> None:
            parsed = parse_json(getattr(out, "raw", str(out)))
            state["assistant"] = parsed
            ans = str(parsed.get("answer") or "")
            emit("agent_finished", "assistant", "Answer ready" if ans else "No answer in knowledge base",
                 {"output": parsed, "preview": _preview(ans)})
            emit("handoff", "assistant", "Assistant → Search Assistant",
                 {"from": "assistant", "to": "search", "payload_preview": _preview(ans or "nothing found")})
            emit("agent_started", "search", "Checking the live portal…")

        def on_search(out) -> None:
            parsed = parse_json(getattr(out, "raw", str(out)))
            if not state["portal_pages"]:
                # The portal was never actually read (search failed / no results). Whatever the
                # agent wrote is not portal evidence - often it just echoes the Assistant's answer.
                parsed = {"answer": "", "sources": []}
            else:
                parsed["sources"] = [u for u in map(str, parsed.get("sources") or []) if u in state["portal_pages"]]
            state["search"] = parsed
            final, by = decide_final(state["assistant"], parsed, s.confidence_threshold, s.should_append_web_context)
            state["final"], state["produced_by"] = final, by
            parsed["used_as_fallback"] = by == "search"
            emit("agent_finished", "search", "Portal check done", {"output": parsed, "preview": _preview(str(parsed.get("answer") or ""))})
            emit("handoff", "search", "Search Assistant → Entry Agent",
                 {"from": "search", "to": "entry", "payload_preview": _preview(final)})
            tasks["entry"].description = entry_description(
                run_id,
                question,
                str(state["assistant"].get("answer") or ""),
                str(parsed.get("answer") or ""),
                final,
                "ok" if by != "none" else "no_answer",
            )
            emit("agent_started", "entry", "Preparing the log record…")

        def on_entry(out) -> None:
            emit("agent_finished", "entry", "Record saved", {"output": parse_json(getattr(out, "raw", str(out)))})

        tasks = build_tasks(
            agents, question, run_id, {"assistant": on_assistant, "search": on_search, "entry": on_entry}
        )
        crew = Crew(
            agents=list(agents.values()),
            tasks=[tasks["assistant"], tasks["search"], tasks["entry"]],
            process=Process.sequential,
            memory=False,
            verbose=False,
        )

        emit("agent_started", "assistant", "Looking in the knowledge base…")
        crew.kickoff()

        # Safety net: if the Entry Agent never called the tool, save deterministically.
        if state["saved"] is None:
            rec = LogInput(
                run_id=run_id,
                question=question,
                assistant_answer=str(state["assistant"].get("answer") or ""),
                search_answer=str(state["search"].get("answer") or ""),
                final_answer=state["final"],
                status="ok" if state["produced_by"] != "none" else "no_answer",
            )
            saved_text = write_text_log(rec)
            saved_sheet, _, note = write_sheet_row(rec)
            emit("tool_result", "entry", f"Saved by fallback ({'sheet ok' if saved_sheet else note})",
                 {"saved_text": saved_text, "saved_sheet": saved_sheet})

        sources = list(dict.fromkeys(
            [*map(str, state["assistant"].get("sources") or []), *map(str, state["search"].get("sources") or [])]
        ))
        result = {
            "ok": True,
            "final_answer": state["final"],
            "produced_by": state["produced_by"],
            "sources": sources,
            "assistant": state["assistant"],
            "search": state["search"],
            "search_error": "" if state["portal_pages"] else state["search_error"],
        }
        emit("run_finished", None, "Run finished", result)
        return result
    except Exception as e:  # any crew failure must surface as an event, never hang the stream
        emit("error", None, f"Run failed: {str(e)[:300]}")
        return {"ok": False, "error": str(e)}

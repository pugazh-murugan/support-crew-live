from __future__ import annotations

import json
import re
from typing import Any, Callable

from crewai import Agent, Task


def parse_json(raw: str) -> dict[str, Any]:
    """Extract the first JSON object from an LLM response; return {} if none."""
    if not raw:
        return {}
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return {}
        text = text[start : end + 1]
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        return {}


def decide_final(assistant: dict, search: dict, threshold: float, append_context: bool = True) -> tuple[str, str]:
    """Deterministic merge rule. Returns (final_answer, produced_by)."""
    a_ans = str(assistant.get("answer") or "").strip()
    try:
        conf = float(assistant.get("confidence") or 0)
    except (TypeError, ValueError):
        conf = 0.0
    s_ans = str(search.get("answer") or "").strip()

    if a_ans and conf >= threshold:
        if s_ans and append_context:
            return f"{a_ans}\n\nAdditional context from the live portal: {s_ans}", "assistant"
        return a_ans, "assistant"
    if s_ans:
        return s_ans, "search"
    if a_ans:
        return (
            f"{a_ans}\n\n(Low confidence - the live portal had nothing to confirm this. "
            "Please verify with our support team.)",
            "assistant",
        )
    return (
        "I couldn't find a reliable answer to that question. Please contact our support team directly.",
        "none",
    )


def build_tasks(
    agents: dict[str, Agent],
    question: str,
    run_id: str,
    callbacks: dict[str, Callable],
) -> dict[str, Task]:
    t1 = Task(
        description=(
            f"Customer question: {question}\n\n"
            "Use the knowledge_base_search tool (you may refine the query once) and answer ONLY from "
            "the returned chunks. If nothing relevant is returned, do not guess.\n"
            "Confidence guide: 0.8-1.0 if the chunks state the answer directly; 0.5-0.8 if it is only "
            "partly covered or needs inference; below 0.5 if the chunks are barely related."
        ),
        expected_output=(
            'A JSON object only: {"answer": string, "confidence": number between 0 and 1, '
            '"sources": [string]}. If nothing relevant: {"answer": "", "confidence": 0, "sources": []}.'
        ),
        agent=agents["assistant"],
        callback=callbacks["assistant"],
    )

    t2 = Task(
        description=(
            f"Customer question: {question}\n\n"
            "The Support Assistant's JSON result is in your context. Use the portal_live_search tool to "
            "search the live portal. If the Assistant's answer is empty or its confidence is low, give the "
            "best answer you can from the portal pages (this is the fallback). Otherwise provide only "
            "supporting or corrective context, or an empty answer if the portal adds nothing."
        ),
        expected_output=(
            'A JSON object only: {"answer": string, "sources": [string], "used_as_fallback": boolean}. '
            "Only use facts from the pages you read."
        ),
        agent=agents["search"],
        context=[t1],
        callback=callbacks["search"],
    )

    t3 = Task(
        description=f"Save the support record for run_id={run_id}. (Details are filled in once earlier steps finish.)",
        expected_output='A JSON object only: {"saved_text": boolean, "saved_sheet": boolean, "row_number": number or null}',
        agent=agents["entry"],
        context=[t1, t2],
        callback=callbacks["entry"],
    )
    return {"assistant": t1, "search": t2, "entry": t3}


def entry_description(run_id: str, question: str, assistant_answer: str, search_answer: str, final_answer: str, status: str) -> str:
    return (
        "Call the save_support_record tool exactly once with these values, copied verbatim:\n"
        f"run_id: {json.dumps(run_id)}\n"
        f"question: {json.dumps(question)}\n"
        f"assistant_answer: {json.dumps(assistant_answer)}\n"
        f"search_answer: {json.dumps(search_answer)}\n"
        f"final_answer: {json.dumps(final_answer)}\n"
        f"status: {json.dumps(status)}\n"
        "Then report the tool's result."
    )

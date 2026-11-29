from __future__ import annotations

import json
from typing import Callable, Optional

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from app.config import get_settings
from app.rag import store
from app.rag.ingest import embed


class RagInput(BaseModel):
    query: str = Field(..., description="The customer's support question")


def run_rag_search(query: str, k: int = 5) -> dict:
    s = get_settings()
    try:
        vec = embed([query])[0]
        hits = store.search(vec, k=k)
    except Exception as e:  # OpenAI/LanceDB failure must not crash the run
        return {"ok": False, "error": f"Knowledge base search failed: {e}", "chunks": []}
    relevant = [h for h in hits if h["score"] >= s.rag_min_score]
    return {"ok": True, "chunks": relevant, "total_hits": len(hits)}


class KnowledgeBaseTool(BaseTool):
    name: str = "knowledge_base_search"
    description: str = (
        "Search the internal support knowledge base (scraped portal + uploaded files). "
        "Returns relevant text chunks with source and similarity score."
    )
    args_schema: type[BaseModel] = RagInput
    on_event: Optional[Callable] = None

    def _run(self, query: str) -> str:
        if self.on_event:
            self.on_event("tool_called", "assistant", "Searching knowledge base…", {"query": query})
        result = run_rag_search(query)
        n = len(result["chunks"])
        if self.on_event:
            msg = f"Found {n} relevant chunk{'s' if n != 1 else ''}" if result["ok"] else result["error"]
            self.on_event("tool_result", "assistant", msg, {"chunks": n})
        if not result["ok"]:
            return json.dumps(result)
        if n == 0:
            return json.dumps({"chunks": [], "note": "No relevant knowledge found."})
        return json.dumps({"chunks": result["chunks"]})

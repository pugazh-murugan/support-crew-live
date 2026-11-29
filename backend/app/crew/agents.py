from __future__ import annotations

from typing import Callable

from crewai import Agent, LLM

from app.config import get_settings
from app.crew.tools.logging_tools import SaveSupportRecordTool
from app.crew.tools.portal_search_tool import PortalSearchTool
from app.crew.tools.rag_tool import KnowledgeBaseTool


def build_llm() -> LLM:
    s = get_settings()
    return LLM(model=f"openai/{s.openai_model}", api_key=s.openai_api_key, temperature=0.1)


def build_agents(on_event: Callable) -> dict[str, Agent]:
    llm = build_llm()

    assistant = Agent(
        role="Support Assistant",
        goal="Answer customer support questions using only the internal knowledge base.",
        backstory=(
            "You are a precise support specialist. You only state facts found in the knowledge base "
            "and you are honest when it does not contain the answer."
        ),
        tools=[KnowledgeBaseTool(on_event=on_event)],
        llm=llm,
        verbose=False,
        allow_delegation=False,
        max_iter=4,
    )

    search = Agent(
        role="Portal Search Specialist",
        goal="Find or verify the answer on the live support portal.",
        backstory=(
            "You browse the live support portal. You rely only on the pages you read and always "
            "cite the URLs you used."
        ),
        tools=[PortalSearchTool(on_event=on_event)],
        llm=llm,
        verbose=False,
        allow_delegation=False,
        max_iter=4,
    )

    entry = Agent(
        role="Support Logger",
        goal="Record each support interaction exactly as provided.",
        backstory="You are a meticulous record keeper. You never rewrite or embellish the text you log.",
        tools=[SaveSupportRecordTool(on_event=on_event)],
        llm=llm,
        verbose=False,
        allow_delegation=False,
        max_iter=3,
    )
    return {"assistant": assistant, "search": search, "entry": entry}

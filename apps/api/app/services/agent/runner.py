import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Employee
from app.db.models.enums import ActivityStatus
from app.services.agent.prompt import ABSTENTION, SYSTEM_PROMPT
from app.services.agent.tools import (
    DATABASE_TOOLS,
    Retriever,
    execute_tool,
    parse_arguments,
    tool_definitions,
)
from app.services.llm.types import LLMResult, ToolCallRequest


@dataclass
class RecordedCall:
    name: str
    arguments: dict[str, Any]
    output: dict[str, Any]
    status: ActivityStatus
    latency_ms: int


@dataclass
class AgentTurn:
    answer: str
    sources: list[dict[str, Any]]
    calls: list[RecordedCall] = field(default_factory=list)
    pending_action: dict[str, Any] | None = None


def run_turn(
    history: list[dict[str, str]],
    *,
    llm,
    session: Session,
    employee: Employee,
    retriever: Retriever,
    conversation_id: uuid.UUID | None = None,
) -> AgentTurn:
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
    tools = tool_definitions()
    calls: list[RecordedCall] = []
    sources: list[dict[str, Any]] = []
    pending_action: dict[str, Any] | None = None
    saw_passages = False
    saw_empty_search = False
    saw_database = False
    rounds = get_settings().agent_max_tool_rounds

    for _round in range(rounds):
        result = llm.complete(messages, tools)
        if not result.tool_calls:
            answer = (result.content or "").strip() or ABSTENTION
            return _finish(
                answer, sources, calls, saw_passages, saw_empty_search, saw_database, pending_action
            )
        messages.append(_assistant_message(result))
        for call in result.tool_calls:
            recorded, new_sources, flags, prepared = _run_call(
                call,
                session=session,
                employee=employee,
                retriever=retriever,
                conversation_id=conversation_id,
            )
            calls.append(recorded)
            sources = _merge_sources(sources, new_sources)
            if prepared is not None:
                pending_action = prepared
            saw_passages = saw_passages or flags[0]
            saw_empty_search = saw_empty_search or flags[1]
            saw_database = saw_database or flags[2]
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(recorded.output, default=str),
                }
            )

    final = llm.complete(messages, None)
    answer = (final.content or "").strip() or ABSTENTION
    return _finish(answer, sources, calls, saw_passages, saw_empty_search, saw_database, pending_action)


def _run_call(
    call: ToolCallRequest,
    *,
    session,
    employee,
    retriever,
    conversation_id,
) -> tuple[RecordedCall, list[dict], tuple[bool, bool, bool], dict | None]:
    started = time.perf_counter()
    arguments, parse_error = parse_arguments(call.arguments)
    prepared: dict | None = None
    if parse_error is not None or arguments is None:
        outcome_output = {"error": parse_error or "Tool arguments must be a JSON object."}
        status = ActivityStatus.ERROR
        sources: list[dict] = []
        flags = (False, False, False)
        stored_arguments: dict[str, Any] = {}
    else:
        outcome = execute_tool(
            call.name,
            arguments,
            session=session,
            employee=employee,
            retriever=retriever,
            conversation_id=conversation_id,
        )
        outcome_output = outcome.output
        status = outcome.status
        sources = outcome.sources
        stored_arguments = arguments
        passages = outcome.output.get("passages") if call.name == "search_knowledge_base" else None
        flags = (
            bool(passages),
            call.name == "search_knowledge_base" and not passages and status == ActivityStatus.SUCCESS,
            call.name in DATABASE_TOOLS and status == ActivityStatus.SUCCESS,
        )
        candidate = outcome.output.get("pending_action")
        if isinstance(candidate, dict):
            prepared = candidate
    elapsed = int((time.perf_counter() - started) * 1000)
    return (
        RecordedCall(call.name, stored_arguments, outcome_output, status, elapsed),
        sources,
        flags,
        prepared,
    )


def _finish(answer, sources, calls, saw_passages, saw_empty_search, saw_database, pending_action) -> AgentTurn:
    if saw_empty_search and not saw_passages and not saw_database:
        return AgentTurn(answer=ABSTENTION, sources=[], calls=calls, pending_action=pending_action)
    if not saw_database and _refuses(answer):
        return AgentTurn(answer=ABSTENTION, sources=[], calls=calls, pending_action=pending_action)
    return AgentTurn(answer=answer, sources=sources, calls=calls, pending_action=pending_action)


def _refuses(answer: str) -> bool:
    text = answer.lower()
    markers = (
        "does not contain",
        "doesn't contain",
        "do not contain",
        "not in the knowledge base",
        "knowledge base does not",
        "can't share",
        "cannot share",
        "can not share",
    )
    return any(marker in text for marker in markers)


def _assistant_message(result: LLMResult) -> dict:
    return {
        "role": "assistant",
        "content": result.content or "",
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": call.arguments},
            }
            for call in result.tool_calls
        ],
    }


def _merge_sources(current: list[dict], new_sources: list[dict]) -> list[dict]:
    seen = {item.get("chunk_id") for item in current}
    merged = list(current)
    for source in new_sources:
        if source.get("chunk_id") in seen:
            continue
        seen.add(source.get("chunk_id"))
        merged.append(dict(source))
    return merged

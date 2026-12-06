from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_employee, get_db
from app.core.errors import AppError
from app.db.models import Employee
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.agent.chat import answer_message
from app.services.agent.tools import Retriever, default_retriever
from app.services.llm.groq_client import GroqLLM
from app.services.llm.types import LLMError

router = APIRouter(prefix="/chat")

_LLM_STATUS = {
    "missing_api_key": (503, "llm_not_configured"),
    "rate_limited": (429, "llm_rate_limited"),
    "timeout": (504, "llm_timeout"),
    "unavailable": (502, "llm_unavailable"),
}


def get_llm() -> GroqLLM:
    try:
        return GroqLLM.from_settings()
    except LLMError as exc:
        status, code = _LLM_STATUS.get(exc.code, (502, "llm_unavailable"))
        raise AppError(status, code, exc.message) from exc


def get_retriever() -> Retriever:
    return default_retriever


@router.post("", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    employee: Employee = Depends(get_current_employee),
    db: Session = Depends(get_db),
    llm: GroqLLM = Depends(get_llm),
    retriever: Retriever = Depends(get_retriever),
) -> ChatResponse:
    try:
        payload = answer_message(
            db,
            employee,
            body.message,
            body.conversation_id,
            llm=llm,
            retriever=retriever,
        )
    except LLMError as exc:
        status, code = _LLM_STATUS.get(exc.code, (502, "llm_unavailable"))
        raise AppError(status, code, exc.message) from exc
    return ChatResponse.model_validate(payload)

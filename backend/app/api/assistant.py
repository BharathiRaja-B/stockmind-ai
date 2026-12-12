from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.assistant.service import chat, get_conversation
from app.core.config import get_settings
from app.db.session import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.assistant.providers import LLMProviderError

router = APIRouter(prefix="/assistant", tags=["ai-assistant"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=6000)
    symbols: list[str] = Field(default_factory=list, max_length=2)
    exchange: str = Field(default="NSE", min_length=2, max_length=16)
    mode: Literal["beginner", "analyst"] = "beginner"
    conversation_id: str | None = Field(default=None, max_length=36)

    @field_validator("symbols")
    @classmethod
    def clean_symbols(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip().upper() for value in values if value.strip()]
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Duplicate symbols are not allowed")
        return cleaned


@router.post("/chat")
def assistant_chat(request: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    try:
        return chat(db, message=request.message.strip(), symbols=request.symbols,
                    exchange=request.exchange.upper(), mode=request.mode,
                    conversation_id=request.conversation_id, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(404 if "not found" in str(exc).lower() else 422, str(exc)) from exc
    except LLMProviderError as exc:
        db.rollback()
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(500, f"Assistant request failed: {type(exc).__name__}") from exc


@router.get("/conversations/{conversation_id}")
def assistant_conversation(conversation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    try:
        return get_conversation(db, conversation_id, user.id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/status")
def assistant_status(user: User = Depends(get_current_user)) -> dict:
    settings = get_settings()
    enabled = settings.llm_provider.lower() == "openai_compatible"
    return {"llm_enabled": enabled, "provider": settings.llm_provider,
            "model": settings.llm_model if enabled else None,
            "mode": "llm_grounded" if enabled else "offline_grounded",
            "api_key_configured": bool(settings.llm_api_key) if enabled else None,
            "note": "The API key is never returned. Offline mode uses retrieved facts and a small educational glossary; it does not pretend to be an LLM."}

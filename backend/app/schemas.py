"""Input and output validation."""
from typing import Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class OverrideRequest(BaseModel):
    field: Literal["category", "priority", "outcome"]
    value: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=5, max_length=500)


class ChatResponse(BaseModel):
    conversation_id: int
    masked_message: str
    reply: str
    outcome: str
    category: str
    priority: str
    article_id: str | None
    ticket_id: str | None
    reason: str

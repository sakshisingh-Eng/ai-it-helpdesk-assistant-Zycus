"""HTTP routes. Thin layer: validate input, find the user, call the services."""
import logging

from fastapi import APIRouter, Header, HTTPException

from app.db import database
from app.schemas import ChatRequest, ChatResponse, OverrideRequest
from app.services import chat, tickets
from app.services.safety import mask_secrets
from app.services.settings import directory, get_user, rules

router = APIRouter(prefix="/api")
log = logging.getLogger("helpdesk")

# MOCK agent login for the dashboard. In production: SSO + a helpdesk-agent role.
HELPDESK_AGENTS = {"helpdesk.lead"}


def current_user(x_mock_user: str | None) -> dict:
    """MOCK LOGIN: the browser sends the selected user in the X-Mock-User header.
    In production this would come from SSO, never from the message text."""
    user = get_user(x_mock_user or "")
    if user is None:
        raise HTTPException(status_code=401, detail="Unknown or missing user.")
    return user


@router.get("/users")
def list_users():
    return directory()["users"]


@router.get("/me")
def me(x_mock_user: str | None = Header(default=None)):
    user = current_user(x_mock_user)
    return {**user, "open_tickets": tickets.open_tickets_for(user["id"])}


@router.post("/chat", response_model=ChatResponse)
def post_chat(body: ChatRequest, x_mock_user: str | None = Header(default=None)):
    user = current_user(x_mock_user)
    try:
        record = chat.handle_message(user, body.message)
    except Exception as exc:
        # Never let a traceback (which could quote the message) reach logs or the user.
        log.error("Chat flow failed: %s", type(exc).__name__)
        raise HTTPException(status_code=500,
                            detail="Something went wrong. Please try again or contact IT.") from None
    return ChatResponse(conversation_id=record["id"], **{
        k: record[k] for k in ("masked_message", "reply", "outcome", "category", "priority",
                               "article_id", "ticket_id", "reason")})


@router.get("/conversations")
def list_conversations():
    return database.list_conversations()


@router.get("/tickets")
def list_tickets():
    return database.list_tickets()


@router.get("/options")
def override_options():
    """Allowed values for overrides, so the dashboard doesn't hardcode them."""
    return {"category": [c["name"] for c in rules()["categories"]],
            "priority": rules()["priorities"], "outcome": chat.OUTCOMES}


@router.post("/conversations/{conversation_id}/override")
def override(conversation_id: int, body: OverrideRequest,
             x_mock_agent: str | None = Header(default=None)):
    if x_mock_agent not in HELPDESK_AGENTS:
        raise HTTPException(status_code=403, detail="Only helpdesk agents can override.")
    allowed = override_options()[body.field]
    if body.value not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid {body.field}.")
    reason = mask_secrets(body.reason.strip()).text  # agents can paste secrets too
    if len(reason) < 5:
        raise HTTPException(status_code=400, detail="A reason of at least 5 characters is required.")
    try:
        return database.override(conversation_id, x_mock_agent, body.field, body.value, reason)
    except LookupError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None


@router.get("/audit")
def audit():
    return database.list_audit()

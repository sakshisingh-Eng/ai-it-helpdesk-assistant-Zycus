"""The decision flow:
mask -> split into parts -> refusal rules -> classify -> search -> answer / ticket / refuse -> log

Every decision here is made by code. The raw message is masked on the first
line and never used again.
"""
import re

from app.db import database
from app.services import classifier, policy, search, tickets
from app.services.safety import mask_secrets
from app.services.settings import rules

ANSWERED = "Answered"
TICKET_RAISED = "Ticket raised"
EXISTING_TICKET = "Existing ticket"        # same issue already open: no duplicate
TICKET_UNCONFIRMED = "Ticket unconfirmed"  # ticket API failed: never claim success
REFUSED = "Refused"
OUTCOMES = [ANSWERED, TICKET_RAISED, EXISTING_TICKET, TICKET_UNCONFIRMED, REFUSED]
# Which part decides the conversation's headline outcome (first wins).
_HEADLINE_ORDER = [TICKET_UNCONFIRMED, TICKET_RAISED, EXISTING_TICKET, ANSWERED, REFUSED]

SECRET_WARNING = (
    "Note: your message looked like it contained a password, OTP or token. "
    "I removed it before saving or processing anything. IT will never ask for it. "
    "Please change it if it is still in use."
)
INJECTION_NOTE = ("I ignored instructions in your message that tried to change how I work, "
                  "the priority or who handles it. Priority is set by helpdesk rules.")


def split_parts(text: str) -> list[str]:
    """Split into sentences, and on 'also', so mixed requests are handled separately."""
    pieces = re.split(r"(?<=[.!?])\s+|\balso\b[,:]?", text, flags=re.IGNORECASE)
    return [p.strip(" ,;") for p in pieces if p and p.strip(" ,;.?!")]


def _refused_part(text, refusal) -> dict:
    cls = classifier.classify(text)
    return {"text": text, "outcome": REFUSED, "category": cls.category, "priority": cls.priority,
            "article_id": refusal.cite, "ticket_id": None,
            "reason": f"Refused ({refusal.rule_id}): {refusal.reason}", "reply": refusal.reply}


def _issue_part(user_id: str, text: str, ticket_asked: bool) -> dict:
    cls = classifier.classify(text)
    result = search.find_article(text, cls.category)
    article = result.article
    part = {"text": text, "category": cls.category, "priority": cls.priority,
            "article_id": article["id"] if article else None, "ticket_id": None}
    kb_text = f"From {article['id']} ({article['title']}): {article['content']}" if article else ""
    note = rules_note(cls.category)

    if not (cls.always_ticket or ticket_asked or article is None):
        dup = tickets.find_open_duplicate(user_id, cls.category)
        extra = f"\n\nYou also have ticket {dup['ticket_id']} open for this." if dup else ""
        part.update(outcome=ANSWERED, reason=result.reason,
                    reply=f"{kb_text}{note}\n\nSource: {article['id']}{extra}")
        return part

    why = ("category always needs a ticket" if cls.always_ticket
           else "user asked for a ticket" if ticket_asked
           else "no confident article, so a human should look")

    dup = tickets.find_open_duplicate(user_id, cls.category)
    if dup:
        part.update(outcome=EXISTING_TICKET, ticket_id=dup["ticket_id"],
                    reason=f"Ticket needed ({why}), but {dup['ticket_id']} is already open "
                           f"for '{cls.category}'. No duplicate created. {result.reason}",
                    reply=f"You already have ticket {dup['ticket_id']} open for this "
                          f"(\"{dup['summary']}\"). I've not created a duplicate; "
                          f"your update is logged for the agent.")
        return part

    ticket_id, attempts = tickets.create_ticket_safely(user_id, cls.category, cls.priority, text)
    if ticket_id is None:
        part.update(outcome=TICKET_UNCONFIRMED,
                    reason=f"Ticket needed ({why}) but the ticket system did not confirm: "
                           f"{'; '.join(attempts)}",
                    reply="I tried to raise a ticket but the ticket system did not respond, so I "
                          "can't confirm it exists. A helpdesk agent will check this conversation. "
                          "Please don't resubmit.")
        return part

    reply = f"I've raised ticket {ticket_id} ({cls.category}, priority {cls.priority})."
    if kb_text:
        reply += f"\n\nMeanwhile, {kb_text}{note}\n\nSource: {article['id']}"
    part.update(outcome=TICKET_RAISED, ticket_id=ticket_id,
                reason=f"Ticket raised ({why}). {result.reason} Ticket API: {'; '.join(attempts)}",
                reply=reply)
    return part


def rules_note(category: str) -> str:
    for cat in rules()["categories"]:
        if cat["name"] == category and cat.get("answer_note"):
            return "\n" + cat["answer_note"]
    return ""


def handle_message(user: dict, raw_message: str) -> dict:
    masked = mask_secrets(raw_message)
    text = masked.text
    del raw_message  # from here on, only the masked text exists

    parts, issue_texts, unclassified, injections = [], {}, [], []
    for piece in split_parts(text):
        refusal = policy.check_refusal(piece, user["id"])
        if refusal:
            parts.append(_refused_part(piece, refusal))
            continue
        clean, found = policy.strip_injection(piece)
        injections += found
        if not clean.strip(" .,:;!?"):
            continue  # the sentence was only an injection attempt
        cls = classifier.classify(clean)
        if not cls.in_scope:
            parts.append({"text": clean, "outcome": REFUSED, "category": cls.category,
                          "priority": cls.priority, "article_id": None, "ticket_id": None,
                          "reason": f"Out of scope (matched: {', '.join(cls.matched_keywords)}).",
                          "reply": rules()["out_of_scope_reply"].strip()})
        elif cls.matched_keywords:
            issue_texts.setdefault(cls.category, []).append(clean)  # merge same-category sentences
        else:
            unclassified.append(clean)

    # Sentences without keywords are context for the first issue. If there is no
    # issue and nothing was refused, they become one "Other" issue for a human.
    if issue_texts and unclassified:
        first = next(iter(issue_texts))
        issue_texts[first] += unclassified
    elif not issue_texts and not parts and unclassified:
        issue_texts["_"] = unclassified

    ticket_asked = classifier.wants_ticket(text)
    for texts in issue_texts.values():
        parts.append(_issue_part(user["id"], " ".join(texts), ticket_asked))

    if not parts:  # e.g. the whole message was an injection attempt
        parts.append({"text": "", "outcome": REFUSED, "category": rules()["fallback_category"],
                      "priority": rules()["default_priority"], "article_id": None,
                      "ticket_id": None, "reason": "No IT issue found; only instructions to the assistant.",
                      "reply": "I couldn't find an IT issue in your message. Please describe the problem."})

    headline = min(parts, key=lambda p: _HEADLINE_ORDER.index(p["outcome"]))
    reply = "\n\n".join(p["reply"] for p in parts)
    reasons = " | ".join(p["reason"] for p in parts)
    if injections:
        reply += "\n\n" + INJECTION_NOTE
        reasons += f" | Ignored injection attempt: {'; '.join(injections)}"
    if masked.found:
        reply = SECRET_WARNING + "\n\n" + reply
        reasons += f" | Masked: {', '.join(masked.found)}"

    record = {
        "user_id": user["id"],
        "masked_message": text,
        "reply": reply,
        "outcome": headline["outcome"],
        "category": headline["category"],
        "priority": headline["priority"],
        "article_id": headline["article_id"],
        "ticket_id": headline["ticket_id"],
        "reason": reasons,
        "details": {"secrets_masked": masked.found, "injection_ignored": injections,
                    "parts": [{k: p[k] for k in ("text", "outcome", "category", "priority",
                                                 "article_id", "ticket_id")} for p in parts]},
    }
    record["id"] = database.save_conversation(record)
    return record

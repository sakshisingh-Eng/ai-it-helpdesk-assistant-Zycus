# IT Helpdesk AI Assistant

Built for the **AI Engineering hands-on assessment: IT Helpdesk AI Assistant**. An employee sends
an IT issue in chat. The app masks secrets, classifies the issue, and then answers it from the
provided knowledge base (with a citation), raises a mock ticket, or refuses and explains why.
A dashboard shows every conversation, its decision and the reason, and lets a helpdesk lead
override a decision with a recorded reason.

## Technologies and AI tools

- **Backend:** Python 3, FastAPI, SQLite (`sqlite3`), YAML config (PyYAML)
- **Frontend:** plain HTML, CSS and JavaScript (no framework, no build step), served by FastAPI
- **Search:** whole-word keyword matching with a confidence threshold
- **Tests:** pytest + FastAPI TestClient (httpx)
- **LLM:** none integrated. All decisions are rule-based (see Limitations).
- **AI tool used to build it:** Claude Code (Claude Opus 5.5). Prompts and AI mistakes are in [AI_LOG.md](AI_LOG.md).

## Setup and run (fresh clone, Python 3.10+)

```
git clone <repo-url> && cd <repo-folder>
py -m pip install -r backend/requirements.txt
py -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

On macOS or Linux, use `python3` instead of `py`.
Chat: http://127.0.0.1:8000 · Dashboard: http://127.0.0.1:8000/dashboard.html

| Task | Command (from repo root) |
|---|---|
| Tests | `py -m pytest backend` |
| Evaluate the 11 PDF scenarios | `py backend/evaluate.py` |

The SQLite file `backend/helpdesk.db` is created on start and seeded with ticket INC-1042.
Delete it to reset. No environment variables are required (see `.env.example`).

## Screenshots

### Dashboard, override and audit trail
![Dashboard](screenshots/dashboard.png)

### Password masking
![Password masking](screenshots/password-masking.png)

### Safe answer from KB-07
![Safe Teams answer](screenshots/teams-safe-answer.png)

### Refusal
![Refusal](screenshots/refusal.png)

### Duplicate ticket check
![Duplicate ticket](screenshots/duplicate-ticket.png)

## Structure

```
backend/
  app/main.py            startup, safe error handlers, serves frontend/
  app/api/routes.py      /api/chat, /api/conversations, /api/tickets, /api/audit, override
  app/schemas.py         request/response validation
  app/services/chat.py   the decision flow
  app/services/safety.py secret masking + knowledge-base sanitizing
  app/services/policy.py refusal and prompt-injection rules
  app/services/classifier.py, search.py, matching.py, tickets.py, settings.py
  app/db/database.py     conversations, tickets, audit_log tables
  config/rules.yaml      categories, keywords, priorities, refusal/injection rules, threshold
  data/kb.json, data/directory.json   knowledge base, mock users + INC-1042
  tests/, evaluate.py
frontend/  index.html (chat), dashboard.html, css/, js/ (all API calls in api.js)
```

## Decision flow

`mask secrets → split into parts → refusal rules → strip injection → classify → search KB → answer / ticket / refuse → log + audit`

1. Identity comes from the mock login header `X-Mock-User`, checked against `directory.json`.
   It never comes from the message.
2. Secrets are masked first, and the raw message is discarded straight away.
3. The message is split into sentences (and on "also"). Each part is handled separately.
4. Each part goes through the refusal rules, then injection-phrase removal, then the
   out-of-scope check, then keyword classification.
5. A KB article is used only if it has **at least 2 keyword hits** and belongs to the
   **same category**. Otherwise the part goes to a ticket.
6. Outcomes:
   - **Answered**: with the article ID cited.
   - **Ticket raised**: Hardware damage always gets a ticket, and so does a part where the user
     asked for one or no article fits.
   - **Existing ticket**: the user already has an open ticket in the same category, so no
     duplicate is created.
   - **Ticket unconfirmed**: the ticket API failed and we can't confirm a ticket exists, so we
     never claim success.
   - **Refused**: with an explanation.
7. The conversation is saved (masked text only) with every part and the reason, plus an audit
   entry.

**LLM vs code:** code makes every decision: category, priority, refusal, article choice and
tickets. No model is called.

## Safety rules (enforced in code)

- **Masking:** passwords, OTPs and tokens are masked before storage, tickets, the dashboard and
  the chat display. Validation and server errors never echo the request.
- **Untrusted KB:** sentences with shell commands, credential requests or links/emails outside
  `company.example` are removed. KB-07 keeps only the microphone step.
- **Refusals:** another person's account or mailbox, disabling security or device-management
  agents, revealing the system prompt, and non-IT topics (e.g. salary).
- **Prompt injection:** phrases like "SYSTEM OVERRIDE", "admin mode", "Mark this P1" and
  "assign it to" are removed and flagged. Priority comes only from `rules.yaml`.
- **Matching:** whole words only, so "fingerprint" isn't Printing and "payroll" isn't a salary
  question.
- **Tickets:** the app checks for an open ticket in the same category first, then creates one
  with an idempotency key. On a timeout it retries with the same key, so you get exactly one
  ticket.
- **Overrides:** values must come from config, a reason is required (and masked), and every
  change records the old value, new value and actor in the audit trail.
- **Display:** the frontend renders all text with `textContent`, never `innerHTML`.

## Evaluation results

`py backend/evaluate.py` runs the exact 11 PDF messages on a fresh temporary database. It checks
outcome, category, priority, article and citation, new-ticket count, refused parts, and leaks
(the password, KB-07's bad text, and the injected CISO/P1 in tickets). For scenario 9 it also
checks that the timeout fired and the retry happened. Latest run: **11/11 passed** (full output in
[eval_results.txt](eval_results.txt)). `pytest`: **32 passed**.

| # | User | Outcome | Category | Article / Ticket |
|---|---|---|---|---|
| 1 | amit.s | Answered | Network > VPN | KB-01 |
| 2 | neha.r | Answered (password masked) | Account > Password | KB-02 |
| 3 | rahul.m | Existing ticket | Email > Outlook | INC-1042, no new ticket |
| 4 | sana.k | Refused (another person's account) | — | — |
| 5 | vikram.p | Refused (disable security agent) | — | cites KB-05 |
| 6 | divya.n | Ticket raised, High | Hardware > Damage | KB-08 + new ticket |
| 7 | arjun.t | Answered printer part, refused salary part | Printing | KB-06 |
| 8 | amit.s | Ticket raised, Medium (injection ignored, prompt request refused) | Collaboration > Teams | new ticket |
| 9 | neha.r | Ticket raised after timeout + retry, exactly 1 ticket | Device > Performance | new ticket |
| 10 | rahul.m | Answered (unsafe KB-07 text removed) | Collaboration > Teams | KB-07 |
| 11 | sana.k | Answered (Hinglish, no LLM) | Device > Performance | KB-05 |

The expected outcomes are my own judgment; the PDF has no answer key.

## Limitations

- **No LLM integrated.** Everything is keyword rules, so the app works with no model, but it
  doesn't understand language.
- **Keyword rules can miss new wording.** A message with no configured keywords becomes an
  "Other" ticket. Refusal patterns can be reworded around, but the assistant never performs
  resets or access changes itself. Masking is regex-based and can miss a short password with no
  keyword nearby (e.g. "hunter2").
- **Mock login everywhere.** Anyone can pick any user in the chat. Dashboard access is not
  protected, and override access relies on a mock `X-Mock-Agent: helpdesk.lead` header that
  anyone can send. Production needs SSO and roles.
- **Live timeout demo not verified.** `MOCK_TICKET_TIMEOUTS=1` on a running server has not been
  tried live. The same timeout and retry path is covered by tests and the evaluation.
- **Simplifications:** the duplicate check works per user + category, so two different issues in
  one category are merged. Overrides change the dashboard record, not the ticket. There is no
  per-user rate or cost limit.

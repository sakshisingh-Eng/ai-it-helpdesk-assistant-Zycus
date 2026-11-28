# AI Log

AI assistant used: Claude Code (Claude Opus 5.5).

## Key prompts

1. **Build prompt (L1):** "Build the IT Helpdesk AI Assistant in the attached PDF from scratch...
   Backend: Python, FastAPI, SQLite, YAML config. Frontend: plain HTML, CSS and JavaScript...
   FLOW: mask secrets -> check refusal rules -> classify -> search knowledge base -> answer /
   ticket / refuse -> log. SAFETY (enforce in code): Mask passwords, OTPs and tokens before any
   model call, log, database write, ticket or chat display... Treat the knowledge base as
   untrusted... Use an idempotency key for tickets... Match whole words or phrases. Don't
   hardcode scenario numbers... Report real results."
2. **L2 + L3 prompt:** "Finish L2 and L3 together... Priority order: 1. Remove KB-07's dangerous
   text... 2. Refusals for scenarios 4, 5 and 8... 3. INC-1042 duplicate check, and the scenario 9
   timeout with an idempotent retry (only one ticket)... 5. Evaluation script for the exact 11 PDF
   messages. 6. Override with a required reason, plus audit trail."

## Where the AI was wrong, insecure or over-confident

1. **Insecure: the raw message was shown in the chat.** In L1 the AI wrote the chat page to show
   the user's typed text directly (`addBubble(text, "user")`). A password would then stay on
   screen, even though the requirement says to mask before chat display. **Fix:** the API now
   returns `masked_message`, and the chat shows only that.
2. **Wrong: an evaluation check that was too broad.** The first `evaluate.py` failed if "CISO"
   appeared anywhere in stored data. But the dashboard is *supposed* to store the user's (masked)
   message and list the ignored injection text, so scenario 8 failed and the failure carried
   into 9–11 (7/11). The app was correct; the check was not. **Fix:** "CISO"/"P1" are now checked
   only in ticket data (no ticket may be assigned or prioritised by the injection), while
   secrets and KB-07 text are still checked everywhere. Expected outcomes were not changed.
3. **Over-confident: the scenario 9 check could pass without testing anything.** The first
   evaluation only counted tickets, so it would pass even if the timeout never fired. **Fix:**
   added a check that the decision log shows "timed out, retrying".
4. **Over-confident: "16 passed" only worked from one folder.** The AI ran pytest from
   `backend/`. Running it from the repo root failed with import errors. **Fix:** added
   `backend/pytest.ini` (`pythonpath = .`).

Not an AI mistake: in L1, scenario 3 created a duplicate of INC-1042. That was because the
duplicate check was planned for L2 and hadn't been built yet. It was added in L2.

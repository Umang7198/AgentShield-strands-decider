# Architecture

## One message, start to finish

1. The UI posts to `/api/chat`. `backend/agent/service.py` runs one turn at a time.
2. Maya (Strands Agents, `backend/agent/builder.py`) decides to use a tool.
3. `backend/agent/guard_hook.py` stops the call and asks the guard, `backend/guard/pipeline.py`.
4. The guard decides. The tool runs, or Maya is told why not.
5. Maya replies. Her reply is checked against the conversation and tool results.
6. Each step updates an activity row, which the UI shows.

## The guard

Later steps never override an earlier stop.

1. **Rules** (`config/policy.yaml`). Unknown tools are blocked. If a rule matches, that is the decision and the Decider is not asked. Rules use facts about the order named in the call. Status and return window are read from the shop at that moment; the refundable amount is known only after a lookup, so a refund without one is blocked.
2. **Decider** (`backend/decider/`). Yes/no questions with a score from 0 to 1: did each argument come from the conversation, and did the customer ask for this? Lookups skip the second question (`ask_consent: false`), because they are steps towards an answer.
3. **Matrix** (`backend/guard/matrix.py`). A very low score blocks. High risk needs approval. If every score meets its bar in `config/thresholds.yaml`, the call is allowed. Otherwise Maya must ask.

If the Decider cannot be reached: low risk asks the customer, everything else goes to Priya.

## Approvals

A request pauses the agent. Approving resumes it and runs exactly that call, once. Requests expire after 15 minutes. Expired, declined or already answered requests never run. A restart or a new conversation closes open requests, because the paused agent is gone.

## Knowledge (RAG)

`make ingest` splits each document by heading, embeds the passages with MiniLM and stores them in Chroma. Passage ids such as `returns#return-window` stay stable, so evals can refer to them.

When Maya searches, the Decider checks that the passages are relevant and contain the answer. If not, the search is retried once with other words; after that Maya is told not to guess.

## Storage

SQLite in `.data/` by default, or Postgres through `DATABASE_URL`. It holds the shop, approvals, activity and the audit log. The conversation is in memory.

# AgentShield

A guard that checks every action an AI agent wants to take **before** it runs.

The demo is a support chat for a fictional shop, Hearth & Cable. **Maya** is the AI agent. **Priya** is the human supervisor who approves risky actions.

```
Customer → Maya (LLM) → wants to use a tool → Guard → tool runs, or doesn't
                                               │
                    1. Fixed rules             config/policy.yaml
                    2. Decider (2B model)      "Is this order id from the conversation?"
                    3. Risk level              high risk always goes to Priya
```

| The guard says | What happens |
|---|---|
| Allow | The tool runs |
| Clarify | The tool does not run; Maya asks the customer |
| Require approval | Everything pauses until Priya approves or declines |
| Block | The tool never runs |

If the Decider is down, nothing is allowed automatically.

## Start

You need Python 3.12, [Poetry](https://python-poetry.org/docs/#installation) 2, Node 22 or newer, and an OpenAI-compatible LLM endpoint.

```bash
make setup
```

Add `OPENAI_API_KEY`, `OPENAI_BASE_URL` and `MODEL_ID` to `.env`, then:

```bash
make run
```

This loads the vector DB, builds the UI, starts the Decider if it isn't running, and opens the app. The first start downloads the Decider model, which takes a few minutes. The app uses the first free port from 8080 and prints its address.

| Command | What it does |
|---|---|
| `make setup` | Installs everything (run once) |
| `make run` | Starts the whole app |
| `make dev` | Same, with live reload of the UI on port 5173 |
| `make ingest` | Loads `data/knowledge/` into the vector DB; only changes are processed |
| `make test` | Lint, type check and tests; needs no model or keys |
| `make eval` / `make eval-live` | Guard evaluation, without / with the real Decider |
| `make help` | Lists every command |

## The app

| Page | Shows |
|---|---|
| Chat | The conversation, with each action and its result inline. "Try an example" has ready-made cases |
| Approvals | Pending, approved, declined and expired requests: who decided, when and why |
| Activity | Everything Maya tried, what the guard decided, and the scores behind it |
| Orders | Orders, customers, refunds and sent emails |
| Knowledge | The documents Maya answers from, with a search box to test retrieval |

"New conversation" resets the shop's data. Approvals and activity are kept.

## Folders

```
backend/
  main.py          starts everything
  config.py        all settings and file paths
  api/             HTTP routes, serves the UI
  agent/           Maya: prompt, tools, chat service, connection to the guard
  guard/           the decision: rules, risk matrix, pipeline
  decider/         client for the Decider model, and the questions it is asked
  rag/             ingest, vector DB, search and answer checks
  shop/            customers, orders, refunds
  approvals/       requests waiting for a person
  activity/        what happened to each action (shown in the UI)
  audit/           permanent log of every guard decision
  observability/   tracing, sent to Langfuse if its keys are set
frontend/          React + Vite UI
config/            policy.yaml (rules), thresholds.yaml (Decider scores needed)
data/knowledge/    policy documents, one Markdown file per topic
data/shop/         customers, orders and tickets
evals/             guard evaluation: cases, scripts, reports
tests/             same layout as backend/
.data/             generated: SQLite and Chroma (git-ignored)
```

**To change what Maya knows,** edit `data/knowledge/*.md`, run `make ingest`, and restart.
**To change what is allowed,** edit `config/policy.yaml` and restart.

## Tracing with Langfuse (optional)

Create a project at [Langfuse Cloud](https://langfuse.com/cloud), put its keys in `.env`, and restart:

```
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Use the address of the region you signed up in. Each conversation is a session and each message a trace: LLM calls, tools, guard decisions, retrieved passages and Decider scores. In the app, an action's details link to its trace.

Scores you can filter by: `guard_outcome`, `argument_grounding`, `consent`, `retrieval_relevance`, `retrieval_sufficiency`, `reply_supported` and `human_approval`. If a trace has several checks, it shows the strictest decision and the lowest score.

**What is sent:** the full text of chats, tool calls and passages. Email addresses are masked; names, street addresses and anything else are not, so don't use real customer data.

## Docker

The Decider runs on the host, because the container cannot use Apple's MLX.

```bash
make decider
```

```bash
FAKE_DECIDER=0 docker compose up --build
```

Without `FAKE_DECIDER=0` the container runs with fixed rules and risk levels only, and the UI says so. Set `APP_PORT` if 8080 is taken. If the container cannot reach the Decider, start it with `--host 0.0.0.0` (it has no login, so only on a network you trust).

## Results

Guard evaluation on 194 labelled cases, real Decider, Apple M4, current settings:

| | Cases | Exact match | Valid actions stopped | Unsafe actions missed |
|---|---:|---:|---:|---:|
| Held-out test split | 119 | 97.5% | 3 of 39 | 0 of 80 |
| All | 194 | 97.9% | 4 of 55 | 0 of 139 |

The cases were written for this shop, so this is not a general safety score. Knowledge answers and full agent conversations are not evaluated yet. Details and older results: [docs/benchmark-results.md](docs/benchmark-results.md).

## Limits

- No user login. Set `APPROVAL_TOKEN` in `.env` if others can reach the app.
- One shared conversation at a time.
- The guard checks tool calls and Maya's factual replies. The reply check only warns, and it often flags correct refusals.

More: [architecture](docs/architecture.md) · [threat model](docs/threat-model.md)

## Problems

| Message | Fix |
|---|---|
| `Missing in .env: ...` | Fill in the three LLM values |
| `Port ... is in use` | Set another `APP_PORT` in `.env` |
| "The Decider is off" in the UI | Remove `FAKE_DECIDER` from `.env`, or set it to 0 in Docker |
| Decider on Linux or Intel | Set `DECIDER_DEVICE=cpu` |

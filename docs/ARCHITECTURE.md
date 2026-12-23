# InvestEdge architecture

This describes what the code does today. Anything not built is listed under [Not built](#not-built).

## Components

```mermaid
flowchart TD
    UI["Frontend: React + Vite (GitHub Pages)"] -- "HTTPS, Supabase JWT" --> API

    subgraph API["Backend: FastAPI (Cloud Run)"]
        MW["Middleware: security headers, body-size limit, auth, rate limit, LLM budget"]
        ROUTES["Routers: chat, analysis, market, news, backtest, track record, me"]
        AGENTS["agents_v2: root agent, six sub-agents, optional critic"]
        RAG["rag: embeddings, retriever, ingest, store"]
        DATA["data: provider service, circuit breaker, cache"]
        FIL["filings: NSE RSS parser for the Opportunity Radar"]
        LLM["llm_client: one OpenAI-compatible client, key and provider fallback, token accounting"]
        MW --> ROUTES
        ROUTES --> AGENTS & RAG & DATA & FIL
        AGENTS --> LLM & RAG & DATA
        ROUTES --> LLM
    end

    API --> PG[("Postgres + pgvector<br/>signals, conversations, LLM calls, RAG chunks")]
    API --> REDIS[("Redis<br/>rate limits, daily token budget, job queue")]
    WORKER["Arq worker: outcome evaluation, RAG ingest"] --> PG & REDIS
    LLM --> GROQ["Groq (primary)"]
    LLM -. "fallback" .-> GEM["Gemini (optional)"]
    FIL --> NSERSS["NSE corporate-filing RSS"]
    DATA --> BROKER["Upstox / Angel One (production)<br/>yfinance (development only)"]
    MW --> SUPA["Supabase: auth keys (JWKS), broker_tokens with RLS"]
    API -. "only if configured" .-> OBS["Sentry, OTLP traces"]
```

The worker is a separate service (`python -m arq jobs.WorkerSettings`) and is not deployed by CI.

## Request path

1. `AuthMiddleware` classifies the route. Public routes are health checks and API docs. Everything else needs a valid Supabase JWT. Admin routes need `app_metadata.role = "admin"`.
2. Rate limiting is per user or IP, using Redis. In development without Redis it is per process.
3. Routes that call a model are charged against a per-user daily token budget (`DAILY_LLM_TOKEN_BUDGET`).
4. Every response that carries a number also carries `source` and `as_of`. If no provider can answer, the response is `{"status":"unavailable","as_of","source","reason"}` and the frontend shows "Data unavailable".

## Agent query

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as /api/v2/agent/query
    participant ROOT as Root agent
    participant SUB as Sub-agent
    participant TOOL as Tools
    participant LLM as Groq
    FE->>API: query, symbol
    API->>ROOT: run
    ROOT->>SUB: delegate
    loop up to max_steps
        SUB->>LLM: messages + tool schemas
        LLM-->>SUB: tool call
        SUB->>TOOL: execute (validated arguments)
        TOOL-->>SUB: observation
    end
    SUB-->>ROOT: draft + evidence
    ROOT->>LLM: critic pass (if AGENT_ENABLE_REFLECTION)
    ROOT-->>API: answer, trace, citations, trace_id
```

Tool arguments are validated (`tool_args.py`). Retrieved text is placed in the prompt as untrusted data. Each LLM call is recorded in the `llm_metrics` table with its trace ID.

## RAG

Documents are chunked, embedded locally with BAAI/bge-small-en-v1.5 (384 dimensions) and stored in Postgres with pgvector. A query is embedded, the nearest chunks are retrieved, and chunks below `RAG_MIN_SCORE` are dropped. If none remain, the endpoint refuses with a reason. If some remain, the model must answer only from them and cite each claim as `[n]`. An answer without valid `[n]` citations is withheld. Without Postgres the RAG endpoints answer 503.

## Data and money-adjacent features

- **Market data:** `data/service.py` tries providers in order behind a circuit breaker and a cache. Production never builds the yfinance provider. See [backend/data/LICENSING.md](../backend/data/LICENSING.md).
- **Backtester:** deterministic engine, next-open fills, flat costs. Limits are in [BACKTESTING.md](BACKTESTING.md) and returned with every result.
- **Signal ledger:** signals are written when generated; the worker later resolves outcomes against Nifty 50 at fixed horizons.
- **Calibration:** `calibration.py` has Brier score and reliability bins. No score is yet calibrated, so none is called a probability.

## Opportunity Radar

`backend/filings/feeds.py` reads five NSE RSS feeds (announcements, results, board meetings, insider trading, shareholding), parses them with `defusedxml`, and returns neutral events: company, a descriptive category, the filing's own headline, publication time (IST converted to UTC) and a link to NSE's document. `GET /api/radar/filings` caches the result for five minutes, supports symbol, category and text filters, and reports which feeds failed. If every feed fails it answers 503 `unavailable`.

Category rules match whole words in NSE's subject and description text. They describe the type of filing only. There is no score, sentiment or buy/sell label. Fund NAV and debt notices are tagged and hidden by default. A ticker is attached only when NSE supplies one in the text or the company name matches the instrument master exactly and uniquely, otherwise `symbol` is null. Filings are not yet indexed into RAG.

## Storage

| Store | Contents |
|---|---|
| Postgres | `signals`, `signal_outcomes`, `conversations`, `messages`, `llm_metrics`, `rag_chunks`. Schema is managed by Alembic (`backend/migrations`). |
| Supabase | Users, and `broker_tokens` (Fernet ciphertext) under row-level security. |
| Redis | Rate-limit counters, daily token budgets, Arq queue. |
| SQLite | Development fallback only. |

## Delivery

GitHub Actions: lint and types, tests with a coverage gate, eval gate and Docker build run on every push. On `main`, if the `GCP_*` repository variables exist, the image is pushed to Artifact Registry and deployed to Cloud Run through Workload Identity Federation, followed by a `/readyz` smoke test. The frontend has its own workflow (typecheck, vitest, build, Playwright) and is published to GitHub Pages.

## Not built

- Filings indexed into RAG, and per-company filing history beyond the feeds' current window.
- Per-user portfolios stored server-side.
- Self-service account and chat deletion.
- Corporate-action adjustment of prices.
- A licensed source for fundamentals, news and earnings dates.
- Automatic retention limits on `llm_metrics`.
- Per-user broker OAuth in the UI (the API exists).

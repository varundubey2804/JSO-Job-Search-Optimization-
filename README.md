# JSO - Job Search Optimization

JSO generates Boolean and platform-specific job search queries from a role, skills,
experience level, and location.

## Architecture

FastAPI serves both the API and the vanilla HTML/CSS/JavaScript frontend. There is
no separate gateway or proxy. LLM generation uses Groq's chat completions API.
A LangGraph state machine provides skill normalization, query generation, validation,
bounded feedback/retries, platform adaptation, and resume skill extraction.

The query workflow is an autonomous LangGraph controller: it creates a goal-based
plan, executes explicit tools, validates and scores the result, probes target
platform availability, revises low-quality output within bounded retries, adapts
platform syntax, and records a completed task with an execution trace.

```text
Browser -> FastAPI static files -> /api endpoints -> local query pipeline -> Groq
```

## Working screenshots

### User dashboard

The job seeker dashboard includes role, experience, location, platform, and skill
inputs, plus an explicit DPDP consent notice and privacy controls.

![JSO user dashboard](docs/screenshots/user-dashboard.png)

### Generated search results

A consented request produces a Boolean query, X-Ray query, and platform search links.

![JSO generated query results](docs/screenshots/query-results.png)

### HR resume workflow

The HR dashboard collects candidate consent before resume processing and limits
resume uploads to plain text.

![JSO HR consent dashboard](docs/screenshots/hr-consent-dashboard.png)

## Run locally

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

# Optional: enables live LLM generation
set GROQ_API_KEY=your_key
set GROQ_MODEL=openai/gpt-oss-20b

uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. Health status is available at
`http://127.0.0.1:8000/health`.

Without `GROQ_API_KEY`, the application uses a local deterministic mock response.
Resume text is sent to the configured LLM provider only when live generation is
enabled. JSO does not upload files or candidate data to Supabase.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | none | Enables live Groq generation |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq chat-completions model |
| `PORT` | `8000` | Port used by direct Python execution |
| `HOST` | `0.0.0.0` | Host used by direct Python execution |
| `HISTORY_RETENTION_MINUTES` | `15` | In-memory query history retention |
| `MAX_HISTORY_ITEMS_PER_USER` | `20` | Maximum retained query history items |
| `MAX_RESUME_BYTES` | `100000` | Maximum resume upload size |

## DPDP-oriented privacy controls

This implementation applies these technical safeguards:

- Explicit checkbox consent and a versioned consent notice are required for processing.
- Groq cloud inference is disabled unless consent is explicitly granted.
- Resume uploads accept UTF-8 plain text only, are capped, and are not persisted.
- Query history is in-memory, expires after a configurable interval, and is capped per user.
- Users can delete retained query history with `DELETE /api/privacy/data`.
- Application logs avoid recording profile values or resume content.

This is a technical implementation aid, not legal advice or a determination of statutory compliance.

## API

- `POST /api/generate-query`
- `POST /api/extract-skills`
- `GET /api/query-history`
- `GET /api/analytics`
- `GET /api/agent/tasks/{task_id}`
- `GET /health`

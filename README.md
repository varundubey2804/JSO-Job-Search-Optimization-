# JSO - Job Search Optimization

JSO is a self-directed, LangGraph-based job search optimization system. It turns a
role, skills, experience level, location, and target platform into validated Boolean
and X-Ray queries, platform search links, and an inspectable completed-agent task.

## Architecture

FastAPI is the only application server: it serves the vanilla HTML/CSS/JavaScript
frontend and all API endpoints. The Node.js gateway and legacy Supabase storage
integration have been removed.

```text
Browser
  -> FastAPI frontend + API
  -> LangGraph autonomous query controller
       -> planner
       -> skill normalization tool
       -> Groq LLM or local deterministic fallback
       -> query validation
       -> quality evaluation tool
       -> target platform availability probe
       -> revision loop (maximum 2 retries)
       -> platform adapter
       -> completed task state + execution trace
```

## Autonomous agent behavior

- **Goal planning:** Creates a goal and ordered execution plan for each request.
- **Tool use:** Executes a skill normalization tool, query quality tool, and platform availability tool.
- **Feedback loop:** Re-generates and revalidates weak queries, with bounded retries.
- **Deterministic fallback:** Produces a safe local query if live LLM generation is unavailable.
- **Observable state:** Returns agent status, quality score, task ID, execution plan, tool calls, and trace.
- **Task lookup:** Stores completed task metadata in memory and exposes it through the API.
- **Resume workflow:** Uses a separate LangGraph graph for resume skill extraction and validation.

## Working screenshots

### User dashboard

The job seeker dashboard includes role, experience, location, platform, and skill
inputs, plus an explicit DPDP consent notice and privacy controls.

![JSO user dashboard](docs/screenshots/user-dashboard.png)

### Autonomous agent execution

This live run shows generated Boolean and X-Ray queries, a quality score of
`100/100`, and the complete six-step execution plan produced by the agent.

![JSO autonomous agent working](docs/screenshots/autonomous-agent-working.png)

### Generated search results

A consented request produces platform search links together with the agent output.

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

## Test and build evidence

Run the latest focused test suite:

```bash
python -m unittest discover -s tests -v
python -m compileall -q backend tests
```

The suite currently validates:

- LangGraph query and resume behavior
- Skill deduplication
- Platform adaptation
- Consent rejection and acceptance
- Resume consent enforcement
- Personal data deletion
- Autonomous task completion and quality/tool metadata

## API

- `POST /api/generate-query`
- `POST /api/extract-skills`
- `GET /api/query-history`
- `GET /api/analytics`
- `DELETE /api/privacy/data`
- `GET /api/agent/tasks/{task_id}`
- `GET /health`

# JSO - Job Search Optimization

JSO generates Boolean and platform-specific job search queries from a role, skills,
experience level, and location.

## Architecture

FastAPI serves both the API and the vanilla HTML/CSS/JavaScript frontend. There is
no separate gateway or proxy. LLM generation uses Groq's chat completions API.
A LangGraph state machine provides skill normalization, query generation, validation,
bounded feedback/retries, platform adaptation, and resume skill extraction.

```text
Browser -> FastAPI static files -> /api endpoints -> local query pipeline -> Groq
```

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

## API

- `POST /api/generate-query`
- `POST /api/extract-skills`
- `GET /api/query-history`
- `GET /api/analytics`
- `GET /health`

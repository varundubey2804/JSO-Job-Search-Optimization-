import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from dotenv import find_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import router

load_dotenv(find_dotenv())

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="JSO Agent Backend API",
    description="Backend and static frontend for Job Search Optimization",
    version="1.1.0",
)

app.include_router(router, prefix="/api")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/")
def read_root():
    return FileResponse(FRONTEND_DIR / "dashboards" / "user.html")


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")

    logger.info(f"Starting server at http://{host}:{port}")

    uvicorn.run("backend.app:app", host=host, port=port, reload=True)
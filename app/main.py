"""FastAPI-Anwendung – Aktien-Dashboard.

Lokal:    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
Railway:  PORT wird automatisch gesetzt; Procfile/railway.toml übernehmen das.
"""
import logging
import logging.handlers
import os
from pathlib import Path

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api import router as api_router

# Arbeitsverzeichnis (Railway startet im Repo-Root)
ROOT_DIR = Path(__file__).parent.parent
BASE_DIR = Path(__file__).parent

# Verzeichnisse sicherstellen (Railway hat ephemeres Filesystem)
for _d in ["data/cache", "data/signals", "logs", "reports"]:
    (ROOT_DIR / _d).mkdir(parents=True, exist_ok=True)

# Logging – auf Railway nur StreamHandler (kein rotiertedes File-Logging)
_log_handlers = [logging.StreamHandler()]
_log_file = ROOT_DIR / "logs" / "dashboard.log"
try:
    _log_handlers.append(
        logging.handlers.RotatingFileHandler(
            str(_log_file), maxBytes=10_485_760, backupCount=3, encoding="utf-8"
        )
    )
except Exception:
    pass  # Auf ephemeren Systemen kann das fehlschlagen

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=_log_handlers,
)
logger = logging.getLogger(__name__)


def _load_settings() -> dict:
    try:
        cfg_path = ROOT_DIR / "config" / "settings.yaml"
        return yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


settings = _load_settings()
app_title = settings.get("app", {}).get("title", "Aktien-Dashboard")

app = FastAPI(
    title=app_title,
    description="Lokales Aktien-Dashboard mit Signal-Engine",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url=None,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.include_router(api_router, prefix="/api")


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(
        "dashboard.html", {"request": request, "title": app_title}
    )


@app.get("/stock/{ticker}", response_class=HTMLResponse)
async def stock_detail(request: Request, ticker: str):
    return templates.TemplateResponse(
        "stock.html",
        {"request": request, "ticker": ticker.upper(), "title": app_title},
    )


@app.on_event("startup")
async def startup_event():
    port = os.environ.get("PORT", "8000")
    env = "Railway" if os.environ.get("RAILWAY_ENVIRONMENT") else "Lokal"
    logger.info("Aktien-Dashboard gestartet – Umgebung: %s, Port: %s", env, port)

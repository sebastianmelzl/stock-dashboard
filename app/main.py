"""FastAPI-Anwendung – Aktien-Dashboard.

Lokal:    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
Railway:  PORT wird automatisch gesetzt; Procfile/railway.toml übernehmen das.
"""
import logging
import logging.handlers
import os
from contextlib import asynccontextmanager
from pathlib import Path

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

ROOT_DIR = Path(__file__).parent.parent
BASE_DIR = Path(__file__).parent

# Verzeichnisse sicherstellen (Railway hat ephemeres Filesystem)
for _d in ["data/cache", "data/signals", "logs", "reports"]:
    (ROOT_DIR / _d).mkdir(parents=True, exist_ok=True)

# Logging
_log_handlers = [logging.StreamHandler()]
try:
    _log_handlers.append(
        logging.handlers.RotatingFileHandler(
            str(ROOT_DIR / "logs" / "dashboard.log"),
            maxBytes=10_485_760, backupCount=3, encoding="utf-8",
        )
    )
except Exception:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=_log_handlers,
)
logger = logging.getLogger(__name__)


def _load_settings() -> dict:
    try:
        return yaml.safe_load((ROOT_DIR / "config" / "settings.yaml").read_text(encoding="utf-8"))
    except Exception:
        return {}


settings = _load_settings()
app_title = settings.get("app", {}).get("title", "Aktien-Dashboard")


# ─── Lifespan: Scheduler starten/stoppen ─────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.scheduler import start_scheduler, stop_scheduler
    port = os.environ.get("PORT", "8000")
    env = "Railway" if os.environ.get("RAILWAY_ENVIRONMENT") else "Lokal"
    logger.info("Aktien-Dashboard gestartet – Umgebung: %s, Port: %s", env, port)
    start_scheduler()
    yield
    stop_scheduler()


# ─── App ─────────────────────────────────────────────────────────────────────

app = FastAPI(
    title=app_title,
    description="Aktien-Dashboard mit APScheduler & Telegram-Alerts",
    version="1.1.0",
    docs_url="/api/docs",
    redoc_url=None,
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

from app.api import router as api_router
app.include_router(api_router, prefix="/api")


# ─── HTML-Routen ─────────────────────────────────────────────────────────────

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

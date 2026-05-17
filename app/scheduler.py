"""APScheduler-Integration – läuft im FastAPI-Prozess, 24/7 auf Railway.

Jobs:
  update_data_job   – alle 30 Min: Cache für Watchlist-Ticker auffrischen
  check_signals_job – alle 60 Min: Signale berechnen, Alerts senden

Konfigurierbar in config/settings.yaml unter 'scheduler'.
"""
import asyncio
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import yaml
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.notifier import format_summary_message, notify_alerts

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).parent.parent

# Scheduler-Singleton
scheduler = AsyncIOScheduler(timezone="Europe/Berlin")

# Laufzeit-Status (für /api/scheduler/status)
_status: Dict[str, Any] = {
    "running": False,
    "last_update": None,
    "last_signal_check": None,
    "last_alert_count": 0,
    "update_count": 0,
    "signal_check_count": 0,
    "errors": [],
}


def _load_config() -> dict:
    try:
        cfg = yaml.safe_load((_ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
        return cfg.get("scheduler", {})
    except Exception:
        return {}


def _load_watchlist() -> list:
    try:
        cfg = yaml.safe_load((_ROOT / "config" / "watchlist.yaml").read_text(encoding="utf-8"))
        return [e["ticker"] for e in cfg.get("tickers", [])]
    except Exception:
        return []


def _load_alert_config() -> dict:
    try:
        cfg = yaml.safe_load((_ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
        return cfg.get("signals", {})
    except Exception:
        return {}


# ─── Job 1: Daten-Update ─────────────────────────────────────────────────────

async def update_data_job() -> None:
    """Aktualisiert den Cache für alle Watchlist-Ticker (läuft alle 30 Min)."""
    tickers = _load_watchlist()
    if not tickers:
        logger.warning("[Scheduler] Keine Ticker in der Watchlist.")
        return

    logger.info("[Scheduler] Daten-Update startet – %d Ticker", len(tickers))
    t0 = time.time()
    ok, failed = 0, 0

    # Preis-Cache invalidieren damit frische Kurse geholt werden
    from pipeline.cache import cache_invalidate
    for ticker in tickers:
        cache_invalidate(f"price_{ticker}")

    for ticker in tickers:
        try:
            # Sync yfinance-Aufruf in Thread auslagern → Event-Loop bleibt frei
            await asyncio.to_thread(_fetch_single, ticker)
            ok += 1
        except Exception as exc:
            failed += 1
            logger.error("[Scheduler] Update-Fehler %s: %s", ticker, exc)
            _status["errors"].append(f"{datetime.now():%H:%M} {ticker}: {exc}")
            _status["errors"] = _status["errors"][-10:]  # max. 10 Fehler merken

        await asyncio.sleep(0.5)  # kurze Pause – Rate-Limits respektieren

    elapsed = time.time() - t0
    _status["last_update"] = datetime.now().isoformat()
    _status["update_count"] += 1
    logger.info(
        "[Scheduler] Daten-Update abgeschlossen: %d ok, %d Fehler (%.1fs)",
        ok, failed, elapsed,
    )


def _fetch_single(ticker: str) -> None:
    """Sync-Wrapper für process_stock – wird in Thread ausgeführt."""
    from pipeline.processor import process_stock
    process_stock(ticker)


# ─── Job 2: Signal-Check ─────────────────────────────────────────────────────

async def check_signals_job() -> None:
    """Berechnet Signale, erkennt Änderungen, sendet Alerts (läuft alle 60 Min)."""
    tickers = _load_watchlist()
    if not tickers:
        return

    sig_cfg = _load_alert_config()
    delta_threshold = sig_cfg.get("alert_score_delta", 8)
    alert_on = sig_cfg.get("alert_on_signals", ["Strong Buy", "Buy"])

    logger.info("[Scheduler] Signal-Check startet – %d Ticker", len(tickers))
    t0 = time.time()

    from signals.engine import (
        compute_signal, detect_changes, load_previous_signals, save_signals,
    )

    previous = await asyncio.to_thread(load_previous_signals)
    current_signals = []

    for ticker in tickers:
        try:
            data = await asyncio.to_thread(_fetch_single_data, ticker)
            sig = await asyncio.to_thread(compute_signal, ticker, data)
            current_signals.append(sig)
        except Exception as exc:
            logger.error("[Scheduler] Signal-Fehler %s: %s", ticker, exc)

        await asyncio.sleep(0.3)

    # Signale speichern
    await asyncio.to_thread(save_signals, current_signals)

    # Veränderungen erkennen
    all_changes = await asyncio.to_thread(
        detect_changes, current_signals, previous, delta_threshold
    )
    alert_changes = [c for c in all_changes if c.get("new_label") in alert_on]

    elapsed = time.time() - t0
    _status["last_signal_check"] = datetime.now().isoformat()
    _status["last_alert_count"] = len(alert_changes)
    _status["signal_check_count"] += 1

    summary = format_summary_message(current_signals, elapsed)
    logger.info("[Scheduler] %s", summary)

    # Alerts senden (Telegram falls konfiguriert, sonst nur Log)
    if alert_changes:
        await notify_alerts(alert_changes)
    else:
        logger.info("[Scheduler] Keine neuen Alert-Signale.")


def _fetch_single_data(ticker: str) -> dict:
    from pipeline.processor import process_stock
    return process_stock(ticker)


# ─── Scheduler starten / stoppen ─────────────────────────────────────────────

def start_scheduler() -> None:
    """Startet den Scheduler mit den konfigurierten Intervallen."""
    cfg = _load_config()

    if not cfg.get("enabled", True):
        logger.info("[Scheduler] Deaktiviert (scheduler.enabled=false in settings.yaml)")
        return

    update_minutes = cfg.get("update_interval_minutes", 30)
    signal_minutes = cfg.get("signal_check_interval_minutes", 60)
    # Versatz damit beide Jobs nicht gleichzeitig starten
    signal_offset = cfg.get("signal_check_offset_minutes", 5)

    scheduler.add_job(
        update_data_job,
        trigger=IntervalTrigger(minutes=update_minutes),
        id="update_data",
        name="Daten-Update",
        replace_existing=True,
        misfire_grace_time=120,
    )

    scheduler.add_job(
        check_signals_job,
        trigger=IntervalTrigger(minutes=signal_minutes, start_date=_offset_now(signal_offset)),
        id="check_signals",
        name="Signal-Check",
        replace_existing=True,
        misfire_grace_time=120,
    )

    scheduler.start()
    _status["running"] = True

    logger.info(
        "[Scheduler] Gestartet – Update alle %dmin, Signal-Check alle %dmin",
        update_minutes, signal_minutes,
    )

    # Sofortiger erster Lauf beim Start (in 10s Verzögerung)
    scheduler.add_job(
        update_data_job,
        trigger="date",
        id="initial_update",
        name="Initialer Daten-Lauf",
        run_date=_offset_now(seconds=10),
        replace_existing=True,
    )
    scheduler.add_job(
        check_signals_job,
        trigger="date",
        id="initial_signals",
        name="Initialer Signal-Check",
        run_date=_offset_now(seconds=90),  # nach dem ersten Update
        replace_existing=True,
    )


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
        _status["running"] = False
        logger.info("[Scheduler] Gestoppt.")


def get_status() -> Dict[str, Any]:
    jobs = []
    for job in scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
        })
    return {**_status, "jobs": jobs}


def _offset_now(minutes: int = 0, seconds: int = 0):
    from datetime import timedelta
    return datetime.now(tz=scheduler.timezone) + timedelta(minutes=minutes, seconds=seconds)

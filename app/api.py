"""REST-API-Endpunkte für das Aktien-Dashboard."""
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from pipeline.fetcher import fetch_market_overview, fetch_price_history
from pipeline.processor import process_stock
from signals.engine import (
    SignalResult,
    compute_all_signals,
    compute_signal,
    load_previous_signals,
    save_signals,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_ROOT = Path(__file__).parent.parent
WATCHLIST_FILE = _ROOT / "config" / "watchlist.yaml"
SETTINGS_FILE = _ROOT / "config" / "settings.yaml"


# ─── Hilfsfunktionen ────────────────────────────────────────────────────────

def _load_watchlist() -> List[str]:
    try:
        cfg = yaml.safe_load(WATCHLIST_FILE.read_text(encoding="utf-8"))
        return [entry["ticker"] for entry in cfg.get("tickers", [])]
    except Exception as exc:
        logger.error("Watchlist nicht geladen: %s", exc)
        return []


def _load_watchlist_full() -> List[Dict]:
    try:
        cfg = yaml.safe_load(WATCHLIST_FILE.read_text(encoding="utf-8"))
        return cfg.get("tickers", [])
    except Exception:
        return []


def _save_watchlist(entries: List[Dict]) -> None:
    cfg = {"tickers": entries}
    WATCHLIST_FILE.write_text(
        yaml.dump(cfg, allow_unicode=True, default_flow_style=False),
        encoding="utf-8",
    )


def _stock_summary(data: Dict, signal: SignalResult) -> Dict[str, Any]:
    """Kompakter Stock-Snapshot für die Dashboard-Übersicht."""
    price = data.get("current_price")
    prev = data.get("previous_close")
    change_pct = data.get("change_pct")

    return {
        "ticker": data["ticker"],
        "name": data.get("name", data["ticker"]),
        "sector": data.get("sector", ""),
        "currency": data.get("currency", "USD"),
        "price": price,
        "change": data.get("change"),
        "change_pct": change_pct,
        "high_52w": data.get("high_52w"),
        "low_52w": data.get("low_52w"),
        "pct_from_52w_high": data.get("pct_from_52w_high"),
        "market_cap": data.get("market_cap"),
        "trailing_pe": data.get("trailing_pe"),
        "forward_pe": data.get("forward_pe"),
        "revenue_growth": data.get("revenue_growth"),
        "earnings_growth": data.get("earnings_growth"),
        "profit_margins": data.get("profit_margins"),
        "free_cashflow": data.get("free_cashflow"),
        "debt_to_equity": data.get("debt_to_equity"),
        "beta": data.get("beta"),
        "rsi": data.get("rsi"),
        "ma20": data.get("ma20"),
        "ma50": data.get("ma50"),
        "ma200": data.get("ma200"),
        "macd": data.get("macd"),
        "macd_signal": data.get("macd_signal"),
        "analyst_target_price": data.get("analyst_target_price"),
        "recommendation_mean": data.get("recommendation_mean"),
        "upside_to_target": data.get("upside_to_target"),
        "dividend_yield": data.get("dividend_yield"),
        "volume": data.get("volume"),
        "avg_volume": data.get("avg_volume"),
        "data_quality": data.get("data_quality"),
        "signal": signal.to_dict(),
    }


# ─── Endpunkte ──────────────────────────────────────────────────────────────

@router.get("/watchlist")
async def get_watchlist():
    """Komplette Watchlist mit aktuellen Kursen, Kennzahlen und Signalen."""
    tickers = _load_watchlist()
    if not tickers:
        return {"stocks": [], "market": {}, "signals_summary": {}, "updated_at": ""}

    stocks_data = []
    signals = []

    for ticker in tickers:
        try:
            data = process_stock(ticker)
            sig = compute_signal(ticker, data)
            signals.append(sig)
            stocks_data.append(_stock_summary(data, sig))
        except Exception as exc:
            logger.error("Fehler bei %s: %s", ticker, exc)
            stocks_data.append({
                "ticker": ticker, "name": ticker,
                "price": None, "change_pct": None,
                "signal": {"label": "Error", "label_de": "Fehler",
                           "label_color": "gray", "total_score": 0},
            })

    # Signale speichern
    try:
        save_signals(signals)
    except Exception as exc:
        logger.warning("Signale nicht gespeichert: %s", exc)

    # Zusammenfassung
    summary = {
        "Strong Buy": sum(1 for s in signals if s.label == "Strong Buy"),
        "Buy": sum(1 for s in signals if s.label == "Buy"),
        "Watch": sum(1 for s in signals if s.label == "Watch"),
        "Avoid": sum(1 for s in signals if s.label == "Avoid"),
    }

    # Sortierung: Score absteigend
    stocks_data.sort(
        key=lambda x: x.get("signal", {}).get("total_score", 0),
        reverse=True,
    )

    market = {}
    try:
        market = fetch_market_overview()
    except Exception as exc:
        logger.warning("Marktdaten nicht verfügbar: %s", exc)

    return {
        "stocks": stocks_data,
        "market": market,
        "signals_summary": summary,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


@router.get("/stock/{ticker}")
async def get_stock(ticker: str):
    """Detaillierte Daten für einen Ticker."""
    ticker = ticker.upper()
    try:
        data = process_stock(ticker)
        sig = compute_signal(ticker, data)
        return {
            **data,
            "signal": sig.to_dict(),
        }
    except Exception as exc:
        logger.error("Fehler bei %s: %s", ticker, exc)
        raise HTTPException(status_code=500, detail=f"Datenfehler: {exc}")


@router.get("/stock/{ticker}/history")
async def get_history(ticker: str, period: str = "1y", interval: str = "1d"):
    """OHLCV-Kurshistorie für Chart-Rendering."""
    ticker = ticker.upper()
    valid_periods = {"1d", "5d", "1mo", "3mo", "6mo", "1y", "2y", "5y"}
    valid_intervals = {"1m", "2m", "5m", "15m", "30m", "60m", "1h", "1d", "1wk", "1mo"}

    if period not in valid_periods:
        period = "1y"
    if interval not in valid_intervals:
        interval = "1d"

    try:
        history = fetch_price_history(ticker, period=period, interval=interval)
        return {"ticker": ticker, "period": period, "interval": interval, "data": history or []}
    except Exception as exc:
        logger.error("History-Fehler %s: %s", ticker, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/signals")
async def get_signals():
    """Aktuelle Signale aller Watchlist-Ticker."""
    tickers = _load_watchlist()
    signals = compute_all_signals(tickers)
    save_signals(signals)
    return {
        "signals": [s.to_dict() for s in signals],
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


@router.get("/market")
async def get_market():
    """Markt-Snapshot: wichtigste Indizes."""
    try:
        return fetch_market_overview()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/refresh")
async def refresh_data(background_tasks: BackgroundTasks):
    """Leert den Cache und lädt alle Daten neu (läuft im Hintergrund)."""
    from pipeline.cache import cache_clear_all
    cleared = cache_clear_all()
    logger.info("Cache geleert: %d Dateien", cleared)
    return {"status": "ok", "cache_cleared": cleared, "message": "Daten werden neu geladen"}


@router.get("/watchlist/list")
async def list_watchlist():
    """Gibt die aktuelle Watchlist-Konfiguration zurück."""
    return {"tickers": _load_watchlist_full()}


class AddTickerRequest(BaseModel):
    ticker: str
    name: Optional[str] = None
    sector: Optional[str] = None
    region: Optional[str] = None


@router.post("/watchlist/{ticker}")
async def add_to_watchlist(ticker: str, body: Optional[AddTickerRequest] = None):
    """Fügt einen Ticker zur Watchlist hinzu."""
    ticker = ticker.upper()
    entries = _load_watchlist_full()

    if any(e["ticker"] == ticker for e in entries):
        return {"status": "exists", "message": f"{ticker} ist bereits in der Watchlist"}

    new_entry: Dict[str, Any] = {"ticker": ticker}
    if body:
        if body.name:
            new_entry["name"] = body.name
        if body.sector:
            new_entry["sector"] = body.sector
        if body.region:
            new_entry["region"] = body.region

    entries.append(new_entry)
    _save_watchlist(entries)
    logger.info("Watchlist: %s hinzugefügt", ticker)
    return {"status": "added", "ticker": ticker}


@router.delete("/watchlist/{ticker}")
async def remove_from_watchlist(ticker: str):
    """Entfernt einen Ticker aus der Watchlist."""
    ticker = ticker.upper()
    entries = _load_watchlist_full()
    new_entries = [e for e in entries if e["ticker"] != ticker]

    if len(new_entries) == len(entries):
        raise HTTPException(status_code=404, detail=f"{ticker} nicht in Watchlist")

    _save_watchlist(new_entries)
    logger.info("Watchlist: %s entfernt", ticker)
    return {"status": "removed", "ticker": ticker}


@router.get("/health")
async def health():
    return {"status": "ok", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")}


# ─── Scheduler-Endpunkte ─────────────────────────────────────────────────────

@router.get("/scheduler/status")
async def scheduler_status():
    """Gibt den aktuellen Scheduler-Status zurück (Jobs, letzter Lauf, Fehler)."""
    from app.scheduler import get_status
    return get_status()


@router.post("/scheduler/run-update")
async def trigger_update(background_tasks: BackgroundTasks):
    """Löst manuell einen Daten-Update-Job aus."""
    from app.scheduler import update_data_job
    background_tasks.add_task(update_data_job)
    return {"status": "ok", "message": "Daten-Update gestartet"}


@router.post("/scheduler/run-signals")
async def trigger_signals(background_tasks: BackgroundTasks):
    """Löst manuell einen Signal-Check aus (inkl. Telegram-Alert falls nötig)."""
    from app.scheduler import check_signals_job
    background_tasks.add_task(check_signals_job)
    return {"status": "ok", "message": "Signal-Check gestartet"}

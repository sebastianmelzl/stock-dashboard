"""yfinance-Datenabruf – optimiert für Cloud-Deployment (Railway).

Warum yfinance 0.2.66:
  Nutzt curl_cffi intern, das Chrome's TLS-Fingerprint imitiert.
  Yahoo Finance erkennt Anfragen von Datacenter-IPs nicht als Bot.

Strategie:
  fast_info  → Kurs, MarketCap, 52W-Range  (v8 Chart-API, sehr zuverlässig)
  info       → Fundamentaldaten            (quoteSummary, gecacht 4h)
  download() → OHLCV-Historie             (v8 Chart-API, sehr zuverlässig)
"""
import logging
import time
from typing import Any, Dict, List, Optional

import yfinance as yf

from pipeline.cache import cache_get, cache_set

logger = logging.getLogger(__name__)

TTL_INFO      = 14400   # 4h  – Fundamentaldaten
TTL_PRICE     = 900     # 15m – Kursdaten
TTL_HISTORY   = 3600    # 1h  – OHLCV-Historie


# ─── Hilfsfunktionen ─────────────────────────────────────────────────────────

def _safe(d: dict, *keys, default=None):
    """Sicheres Dict-Lookup mit NaN-Prüfung."""
    for k in keys:
        v = d.get(k)
        if v is not None and v != "N/A" and v == v:  # NaN guard
            return v
    return default


def _safe_attr(obj, *attrs, default=None):
    """Sicheres Attribut-Lookup für fast_info-Objekte."""
    for attr in attrs:
        try:
            v = getattr(obj, attr, None)
            if v is not None and v == v:  # NaN guard
                return float(v) if isinstance(v, (int, float)) else v
        except Exception:
            continue
    return default


# ─── fast_info: Kurs + Marktdaten ────────────────────────────────────────────

def _fetch_fast_info(ticker: str) -> Dict[str, Any]:
    """
    Kursdaten über fast_info (v8 Chart-Endpoint).
    Funktioniert zuverlässig auch von Cloud-IPs.
    """
    cache_key = f"price_{ticker}"
    cached = cache_get(cache_key, TTL_PRICE)
    if cached:
        return cached

    try:
        fi = yf.Ticker(ticker).fast_info
        data = {
            "current_price":   _safe_attr(fi, "last_price"),
            "previous_close":  _safe_attr(fi, "previous_close"),
            "open":            _safe_attr(fi, "open"),
            "day_high":        _safe_attr(fi, "day_high"),
            "day_low":         _safe_attr(fi, "day_low"),
            "volume":          _safe_attr(fi, "last_volume", "three_month_average_volume"),
            "avg_volume":      _safe_attr(fi, "three_month_average_volume"),
            "market_cap":      _safe_attr(fi, "market_cap"),
            "shares_outstanding": _safe_attr(fi, "shares"),
            "high_52w":        _safe_attr(fi, "year_high"),
            "low_52w":         _safe_attr(fi, "year_low"),
            "currency":        _safe_attr(fi, "currency") or "USD",
            "exchange":        _safe_attr(fi, "exchange") or "",
            "timezone":        _safe_attr(fi, "timezone") or "",
        }
        cache_set(cache_key, data)
        return data
    except Exception as exc:
        logger.warning("fast_info Fehler %s: %s", ticker, exc)
        return {}


# ─── info: Fundamentaldaten ───────────────────────────────────────────────────

def _fetch_info(ticker: str) -> Dict[str, Any]:
    """
    Fundamentaldaten über ticker.info (quoteSummary-Endpoint).
    Gecacht für 4h – Fehler werden als None-Felder zurückgegeben.
    """
    cache_key = f"info_{ticker}"
    cached = cache_get(cache_key, TTL_INFO)
    if cached:
        return cached

    logger.info("Lade info für %s …", ticker)
    try:
        raw = yf.Ticker(ticker).info or {}
        if not raw:
            return {}
    except Exception as exc:
        logger.warning("info Fehler %s: %s", ticker, exc)
        return {}

    data = {
        # Identifikation
        "name":            _safe(raw, "shortName", "longName"),
        "sector":          _safe(raw, "sector"),
        "industry":        _safe(raw, "industry"),
        "country":         _safe(raw, "country"),
        "website":         _safe(raw, "website"),
        # Bewertung
        "trailing_pe":     _safe(raw, "trailingPE"),
        "forward_pe":      _safe(raw, "forwardPE"),
        "peg_ratio":       _safe(raw, "pegRatio"),
        "price_to_book":   _safe(raw, "priceToBook"),
        "price_to_sales":  _safe(raw, "priceToSalesTrailingTwelveMonths"),
        "ev_to_ebitda":    _safe(raw, "enterpriseToEbitda"),
        "ev_to_revenue":   _safe(raw, "enterpriseToRevenue"),
        "enterprise_value": _safe(raw, "enterpriseValue"),
        # Wachstum
        "revenue_growth":           _safe(raw, "revenueGrowth"),
        "earnings_growth":          _safe(raw, "earningsGrowth"),
        "earnings_quarterly_growth": _safe(raw, "earningsQuarterlyGrowth"),
        # Ergebnisse
        "total_revenue":      _safe(raw, "totalRevenue"),
        "ebitda":             _safe(raw, "ebitda"),
        "net_income":         _safe(raw, "netIncomeToCommon"),
        "eps_trailing":       _safe(raw, "trailingEps"),
        "eps_forward":        _safe(raw, "forwardEps"),
        "free_cashflow":      _safe(raw, "freeCashflow"),
        "operating_cashflow": _safe(raw, "operatingCashflow"),
        # Margen
        "gross_margins":     _safe(raw, "grossMargins"),
        "operating_margins": _safe(raw, "operatingMargins"),
        "profit_margins":    _safe(raw, "profitMargins"),
        "ebitda_margins":    _safe(raw, "ebitdaMargins"),
        # Bilanz / Risiko
        "total_cash":      _safe(raw, "totalCash"),
        "total_debt":      _safe(raw, "totalDebt"),
        "debt_to_equity":  _safe(raw, "debtToEquity"),
        "current_ratio":   _safe(raw, "currentRatio"),
        "quick_ratio":     _safe(raw, "quickRatio"),
        "return_on_equity": _safe(raw, "returnOnEquity"),
        "return_on_assets": _safe(raw, "returnOnAssets"),
        "beta":            _safe(raw, "beta"),
        "float_shares":    _safe(raw, "floatShares"),
        # Dividende
        "dividend_yield":  _safe(raw, "dividendYield"),
        "payout_ratio":    _safe(raw, "payoutRatio"),
        # Analysten
        "analyst_target_price": _safe(raw, "targetMeanPrice"),
        "analyst_target_low":   _safe(raw, "targetLowPrice"),
        "analyst_target_high":  _safe(raw, "targetHighPrice"),
        "recommendation_mean":  _safe(raw, "recommendationMean"),
        "recommendation_key":   _safe(raw, "recommendationKey"),
        "number_of_analyst_opinions": _safe(raw, "numberOfAnalystOpinions"),
    }

    cache_set(cache_key, data)
    return data


# ─── Öffentliche API ──────────────────────────────────────────────────────────

def fetch_stock_info(ticker: str) -> Dict[str, Any]:
    """
    Kombiniert fast_info (Kurs) + info (Fundamental) zu einem vollständigen Datensatz.
    Funktioniert auch wenn Fundamentaldaten nicht verfügbar sind.
    """
    price_data = _fetch_fast_info(ticker)
    fund_data  = _fetch_info(ticker)

    # Name-Fallback: Ticker selbst wenn kein Name verfügbar
    name = fund_data.get("name") or price_data.get("name") or ticker

    return {
        "ticker":   ticker,
        "name":     name,
        "sector":   fund_data.get("sector") or "Unbekannt",
        "industry": fund_data.get("industry") or "",
        "country":  fund_data.get("country") or "",
        "currency": price_data.get("currency") or "USD",
        "exchange": price_data.get("exchange") or "",
        "website":  fund_data.get("website") or "",
        # Kurs (aus fast_info)
        "current_price":      price_data.get("current_price"),
        "previous_close":     price_data.get("previous_close"),
        "open":               price_data.get("open"),
        "day_high":           price_data.get("day_high"),
        "day_low":            price_data.get("day_low"),
        "volume":             price_data.get("volume"),
        "avg_volume":         price_data.get("avg_volume"),
        "market_cap":         price_data.get("market_cap"),
        "shares_outstanding": price_data.get("shares_outstanding"),
        "high_52w":           price_data.get("high_52w"),
        "low_52w":            price_data.get("low_52w"),
        # Fundamentaldaten (aus info)
        **{k: fund_data.get(k) for k in [
            "enterprise_value", "float_shares",
            "trailing_pe", "forward_pe", "peg_ratio", "price_to_book",
            "price_to_sales", "ev_to_ebitda", "ev_to_revenue",
            "revenue_growth", "earnings_growth", "earnings_quarterly_growth",
            "total_revenue", "ebitda", "net_income", "eps_trailing", "eps_forward",
            "free_cashflow", "operating_cashflow",
            "gross_margins", "operating_margins", "profit_margins", "ebitda_margins",
            "total_cash", "total_debt", "debt_to_equity", "current_ratio",
            "quick_ratio", "return_on_equity", "return_on_assets",
            "beta", "dividend_yield", "payout_ratio",
            "analyst_target_price", "analyst_target_low", "analyst_target_high",
            "recommendation_mean", "recommendation_key", "number_of_analyst_opinions",
        ]},
        "data_source": "yfinance-0.2.66",
        "data_quality": None,  # wird in processor.py gesetzt
    }


def fetch_price_history(
    ticker: str, period: str = "1y", interval: str = "1d"
) -> Optional[List[Dict]]:
    """OHLCV-Kurshistorie über yf.download() (v8 Chart-API)."""
    cache_key = f"history_{ticker}_{period}_{interval}"
    cached = cache_get(cache_key, TTL_HISTORY)
    if cached:
        return cached

    logger.info("Lade History %s (period=%s interval=%s) …", ticker, period, interval)
    try:
        df = yf.download(
            ticker, period=period, interval=interval,
            progress=False, auto_adjust=True,
        )
        if df.empty:
            logger.warning("Keine Historiedaten für %s", ticker)
            return []

        # Bei Einzelticker: MultiIndex abflachen
        if hasattr(df.columns, "levels"):
            df.columns = df.columns.get_level_values(0)

        records = []
        for ts, row in df.iterrows():
            records.append({
                "date":   ts.isoformat(),
                "open":   round(float(row["Open"]),   4) if "Open"   in row else None,
                "high":   round(float(row["High"]),   4) if "High"   in row else None,
                "low":    round(float(row["Low"]),    4) if "Low"    in row else None,
                "close":  round(float(row["Close"]),  4) if "Close"  in row else None,
                "volume": int(row["Volume"])               if "Volume" in row else None,
            })

        cache_set(cache_key, records)
        return records

    except Exception as exc:
        logger.error("History-Fehler %s: %s", ticker, exc)
        return []


def fetch_market_overview() -> Dict[str, Any]:
    """Markt-Snapshot der wichtigsten Indizes über fast_info."""
    cache_key = "market_overview"
    cached = cache_get(cache_key, TTL_PRICE)
    if cached:
        return cached

    indices = {
        "S&P 500":                "^GSPC",
        "Nasdaq":                 "^IXIC",
        "Dow Jones":              "^DJI",
        "VIX":                    "^VIX",
        "Philadelphia Semiconductor": "^SOX",
    }

    result = {}
    for name, sym in indices.items():
        try:
            fi = yf.Ticker(sym).fast_info
            price = _safe_attr(fi, "last_price")
            prev  = _safe_attr(fi, "previous_close")
            change_pct = ((price - prev) / prev * 100) if (price and prev and prev != 0) else None
            result[name] = {
                "symbol":     sym,
                "price":      price,
                "change_pct": round(change_pct, 2) if change_pct is not None else None,
            }
        except Exception as exc:
            logger.warning("Index-Fehler %s: %s", sym, exc)
            result[name] = {"symbol": sym, "price": None, "change_pct": None}
        time.sleep(0.1)

    cache_set(cache_key, result)
    return result

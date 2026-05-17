"""yfinance-basierter Datenabruf mit Cache und robustem Error Handling.

Datenquelle: yfinance (kostenlos, kein API-Key nötig)
Fallback: Fehlende Felder werden als None zurückgegeben und im Score markiert.
Bei 429-Fehlern (Rate Limit) wird mit Backoff erneut versucht.
"""
import logging
import time
from typing import Any, Dict, List, Optional

import yfinance as yf

from pipeline.cache import cache_get, cache_set

logger = logging.getLogger(__name__)

TTL_INFO = 14400   # 4h für Fundamentaldaten
TTL_PRICE = 900    # 15min für Kursdaten
TTL_HISTORY = 3600  # 1h für Kurshistorie

_RETRY_DELAYS = [2, 5, 12]  # Sekunden zwischen Retries bei Rate-Limit


def _safe_get(d: dict, *keys: str, default=None):
    for k in keys:
        v = d.get(k)
        if v is not None and v != "N/A" and v == v:  # NaN check
            return v
    return default


def _fetch_with_retry(ticker: str) -> dict:
    """Versucht yfinance.info mehrfach mit Backoff bei 429."""
    last_exc = None
    for attempt, delay in enumerate([0] + _RETRY_DELAYS):
        if delay:
            logger.info("Rate-Limit für %s – warte %ds (Versuch %d/4)", ticker, delay, attempt + 1)
            time.sleep(delay)
        try:
            yf_ticker = yf.Ticker(ticker)
            raw = yf_ticker.info or {}
            # Valider Datensatz hat mindestens einen Kurswert
            if raw.get("regularMarketPrice") or raw.get("currentPrice") or raw.get("previousClose"):
                return raw
            # Leere Antwort – kurz warten und nochmal
            if attempt < len(_RETRY_DELAYS):
                time.sleep(2)
                continue
            return raw
        except Exception as exc:
            last_exc = exc
            err_str = str(exc).lower()
            if "429" in err_str or "too many requests" in err_str:
                continue
            logger.error("yfinance Fehler für %s: %s", ticker, exc)
            return {}
    logger.error("yfinance: Alle Versuche für %s fehlgeschlagen: %s", ticker, last_exc)
    return {}


def fetch_stock_info(ticker: str) -> Dict[str, Any]:
    """Liefert Fundamentaldaten + aktueller Kurs für einen Ticker."""
    cache_key = f"info_{ticker}"
    cached = cache_get(cache_key, TTL_INFO)
    if cached:
        return cached

    logger.info("Lade Daten für %s von yfinance …", ticker)
    raw = _fetch_with_retry(ticker)
    if not raw:
        return _empty_info(ticker)

    # Kurs-Snapshot separat cachen (kürzere TTL)
    price_data = {
        "current_price": _safe_get(raw, "currentPrice", "regularMarketPrice", "navPrice"),
        "previous_close": _safe_get(raw, "previousClose", "regularMarketPreviousClose"),
        "open": _safe_get(raw, "open", "regularMarketOpen"),
        "day_high": _safe_get(raw, "dayHigh", "regularMarketDayHigh"),
        "day_low": _safe_get(raw, "dayLow", "regularMarketDayLow"),
        "volume": _safe_get(raw, "volume", "regularMarketVolume"),
        "avg_volume": _safe_get(raw, "averageVolume"),
    }
    cache_set(f"price_{ticker}", price_data)

    data = {
        # Identifikation
        "ticker": ticker,
        "name": _safe_get(raw, "shortName", "longName", default=ticker),
        "sector": _safe_get(raw, "sector", default="Unbekannt"),
        "industry": _safe_get(raw, "industry", default=""),
        "country": _safe_get(raw, "country", default=""),
        "currency": _safe_get(raw, "currency", default="USD"),
        "exchange": _safe_get(raw, "exchange", default=""),
        "website": _safe_get(raw, "website", default=""),
        # Kurs
        "current_price": price_data["current_price"],
        "previous_close": price_data["previous_close"],
        "open": price_data["open"],
        "day_high": price_data["day_high"],
        "day_low": price_data["day_low"],
        "volume": price_data["volume"],
        "avg_volume": price_data["avg_volume"],
        "high_52w": _safe_get(raw, "fiftyTwoWeekHigh"),
        "low_52w": _safe_get(raw, "fiftyTwoWeekLow"),
        # Marktdaten
        "market_cap": _safe_get(raw, "marketCap"),
        "shares_outstanding": _safe_get(raw, "sharesOutstanding"),
        "float_shares": _safe_get(raw, "floatShares"),
        "enterprise_value": _safe_get(raw, "enterpriseValue"),
        # Bewertung
        "trailing_pe": _safe_get(raw, "trailingPE"),
        "forward_pe": _safe_get(raw, "forwardPE"),
        "peg_ratio": _safe_get(raw, "pegRatio"),
        "price_to_book": _safe_get(raw, "priceToBook"),
        "price_to_sales": _safe_get(raw, "priceToSalesTrailingTwelveMonths"),
        "ev_to_ebitda": _safe_get(raw, "enterpriseToEbitda"),
        "ev_to_revenue": _safe_get(raw, "enterpriseToRevenue"),
        # Wachstum
        "revenue_growth": _safe_get(raw, "revenueGrowth"),
        "earnings_growth": _safe_get(raw, "earningsGrowth"),
        "earnings_quarterly_growth": _safe_get(raw, "earningsQuarterlyGrowth"),
        # Ergebnisse
        "total_revenue": _safe_get(raw, "totalRevenue"),
        "ebitda": _safe_get(raw, "ebitda"),
        "net_income": _safe_get(raw, "netIncomeToCommon"),
        "eps_trailing": _safe_get(raw, "trailingEps"),
        "eps_forward": _safe_get(raw, "forwardEps"),
        "free_cashflow": _safe_get(raw, "freeCashflow"),
        "operating_cashflow": _safe_get(raw, "operatingCashflow"),
        # Margen
        "gross_margins": _safe_get(raw, "grossMargins"),
        "operating_margins": _safe_get(raw, "operatingMargins"),
        "profit_margins": _safe_get(raw, "profitMargins"),
        "ebitda_margins": _safe_get(raw, "ebitdaMargins"),
        # Bilanz / Risiko
        "total_cash": _safe_get(raw, "totalCash"),
        "total_debt": _safe_get(raw, "totalDebt"),
        "debt_to_equity": _safe_get(raw, "debtToEquity"),
        "current_ratio": _safe_get(raw, "currentRatio"),
        "quick_ratio": _safe_get(raw, "quickRatio"),
        "return_on_equity": _safe_get(raw, "returnOnEquity"),
        "return_on_assets": _safe_get(raw, "returnOnAssets"),
        "beta": _safe_get(raw, "beta"),
        # Dividende
        "dividend_yield": _safe_get(raw, "dividendYield"),
        "payout_ratio": _safe_get(raw, "payoutRatio"),
        # Analysten
        "analyst_target_price": _safe_get(raw, "targetMeanPrice"),
        "analyst_target_low": _safe_get(raw, "targetLowPrice"),
        "analyst_target_high": _safe_get(raw, "targetHighPrice"),
        "recommendation_mean": _safe_get(raw, "recommendationMean"),
        "recommendation_key": _safe_get(raw, "recommendationKey"),
        "number_of_analyst_opinions": _safe_get(raw, "numberOfAnalystOpinions"),
        # Metadaten
        "data_source": "yfinance",
        "data_quality": None,  # wird in processor.py gesetzt
    }

    cache_set(cache_key, data)
    return data


def _empty_info(ticker: str) -> Dict[str, Any]:
    """Leerer Datensatz mit allen erwarteten Feldern als None."""
    fields = [
        "name", "sector", "industry", "country", "currency", "exchange", "website",
        "current_price", "previous_close", "open", "day_high", "day_low",
        "volume", "avg_volume", "high_52w", "low_52w",
        "market_cap", "shares_outstanding", "float_shares", "enterprise_value",
        "trailing_pe", "forward_pe", "peg_ratio", "price_to_book", "price_to_sales",
        "ev_to_ebitda", "ev_to_revenue", "revenue_growth", "earnings_growth",
        "earnings_quarterly_growth", "total_revenue", "ebitda", "net_income",
        "eps_trailing", "eps_forward", "free_cashflow", "operating_cashflow",
        "gross_margins", "operating_margins", "profit_margins", "ebitda_margins",
        "total_cash", "total_debt", "debt_to_equity", "current_ratio", "quick_ratio",
        "return_on_equity", "return_on_assets", "beta", "dividend_yield", "payout_ratio",
        "analyst_target_price", "analyst_target_low", "analyst_target_high",
        "recommendation_mean", "recommendation_key", "number_of_analyst_opinions",
    ]
    result = {f: None for f in fields}
    result.update({
        "ticker": ticker, "name": ticker, "currency": "USD",
        "data_source": "yfinance", "data_quality": 0.0,
        "error": "Datenabruf fehlgeschlagen",
    })
    return result


def fetch_price_history(
    ticker: str, period: str = "1y", interval: str = "1d"
) -> Optional[List[Dict]]:
    """Liefert OHLCV-Kurshistorie als Liste von Dicts."""
    cache_key = f"history_{ticker}_{period}_{interval}"
    cached = cache_get(cache_key, TTL_HISTORY)
    if cached:
        return cached

    logger.info("Lade History für %s (period=%s, interval=%s) …", ticker, period, interval)
    try:
        df = yf.download(ticker, period=period, interval=interval,
                         progress=False, auto_adjust=True)
        if df.empty:
            logger.warning("Keine Historiedaten für %s", ticker)
            return []

        # MultiIndex bei Einzelticker abflachen
        if hasattr(df.columns, "levels"):
            df.columns = df.columns.get_level_values(0)

        records = []
        for ts, row in df.iterrows():
            records.append({
                "date": ts.isoformat(),
                "open": round(float(row["Open"]), 4) if "Open" in row else None,
                "high": round(float(row["High"]), 4) if "High" in row else None,
                "low": round(float(row["Low"]), 4) if "Low" in row else None,
                "close": round(float(row["Close"]), 4) if "Close" in row else None,
                "volume": int(row["Volume"]) if "Volume" in row else None,
            })

        cache_set(cache_key, records)
        return records

    except Exception as exc:
        logger.error("Historiedaten Fehler %s: %s", ticker, exc)
        return []


def fetch_market_overview() -> Dict[str, Any]:
    """Liefert Snapshot der wichtigsten Marktindizes."""
    cache_key = "market_overview"
    cached = cache_get(cache_key, TTL_PRICE)
    if cached:
        return cached

    indices = {
        "S&P 500": "^GSPC",
        "Nasdaq": "^IXIC",
        "Dow Jones": "^DJI",
        "VIX": "^VIX",
        "Philadelphia Semiconductor": "^SOX",
    }

    result = {}
    for name, sym in indices.items():
        try:
            info = yf.Ticker(sym).info or {}
            price = _safe_get(info, "regularMarketPrice", "previousClose")
            prev = _safe_get(info, "regularMarketPreviousClose", "previousClose")
            change_pct = ((price - prev) / prev * 100) if (price and prev and prev != 0) else None
            result[name] = {
                "symbol": sym,
                "price": price,
                "change_pct": round(change_pct, 2) if change_pct is not None else None,
            }
        except Exception as exc:
            logger.warning("Marktindex Fehler %s: %s", sym, exc)
            result[name] = {"symbol": sym, "price": None, "change_pct": None}
        time.sleep(0.1)

    cache_set(cache_key, result)
    return result

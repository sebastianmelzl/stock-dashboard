"""Technische Indikatoren und Datenqualitäts-Berechnung.

Berechnet MA20/50/200, RSI(14), MACD aus der Kurshistorie.
Keine externen TA-Bibliotheken – nur pandas/numpy.
"""
import logging
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from pipeline.fetcher import fetch_stock_info, fetch_price_history

logger = logging.getLogger(__name__)

FUNDAMENTAL_FIELDS = [
    "current_price", "market_cap", "trailing_pe", "forward_pe", "peg_ratio",
    "revenue_growth", "earnings_growth", "free_cashflow", "total_revenue",
    "gross_margins", "operating_margins", "profit_margins",
    "debt_to_equity", "current_ratio", "beta",
    "analyst_target_price", "recommendation_mean",
]


def _compute_rsi(closes: pd.Series, period: int = 14) -> pd.Series:
    delta = closes.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def _compute_macd(
    closes: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    ema_fast = closes.ewm(span=fast, adjust=False).mean()
    ema_slow = closes.ewm(span=slow, adjust=False).mean()
    macd = ema_fast - ema_slow
    signal_line = macd.ewm(span=signal, adjust=False).mean()
    histogram = macd - signal_line
    return macd, signal_line, histogram


def compute_technicals(history: List[Dict]) -> Dict[str, Optional[float]]:
    """Berechnet technische Indikatoren aus OHLCV-Historie."""
    if not history or len(history) < 20:
        return {
            "ma20": None, "ma50": None, "ma200": None,
            "rsi": None, "macd": None, "macd_signal": None,
            "macd_histogram": None, "volume_trend": None,
        }

    df = pd.DataFrame(history)
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df["volume"] = pd.to_numeric(df.get("volume", pd.Series(dtype=float)), errors="coerce")
    df = df.dropna(subset=["close"])

    closes = df["close"]
    n = len(closes)

    def last(s: pd.Series) -> Optional[float]:
        v = s.dropna()
        return round(float(v.iloc[-1]), 4) if not v.empty else None

    ma20 = last(closes.rolling(20).mean()) if n >= 20 else None
    ma50 = last(closes.rolling(50).mean()) if n >= 50 else None
    ma200 = last(closes.rolling(200).mean()) if n >= 200 else None

    rsi = last(_compute_rsi(closes)) if n >= 15 else None

    macd_val = macd_sig = macd_hist = None
    if n >= 27:
        m, s, h = _compute_macd(closes)
        macd_val = last(m)
        macd_sig = last(s)
        macd_hist = last(h)

    # Volumen-Trend: Durchschnitt letzte 5 Tage vs. letzte 20 Tage
    vol_trend = None
    if "volume" in df.columns and n >= 20:
        avg5 = df["volume"].tail(5).mean()
        avg20 = df["volume"].tail(20).mean()
        if avg20 and avg20 > 0:
            vol_trend = round(float((avg5 - avg20) / avg20), 4)

    return {
        "ma20": ma20,
        "ma50": ma50,
        "ma200": ma200,
        "rsi": rsi,
        "macd": macd_val,
        "macd_signal": macd_sig,
        "macd_histogram": macd_hist,
        "volume_trend": vol_trend,
    }


def compute_data_quality(data: Dict[str, Any]) -> float:
    """Berechnet Datenqualität als Anteil verfügbarer Felder (0.0–1.0)."""
    available = sum(1 for f in FUNDAMENTAL_FIELDS if data.get(f) is not None)
    return round(available / len(FUNDAMENTAL_FIELDS), 2)


def compute_change(current: Optional[float], previous: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
    """Liefert absolute und prozentuale Kursveränderung."""
    if current is None or previous is None or previous == 0:
        return None, None
    change = current - previous
    change_pct = (change / previous) * 100
    return round(change, 4), round(change_pct, 2)


def process_stock(ticker: str) -> Dict[str, Any]:
    """Vollständige Verarbeitung für einen Ticker: Fundamentaldaten + Technicals."""
    info = fetch_stock_info(ticker)

    # Kurshistorie (1 Jahr für Technicals)
    history = fetch_price_history(ticker, period="1y", interval="1d")
    technicals = compute_technicals(history or [])

    # Tagesveränderung
    change, change_pct = compute_change(
        info.get("current_price"), info.get("previous_close")
    )

    # Abstand zum 52-Wochen-Hoch/-Tief
    price = info.get("current_price")
    high52 = info.get("high_52w")
    low52 = info.get("low_52w")
    pct_from_high = round((price - high52) / high52 * 100, 2) if (price and high52 and high52 > 0) else None
    pct_from_low = round((price - low52) / low52 * 100, 2) if (price and low52 and low52 > 0) else None

    # Upside zum Analystenziel
    target = info.get("analyst_target_price")
    upside_to_target = round((target - price) / price * 100, 2) if (target and price and price > 0) else None

    # Debt/Equity normalisieren: yfinance gibt manchmal Prozent statt Dezimal
    de = info.get("debt_to_equity")
    if de is not None and de > 20:
        de = de / 100  # War als Prozent, umrechnen

    result = {
        **info,
        **technicals,
        "change": change,
        "change_pct": change_pct,
        "pct_from_52w_high": pct_from_high,
        "pct_from_52w_low": pct_from_low,
        "upside_to_target": upside_to_target,
        "debt_to_equity": de,
    }

    result["data_quality"] = compute_data_quality(result)
    return result

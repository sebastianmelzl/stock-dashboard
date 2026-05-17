"""Technischer Score (0–25 Punkte).

Bewertet: MA-Trend (MA20/50/200), RSI, MACD, Volumen-Trend.
"""
from typing import Any, Dict, List, Optional, Tuple


def score_technical(data: Dict[str, Any]) -> Tuple[int, List[str]]:
    score = 0
    details: List[str] = []

    price: Optional[float] = data.get("current_price")
    ma20: Optional[float] = data.get("ma20")
    ma50: Optional[float] = data.get("ma50")
    ma200: Optional[float] = data.get("ma200")
    rsi: Optional[float] = data.get("rsi")
    macd: Optional[float] = data.get("macd")
    macd_signal: Optional[float] = data.get("macd_signal")
    vol_trend: Optional[float] = data.get("volume_trend")

    # --- Gleitende Durchschnitte (0–12 Punkte) ---
    ma_available = 0

    if price and ma200 is not None:
        ma_available += 1
        if price > ma200:
            score += 5
            pct = (price - ma200) / ma200 * 100
            details.append(f"Kurs über MA200 (+{pct:.1f}%) – Aufwärtstrend")
        else:
            pct = (price - ma200) / ma200 * 100
            details.append(f"Kurs unter MA200 ({pct:.1f}%) – Abwärtstrend")

    if price and ma50 is not None:
        ma_available += 1
        if price > ma50:
            score += 4
            pct = (price - ma50) / ma50 * 100
            details.append(f"Kurs über MA50 (+{pct:.1f}%)")
        else:
            pct = (price - ma50) / ma50 * 100
            details.append(f"Kurs unter MA50 ({pct:.1f}%)")

    if price and ma20 is not None:
        ma_available += 1
        if price > ma20:
            score += 3
            details.append("Kurs über MA20 – kurzfristig bullisch")
        else:
            details.append("Kurs unter MA20 – kurzfristig schwach")

    if ma_available == 0:
        details.append("Gleitende Durchschnitte: keine Daten")

    # Goldenes/Todeskreuz MA50 vs MA200
    if ma50 and ma200:
        if ma50 > ma200:
            score += 1
            details.append("Goldenes Kreuz: MA50 > MA200")
        else:
            details.append("Todeskreuz: MA50 < MA200")

    # --- RSI (0–7 Punkte, Malus möglich) ---
    if rsi is not None:
        if 40 <= rsi <= 55:
            score += 7
            details.append(f"RSI optimal: {rsi:.1f} (neutraler Bereich)")
        elif 30 <= rsi < 40:
            score += 6
            details.append(f"RSI leicht überverkauft (Kaufgelegenheit?): {rsi:.1f}")
        elif 55 < rsi <= 65:
            score += 4
            details.append(f"RSI leicht überkauft: {rsi:.1f}")
        elif rsi < 30:
            score += 4
            details.append(f"RSI stark überverkauft: {rsi:.1f}")
        elif 65 < rsi <= 75:
            score += 1
            details.append(f"RSI überkauft: {rsi:.1f}")
        else:
            score -= 1
            details.append(f"RSI extrem überkauft ({rsi:.1f}) – Vorsicht")
    else:
        details.append("RSI: keine Daten")

    # --- MACD (0–4 Punkte) ---
    if macd is not None and macd_signal is not None:
        if macd > macd_signal:
            score += 4
            details.append(f"MACD bullisch (MACD: {macd:.3f} > Signal: {macd_signal:.3f})")
        else:
            details.append(f"MACD bearisch (MACD: {macd:.3f} < Signal: {macd_signal:.3f})")
    else:
        details.append("MACD: keine Daten")

    # --- Volumen-Trend (0–1 Punkt) ---
    if vol_trend is not None:
        if vol_trend > 0.10:
            score += 1
            details.append(f"Volumen steigend (+{vol_trend:.0%} vs. 20T-Ø)")
        elif vol_trend < -0.20:
            details.append(f"Volumen rückläufig ({vol_trend:.0%} vs. 20T-Ø)")

    score = max(0, min(25, score))
    return score, details

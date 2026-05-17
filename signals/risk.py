"""Risiko-Score (0–25 Punkte).

Bewertet: Verschuldung, Liquidität, Beta, Marktkapitalisierung, Analysten-Konsens.
"""
from typing import Any, Dict, List, Tuple


def score_risk(data: Dict[str, Any]) -> Tuple[int, List[str]]:
    score = 0
    details: List[str] = []

    # --- Verschuldung D/E (0–8 Punkte) ---
    de = data.get("debt_to_equity")
    if de is not None:
        if de < 0.2:
            score += 8
            details.append(f"Bilanz hervorragend: D/E {de:.2f} – kaum Schulden")
        elif de < 0.5:
            score += 7
            details.append(f"Bilanz stark: D/E {de:.2f}")
        elif de < 1.0:
            score += 5
            details.append(f"Verschuldung moderat: D/E {de:.2f}")
        elif de < 2.0:
            score += 3
            details.append(f"Verschuldung erhöht: D/E {de:.2f}")
        elif de < 4.0:
            score += 1
            details.append(f"Verschuldung hoch: D/E {de:.2f}")
        else:
            details.append(f"Verschuldung sehr hoch: D/E {de:.2f} – Risiko")
    else:
        details.append("D/E: keine Daten")

    # --- Liquidität Current Ratio (0–5 Punkte) ---
    cr = data.get("current_ratio")
    if cr is not None:
        if cr > 3.0:
            score += 5
            details.append(f"Liquidität exzellent: Current Ratio {cr:.2f}")
        elif cr > 2.0:
            score += 4
            details.append(f"Liquidität stark: Current Ratio {cr:.2f}")
        elif cr > 1.5:
            score += 3
            details.append(f"Liquidität gut: Current Ratio {cr:.2f}")
        elif cr > 1.0:
            score += 2
            details.append(f"Liquidität ausreichend: Current Ratio {cr:.2f}")
        elif cr > 0.8:
            score += 0
            details.append(f"Liquidität angespannt: Current Ratio {cr:.2f}")
        else:
            score -= 1
            details.append(f"Liquiditätsprobleme: Current Ratio {cr:.2f}")
    else:
        details.append("Current Ratio: keine Daten")

    # --- Beta / Volatilität (0–5 Punkte) ---
    beta = data.get("beta")
    if beta is not None:
        if beta < 0.7:
            score += 5
            details.append(f"Sehr defensiv: Beta {beta:.2f}")
        elif beta < 1.0:
            score += 4
            details.append(f"Defensiv: Beta {beta:.2f}")
        elif beta < 1.3:
            score += 3
            details.append(f"Markt-Beta: {beta:.2f}")
        elif beta < 1.7:
            score += 2
            details.append(f"Erhöhte Volatilität: Beta {beta:.2f}")
        elif beta < 2.2:
            score += 1
            details.append(f"Hohe Volatilität: Beta {beta:.2f}")
        else:
            details.append(f"Sehr hohe Volatilität: Beta {beta:.2f}")
    else:
        details.append("Beta: keine Daten")

    # --- Marktkapitalisierung (0–4 Punkte) ---
    mcap = data.get("market_cap")
    if mcap is not None:
        if mcap > 500e9:
            score += 4
            details.append(f"Mega Cap: {_fmt_mcap(mcap)}")
        elif mcap > 100e9:
            score += 3
            details.append(f"Large Cap: {_fmt_mcap(mcap)}")
        elif mcap > 20e9:
            score += 2
            details.append(f"Mid Cap: {_fmt_mcap(mcap)}")
        elif mcap > 2e9:
            score += 1
            details.append(f"Small Cap: {_fmt_mcap(mcap)}")
        else:
            details.append(f"Micro Cap: {_fmt_mcap(mcap)} – erhöhtes Risiko")
    else:
        details.append("Marktkapitalisierung: keine Daten")

    # --- Analysten-Konsens (0–3 Punkte) ---
    # yfinance: 1.0=Strong Buy, 2.0=Buy, 3.0=Hold, 4.0=Sell, 5.0=Strong Sell
    rec = data.get("recommendation_mean")
    if rec is not None:
        n_analysts = data.get("number_of_analyst_opinions", 0) or 0
        analyst_info = f"({int(n_analysts)} Analysten)" if n_analysts > 0 else ""
        if rec <= 1.5:
            score += 3
            details.append(f"Analysten: Strong Buy {analyst_info}")
        elif rec <= 2.2:
            score += 2
            details.append(f"Analysten: Buy {analyst_info}")
        elif rec <= 2.8:
            score += 1
            details.append(f"Analysten: Hold {analyst_info}")
        elif rec <= 3.5:
            score += 0
            details.append(f"Analysten: Underperform {analyst_info}")
        else:
            score -= 1
            details.append(f"Analysten: Sell {analyst_info}")
    else:
        details.append("Analysten-Konsens: keine Daten")

    score = max(0, min(25, score))
    return score, details


def _fmt_mcap(val: float) -> str:
    if val >= 1e12:
        return f"${val/1e12:.2f}T"
    if val >= 1e9:
        return f"${val/1e9:.1f}B"
    return f"${val/1e6:.0f}M"

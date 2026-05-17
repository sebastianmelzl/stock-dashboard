"""Fundamental-Score (0–25 Punkte).

Bewertet: Umsatzwachstum, Gewinnwachstum, Free Cashflow, Margen.
"""
from typing import Any, Dict, List, Tuple


def score_fundamental(data: Dict[str, Any]) -> Tuple[int, List[str]]:
    score = 0
    details: List[str] = []

    # --- Umsatzwachstum (0–10 Punkte) ---
    rev_growth = data.get("revenue_growth")
    if rev_growth is not None:
        if rev_growth > 0.30:
            score += 10
            details.append(f"Umsatzwachstum exzellent: +{rev_growth:.1%}")
        elif rev_growth > 0.15:
            score += 7
            details.append(f"Umsatzwachstum stark: +{rev_growth:.1%}")
        elif rev_growth > 0.05:
            score += 4
            details.append(f"Umsatzwachstum positiv: +{rev_growth:.1%}")
        elif rev_growth > 0:
            score += 2
            details.append(f"Umsatzwachstum gering: +{rev_growth:.1%}")
        else:
            details.append(f"Umsatzrückgang: {rev_growth:.1%}")
    else:
        details.append("Umsatzwachstum: keine Daten")

    # --- Gewinnwachstum (0–8 Punkte) ---
    earn_growth = data.get("earnings_growth")
    if earn_growth is not None:
        if earn_growth > 0.30:
            score += 8
            details.append(f"Gewinnwachstum exzellent: +{earn_growth:.1%}")
        elif earn_growth > 0.15:
            score += 6
            details.append(f"Gewinnwachstum stark: +{earn_growth:.1%}")
        elif earn_growth > 0.05:
            score += 4
            details.append(f"Gewinnwachstum positiv: +{earn_growth:.1%}")
        elif earn_growth > 0:
            score += 2
            details.append(f"Gewinnwachstum gering: +{earn_growth:.1%}")
        elif earn_growth > -0.10:
            score += 0
            details.append(f"Gewinn leicht rückläufig: {earn_growth:.1%}")
        else:
            score -= 2
            details.append(f"Gewinnrückgang signifikant: {earn_growth:.1%}")
    else:
        details.append("Gewinnwachstum: keine Daten")

    # --- Free Cash Flow (0–7 Punkte) ---
    fcf = data.get("free_cashflow")
    revenue = data.get("total_revenue")
    if fcf is not None:
        if fcf > 0:
            score += 3
            details.append(f"FCF positiv: {_fmt_billion(fcf)}")
            if revenue and revenue > 0:
                fcf_margin = fcf / revenue
                if fcf_margin > 0.20:
                    score += 4
                    details.append(f"FCF-Marge exzellent: {fcf_margin:.1%}")
                elif fcf_margin > 0.10:
                    score += 3
                    details.append(f"FCF-Marge stark: {fcf_margin:.1%}")
                elif fcf_margin > 0.04:
                    score += 1
                    details.append(f"FCF-Marge ok: {fcf_margin:.1%}")
        else:
            details.append(f"FCF negativ: {_fmt_billion(fcf)}")
    else:
        details.append("FCF: keine Daten")

    score = max(0, min(25, score))
    return score, details


def _fmt_billion(val: float) -> str:
    if abs(val) >= 1e9:
        return f"${val/1e9:.1f}B"
    if abs(val) >= 1e6:
        return f"${val/1e6:.0f}M"
    return f"${val:,.0f}"

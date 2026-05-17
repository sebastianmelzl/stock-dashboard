"""Bewertungs-Score (0–25 Punkte).

Bewertet: KGV (forward/trailing), PEG, EV/EBITDA, Analysten-Upside.
"""
from typing import Any, Dict, List, Tuple


def score_valuation(data: Dict[str, Any]) -> Tuple[int, List[str]]:
    score = 0
    details: List[str] = []

    # --- KGV: Forward > Trailing bevorzugt (0–10 Punkte) ---
    pe = data.get("forward_pe") or data.get("trailing_pe")
    pe_label = "Forward-KGV" if data.get("forward_pe") else "Trailing-KGV"

    if pe is not None and pe > 0:
        if pe < 12:
            score += 10
            details.append(f"{pe_label} sehr attraktiv: {pe:.1f}")
        elif pe < 20:
            score += 8
            details.append(f"{pe_label} attraktiv: {pe:.1f}")
        elif pe < 30:
            score += 5
            details.append(f"{pe_label} fair: {pe:.1f}")
        elif pe < 45:
            score += 2
            details.append(f"{pe_label} erhöht: {pe:.1f}")
        else:
            details.append(f"{pe_label} sehr hoch: {pe:.1f}")
    elif pe is not None and pe < 0:
        details.append(f"{pe_label} negativ (Verlust): {pe:.1f}")
    else:
        details.append("KGV: keine Daten")

    # --- PEG-Ratio (0–5 Punkte) ---
    peg = data.get("peg_ratio")
    if peg is not None and peg > 0:
        if peg < 0.8:
            score += 5
            details.append(f"PEG sehr attraktiv: {peg:.2f}")
        elif peg < 1.2:
            score += 4
            details.append(f"PEG attraktiv: {peg:.2f}")
        elif peg < 1.8:
            score += 2
            details.append(f"PEG fair: {peg:.2f}")
        elif peg < 2.5:
            score += 1
            details.append(f"PEG erhöht: {peg:.2f}")
        else:
            details.append(f"PEG hoch: {peg:.2f}")
    else:
        details.append("PEG: keine Daten")

    # --- EV/EBITDA (0–5 Punkte) ---
    ev_ebitda = data.get("ev_to_ebitda")
    if ev_ebitda is not None and ev_ebitda > 0:
        if ev_ebitda < 8:
            score += 5
            details.append(f"EV/EBITDA günstig: {ev_ebitda:.1f}")
        elif ev_ebitda < 15:
            score += 4
            details.append(f"EV/EBITDA fair: {ev_ebitda:.1f}")
        elif ev_ebitda < 25:
            score += 2
            details.append(f"EV/EBITDA erhöht: {ev_ebitda:.1f}")
        elif ev_ebitda < 40:
            score += 1
            details.append(f"EV/EBITDA hoch: {ev_ebitda:.1f}")
        else:
            details.append(f"EV/EBITDA sehr hoch: {ev_ebitda:.1f}")
    else:
        details.append("EV/EBITDA: keine Daten")

    # --- Analysten-Upside zum Kursziel (0–5 Punkte) ---
    upside = data.get("upside_to_target")
    if upside is not None:
        if upside > 35:
            score += 5
            details.append(f"Analysten-Upside sehr hoch: +{upside:.1f}%")
        elif upside > 20:
            score += 4
            details.append(f"Analysten-Upside stark: +{upside:.1f}%")
        elif upside > 10:
            score += 3
            details.append(f"Analysten-Upside vorhanden: +{upside:.1f}%")
        elif upside > 0:
            score += 1
            details.append(f"Analysten-Upside gering: +{upside:.1f}%")
        else:
            details.append(f"Kurs über Analystenziel: {upside:.1f}%")
    else:
        details.append("Analysten-Kursziel: keine Daten")

    score = max(0, min(25, score))
    return score, details

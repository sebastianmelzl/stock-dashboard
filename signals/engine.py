"""Signal-Engine: Aggregiert die 4 Teil-Scores zu einem Gesamtsignal.

Scoring-System (transparent):
  Fundamental-Score:  0–25 Punkte  (Wachstum, FCF, Margen)
  Bewertungs-Score:   0–25 Punkte  (KGV, PEG, EV/EBITDA, Upside)
  Technischer Score:  0–25 Punkte  (MA, RSI, MACD)
  Risiko-Score:       0–25 Punkte  (Verschuldung, Liquidität, Beta, Größe)
  Gesamt:             0–100 Punkte

Signalschwellen (konfigurierbar in config/settings.yaml):
  72–100 → Strong Buy Candidate
  58–71  → Buy Candidate
  42–57  → Watch
  0–41   → Avoid
"""
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from pipeline.processor import process_stock
from signals.fundamental import score_fundamental
from signals.technical import score_technical
from signals.valuation import score_valuation
from signals.risk import score_risk

logger = logging.getLogger(__name__)

_ROOT = Path(__file__).parent.parent
SIGNAL_HISTORY_FILE = _ROOT / "data" / "signals" / "history.json"
SETTINGS_FILE = _ROOT / "config" / "settings.yaml"


def _load_thresholds() -> Dict[str, int]:
    try:
        cfg = yaml.safe_load(SETTINGS_FILE.read_text())
        return cfg["signals"]["thresholds"]
    except Exception:
        return {"strong_buy": 72, "buy": 58, "watch": 42}


def _load_min_quality() -> float:
    try:
        cfg = yaml.safe_load(SETTINGS_FILE.read_text())
        return cfg["signals"].get("min_data_quality", 0.35)
    except Exception:
        return 0.35


@dataclass
class SignalResult:
    ticker: str
    name: str
    total_score: int
    fundamental_score: int
    valuation_score: int
    technical_score: int
    risk_score: int
    label: str          # "Strong Buy" | "Buy" | "Watch" | "Avoid" | "Insufficient Data"
    label_de: str       # Deutsch
    label_color: str    # "green" | "teal" | "yellow" | "red" | "gray"
    confidence: float   # Datenqualität 0.0–1.0
    top_reasons: List[str] = field(default_factory=list)
    fundamental_details: List[str] = field(default_factory=list)
    valuation_details: List[str] = field(default_factory=list)
    technical_details: List[str] = field(default_factory=list)
    risk_details: List[str] = field(default_factory=list)
    computed_at: str = ""
    data_source: str = "yfinance"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _classify(score: int, thresholds: Dict[str, int], quality: float, min_quality: float):
    if quality < min_quality:
        return "Insufficient Data", "Datenlage unzureichend", "gray"
    if score >= thresholds["strong_buy"]:
        return "Strong Buy", "Starker Kaufkandidat", "green"
    if score >= thresholds["buy"]:
        return "Buy", "Kaufkandidat", "teal"
    if score >= thresholds["watch"]:
        return "Watch", "Beobachten", "yellow"
    return "Avoid", "Meiden", "red"


def _top_reasons(
    f_details: List[str],
    v_details: List[str],
    t_details: List[str],
    r_details: List[str],
    label: str,
) -> List[str]:
    """Wählt die 3 relevantesten Gründe für das Signal aus."""
    positive_keywords = ["stark", "exzellent", "attraktiv", "günstig", "positiv",
                         "über", "bullisch", "optimal", "Buy", "hervorragend"]
    negative_keywords = ["hoch", "schwach", "rückgang", "unter", "bearisch",
                         "negativ", "sehr hoch", "Sell"]

    all_details = f_details + v_details + t_details + r_details
    is_positive = label in ("Strong Buy", "Buy")

    keywords = positive_keywords if is_positive else negative_keywords
    ranked = [d for d in all_details if any(k.lower() in d.lower() for k in keywords)]
    rest = [d for d in all_details if d not in ranked]

    combined = ranked + rest
    return combined[:3]


def compute_signal(ticker: str, stock_data: Optional[Dict] = None) -> SignalResult:
    """Berechnet das vollständige Signal für einen Ticker."""
    thresholds = _load_thresholds()
    min_quality = _load_min_quality()

    if stock_data is None:
        logger.info("Verarbeite Daten für %s …", ticker)
        stock_data = process_stock(ticker)

    quality = stock_data.get("data_quality", 0.0) or 0.0

    f_score, f_details = score_fundamental(stock_data)
    v_score, v_details = score_valuation(stock_data)
    t_score, t_details = score_technical(stock_data)
    r_score, r_details = score_risk(stock_data)

    total = f_score + v_score + t_score + r_score
    label, label_de, color = _classify(total, thresholds, quality, min_quality)

    top = _top_reasons(f_details, v_details, t_details, r_details, label)

    return SignalResult(
        ticker=ticker,
        name=stock_data.get("name", ticker),
        total_score=total,
        fundamental_score=f_score,
        valuation_score=v_score,
        technical_score=t_score,
        risk_score=r_score,
        label=label,
        label_de=label_de,
        label_color=color,
        confidence=quality,
        top_reasons=top,
        fundamental_details=f_details,
        valuation_details=v_details,
        technical_details=t_details,
        risk_details=r_details,
        computed_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
        data_source=stock_data.get("data_source", "yfinance"),
    )


def compute_all_signals(tickers: List[str]) -> List[SignalResult]:
    """Berechnet Signale für alle Ticker der Watchlist."""
    results = []
    for ticker in tickers:
        try:
            result = compute_signal(ticker)
            results.append(result)
            logger.info(
                "%s → %s (%d/100, Qualität: %.0f%%)",
                ticker, result.label, result.total_score, result.confidence * 100,
            )
        except Exception as exc:
            logger.error("Signal-Fehler für %s: %s", ticker, exc)
            results.append(SignalResult(
                ticker=ticker, name=ticker,
                total_score=0, fundamental_score=0, valuation_score=0,
                technical_score=0, risk_score=0,
                label="Error", label_de="Fehler", label_color="gray",
                confidence=0.0, top_reasons=[f"Fehler: {exc}"],
                computed_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            ))
    return results


def load_previous_signals() -> Dict[str, Dict]:
    """Lädt die zuletzt gespeicherten Signale aus der Datei."""
    if not SIGNAL_HISTORY_FILE.exists():
        return {}
    try:
        raw = json.loads(SIGNAL_HISTORY_FILE.read_text(encoding="utf-8"))
        return {entry["ticker"]: entry for entry in raw}
    except Exception as exc:
        logger.warning("Signal-History nicht lesbar: %s", exc)
        return {}


def save_signals(signals: List[SignalResult]) -> None:
    """Speichert aktuelle Signale als JSON."""
    SIGNAL_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = [s.to_dict() for s in signals]
    SIGNAL_HISTORY_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    logger.info("Signale gespeichert: %d Ticker", len(signals))


def detect_changes(
    current: List[SignalResult],
    previous: Dict[str, Dict],
    delta_threshold: int = 8,
) -> List[Dict]:
    """Erkennt signifikante Signalveränderungen."""
    changes = []
    for sig in current:
        prev = previous.get(sig.ticker)
        if not prev:
            if sig.label in ("Strong Buy", "Buy"):
                changes.append({
                    "ticker": sig.ticker,
                    "type": "new_signal",
                    "new_label": sig.label,
                    "new_label_de": sig.label_de,
                    "new_score": sig.total_score,
                    "prev_score": None,
                    "delta": None,
                    "top_reasons": sig.top_reasons,
                })
            continue

        prev_score = prev.get("total_score", 0)
        delta = sig.total_score - prev_score
        prev_label = prev.get("label", "")

        is_upgrade = (
            sig.label in ("Strong Buy", "Buy") and
            prev_label not in ("Strong Buy", "Buy")
        )
        is_significant = abs(delta) >= delta_threshold

        if is_upgrade or is_significant:
            changes.append({
                "ticker": sig.ticker,
                "type": "upgrade" if delta > 0 else "downgrade",
                "new_label": sig.label,
                "new_label_de": sig.label_de,
                "prev_label": prev_label,
                "prev_label_de": prev.get("label_de", ""),
                "new_score": sig.total_score,
                "prev_score": prev_score,
                "delta": delta,
                "top_reasons": sig.top_reasons,
            })
    return changes

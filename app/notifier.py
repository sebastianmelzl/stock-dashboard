"""Telegram-Benachrichtigung für Kauf-Signale.

Setup:
  1. @BotFather in Telegram → /newbot → Token kopieren
  2. Dem Bot einmal schreiben, dann:
     curl "https://api.telegram.org/bot<TOKEN>/getUpdates"
     → chat.id aus der Antwort kopieren
  3. Railway-Env-Variablen setzen:
     railway variables set TELEGRAM_BOT_TOKEN=<token> TELEGRAM_CHAT_ID=<id>

Ohne Token: Ausgabe nur ins Log (kein Absturz).
"""
import logging
import os
from typing import List, Optional

import httpx

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"

DASHBOARD_URL = os.environ.get(
    "DASHBOARD_URL",
    "https://stock-dashboard-production-028c.up.railway.app",
)


def _credentials() -> tuple[Optional[str], Optional[str]]:
    return os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")


def _telegram_configured() -> bool:
    token, chat_id = _credentials()
    return bool(token and chat_id)


async def send_telegram(text: str) -> bool:
    """Sendet eine Nachricht via Telegram Bot API (async)."""
    token, chat_id = _credentials()
    if not token or not chat_id:
        logger.info("[Notifier] Telegram nicht konfiguriert – Ausgabe nur im Log")
        return False

    url = TELEGRAM_API.format(token=token)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            })
        if resp.status_code == 200:
            logger.info("[Notifier] Telegram-Nachricht gesendet")
            return True
        logger.warning("[Notifier] Telegram-Fehler %d: %s", resp.status_code, resp.text[:200])
        return False
    except Exception as exc:
        logger.error("[Notifier] Telegram-Ausnahme: %s", exc)
        return False


def _signal_emoji(label: str) -> str:
    return {
        "Strong Buy": "🟢",
        "Buy": "🔵",
        "Watch": "🟡",
        "Avoid": "🔴",
    }.get(label, "⚪")


def _change_emoji(delta: Optional[int]) -> str:
    if delta is None: return "🆕"
    if delta >= 15: return "🚀"
    if delta >= 8:  return "⬆️"
    if delta <= -8: return "⬇️"
    return "↕️"


def format_alert_message(changes: List[dict]) -> str:
    """Formatiert eine strukturierte Telegram-Nachricht für Kauf-Signale."""
    lines = [f"<b>📈 Aktien-Signale – {len(changes)} Alert(s)</b>\n"]

    for c in changes:
        ticker   = c["ticker"]
        label    = c["new_label"]
        label_de = c["new_label_de"]
        score    = c["new_score"]
        delta    = c.get("delta")
        reasons  = c.get("top_reasons", [])[:3]

        sig_emoji = _signal_emoji(label)
        chg_emoji = _change_emoji(delta)

        delta_str = f" {chg_emoji} <b>{delta:+d} Punkte</b>" if delta is not None else " 🆕 Erstsignal"
        prev_str  = f" (vorher: {c['prev_score']})" if c.get("prev_score") is not None else ""

        lines.append(
            f"{sig_emoji} <b>{ticker} – {label_de}</b>\n"
            f"Score: <b>{score}/100</b>{delta_str}{prev_str}"
        )

        for r in reasons:
            lines.append(f"  → {r}")

        url = f"{DASHBOARD_URL}/stock/{ticker}"
        lines.append(f'  <a href="{url}">🔗 Detail-Ansicht</a>\n')

    lines.append(f'<a href="{DASHBOARD_URL}">📊 Dashboard öffnen</a>')
    return "\n".join(lines)


def format_summary_message(signals: list, elapsed_s: float) -> str:
    """Kompakte Zusammenfassung nach jedem Signal-Check (ins Log, nicht Telegram)."""
    counts = {}
    for s in signals:
        counts[s.label] = counts.get(s.label, 0) + 1

    parts = []
    for label in ("Strong Buy", "Buy", "Watch", "Avoid"):
        n = counts.get(label, 0)
        if n:
            parts.append(f"{_signal_emoji(label)} {label}: {n}")

    return f"Signal-Check: {' · '.join(parts)} ({elapsed_s:.1f}s)"


async def notify_alerts(changes: List[dict]) -> None:
    """Prüft ob Alerts vorliegen und sendet ggf. Telegram-Nachricht."""
    if not changes:
        return

    msg = format_alert_message(changes)

    # Immer ins Log
    logger.info("[Alert]\n%s", msg.replace("<b>", "").replace("</b>", "")
                .replace("<a href=", "").replace("</a>", ""))

    # Telegram falls konfiguriert
    if _telegram_configured():
        await send_telegram(msg)
    else:
        logger.warning(
            "[Notifier] Telegram nicht konfiguriert. "
            "Setze TELEGRAM_BOT_TOKEN und TELEGRAM_CHAT_ID als Umgebungsvariablen."
        )

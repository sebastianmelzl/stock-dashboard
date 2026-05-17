# 📈 Aktien-Dashboard

Lokales Aktien-Dashboard mit Kauf-Signal-Engine, interaktiven Charts und Terminal-Benachrichtigung.

## Inhalt
- [Setup](#setup)
- [Dashboard starten](#dashboard-starten)
- [Watchlist ändern](#watchlist-ändern)
- [Signale im Terminal](#signale-im-terminal)
- [Cronjob aktivieren](#cronjob-aktivieren)
- [Signalregeln anpassen](#signalregeln-anpassen)
- [Datenquellen & Fallbacks](#datenquellen--fallbacks)
- [Projektstruktur](#projektstruktur)

---

## Setup

```bash
cd stock-dashboard

# Abhängigkeiten installieren
make install

# Oder manuell:
pip install -r requirements.txt
```

**Systemvoraussetzungen:** Python 3.9+, macOS oder Linux

---

## Dashboard starten

```bash
make run
# → http://localhost:8000
```

Oder direkt:
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Der erste Start dauert 30–90 Sekunden, da alle Ticker-Daten von yfinance geladen werden.

---

## Watchlist ändern

**Option 1 – Im Browser:** Ganz unten auf der Dashboard-Seite → Ticker eingeben → Hinzufügen / ✕ Entfernen

**Option 2 – Datei direkt bearbeiten:**
```bash
nano config/watchlist.yaml
```

Format:
```yaml
tickers:
  - ticker: AAPL
    name: Apple Inc.
    sector: Technologie
    region: US
```

Nach Änderung im Browser auf ⟳ klicken oder:
```bash
make clear-cache && make run
```

---

## Signale im Terminal

```bash
# Einfache Ausgabe
python scripts/check_signals.py

# Detailliert (zeigt jeden Ticker beim Laden)
python scripts/check_signals.py --verbose

# Nur bestimmte Ticker
python scripts/check_signals.py --tickers AAPL NVDA TSLA

# Ausgabe als JSON-Datei
python scripts/check_signals.py --output reports/signals.json

# Niedrigere Alert-Schwelle (Standard: 8 Punkte Änderung)
python scripts/check_signals.py --delta 5
```

**Beispiel-Ausgabe:**
```
╔══════════════════════════════╗
║ Aktien Signal-Check          ║
║ 17.05.2026 09:00:00 · 11     ║
╚══════════════════════════════╝

  Signal-Übersicht
  ──────────────────────────────────────────────────────────
  NVDA  ⬆⬆ Starker Kaufkandidat  ████████████████░░  78
  MSFT  ↑  Kaufkandidat          ████████████░░░░░░  65
  AAPL  ◎  Beobachten            ████████░░░░░░░░░░  52
  NIO   ↓  Meiden                ████░░░░░░░░░░░░░░  30
```

---

## Cronjob aktivieren

### macOS / Linux – Stündlich, werktags 09:00–18:00

```bash
# Crontab öffnen
crontab -e
```

Folgende Zeilen einfügen:
```cron
# Aktien-Signalcheck – stündlich, werktags
0 9-18 * * 1-5 cd /Users/sebastianmelzl/Desktop/stock-dashboard && /usr/bin/python3 scripts/check_signals.py >> logs/signals.log 2>&1

# Daten-Update – alle 30 Minuten, werktags
*/30 8-19 * * 1-5 cd /Users/sebastianmelzl/Desktop/stock-dashboard && /usr/bin/python3 scripts/update_data.py >> logs/update.log 2>&1
```

> **Pfad anpassen:** `/Users/sebastianmelzl/Desktop/stock-dashboard` → eigener Pfad

Python-Pfad prüfen:
```bash
which python3
```

Logs prüfen:
```bash
tail -f logs/signals.log
tail -f logs/update.log
```

### Cron verifizieren:
```bash
crontab -l
```

### Alternativer Einzellauf (macOS launchd):
Für macOS-Users die Cron bevorzugen zu vermeiden:
```bash
# Einmalig testen
make check-signals
```

---

## Signalregeln anpassen

Datei: `config/settings.yaml`

```yaml
signals:
  thresholds:
    strong_buy: 72   # Ab diesem Score: Strong Buy
    buy: 58          # Ab diesem Score: Buy
    watch: 42        # Ab diesem Score: Watch
                     # Darunter: Avoid

  min_data_quality: 0.35  # Mindest-Datenverfügbarkeit (0.0–1.0)

  alert_score_delta: 8    # Mindest-Punkteänderung für Terminal-Alert

  alert_on_signals:       # Nur bei diesen Labels benachrichtigen
    - "Strong Buy"
    - "Buy"
```

### Scoring-System (transparent):

| Kategorie    | Max. Punkte | Was wird bewertet |
|-------------|------------|-------------------|
| Fundamental | 25 | Umsatzwachstum, Gewinnwachstum, FCF, Margen |
| Bewertung   | 25 | KGV, PEG, EV/EBITDA, Analysten-Upside |
| Technik     | 25 | MA20/50/200, RSI, MACD, Volumen |
| Risiko      | 25 | D/E-Ratio, Liquidität, Beta, Marktgröße, Konsens |
| **Gesamt**  | **100** | |

### Scoring-Dateien:
- `signals/fundamental.py` – Umsatz-/Gewinnwachstum, FCF
- `signals/valuation.py` – Bewertungsmultiplikatoren
- `signals/technical.py` – Technische Indikatoren
- `signals/risk.py` – Risikometriken

---

## Datenquellen & Fallbacks

| Quelle | Status | Felder |
|--------|--------|--------|
| **yfinance** | ✅ Aktiv (kostenlos) | Kurs, Fundamental, Technisch |
| FactSet | 🔒 Erfordert Auth | – |
| Morningstar | 🔒 Erfordert Auth | – |
| S&P Global | 🔒 Erfordert Auth | – |

**Hinweis zu bestimmten Tickern:**
- `XIACY` (Xiaomi OTC): Begrenzte Datenverfügbarkeit – Datenqualität kann niedrig sein
- `ASML`: Auf Nasdaq gelistet, gute Verfügbarkeit
- `TSM`: NYSE-ADR, gute Verfügbarkeit
- `NIO`: NYSE-ADR, gute Verfügbarkeit

**Fehlende Felder** werden als `–` angezeigt und reduzieren den Confidence-Score.
Signale unter 35% Datenqualität werden als "Datenlage unzureichend" markiert.

---

## Projektstruktur

```
stock-dashboard/
├── app/
│   ├── main.py              FastAPI-App (Einstiegspunkt)
│   ├── api.py               REST-API-Endpunkte
│   ├── templates/
│   │   ├── base.html        Basis-Template (Navbar, Utilities)
│   │   ├── dashboard.html   Hauptseite (Watchlist-Übersicht)
│   │   └── stock.html       Detail-Seite pro Aktie
│   └── static/
│       └── css/style.css    Dark-Mode-Stylesheet
├── pipeline/
│   ├── cache.py             JSON-Cache mit TTL
│   ├── fetcher.py           yfinance-Datenabruf
│   └── processor.py        Technische Indikatoren (MA/RSI/MACD)
├── signals/
│   ├── engine.py            Haupt-Signal-Aggregator
│   ├── fundamental.py       Fundamental-Score (0–25)
│   ├── valuation.py         Bewertungs-Score (0–25)
│   ├── technical.py         Technischer Score (0–25)
│   └── risk.py              Risiko-Score (0–25)
├── scripts/
│   ├── check_signals.py     CLI: Terminal-Signal-Check
│   └── update_data.py       CLI: Daten-Update
├── config/
│   ├── watchlist.yaml       Ticker-Liste
│   └── settings.yaml        App-Konfiguration
├── data/
│   ├── cache/               Gecachte JSON-Daten (auto)
│   └── signals/             Signal-Historie (auto)
├── logs/                    Log-Dateien (auto)
├── reports/                 Exportierte Berichte
├── requirements.txt
├── .env.example
├── Makefile
└── README.md
```

---

## API-Endpunkte

| Methode | Pfad | Beschreibung |
|---------|------|--------------|
| GET | `/` | Dashboard-Startseite |
| GET | `/stock/{ticker}` | Aktien-Detailseite |
| GET | `/api/watchlist` | Alle Ticker mit Signalen |
| GET | `/api/stock/{ticker}` | Detaildaten JSON |
| GET | `/api/stock/{ticker}/history` | OHLCV-Historie |
| GET | `/api/signals` | Alle aktuellen Signale |
| GET | `/api/market` | Marktindizes |
| POST | `/api/refresh` | Cache leeren |
| POST | `/api/watchlist/{ticker}` | Ticker hinzufügen |
| DELETE | `/api/watchlist/{ticker}` | Ticker entfernen |
| GET | `/api/docs` | API-Dokumentation (Swagger) |

---

## Hinweis

Dieses Dashboard ist ein **regelbasiertes Analyse-Tool für Eigenzwecke**.
Es enthält **keine Finanzberatung**. Alle Signale basieren auf automatisierten
Regeln und öffentlich verfügbaren Daten. Eigene Due Diligence ist immer
erforderlich.

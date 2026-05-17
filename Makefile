.PHONY: install run update check-signals check-signals-verbose clear-cache clean help

PYTHON := python3
PORT   := 8000

help:
	@echo ""
	@echo "  Aktien-Dashboard – Befehle"
	@echo "  ─────────────────────────────────────────────────────────"
	@echo "  make install          Abhängigkeiten installieren"
	@echo "  make run              Dashboard starten (http://localhost:8000)"
	@echo "  make update           Daten für alle Watchlist-Ticker aktualisieren"
	@echo "  make check-signals    Signale prüfen + Terminal-Ausgabe"
	@echo "  make check-verbose    Signale prüfen (detailliert)"
	@echo "  make clear-cache      Gesamten Cache löschen"
	@echo "  make clean            Temporäre Dateien entfernen"
	@echo ""

install:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements.txt
	@echo ""
	@echo "✓ Abhängigkeiten installiert. Starte mit: make run"

run:
	@mkdir -p data/cache data/signals logs reports
	uvicorn app.main:app --reload --host 0.0.0.0 --port $(PORT)

update:
	$(PYTHON) scripts/update_data.py

check-signals:
	$(PYTHON) scripts/check_signals.py

check-verbose:
	$(PYTHON) scripts/check_signals.py --verbose

clear-cache:
	$(PYTHON) -c "from pipeline.cache import cache_clear_all; n=cache_clear_all(); print(f'Cache geleert: {n} Dateien')"

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	@echo "✓ Temporäre Dateien entfernt"

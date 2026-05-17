"""File-based JSON-Cache mit TTL-Unterstützung."""
import json
import time
import logging
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Absoluter Pfad – funktioniert lokal und auf Railway unabhängig vom cwd
_ROOT = Path(__file__).parent.parent
CACHE_DIR = _ROOT / "data" / "cache"


def _cache_path(key: str) -> Path:
    safe = key.replace("/", "_").replace(":", "_")
    return CACHE_DIR / f"{safe}.json"


def cache_get(key: str, ttl: int) -> Optional[Any]:
    path = _cache_path(key)
    if not path.exists():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        entry = json.loads(raw)
        age = time.time() - entry.get("ts", 0)
        if age > ttl:
            return None
        return entry.get("data")
    except Exception as exc:
        logger.warning("Cache-Lesefehler für %s: %s", key, exc)
        return None


def cache_set(key: str, data: Any) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = _cache_path(key)
    try:
        entry = {"ts": time.time(), "data": data}
        path.write_text(json.dumps(entry, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception as exc:
        logger.warning("Cache-Schreibfehler für %s: %s", key, exc)


def cache_invalidate(key: str) -> None:
    path = _cache_path(key)
    if path.exists():
        path.unlink()


def cache_clear_all() -> int:
    count = 0
    for f in CACHE_DIR.glob("*.json"):
        f.unlink()
        count += 1
    return count

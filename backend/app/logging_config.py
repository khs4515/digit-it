"""Application logging and monitoring with INFO/WARNING/ERROR levels and auto-purge.

- Writes structured logs to rotating files in backend/logs/ (app.log & error.log).
- Automatically purges rotated log files older than LOG_RETENTION_DAYS.
- Never logs passwords, tokens, authorization headers, or API keys.
"""
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Dict, List, Optional
from app.config import settings

LOG_DIR = Path(settings.LOG_DIR)
LOG_DIR.mkdir(parents=True, exist_ok=True)
APP_LOG_FILE = LOG_DIR / "app.log"
ERROR_LOG_FILE = LOG_DIR / "error.log"

_SENSITIVE_PATTERN = re.compile(
    r"(?i)(password|token|secret|authorization|api_key)\s*[=:]\s*([^\s,&\"'}]+)"
)


def mask_sensitive(message: str) -> str:
    """Redact potential credentials or tokens from any log string."""
    return _SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", str(message))


class SafeFormatter(logging.Formatter):
    """Structured single-line formatter with UTC timestamps and secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        record.msg = mask_sensitive(record.getMessage())
        record.args = ()
        return super().format(record)


def _build_handler(file_path: Path, level: int, retention_days: int) -> TimedRotatingFileHandler:
    handler = TimedRotatingFileHandler(
        filename=str(file_path),
        when="midnight",
        interval=1,
        backupCount=max(1, retention_days),
        encoding="utf-8",
        utc=True,
    )
    handler.setLevel(level)
    handler.setFormatter(
        SafeFormatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%SZ",
        )
    )
    return handler


def configure_logging() -> logging.Logger:
    """Configure root app logger once (idempotent)."""
    logger = logging.getLogger("scholarpulse")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Console handler for live container / terminal monitoring
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(
        SafeFormatter(
            fmt="%(asctime)s | %(levelname)-7s | %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%SZ",
        )
    )
    logger.addHandler(console)

    # Rotating app log (INFO, WARNING, ERROR)
    logger.addHandler(_build_handler(APP_LOG_FILE, logging.INFO, settings.LOG_RETENTION_DAYS))

    # Dedicated error log (ERROR, CRITICAL)
    logger.addHandler(_build_handler(ERROR_LOG_FILE, logging.ERROR, settings.LOG_RETENTION_DAYS))

    purge_old_logs(retention_days=settings.LOG_RETENTION_DAYS)
    return logger


def purge_old_logs(retention_days: Optional[int] = None, log_dir: Optional[Path] = None) -> Dict[str, int]:
    """Delete log files older than `retention_days` to bound disk usage."""
    days = settings.LOG_RETENTION_DAYS if retention_days is None else max(0, retention_days)
    target_dir = Path(log_dir) if log_dir is not None else LOG_DIR
    if not target_dir.exists():
        return {"deleted_files": 0, "retention_days": days}

    cutoff = time.time() - (days * 86400)
    deleted = 0
    for item in target_dir.iterdir():
        if not item.is_file() or not item.name.endswith(".log") and ".log." not in item.name:
            continue
        # Never delete the currently active log handles when retention_days > 0
        if days > 0 and item.resolve() in {APP_LOG_FILE.resolve(), ERROR_LOG_FILE.resolve()}:
            continue
        try:
            if item.stat().st_mtime < cutoff:
                item.unlink()
                deleted += 1
        except OSError:
            continue
    return {"deleted_files": deleted, "retention_days": days}


def read_recent_logs(
    level: Optional[str] = None,
    limit: int = 100,
    search: Optional[str] = None,
) -> List[Dict[str, str]]:
    """Parse recent log lines for the Admin monitoring view."""
    source = ERROR_LOG_FILE if (level or "").upper() == "ERROR" and ERROR_LOG_FILE.exists() else APP_LOG_FILE
    if not source.exists():
        return []

    max_lines = max(1, min(500, limit))
    level_filter = level.upper().strip() if level and level.upper() != "ALL" else None
    needle = search.lower().strip() if search else None

    try:
        raw_lines = source.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []

    entries: List[Dict[str, str]] = []
    for line in reversed(raw_lines):
        parts = [p.strip() for p in line.split("|", 3)]
        if len(parts) < 4:
            continue
        ts, lvl, logger_name, msg = parts
        if level_filter and lvl != level_filter:
            continue
        if needle and needle not in line.lower():
            continue
        entries.append({
            "timestamp": ts,
            "level": lvl,
            "logger": logger_name,
            "message": msg,
        })
        if len(entries) >= max_lines:
            break
    return entries


def get_log_stats() -> Dict[str, object]:
    """Return disk footprint and retention policy metadata for monitoring."""
    files = []
    total_bytes = 0
    for item in sorted(LOG_DIR.iterdir()):
        if item.is_file() and (".log" in item.name):
            size = item.stat().st_size
            total_bytes += size
            files.append({
                "name": item.name,
                "size_bytes": size,
                "modified_at": datetime.fromtimestamp(item.stat().st_mtime, tz=timezone.utc).isoformat(),
            })
    return {
        "retention_days": settings.LOG_RETENTION_DAYS,
        "total_size_bytes": total_bytes,
        "file_count": len(files),
        "files": files,
        "next_purge_cutoff_utc": (datetime.now(timezone.utc) - timedelta(days=settings.LOG_RETENTION_DAYS)).isoformat(),
    }


logger = configure_logging()

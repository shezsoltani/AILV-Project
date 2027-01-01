# Eigener Startpunkt, weil uvicorn auf der Kommandozeile die Meldungen seines Hauptprozesses
# im eigenen Format ausgibt, bevor app.main geladen ist.
import sys

import uvicorn

from .config import settings

LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"default": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"default": {"class": "logging.StreamHandler", "formatter": "default"}},
    "root": {"level": settings.log_level, "handlers": ["default"]},
    # Meldet sonst bei jedem PDF-Export dutzende interne Schritte.
    "loggers": {"fontTools": {"level": "WARNING"}},
}

if __name__ == "__main__":
    # Die Zahl der Worker liest uvicorn selbst aus WEB_CONCURRENCY.
    uvicorn.run(
        "app.main:app", host="0.0.0.0", port=8000, reload="--reload" in sys.argv, log_config=LOG_CONFIG,
    )

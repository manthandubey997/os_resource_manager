"""Activity logging. Every module writes to logs/activity.log."""
import logging
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(ROOT, "logs")
LOG_FILE = os.path.join(LOG_DIR, "activity.log")


def get_logger(name="osrm"):
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        except OSError:                      # read-only disk etc. -> never crash the app
            handler = logging.NullHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-7s | %(module)-10s | %(message)s")
        )
        logger.addHandler(handler)
        logger.propagate = False
    return logger


log = get_logger()

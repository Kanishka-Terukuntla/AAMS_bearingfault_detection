"""
fault_detection/app_logging/logger.py

Project-wide logger factory.
Rename note: this folder was originally 'logging/' which shadowed Python's
stdlib. Renamed to 'app_logging/' to fix the conflict permanently.

Usage
-----
    from fault_detection.app_logging.logger import get_logger
    logger = get_logger(__name__)
    logger.info("Starting fetch …")
"""

import logging
import os
import sys

_LEVEL_MAP = {
    "DEBUG":    logging.DEBUG,
    "INFO":     logging.INFO,
    "WARNING":  logging.WARNING,
    "ERROR":    logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
_level = _LEVEL_MAP.get(os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO)

_fmt = logging.Formatter(
    fmt="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

_console = logging.StreamHandler(sys.stdout)
_console.setFormatter(_fmt)
_console.setLevel(_level)

_log_dir = os.getenv("LOG_DIR", "logs")
os.makedirs(_log_dir, exist_ok=True)
_fh = logging.FileHandler(
    os.path.join(_log_dir, "pipeline.log"), encoding="utf-8"
)
_fh.setFormatter(_fmt)
_fh.setLevel(_level)

_root = logging.getLogger()
if not _root.handlers:
    _root.setLevel(_level)
    _root.addHandler(_console)
    _root.addHandler(_fh)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
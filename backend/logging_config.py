import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

APP_LOGGER = "pl_translator"

_LOGGER_DISPLAY_NAMES = {
    "uvicorn.error": "uvicorn",
}


class _Formatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        record = logging.makeLogRecord(record.__dict__)
        record.name = _LOGGER_DISPLAY_NAMES.get(record.name, record.name)
        return super().format(record)


def setup_logging(logs_dir: Path | None = None) -> None:
    logger = logging.getLogger(APP_LOGGER)
    if logger.handlers:
        return  # already configured

    if logs_dir is None:
        logs_dir = Path(__file__).parent.parent / "logs"

    logs_dir.mkdir(exist_ok=True)

    fmt = _Formatter(
        "%(asctime)s %(levelname)-8s %(name)s  %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)

    file_handler = RotatingFileHandler(
        logs_dir / "backend.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)

    logger.setLevel(logging.DEBUG)
    logger.addHandler(console)
    logger.addHandler(file_handler)
    logger.propagate = False

    for uvicorn_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(uvicorn_logger_name)
        uv_logger.handlers.clear()
        uv_logger.addHandler(console)
        uv_logger.addHandler(file_handler)
        uv_logger.propagate = False

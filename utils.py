import logging
import sys
from datetime import datetime
from config import LOG_DIR


def setup_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    date_str = datetime.now().strftime("%Y%m%d")
    fh = logging.FileHandler(
        f"{LOG_DIR}/{name}_{date_str}.log", encoding="utf-8"
    )
    fh.setLevel(logging.INFO)

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    fh.setFormatter(fmt)
    ch.setFormatter(fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger


def truncate_text(text: str, max_len: int = 500) -> str:
    return text[:max_len] + "..." if len(text) > max_len else text

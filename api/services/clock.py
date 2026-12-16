import time


def now_epoch() -> int:
    """Current UTC time as epoch seconds."""
    return int(time.time())

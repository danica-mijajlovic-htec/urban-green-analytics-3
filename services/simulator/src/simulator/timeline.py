"""When readings happen: daily for the history, then on the interval."""

from collections.abc import Iterator

DAY = 86_400


def ticks(after: int, now: int, interval: int) -> Iterator[int]:
    """Reading times after `after`, up to and including `now`, in epoch seconds.

    Times before yesterday's midnight (UTC) are daily, at midnight. From then on they're
    multiples of `interval` seconds, so the last day or two always has full detail.
    """
    cutoff = (now // DAY - 1) * DAY
    day = (after // DAY + 1) * DAY
    while day <= cutoff:
        yield day
        day += DAY
    t = (max(after, cutoff) // interval + 1) * interval
    while t <= now:
        yield t
        t += interval

from datetime import UTC, datetime

from simulator.timeline import ticks


def at(*args: int) -> int:
    return int(datetime(*args, tzinfo=UTC).timestamp())


def test_daily_until_yesterday_then_every_interval():
    times = list(ticks(at(2024, 1, 1), at(2024, 1, 10, 12), 600))
    daily = [at(2024, 1, day) for day in range(2, 10)]
    assert times[: len(daily)] == daily
    rest = times[len(daily) :]
    assert rest[0] == at(2024, 1, 9, 0, 10)
    assert rest[-1] == at(2024, 1, 10, 12)
    assert {b - a for a, b in zip(rest, rest[1:], strict=False)} == {600}


def test_recent_start_skips_the_daily_part():
    times = list(ticks(at(2024, 1, 10, 11, 30), at(2024, 1, 10, 12), 600))
    assert times == [at(2024, 1, 10, 11, 40), at(2024, 1, 10, 11, 50), at(2024, 1, 10, 12)]


def test_interval_that_does_not_divide_a_day_stays_on_its_multiples():
    times = list(ticks(at(2024, 1, 9, 23, 59), at(2024, 1, 10, 0, 30), 420))
    assert times and all(t % 420 == 0 for t in times)


def test_nothing_when_already_up_to_date():
    assert list(ticks(at(2024, 1, 10, 12), at(2024, 1, 10, 12), 600)) == []

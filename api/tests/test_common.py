import time
from datetime import UTC, datetime

from pydantic import BaseModel

from api.models import now_epoch
from api.schemas.common import Timestamp


class _Event(BaseModel):
    at: Timestamp


def test_timestamp_converts_epoch_seconds_to_utc():
    assert _Event(at=1797249600).at == datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def test_timestamp_keeps_a_datetime_as_it_is():
    moment = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

    assert _Event(at=moment).at == moment


def test_now_epoch_returns_the_current_time_in_seconds():
    before = int(time.time())
    value = now_epoch()
    after = int(time.time())

    assert isinstance(value, int)
    assert before <= value <= after

import time

from api.services import clock


def test_now_is_the_current_time_in_epoch_seconds():
    assert abs(clock.now() - time.time()) < 5

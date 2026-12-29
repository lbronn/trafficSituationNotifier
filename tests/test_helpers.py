import traceback

import pytest
import requests

from helpers.callService import ServiceError, call_service
from helpers.formatTravelTime import format_travel_time
from helpers.parseDuration import parse_duration
from tests.fakes import WEBHOOK_URL, FakeNetwork


def test_a_failed_call_names_only_the_service_and_the_type_of_error(network: FakeNetwork) -> None:
    network.unreachable[WEBHOOK_URL] = requests.ConnectTimeout

    with pytest.raises(ServiceError) as raised:
        call_service("Discord", "POST", WEBHOOK_URL, {"json": {}})

    assert str(raised.value) == "Discord could not be reached: ConnectTimeout"
    assert WEBHOOK_URL not in "".join(traceback.format_exception(raised.value))


@pytest.mark.parametrize(
    ("duration", "minutes"),
    [("0s", 0), ("59s", 0), ("60s", 1), ("1799s", 29), ("3600s", 60), ("", 0), (None, 0)],
)
def test_parse_duration_gives_whole_minutes(duration: str | None, minutes: int) -> None:
    assert parse_duration(duration) == minutes


def test_parse_duration_refuses_what_is_not_a_duration() -> None:
    with pytest.raises(ValueError, match="invalid literal"):
        parse_duration("soon")


@pytest.mark.parametrize(
    ("minutes", "text"),
    [
        (0, "0 mins"),
        (59, "59 mins"),
        (60, "1 hr"),
        (62, "1 hr 2 mins"),
        (120, "2 hrs"),
        (135, "2 hrs 15 mins"),
        ("N/A", "N/A"),
    ],
)
def test_format_travel_time(minutes: int | str, text: str) -> None:
    assert format_travel_time(minutes) == text

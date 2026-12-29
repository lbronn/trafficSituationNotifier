import pytest

from helpers.formatTravelTime import format_travel_time
from helpers.parseDuration import parse_duration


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

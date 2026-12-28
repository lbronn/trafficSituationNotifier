import re
from datetime import datetime, timezone, tzinfo
from typing import Any

import pytest
import requests

import trafficSituationNotifier
from config import googleData
from tests.fakes import FakeNetwork, route, sent_json

GREEN = 65280
RED = 16711680
DATE_LINE = re.compile(r"\*\*Date:\*\* \*[A-Z][a-z]+ \d{2}, \d{4} \d{2}:\d{2} [AP]M\*")


def run_and_read_message(network: FakeNetwork) -> dict[str, Any]:
    trafficSituationNotifier.main()
    assert len(network.discord_requests) == 1
    return sent_json(network.discord_requests[0])


def test_light_traffic_message(network: FakeNetwork, capsys: pytest.CaptureFixture[str]) -> None:
    message = run_and_read_message(network)

    text, dates = DATE_LINE.subn("**Date:** *now*", message["content"])
    assert dates == 1
    assert text == (
        "\n>>> ## 🟢 Traffic Situation Advisory\n"
        "**Date:** *now*\n"
        "**Route:** Home (H) ➡️ Office (O)\n"
        "\n"
        "**Estimated Travel Times:**\n"
        "- 🏍️ **Motorcycle:** `20 mins`\n"
        "- 🚗 **Car:** `30 mins`\n"
        "- 🚌 **Commute:** `1 hr 5 mins`\n"
        "\n\n\n"
    )
    [embed] = message["embeds"]
    assert embed["title"] == "Home to JEG Tower Route"
    assert embed["color"] == GREEN
    assert "path=enc:line&" in embed["image"]["url"]
    assert capsys.readouterr().out == "Traffic update sent successfully.\n"


@pytest.mark.usefixtures("manila_time")
def test_the_date_is_the_local_time_of_the_computer(
    network: FakeNetwork, monkeypatch: pytest.MonkeyPatch
) -> None:
    six_in_manila = datetime(2026, 1, 1, 22, 0, tzinfo=timezone.utc)

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> "FixedClock":
            return cls.fromtimestamp(six_in_manila.timestamp(), tz)

    monkeypatch.setattr(trafficSituationNotifier, "datetime", FixedClock)

    assert "**Date:** *January 02, 2026 06:00 AM*" in run_and_read_message(network)["content"]


def test_eleven_minutes_of_delay_is_heavy_traffic(network: FakeNetwork) -> None:
    network.routes["DRIVE"] = [route(41, static_minutes=30)]

    message = run_and_read_message(network)

    assert "🔴 Traffic Situation Advisory" in message["content"]
    assert (
        "⚠️ **HEAVY TRAFFIC DETECTED**\n"
        "Current traffic conditions are adding around 11 minutes of delay compared to free-flow traffic."
    ) in message["content"]
    assert message["embeds"][0]["color"] == RED


def test_ten_minutes_of_delay_is_not_heavy_traffic(network: FakeNetwork) -> None:
    network.routes["DRIVE"] = [route(40, static_minutes=30)]

    message = run_and_read_message(network)

    assert "HEAVY TRAFFIC" not in message["content"]
    assert message["embeds"][0]["color"] == GREEN


def test_only_driving_asks_for_alternatives(network: FakeNetwork) -> None:
    trafficSituationNotifier.main()

    asked = [sent_json(request) for request in network.google_requests]
    assert [(body["travelMode"], body["computeAlternativeRoutes"]) for body in asked] == [
        ("DRIVE", True),
        ("TWO_WHEELER", False),
        ("TRANSIT", False),
    ]


def test_the_first_alternative_that_saves_more_than_five_minutes_is_offered(network: FakeNetwork) -> None:
    network.routes["DRIVE"] = [route(40), route(36), route(34), route(20)]

    message = run_and_read_message(network)

    assert (
        "**ALTERNATIVE ROUTE FOUND!**\n"
        "Please be advised to take an alternate route that saves **6 minutes**.\n"
        "(Travel time: 34 mins)"
    ) in message["content"]


def test_an_alternative_that_saves_four_minutes_is_not_offered(network: FakeNetwork) -> None:
    network.routes["DRIVE"] = [route(40), route(36)]

    assert "ALTERNATIVE ROUTE" not in run_and_read_message(network)["content"]


def test_modes_without_a_route_show_as_not_available(network: FakeNetwork) -> None:
    network.routes["TWO_WHEELER"] = []
    network.routes["TRANSIT"] = []

    content = run_and_read_message(network)["content"]

    assert "**Motorcycle:** `N/A`" in content
    assert "**Commute:** `N/A`" in content


def test_without_a_driving_route_nothing_is_sent(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.routes["DRIVE"] = []

    trafficSituationNotifier.main()

    assert network.discord_requests == []
    assert capsys.readouterr().out == "Error: No routes found.\n"


def test_an_error_from_google_is_printed_and_nothing_is_sent(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.google_error = (500, "backend unavailable")

    trafficSituationNotifier.main()

    assert network.discord_requests == []
    assert capsys.readouterr().out == (
        "Error running script: API request failed with status code 500: backend unavailable\n"
    )


def test_an_error_from_discord_is_printed(network: FakeNetwork, capsys: pytest.CaptureFixture[str]) -> None:
    network.discord_answer = (429, "slow down")

    trafficSituationNotifier.main()

    assert capsys.readouterr().out == (
        "Failed to send traffic update. Status code: 429\nResponse: slow down\n"
    )


def test_no_connection_to_discord_is_printed(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.discord_failure = requests.ConnectionError("no connection")

    trafficSituationNotifier.main()

    assert capsys.readouterr().out == "Error running script: no connection\n"


def test_without_a_webhook_nothing_is_called(
    network: FakeNetwork, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DISCORD_WEBHOOK_URL")

    trafficSituationNotifier.main()

    assert network.google_requests == []
    assert "Discord Webhook URL is missing" in capsys.readouterr().out


@pytest.mark.parametrize("value", [None, ""])
@pytest.mark.parametrize("setting", ["GOOGLE_ROUTES_API", "GOOGLE_STATIC_MAPS_API"])
def test_without_a_google_address_nothing_is_sent(
    setting: str,
    value: str | None,
    network: FakeNetwork,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(googleData, setting, value)

    trafficSituationNotifier.main()

    assert network.discord_requests == []
    assert capsys.readouterr().out == f"Error running script: {setting} is missing\n"


def test_every_call_gives_up_after_a_while(network: FakeNetwork) -> None:
    trafficSituationNotifier.main()

    assert network.timeouts == [30, 30, 30, 30]

import re
import runpy
from datetime import datetime, timezone, tzinfo
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

import trafficSituationNotifier
from config import googleData
from tests.fakes import (
    GOOGLE_KEY,
    MAP_IMAGE,
    ROUTES_URL,
    STATIC_MAPS_URL,
    WEBHOOK_URL,
    FakeNetwork,
    route,
    sent_json,
    sent_message,
    sent_parts,
)

GREEN = 65280
RED = 16711680
MAPS_HOST = "maps.test"
DATE_LINE = re.compile(r"\*\*Date:\*\* \*[A-Z][a-z]+ \d{2}, \d{4} \d{2}:\d{2} [AP]M\*")


def run_and_read_message(network: FakeNetwork) -> dict[str, Any]:
    trafficSituationNotifier.main()
    assert len(network.discord_requests) == 1
    return sent_message(network.discord_requests[0])


def assert_sent_without_an_image(network: FakeNetwork) -> None:
    [request] = network.discord_requests
    message = sent_message(request)
    assert "Traffic Situation Advisory" in message["content"]
    assert "image" not in message["embeds"][0]
    assert request.body is not None
    assert "route.png" not in str(request.body)


def assert_printed_exactly(capsys: pytest.CaptureFixture[str], expected: str) -> None:
    printed = capsys.readouterr()
    assert printed.out == expected
    for setting in (GOOGLE_KEY, MAPS_HOST, ROUTES_URL, WEBHOOK_URL):
        assert setting not in printed.out + printed.err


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
    assert capsys.readouterr().out == "Traffic update sent successfully.\n"


@pytest.mark.usefixtures("new_york_time")
def test_the_date_is_philippine_time_on_any_computer(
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


def test_the_map_is_sent_as_a_file(network: FakeNetwork) -> None:
    trafficSituationNotifier.main()

    [request] = network.discord_requests
    parts = sent_parts(request)
    assert set(parts) == {"payload_json", "files[0]"}
    assert parts["files[0]"] == ("route.png", "image/png", MAP_IMAGE)
    assert sent_message(request)["embeds"][0]["image"] == {"url": "attachment://route.png"}


def test_discord_gets_only_the_message_and_the_image(network: FakeNetwork) -> None:
    trafficSituationNotifier.main()

    [request] = network.discord_requests
    assert isinstance(request.body, bytes)
    sent = f"{request.url} {request.headers}".encode() + request.body
    assert GOOGLE_KEY.encode() not in sent
    assert MAPS_HOST.encode() not in sent


@pytest.mark.parametrize(
    ("routes", "shown"),
    [
        ([route(40, polyline="main")], "enc:main"),
        ([route(40, polyline="main"), route(36, polyline="slower")], "enc:main"),
        (
            [
                route(40, polyline="main"),
                route(36, polyline="slower"),
                route(34, polyline="offered"),
                route(20, polyline="later"),
            ],
            "enc:offered",
        ),
    ],
)
def test_the_map_shows_the_offered_route_and_is_loaded_once(
    routes: list[dict[str, object]], shown: str, network: FakeNetwork
) -> None:
    network.routes["DRIVE"] = routes

    trafficSituationNotifier.main()

    [request] = network.map_requests
    assert parse_qs(urlsplit(str(request.url)).query)["path"] == [shown]


@pytest.mark.parametrize("status", [403, 500])
def test_a_refused_map_leaves_the_message_without_an_image(
    status: int, network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.map_status = status

    assert trafficSituationNotifier.main() == 1

    assert_sent_without_an_image(network)
    assert capsys.readouterr().out == (
        f"The map could not be loaded. Google Maps answered with status code {status}\n"
        "Traffic update sent successfully.\n"
    )


@pytest.mark.parametrize(
    ("map_type", "map_image"),
    [("text/html; charset=utf-8", MAP_IMAGE), ("", MAP_IMAGE), ("image/png", b"")],
)
def test_a_map_answer_without_an_image_leaves_the_message_without_an_image(
    map_type: str, map_image: bytes, network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.map_type = map_type
    network.map_image = map_image

    assert trafficSituationNotifier.main() == 1

    assert_sent_without_an_image(network)
    assert capsys.readouterr().out == (
        "The map could not be loaded. Google Maps sent no image\nTraffic update sent successfully.\n"
    )


def test_a_redirect_from_google_maps_is_a_refused_map(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.moved[STATIC_MAPS_URL] = 302

    assert trafficSituationNotifier.main() == 1

    assert len(network.map_requests) == 1
    assert_sent_without_an_image(network)
    assert "Google Maps answered with status code 302" in capsys.readouterr().out


def test_a_redirect_from_google_routes_is_a_failed_run(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.moved[ROUTES_URL] = 307

    assert trafficSituationNotifier.main() == 1

    assert len(network.google_requests) == 1
    assert network.discord_requests == []
    assert capsys.readouterr().out == ("Error running script: Google Routes answered with status code 307\n")


@pytest.mark.parametrize("failure", [requests.ConnectionError, requests.ReadTimeout])
def test_an_unreachable_map_leaves_the_message_without_an_image(
    failure: type[requests.RequestException], network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.unreachable[STATIC_MAPS_URL] = failure

    assert trafficSituationNotifier.main() == 1

    assert_sent_without_an_image(network)
    assert_printed_exactly(
        capsys,
        f"The map could not be loaded. Google Maps could not be reached: {failure.__name__}\n"
        "Traffic update sent successfully.\n",
    )


def test_no_connection_to_google_routes_is_printed_and_nothing_is_sent(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.unreachable[ROUTES_URL] = requests.ConnectionError

    assert trafficSituationNotifier.main() == 1

    assert network.discord_requests == []
    assert_printed_exactly(
        capsys, "Error running script: Google Routes could not be reached: ConnectionError\n"
    )


def test_no_connection_to_discord_is_printed(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.unreachable[WEBHOOK_URL] = requests.ConnectionError

    assert trafficSituationNotifier.main() == 1

    assert_printed_exactly(capsys, "Error running script: Discord could not be reached: ConnectionError\n")


def test_an_unexpected_error_is_printed_by_its_type_and_place(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    text = "what the exception says"

    def failing_step(*_: object, **__: object) -> None:
        raise ValueError(text)

    monkeypatch.setattr(trafficSituationNotifier, "get_route_data", failing_step)

    assert trafficSituationNotifier.main() == 1

    printed = capsys.readouterr()
    assert printed.out == "Error running script: ValueError\n"
    assert "in failing_step" in printed.err
    assert text not in printed.err


def test_without_a_driving_route_nothing_is_sent(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.routes["DRIVE"] = []

    assert trafficSituationNotifier.main() == 1

    assert network.discord_requests == []
    assert capsys.readouterr().out == "Error: No routes found.\n"


def test_an_error_from_google_is_printed_and_nothing_is_sent(
    network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.google_error = (500, "backend unavailable")

    assert trafficSituationNotifier.main() == 1

    assert network.discord_requests == []
    assert capsys.readouterr().out == ("Error running script: Google Routes answered with status code 500\n")


@pytest.mark.parametrize("status", [200, 204, 299])
def test_every_success_answer_of_discord_is_a_good_run(
    status: int, network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.discord_answer = (status, "")

    assert trafficSituationNotifier.main() == 0

    assert capsys.readouterr().out == "Traffic update sent successfully.\n"


@pytest.mark.parametrize("status", [304, 400, 429, 500])
def test_an_error_from_discord_is_printed(
    status: int, network: FakeNetwork, capsys: pytest.CaptureFixture[str]
) -> None:
    network.discord_answer = (status, "slow down")

    assert trafficSituationNotifier.main() == 1

    assert capsys.readouterr().out == (
        f"Failed to send traffic update. Discord answered with status code {status}\n"
    )


def test_a_redirect_from_discord_is_a_failed_run(network: FakeNetwork) -> None:
    network.moved[WEBHOOK_URL] = 301

    assert trafficSituationNotifier.main() == 1

    assert [request.method for request in network.discord_requests] == ["POST"]


def test_without_a_webhook_nothing_is_called(
    network: FakeNetwork, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DISCORD_WEBHOOK_URL")

    assert trafficSituationNotifier.main() == 1

    assert network.google_requests == []
    assert "Discord Webhook URL is missing" in capsys.readouterr().out


@pytest.mark.parametrize("value", [None, ""])
def test_without_a_google_key_nothing_is_called(
    value: str | None,
    network: FakeNetwork,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(googleData, "GOOGLE_API_KEY", value)

    assert trafficSituationNotifier.main() == 1

    assert network.google_requests + network.map_requests + network.discord_requests == []
    assert capsys.readouterr().out == "Error running script: GOOGLE_API_KEY is missing\n"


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

    assert trafficSituationNotifier.main() == 1

    assert network.discord_requests == []
    assert capsys.readouterr().out == f"Error running script: {setting} is missing\n"


@pytest.mark.parametrize(("discord_status", "exit_code"), [(204, 0), (500, 1)])
def test_the_script_ends_with_the_exit_code(
    discord_status: int, exit_code: int, network: FakeNetwork
) -> None:
    network.discord_answer = (discord_status, "")

    with pytest.raises(SystemExit) as ended:
        runpy.run_path(str(trafficSituationNotifier.__file__), run_name="__main__")

    assert ended.value.code == exit_code


def test_every_call_gives_up_after_a_while(network: FakeNetwork) -> None:
    trafficSituationNotifier.main()

    assert network.timeouts == [30, 30, 30, 30, 30]

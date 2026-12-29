from urllib.parse import parse_qsl, urlsplit

import pytest

from config import googleData
from helpers.callService import ServiceError
from tests.fakes import GOOGLE_KEY, MAP_IMAGE, FakeNetwork, sent_json


@pytest.mark.parametrize("mode", ["DRIVE", "TWO_WHEELER"])
def test_road_modes_ask_for_live_traffic(mode: str, network: FakeNetwork) -> None:
    googleData.get_route_data(mode)

    assert sent_json(network.google_requests[0]) == {
        "origin": {"location": {"latLng": {"latitude": 10.5, "longitude": 123.5}}},
        "destination": {"location": {"latLng": {"latitude": 10.25, "longitude": 123.75}}},
        "travelMode": mode,
        "routingPreference": "TRAFFIC_AWARE",
        "computeAlternativeRoutes": False,
        "units": "METRIC",
    }


def test_transit_sends_no_routing_preference(network: FakeNetwork) -> None:
    googleData.get_route_data("TRANSIT")

    assert "routingPreference" not in sent_json(network.google_requests[0])


def test_alternatives_are_asked_for_only_on_request(network: FakeNetwork) -> None:
    googleData.get_route_data("DRIVE", alternatives=True)

    assert sent_json(network.google_requests[0])["computeAlternativeRoutes"] is True


def test_the_request_names_the_key_and_the_fields(network: FakeNetwork) -> None:
    googleData.get_route_data("DRIVE")

    headers = network.google_requests[0].headers
    assert headers["X-Goog-Api-Key"] == GOOGLE_KEY
    assert headers["X-Goog-FieldMask"] == (
        "routes.duration,routes.staticDuration,routes.distanceMeters,routes.polyline.encodedPolyline"
    )


def test_an_error_from_google_is_raised_with_its_status_only(network: FakeNetwork) -> None:
    network.google_error = (403, "not allowed")

    with pytest.raises(ServiceError, match=r"^Google Routes answered with status code 403$"):
        googleData.get_route_data("DRIVE")


@pytest.mark.parametrize("address", ["https://maps.test/static", "https://maps.test/static?"])
def test_the_map_draws_the_route_and_both_markers(
    address: str, network: FakeNetwork, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(googleData, "GOOGLE_STATIC_MAPS_API", address)

    image = googleData.get_static_map("a?b|c", 10.5, 123.5, 10.25, 123.75)

    assert image == MAP_IMAGE
    [request] = network.map_requests
    url = urlsplit(str(request.url))
    assert request.method == "GET"
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://maps.test/static"
    assert parse_qsl(url.query, strict_parsing=True) == [
        ("size", "640x640"),
        ("scale", "2"),
        ("zoom", "12"),
        ("maptype", "roadmap"),
        ("path", "enc:a?b|c"),
        ("markers", "color:blue|label:H|10.5,123.5"),
        ("markers", "color:red|label:O|10.25,123.75"),
        ("key", GOOGLE_KEY),
    ]

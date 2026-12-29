import pytest

from config import googleData
from tests.fakes import FakeNetwork, sent_json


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
    assert headers["X-Goog-Api-Key"] == "fake"
    assert headers["X-Goog-FieldMask"] == (
        "routes.duration,routes.staticDuration,routes.distanceMeters,routes.polyline.encodedPolyline"
    )


def test_an_error_from_google_is_raised_with_its_status_and_text(network: FakeNetwork) -> None:
    network.google_error = (403, "not allowed")

    with pytest.raises(Exception, match="API request failed with status code 403: not allowed"):
        googleData.get_route_data("DRIVE")


def test_static_map_url_draws_the_route_and_both_markers() -> None:
    url = googleData.generate_static_map_url("abc", 10.5, 123.5, 10.25, 123.75)

    assert url == (
        "https://maps.test/static?size=1600x1600&zoom=12&maptype=roadmap&path=enc:abc"
        "&markers=color:blue%7Clabel:H%7C10.5,123.5"
        "&markers=color:red%7Clabel:O%7C10.25,123.75"
        "&key=fake"
    )

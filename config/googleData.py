from http import HTTPStatus
from typing import TypedDict

from config.config import (
    DESTINATION,
    GOOGLE_API_KEY,
    GOOGLE_ROUTES_API,
    GOOGLE_STATIC_MAPS_API,
    ORIGIN,
    ZOOM_LEVEL,
)
from helpers.callService import NotifierError, ServiceError, call_service


class Polyline(TypedDict):
    encodedPolyline: str


class Route(TypedDict, total=False):
    duration: str
    staticDuration: str
    polyline: Polyline


class RouteData(TypedDict, total=False):
    routes: list[Route]


def require_setting(name: str, value: str | None) -> str:
    if not value:
        message = f"{name} is missing"
        raise NotifierError(message)
    return value


def get_route_data(travel_mode: str, *, alternatives: bool = False) -> RouteData:
    address = require_setting("GOOGLE_ROUTES_API", GOOGLE_ROUTES_API)
    key = require_setting("GOOGLE_API_KEY", GOOGLE_API_KEY)

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": (
            "routes.duration,routes.staticDuration,routes.distanceMeters,routes.polyline.encodedPolyline"
        ),
    }

    body = {
        "origin": {"location": {"latLng": {"latitude": ORIGIN["lat"], "longitude": ORIGIN["lng"]}}},
        "destination": {
            "location": {"latLng": {"latitude": DESTINATION["lat"], "longitude": DESTINATION["lng"]}}
        },
        "travelMode": travel_mode,
        "routingPreference": "TRAFFIC_AWARE" if travel_mode in ["DRIVE", "TWO_WHEELER"] else None,
        "computeAlternativeRoutes": alternatives,
        "units": "METRIC",
    }

    if travel_mode == "TRANSIT":
        body.pop("routingPreference", None)

    response = call_service("Google Routes", "POST", address, {"json": body, "headers": headers})
    if response.status_code != HTTPStatus.OK:
        message = f"Google Routes answered with status code {response.status_code}"
        raise ServiceError(message)
    route_data: RouteData = response.json()
    return route_data


def get_static_map(
    polyline: str, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
) -> bytes:
    address = require_setting("GOOGLE_STATIC_MAPS_API", GOOGLE_STATIC_MAPS_API)
    key = require_setting("GOOGLE_API_KEY", GOOGLE_API_KEY)

    params = [
        ("size", "640x640"),
        ("scale", "2"),
        ("zoom", str(ZOOM_LEVEL)),
        ("maptype", "roadmap"),
        ("path", f"enc:{polyline}"),
        ("markers", f"color:blue|label:H|{origin_lat},{origin_lng}"),
        ("markers", f"color:red|label:O|{dest_lat},{dest_lng}"),
        ("key", key),
    ]
    response = call_service("Google Maps", "GET", address, {"params": params})
    if response.status_code != HTTPStatus.OK:
        message = f"Google Maps answered with status code {response.status_code}"
        raise ServiceError(message)
    is_image = response.headers.get("Content-Type", "").startswith("image/")
    if not is_image or not response.content:
        message = "Google Maps sent no image"
        raise ServiceError(message)
    return response.content

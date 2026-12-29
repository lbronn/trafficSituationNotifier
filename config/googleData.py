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


# Gets route data from Routes API
def get_route_data(travel_mode: str, *, alternatives: bool = False) -> RouteData:
    if not GOOGLE_ROUTES_API:
        message = "GOOGLE_ROUTES_API is missing"
        raise NotifierError(message)

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_API_KEY,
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

    response = call_service("Google Routes", "POST", GOOGLE_ROUTES_API, {"json": body, "headers": headers})
    if response.status_code != HTTPStatus.OK:
        message = f"API request failed with status code {response.status_code}: {response.text}"
        raise ServiceError(message)
    route_data: RouteData = response.json()
    return route_data


# Loads the static map image of the route from Static Maps API
def get_static_map(
    polyline: str, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
) -> bytes:
    if not GOOGLE_STATIC_MAPS_API:
        message = "GOOGLE_STATIC_MAPS_API is missing"
        raise NotifierError(message)

    params = [
        ("size", "1600x1600"),
        ("zoom", str(ZOOM_LEVEL)),
        ("maptype", "roadmap"),
        ("path", f"enc:{polyline}"),
        ("markers", f"color:blue|label:H|{origin_lat},{origin_lng}"),
        ("markers", f"color:red|label:O|{dest_lat},{dest_lng}"),
        ("key", GOOGLE_API_KEY or ""),
    ]
    response = call_service("Google Maps", "GET", GOOGLE_STATIC_MAPS_API, {"params": params})
    if response.status_code != HTTPStatus.OK:
        message = f"Google Maps answered with status code {response.status_code}"
        raise ServiceError(message)
    return response.content

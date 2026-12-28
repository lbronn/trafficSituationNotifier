from http import HTTPStatus
from typing import NotRequired, TypedDict

import requests

from config.config import (
    DESTINATION,
    GOOGLE_API_KEY,
    GOOGLE_ROUTES_API,
    GOOGLE_STATIC_MAPS_API,
    ORIGIN,
    REQUEST_TIMEOUT_SECONDS,
    ZOOM_LEVEL,
)


class Polyline(TypedDict):
    encodedPolyline: str


class Route(TypedDict):
    duration: NotRequired[str]
    staticDuration: NotRequired[str]
    polyline: Polyline


class RouteData(TypedDict):
    routes: NotRequired[list[Route]]


# Gets route data from Routes API
def get_route_data(travel_mode: str, *, alternatives: bool = False) -> RouteData:
    if GOOGLE_ROUTES_API is None:
        message = "GOOGLE_ROUTES_API is missing"
        raise RuntimeError(message)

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

    response = requests.post(GOOGLE_ROUTES_API, json=body, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
    if response.status_code != HTTPStatus.OK:
        message = f"API request failed with status code {response.status_code}: {response.text}"
        raise RuntimeError(message)
    route_data: RouteData = response.json()
    return route_data


# Generates static map image of the route from Static Maps API
def generate_static_map_url(
    polyline: str, origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float
) -> str:
    if GOOGLE_STATIC_MAPS_API is None:
        message = "GOOGLE_STATIC_MAPS_API is missing"
        raise RuntimeError(message)

    origin_marker = f"markers=color:blue%7Clabel:H%7C{origin_lat},{origin_lng}"
    dest_marker = f"markers=color:red%7Clabel:O%7C{dest_lat},{dest_lng}"

    params = [
        "size=1600x1600",
        f"zoom={ZOOM_LEVEL}",
        "maptype=roadmap",
        f"path=enc:{polyline}",
        origin_marker,
        dest_marker,
        f"key={GOOGLE_API_KEY}",
    ]
    return GOOGLE_STATIC_MAPS_API + "&".join(params)

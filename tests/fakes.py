import io
import json
from collections.abc import Mapping
from typing import Any

import pytest
import requests

ROUTES_URL = "https://routes.test/compute"
STATIC_MAPS_URL = "https://maps.test/static?"
WEBHOOK_URL = "https://discord.test/webhook"


def route(minutes: int, static_minutes: int | None = None, polyline: str = "line") -> dict[str, object]:
    static = minutes if static_minutes is None else static_minutes
    return {
        "duration": f"{minutes * 60}s",
        "staticDuration": f"{static * 60}s",
        "polyline": {"encodedPolyline": polyline},
    }


def sent_json(request: requests.PreparedRequest) -> dict[str, Any]:
    assert request.body is not None
    body: dict[str, Any] = json.loads(request.body)
    return body


class FakeNetwork:
    """Answers in place of Google and Discord, and keeps what was sent to them."""

    def __init__(self) -> None:
        self.routes: dict[str, list[dict[str, object]]] = {
            "DRIVE": [route(30)],
            "TWO_WHEELER": [route(20)],
            "TRANSIT": [route(65)],
        }
        self.google_error: tuple[int, str] | None = None
        self.discord_answer = (204, "")
        self.discord_failure: requests.RequestException | None = None
        self.google_requests: list[requests.PreparedRequest] = []
        self.discord_requests: list[requests.PreparedRequest] = []
        self.timeouts: list[object] = []

    def send(self, request: requests.PreparedRequest, options: Mapping[str, object]) -> requests.Response:
        self.timeouts.append(options["timeout"])
        if request.url == ROUTES_URL:
            self.google_requests.append(request)
            return self._answer(*(self.google_error or (200, self._routes_for(request))))
        if request.url == WEBHOOK_URL:
            self.discord_requests.append(request)
            if self.discord_failure:
                raise self.discord_failure
            return self._answer(*self.discord_answer)
        pytest.fail(f"The script called an address the tests don't know: {request.url}")

    def _routes_for(self, request: requests.PreparedRequest) -> str:
        routes = self.routes[sent_json(request)["travelMode"]]
        return json.dumps({"routes": routes} if routes else {})

    @staticmethod
    def _answer(status: int, text: str) -> requests.Response:
        response = requests.Response()
        response.status_code = status
        response.encoding = "utf-8"
        response.raw = io.BytesIO(text.encode())
        return response

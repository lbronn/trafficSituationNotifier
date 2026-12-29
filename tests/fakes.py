import io
import json
from collections.abc import Mapping
from email import message_from_bytes
from typing import Any, NamedTuple

import pytest
import requests

ROUTES_URL = "https://routes.test/compute"
STATIC_MAPS_URL = "https://maps.test/static?"
WEBHOOK_URL = "https://discord.test/webhook"
GOOGLE_KEY = "fake-google-key"
MAP_IMAGE = b"\x89PNG map"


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


class Part(NamedTuple):
    filename: str | None
    content_type: str
    content: bytes


def sent_parts(request: requests.PreparedRequest) -> dict[str, Part]:
    assert isinstance(request.body, bytes)
    head = f"Content-Type: {request.headers['Content-Type']}\r\n\r\n"
    form = message_from_bytes(head.encode() + request.body)
    assert form.get_content_type() == "multipart/form-data"
    parts = {}
    for part in form.walk():
        if part.is_multipart():
            continue
        content = part.get_payload(decode=True)
        assert isinstance(content, bytes)
        name = str(part.get_param("name", header="Content-Disposition"))
        parts[name] = Part(part.get_filename(), part.get_content_type(), content)
    return parts


def sent_message(request: requests.PreparedRequest) -> dict[str, Any]:
    if request.headers["Content-Type"] == "application/json":
        return sent_json(request)
    message: dict[str, Any] = json.loads(sent_parts(request)["payload_json"].content)
    return message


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
        self.map_status = 200
        self.map_type = "image/png"
        self.map_image = MAP_IMAGE
        self.moved: dict[str, int] = {}
        self.unreachable: dict[str, type[requests.RequestException]] = {}
        self.google_requests: list[requests.PreparedRequest] = []
        self.map_requests: list[requests.PreparedRequest] = []
        self.discord_requests: list[requests.PreparedRequest] = []
        self.timeouts: list[object] = []

    def send(self, request: requests.PreparedRequest, options: Mapping[str, object]) -> requests.Response:
        self.timeouts.append(options["timeout"])
        address = str(request.url)
        for service, failure in self.unreachable.items():
            if address.startswith(service):
                raise failure(f"no answer from {address} with {dict(request.headers)}")  # noqa: EM102, TRY003
        answer = self._reply_to(request, address)
        for service in list(self.moved):
            if address.startswith(service):
                return self._moved(request, self.moved.pop(service))
        return answer

    def _reply_to(self, request: requests.PreparedRequest, address: str) -> requests.Response:
        if request.url == ROUTES_URL:
            self.google_requests.append(request)
            return self._answer(*(self.google_error or (200, self._routes_for(request))))
        if address.startswith(STATIC_MAPS_URL):
            self.map_requests.append(request)
            answer = self._answer(self.map_status, self.map_image)
            answer.headers["Content-Type"] = self.map_type
            return answer
        if request.url == WEBHOOK_URL:
            self.discord_requests.append(request)
            return self._answer(*self.discord_answer)
        pytest.fail(f"The script called an address the tests don't know: {request.url}")

    def _routes_for(self, request: requests.PreparedRequest) -> str:
        routes = self.routes[sent_json(request)["travelMode"]]
        return json.dumps({"routes": routes} if routes else {})

    def _moved(self, request: requests.PreparedRequest, status: int) -> requests.Response:
        """Point to the same address, which gives its usual answer to a second call."""
        response = self._answer(status, "moved")
        response.request = request
        response.url = str(request.url)
        response.headers["Location"] = response.url
        return response

    @staticmethod
    def _answer(status: int, content: str | bytes) -> requests.Response:
        response = requests.Response()
        response.status_code = status
        response.encoding = "utf-8"
        response.raw = io.BytesIO(content.encode() if isinstance(content, str) else content)
        return response

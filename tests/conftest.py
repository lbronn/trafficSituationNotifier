import os
import time
from collections.abc import Iterator

import pytest
import requests
from requests.adapters import HTTPAdapter

from tests.fakes import GOOGLE_KEY, ROUTES_URL, STATIC_MAPS_URL, WEBHOOK_URL, FakeNetwork

# Set before the first import of config, so a local .env file never reaches a test.
os.environ.update(
    {
        "GOOGLE_API_KEY": GOOGLE_KEY,
        "GOOGLE_ROUTES_API": ROUTES_URL,
        "GOOGLE_STATIC_MAPS_API": STATIC_MAPS_URL,
        "DISCORD_WEBHOOK_URL": WEBHOOK_URL,
        "LAT_HOME": "10.5",
        "LNG_HOME": "123.5",
        "LAT_DEST": "10.25",
        "LNG_DEST": "123.75",
    }
)


@pytest.fixture(autouse=True)
def network(monkeypatch: pytest.MonkeyPatch) -> FakeNetwork:
    fake = FakeNetwork()

    def send(_: HTTPAdapter, request: requests.PreparedRequest, **options: object) -> requests.Response:
        return fake.send(request, options)

    monkeypatch.setattr(HTTPAdapter, "send", send)
    return fake


@pytest.fixture
def new_york_time() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("TZ", "America/New_York")
        time.tzset()
        yield
    time.tzset()

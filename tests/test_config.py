import runpy
from datetime import timedelta
from pathlib import Path

import pytest

CONFIG_FILE = Path(__file__).parents[1] / "config" / "config.py"


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("dotenv.load_dotenv", lambda: False)


def test_coordinates_come_from_the_environment() -> None:
    config = runpy.run_path(str(CONFIG_FILE))

    assert config["ORIGIN"] == {"lat": 10.5, "lng": 123.5}
    assert config["DESTINATION"] == {"lat": 10.25, "lng": 123.75}


@pytest.mark.parametrize("name", ["LAT_HOME", "LNG_HOME", "LAT_DEST", "LNG_DEST"])
def test_a_missing_coordinate_stops_the_script(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(name)

    with pytest.raises(KeyError, match=name):
        runpy.run_path(str(CONFIG_FILE))


def test_philippine_time_is_eight_hours_ahead_of_utc() -> None:
    config = runpy.run_path(str(CONFIG_FILE))

    assert config["PHILIPPINE_TIME"].utcoffset(None) == timedelta(hours=8)


def test_an_empty_coordinate_stops_the_script(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LAT_HOME", "")

    with pytest.raises(ValueError, match="could not convert"):
        runpy.run_path(str(CONFIG_FILE))

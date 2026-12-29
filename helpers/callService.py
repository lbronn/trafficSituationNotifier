from typing import TypedDict

import requests

from config.config import REQUEST_TIMEOUT_SECONDS


class NotifierError(Exception):
    """An error whose text is written by this script, so it can be printed."""


class ServiceError(NotifierError):
    """Google or Discord could not be reached, or refused the request."""


class RequestOptions(TypedDict, total=False):
    params: list[tuple[str, str]]
    headers: dict[str, str]
    json: object
    files: dict[str, tuple[str | None, str | bytes, str]]


def call_service(service: str, method: str, url: str, options: RequestOptions) -> requests.Response:
    try:
        # A followed redirect can turn a POST into a GET, which succeeds without sending anything
        return requests.request(
            method, url, timeout=REQUEST_TIMEOUT_SECONDS, allow_redirects=False, **options
        )
    except requests.RequestException as error:
        message = f"{service} could not be reached: {type(error).__name__}"
        raise ServiceError(message) from None

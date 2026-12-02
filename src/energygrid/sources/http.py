"""Shared HTTP client with bounded retries for transient failures."""

from __future__ import annotations

from typing import Any

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class SourceError(RuntimeError):
    """Non-retryable error from an upstream data source."""


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_STATUS
    return isinstance(exc, httpx.TransportError)


def get_json(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | list[tuple[str, Any]],
    max_attempts: int = 5,
) -> dict[str, Any]:
    """GET a JSON document, retrying 429/5xx/transport errors with jittered backoff."""

    @retry(
        retry=retry_if_exception(_is_retryable),
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential_jitter(initial=1, max=30),
        reraise=True,
    )
    def _do() -> dict[str, Any]:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        payload: dict[str, Any] = resp.json()
        return payload

    try:
        return _do()
    except httpx.HTTPStatusError as exc:
        # Never include query params in errors: they may contain an API key.
        raise SourceError(
            f"{exc.response.status_code} from {exc.request.url.copy_with(query=None)}"
        ) from None

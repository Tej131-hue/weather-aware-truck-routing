import time

import requests
from django.conf import settings

from .errors import ServiceError

_session = requests.Session()


def request_json(method, url, service, retries=2, timeout=25, **kwargs):
    """Call a JSON API, retrying rate limits and transient server errors."""
    kwargs.setdefault("headers", {"User-Agent": settings.USER_AGENT})
    for attempt in range(retries + 1):
        try:
            response = _session.request(method, url, timeout=timeout, **kwargs)
            if response.status_code != 429 and response.status_code < 500:
                response.raise_for_status()
                return response.json()
            reason = f"HTTP {response.status_code}"
        except requests.HTTPError as exc:
            raise ServiceError(f"{service} rejected the request ({exc.response.status_code}).")
        except (requests.RequestException, ValueError) as exc:
            reason = type(exc).__name__
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    raise ServiceError(f"{service} is unavailable ({reason}). Try again in a minute.")

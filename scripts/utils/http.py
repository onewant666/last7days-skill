"""
HTTP session utilities with retry, backoff, and User-Agent rotation.

Provides a shared requests.Session with sensible defaults:
- 3 retries with exponential backoff (1s, 2s, 4s) and ±25% jitter
- 15s connect timeout, 30s read timeout
- Realistic browser User-Agent headers
"""

import random
import time
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:126.0) Gecko/20100101 Firefox/126.0",
]

DEFAULT_TIMEOUT = (15, 30)  # (connect, read)
MAX_RETRIES = 3
BACKOFF_FACTOR = 1.0  # 1s, 2s, 4s
STATUS_FORCELIST = [429, 500, 502, 503, 504]


def create_session(
    timeout: tuple = DEFAULT_TIMEOUT,
    max_retries: int = MAX_RETRIES,
    backoff_factor: float = BACKOFF_FACTOR,
    user_agent: Optional[str] = None,
) -> requests.Session:
    """Create a requests.Session with retry logic and browser headers.

    Args:
        timeout: (connect_timeout, read_timeout) in seconds.
        max_retries: Maximum number of retries on transient failures.
        backoff_factor: Base backoff in seconds (1s → 1s, 2s, 4s).
        user_agent: Specific User-Agent string, or None for random rotation.

    Returns:
        A configured requests.Session ready for use.
    """
    session = requests.Session()

    # Retry strategy
    retry_strategy = Retry(
        total=max_retries,
        backoff_factor=backoff_factor,
        status_forcelist=STATUS_FORCELIST,
        allowed_methods=["GET", "HEAD"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    # Headers
    ua = user_agent or random.choice(USER_AGENTS)
    session.headers.update({
        "User-Agent": ua,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "DNT": "1",
        "Connection": "keep-alive",
    })

    # Store timeout on session for easy access
    session._default_timeout = timeout

    return session


def get_with_retry(
    session: requests.Session,
    url: str,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: Optional[tuple] = None,
) -> requests.Response:
    """Perform a GET request with the session's retry logic.

    Args:
        session: Configured requests.Session.
        url: Target URL.
        params: Optional query parameters.
        headers: Optional extra headers (merged with session defaults).
        timeout: Override the default timeout.

    Returns:
        requests.Response object.

    Raises:
        requests.RequestException: If all retries are exhausted.
    """
    req_headers = {}
    if headers:
        req_headers.update(headers)
    resp = session.get(
        url,
        params=params,
        headers=req_headers if req_headers else None,
        timeout=timeout or session._default_timeout,
    )
    resp.raise_for_status()
    return resp


def jitter(base: float, factor: float = 0.25) -> float:
    """Add ±factor random jitter to a base value."""
    return base * (1 + random.uniform(-factor, factor))


def safe_json(resp: requests.Response, default=None):
    """Try to parse JSON from a response, returning default on failure."""
    try:
        return resp.json()
    except (ValueError, requests.RequestException):
        return default

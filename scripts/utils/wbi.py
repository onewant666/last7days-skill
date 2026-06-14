"""
Bilibili WBI (Web Interface) signing algorithm.

Bilibili's public API requires a WBI signature for most search endpoints.
The signature involves:
1. Fetching img_key and sub_key from the nav endpoint's wbi_img field
2. Applying a fixed 64-element permutation to get the mixin key
3. Sorting params, concatenating with mixin_key, and computing MD5 hash

Reference: https://github.com/SocialSisterYi/bilibili-API-collect
"""

import hashlib
import time
import functools
from typing import Tuple, Optional
from urllib.parse import urlencode

import requests


# The 64-element permutation table (has never changed since 2023)
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]

# Cache for WBI keys (24-hour TTL)
_wbi_cache: dict = {
    "img_key": None,
    "sub_key": None,
    "fetched_at": 0,
}
CACHE_TTL = 86400  # 24 hours


def get_mixin_key() -> Tuple[str, str]:
    """Get the img_key and sub_key from Bilibili's nav endpoint.

    Returns:
        Tuple of (img_key, sub_key).

    Raises:
        RuntimeError: If the keys cannot be fetched after retries.
    """
    global _wbi_cache

    # Return cached if still valid
    now = time.time()
    if (
        _wbi_cache["img_key"]
        and _wbi_cache["sub_key"]
        and (now - _wbi_cache["fetched_at"]) < CACHE_TTL
    ):
        return _wbi_cache["img_key"], _wbi_cache["sub_key"]

    url = "https://api.bilibili.com/x/web-interface/nav"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.bilibili.com/",
        "Origin": "https://www.bilibili.com",
    }

    for attempt in range(3):
        try:
            resp = requests.get(url, headers=headers, timeout=(10, 20))
            resp.raise_for_status()
            data = resp.json()

            wbi_img = data.get("data", {}).get("wbi_img", {})
            if not wbi_img:
                raise ValueError("wbi_img not found in nav response")

            # wbi_img looks like:
            # {'img_url': '.../wbi/abc123.png', 'sub_url': '.../wbi/def456.png'}
            img_url = wbi_img.get("img_url", "")
            sub_url = wbi_img.get("sub_url", "")

            # Extract key from filename (before .png)
            img_key = img_url.split("/")[-1].split(".")[0]
            sub_key = sub_url.split("/")[-1].split(".")[0]

            # Cache
            _wbi_cache["img_key"] = img_key
            _wbi_cache["sub_key"] = sub_key
            _wbi_cache["fetched_at"] = now

            return img_key, sub_key

        except (requests.RequestException, ValueError, KeyError) as e:
            if attempt == 2:
                raise RuntimeError(f"Failed to fetch WBI keys: {e}")
            time.sleep(1 * (attempt + 1))

    raise RuntimeError("Failed to fetch WBI keys")


def _derive_mixin_key(img_key: str, sub_key: str) -> str:
    """Derive the mixin key by applying the permutation table.

    Args:
        img_key: The img_key from WBI.
        sub_key: The sub_key from WBI.

    Returns:
        The 32-character mixin key.
    """
    combined = img_key + sub_key
    mixin = "".join(combined[i] for i in MIXIN_KEY_ENC_TAB if i < len(combined))
    return mixin[:32]


def sign_params(params: dict) -> dict:
    """Add WBI signature to query parameters.

    Args:
        params: Query parameters dict.

    Returns:
        New dict with w_rid and wts fields added.
    """
    img_key, sub_key = get_mixin_key()
    mixin_key = _derive_mixin_key(img_key, sub_key)

    # Add timestamp
    params = dict(params)
    params["wts"] = int(time.time())

    # Sort params by key
    sorted_params = sorted(params.items(), key=lambda x: x[0])

    # Build query string and append mixin key
    query_string = urlencode(sorted_params)
    sign_string = query_string + mixin_key

    # MD5 hash
    w_rid = hashlib.md5(sign_string.encode()).hexdigest()

    params["w_rid"] = w_rid
    return params

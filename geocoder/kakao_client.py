import time
from typing import Any, Dict, Optional

import requests

from .exceptions import KakaoAPIError, KakaoRateLimitError


class KakaoLocalClient:
    """Kakao Local API keyword search client with rate limiting."""

    BASE_URL = "https://dapi.kakao.com/v2/local/search/keyword"

    def __init__(
        self,
        api_key: str,
        rps_limit: float = 10.0,
        max_retries: int = 3,
        retry_backoff: float = 1.0,
    ):
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"KakaoAK {api_key}"})
        self.rps_limit = rps_limit
        self.min_interval = 1.0 / rps_limit
        self.last_request_time = 0.0
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff

    def _rate_limit_wait(self):
        """Enforce minimum interval between requests."""
        elapsed = time.monotonic() - self.last_request_time
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self.last_request_time = time.monotonic()

    def search_keyword(self, query: str, size: int = 1) -> Optional[Dict[str, Any]]:
        """
        Search for a place by keyword.
        Returns the top result document dict, or None if no results.
        """
        for attempt in range(self.max_retries):
            self._rate_limit_wait()
            try:
                resp = self.session.get(
                    self.BASE_URL,
                    params={"query": query, "size": size},
                    timeout=10,
                )
            except requests.RequestException as e:
                if attempt == self.max_retries - 1:
                    raise KakaoAPIError(0, str(e))
                time.sleep(self.retry_backoff * (attempt + 1))
                continue

            if resp.status_code == 429:
                wait_time = self.retry_backoff * (2**attempt)
                time.sleep(wait_time)
                continue
            elif resp.status_code != 200:
                raise KakaoAPIError(resp.status_code, resp.text)

            data = resp.json()
            documents = data.get("documents", [])
            if documents:
                return documents[0]
            return None

        raise KakaoRateLimitError(429, "Rate limit exceeded after max retries")

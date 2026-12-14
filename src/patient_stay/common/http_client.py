"""Polite HTTP client with robots.txt support, per-domain rate limiting, and raw caching."""

from __future__ import annotations

import hashlib
import logging
import random
import time
import urllib.robotparser as rp
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import urljoin, urlparse

import httpx

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

from .config import MAX_DELAY_SEC, MIN_DELAY_SEC, RAW_DIR, USER_AGENT

logger = logging.getLogger(__name__)


class PoliteHttpClient:
    """Rate-limited HTTP client respecting robots.txt and caching raw payloads."""

    def __init__(
        self,
        user_agent: str = USER_AGENT,
        min_delay: float = MIN_DELAY_SEC,
        max_delay: float = MAX_DELAY_SEC,
        timeout: float = 30.0,
        cache_dir: Optional[Path] = None,
        use_cache: bool = True,
    ) -> None:
        self.user_agent = user_agent
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.cache_dir = cache_dir or RAW_DIR
        self.use_cache = use_cache
        self._last_request_by_host: Dict[str, float] = {}
        self._robots_cache: Dict[str, rp.RobotFileParser] = {}
        self._client = httpx.Client(
            headers={"User-Agent": self.user_agent},
            timeout=timeout,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "PoliteHttpClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _wait_for_domain(self, host: str) -> None:
        last = self._last_request_by_host.get(host)
        if last is not None:
            delay = random.uniform(self.min_delay, self.max_delay)
            elapsed = time.monotonic() - last
            if elapsed < delay:
                time.sleep(delay - elapsed)
        self._last_request_by_host[host] = time.monotonic()

    def can_fetch(self, url: str) -> bool:
        parsed = urlparse(url)
        host = parsed.netloc
        if not host:
            return False
        if host not in self._robots_cache:
            robots_url = urljoin(f"{parsed.scheme}://{host}", "/robots.txt")
            parser = rp.RobotFileParser()
            try:
                self._wait_for_domain(host)
                resp = self._client.get(robots_url, timeout=10.0)
                if resp.status_code == 200:
                    parser.parse(resp.text.splitlines())
                else:
                    parser.allow_all = True
            except Exception as exc:
                logger.debug("robots.txt fetch failed for %s: %s", host, exc)
                parser.allow_all = True
            self._robots_cache[host] = parser
        return self._robots_cache[host].can_fetch(self.user_agent, url)

    def _cache_path(self, url: str, suffix: str = ".bin") -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
        host = urlparse(url).netloc.replace(":", "_") or "local"
        subdir = self.cache_dir / host
        subdir.mkdir(parents=True, exist_ok=True)
        return subdir / f"{digest}{suffix}"

    def get(
        self,
        url: str,
        *,
        respect_robots: bool = True,
        cache_suffix: str = ".bin",
        headers: Optional[Dict[str, str]] = None,
    ) -> Optional[httpx.Response]:
        if respect_robots and not self.can_fetch(url):
            logger.info("Blocked by robots.txt: %s", url)
            return None

        host = urlparse(url).netloc
        self._wait_for_domain(host)
        try:
            resp = self._client.get(url, headers=headers)
            resp.raise_for_status()
            if self.use_cache:
                self._cache_path(url, cache_suffix).write_bytes(resp.content)
            return resp
        except httpx.HTTPError as exc:
            logger.warning("HTTP GET failed for %s: %s", url, exc)
            return None

    def post(
        self,
        url: str,
        *,
        data: Optional[dict] = None,
        json_body: Optional[dict] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Optional[httpx.Response]:
        host = urlparse(url).netloc
        self._wait_for_domain(host)
        try:
            resp = self._client.post(url, data=data, json=json_body, headers=headers)
            resp.raise_for_status()
            return resp
        except httpx.HTTPError as exc:
            logger.warning("HTTP POST failed for %s: %s", url, exc)
            return None

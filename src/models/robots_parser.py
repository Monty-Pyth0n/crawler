import asyncio
import re
import time
from urllib.parse import urljoin, urlparse

import aiohttp

from ..exceptions import CrawlerTimeoutError, HttpError, NetworkError
from ..logger import crawler_logger


class RobotsParser:
    """Parses and caches robots.txt rules per domain."""

    def __init__(self, user_agent: str = "*", request_timeout: int = 10) -> None:
        self.user_agent = user_agent
        self.request_timeout = request_timeout
        # Cache: domain -> {"rules": list[(user_agent, path, allow)], "crawl_delay": float | None}
        self._cache: dict[str, dict] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.request_timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()

    def _get_domain_lock(self, domain: str) -> asyncio.Lock:
        if domain not in self._locks:
            self._locks[domain] = asyncio.Lock()
        return self._locks[domain]

    def _get_robots_url(self, base_url: str) -> str:
        parsed = urlparse(base_url)
        return f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    def _parse_robots_txt(self, content: str) -> dict:
        """Parse robots.txt content into rules and crawl delay."""
        rules: list[tuple[str, str, bool]] = []  # (user_agent, path, allow)
        crawl_delay: float | None = None
        current_user_agents: list[str] = []

        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            if ":" not in line:
                continue

            key, _, value = line.partition(":")
            key = key.strip().lower()
            value = value.strip()

            if key == "user-agent":
                current_user_agents = [ua.strip().lower() for ua in value.split(",")]
            elif key == "disallow":
                for ua in current_user_agents:
                    rules.append((ua, value, False))
            elif key == "allow":
                for ua in current_user_agents:
                    rules.append((ua, value, True))
            elif key == "crawl-delay":
                try:
                    crawl_delay = float(value)
                except ValueError:
                    crawler_logger.warning(f"Invalid crawl-delay value: {value}")

        return {"rules": rules, "crawl_delay": crawl_delay}

    def _match_path(self, path: str, rule_path: str) -> bool:
        """Check if a URL path matches a robots.txt rule path (supports * wildcard)."""
        if rule_path == "*":
            return True
        # Convert robots.txt path pattern to regex
        pattern = re.escape(rule_path).replace(r"\*", ".*")
        return bool(re.match(pattern, path))

    def _find_matching_rule(
        self, rules: list[tuple[str, str, bool]], url_path: str, user_agent: str
    ) -> bool | None:
        """Find the most specific matching rule for the given URL and user agent.
        Returns True (allow), False (disallow), or None (no match).
        """
        ua = user_agent.lower()
        matched: list[tuple[int, bool]] = []  # (path_length, allow)

        for rule_ua, rule_path, allow in rules:
            if rule_ua != ua and rule_ua != "*":
                continue
            if self._match_path(url_path, rule_path):
                matched.append((len(rule_path), allow))

        if not matched:
            return None

        # Most specific (longest path) rule wins
        matched.sort(key=lambda x: x[0], reverse=True)
        return matched[0][1]

    async def fetch_robots(self, base_url: str) -> dict:
        """Fetch and parse robots.txt for the given base URL.

        Returns the parsed rules dict and caches it per domain.
        """
        parsed = urlparse(base_url)
        domain = parsed.netloc
        robots_url = self._get_robots_url(base_url)

        async with self._get_domain_lock(domain):
            if domain in self._cache:
                return self._cache[domain]

            try:
                session = await self._get_session()
                crawler_logger.info(f"Fetching robots.txt: {robots_url}")
                async with session.get(robots_url) as response:
                    if response.status == 404:
                        # No robots.txt — allow everything
                        result = {"rules": [], "crawl_delay": None}
                    elif response.status >= 400:
                        raise HttpError(f"HTTP error for {robots_url}: {response.status}")
                    else:
                        text = await response.text()
                        result = self._parse_robots_txt(text)
            except asyncio.TimeoutError as exc:
                crawler_logger.error(f"Timeout fetching robots.txt: {robots_url}")
                raise CrawlerTimeoutError(f"Timeout for {robots_url}: {exc}") from exc
            except aiohttp.ClientError as exc:
                crawler_logger.error(f"Network error fetching robots.txt: {robots_url}")
                raise NetworkError(f"Network error for {robots_url}: {exc}") from exc

            self._cache[domain] = result
            return result

    def can_fetch(self, url: str, user_agent: str = "*") -> bool:
        """Check whether the given URL is allowed by robots.txt for the user agent."""
        parsed = urlparse(url)
        domain = parsed.netloc
        url_path = parsed.path or "/"

        if domain not in self._cache:
            # Not fetched yet — allow by default
            return True

        rules = self._cache[domain]["rules"]
        result = self._find_matching_rule(rules, url_path, user_agent)

        if result is None:
            return True
        return result

    def get_crawl_delay(self, user_agent: str = "*") -> float | None:
        """Get the crawl delay for the given user agent from cached robots.txt.

        Note: This returns the delay for the last-fetched domain.
        For per-domain delays, call after fetch_robots for a specific domain.
        """
        if not self._cache:
            return None
        # Return the delay from the first cached domain (or could be extended per-domain)
        for domain_data in self._cache.values():
            if domain_data.get("crawl_delay") is not None:
                return domain_data["crawl_delay"]
        return None

    def get_crawl_delay_for_domain(self, domain: str, user_agent: str = "*") -> float | None:
        """Get the crawl delay for a specific domain from cached robots.txt."""
        if domain not in self._cache:
            return None
        return self._cache[domain].get("crawl_delay")

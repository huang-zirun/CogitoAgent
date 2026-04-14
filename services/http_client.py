"""Shared outbound HTTP policy for external API calls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional
from urllib.parse import urlparse

import requests

from core.config import config


@dataclass(frozen=True)
class OutboundRoute:
    """Resolved outbound route for one target URL."""

    host: str
    uses_proxy: bool
    proxy_url: str = ""

    @property
    def proxies(self) -> Optional[Dict[str, str]]:
        if not self.uses_proxy or not self.proxy_url:
            return None
        return {"http": self.proxy_url, "https": self.proxy_url}

    def describe(self) -> str:
        if self.uses_proxy:
            return f"proxy={self.proxy_url} host={self.host}"
        return f"direct host={self.host}"


def _normalized_host(value: str) -> str:
    return value.strip().lower()


def _allowed_proxy_hosts() -> set[str]:
    raw = config.outbound_proxy_allow_hosts.strip()
    if not raw:
        return set()
    return {_normalized_host(item) for item in raw.split(",") if item.strip()}


def resolve_outbound_route(url: str) -> OutboundRoute:
    """Resolve whether a URL should use the explicit proxy."""
    host = _normalized_host(urlparse(url).hostname or "")
    proxy_url = config.outbound_proxy_url.strip()
    allow_hosts = _allowed_proxy_hosts()
    use_proxy = bool(proxy_url and host and host in allow_hosts)
    return OutboundRoute(host=host, uses_proxy=use_proxy, proxy_url=proxy_url)


def request(method: str, url: str, **kwargs) -> requests.Response:
    """
    Make an outbound HTTP request without inheriting environment proxies.

    The optional proxy is explicit and host-whitelisted via config.
    """
    route = resolve_outbound_route(url)
    session = requests.Session()
    session.trust_env = False
    try:
        if route.proxies is not None:
            kwargs.setdefault("proxies", route.proxies)
        return session.request(method=method, url=url, **kwargs)
    finally:
        session.close()

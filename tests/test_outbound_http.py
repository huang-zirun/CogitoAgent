"""Tests for the shared outbound HTTP policy."""

from types import SimpleNamespace

import requests

from core.config import config
from services.http_client import request, resolve_outbound_route


class TestOutboundRoute:
    def test_direct_route_when_no_explicit_proxy(self, monkeypatch):
        monkeypatch.setattr(config, "outbound_proxy_url", "")
        monkeypatch.setattr(config, "outbound_proxy_allow_hosts", "api.example.com")

        route = resolve_outbound_route("https://api.example.com/v1/chat")
        assert route.host == "api.example.com"
        assert route.uses_proxy is False
        assert route.proxies is None

    def test_whitelisted_host_uses_explicit_proxy(self, monkeypatch):
        monkeypatch.setattr(config, "outbound_proxy_url", "http://proxy.internal:8080")
        monkeypatch.setattr(config, "outbound_proxy_allow_hosts", "api.example.com,ocr.example.com")

        route = resolve_outbound_route("https://ocr.example.com/layout-parsing")
        assert route.uses_proxy is True
        assert route.proxies == {
            "http": "http://proxy.internal:8080",
            "https": "http://proxy.internal:8080",
        }

    def test_non_whitelisted_host_stays_direct_even_when_proxy_is_configured(self, monkeypatch):
        monkeypatch.setattr(config, "outbound_proxy_url", "http://proxy.internal:8080")
        monkeypatch.setattr(config, "outbound_proxy_allow_hosts", "api.example.com")

        route = resolve_outbound_route("https://other.example.com/path")
        assert route.uses_proxy is False
        assert route.proxies is None


class TestOutboundRequest:
    def test_request_disables_env_proxy_inheritance(self, monkeypatch):
        captured = {}

        def fake_request(self, method, url, **kwargs):
            captured["trust_env"] = self.trust_env
            captured["proxies"] = kwargs.get("proxies")
            return SimpleNamespace(status_code=200, text="ok")

        monkeypatch.setattr(config, "outbound_proxy_url", "")
        monkeypatch.setattr(config, "outbound_proxy_allow_hosts", "")
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
        monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
        monkeypatch.setattr(requests.Session, "request", fake_request)

        response = request("GET", "https://api.example.com/health", timeout=5)
        assert response.status_code == 200
        assert captured["trust_env"] is False
        assert captured["proxies"] is None

    def test_request_passes_explicit_proxy_only_for_whitelisted_host(self, monkeypatch):
        captured = {}

        def fake_request(self, method, url, **kwargs):
            captured["trust_env"] = self.trust_env
            captured["proxies"] = kwargs.get("proxies")
            return SimpleNamespace(status_code=200, text="ok")

        monkeypatch.setattr(config, "outbound_proxy_url", "http://proxy.internal:8080")
        monkeypatch.setattr(config, "outbound_proxy_allow_hosts", "api.example.com")
        monkeypatch.setattr(requests.Session, "request", fake_request)

        response = request("POST", "https://api.example.com/v1/chat", json={"x": 1}, timeout=5)
        assert response.status_code == 200
        assert captured["trust_env"] is False
        assert captured["proxies"] == {
            "http": "http://proxy.internal:8080",
            "https": "http://proxy.internal:8080",
        }

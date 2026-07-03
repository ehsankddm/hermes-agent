"""Tests for the Browser Use local web_extract provider."""

from __future__ import annotations

import asyncio
import json

import pytest

from plugins.web.browser_use_local.provider import (
    BrowserUseExtractionEnvelope,
    BrowserUseExtractionResult,
    BrowserUseLocalWebExtractProvider,
)


def test_browser_use_local_provider_capabilities() -> None:
    provider = BrowserUseLocalWebExtractProvider()

    assert provider.name == "browser-use-local"
    assert provider.display_name == "Browser Use Local"
    assert provider.supports_extract() is True
    assert provider.supports_search() is False
    schema = provider.get_setup_schema()
    assert schema["badge"] == "local"
    assert "uvx isolation" in schema["tag"]
    assert any(item["key"] == "OPENAI_API_KEY" for item in schema["env_vars"])


@pytest.mark.asyncio
async def test_browser_use_local_extract_returns_setup_error_when_dependency_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = BrowserUseLocalWebExtractProvider()
    monkeypatch.setattr("plugins.web.browser_use_local.provider._ensure_browser_use_available", lambda env=None: "uvx missing")

    results = await provider.extract(["https://example.com"])

    assert results == [
        {
            "url": "https://example.com",
            "title": "",
            "content": "",
            "raw_content": "",
            "error": "uvx missing",
            "metadata": {"sourceURL": "https://example.com", "provider": "browser-use-local"},
        }
    ]


def test_browser_use_local_normalizes_structured_result() -> None:
    provider = BrowserUseLocalWebExtractProvider()
    parsed = BrowserUseExtractionResult(
        url="https://example.com",
        final_url="https://example.com/final",
        title="Example",
        content="# Example\n\nReadable content",
        access_status="ok",
    )

    normalized = provider._normalize_result(parsed, requested_url="https://example.com")

    assert normalized["url"] == "https://example.com"
    assert normalized["title"] == "Example"
    assert normalized["content"] == "# Example\n\nReadable content"
    assert normalized["raw_content"] == "# Example\n\nReadable content"
    assert normalized["metadata"]["finalURL"] == "https://example.com/final"
    assert normalized["metadata"]["provider"] == "browser-use-local"
    assert "error" not in normalized


def test_browser_use_local_parses_output_model_json() -> None:
    provider = BrowserUseLocalWebExtractProvider()
    payload = BrowserUseExtractionEnvelope(
        result=BrowserUseExtractionResult(
            url="https://example.com",
            title="Example",
            content="Content",
            access_status="partial",
            error="Some sections were unavailable",
        )
    ).model_dump_json()

    parsed = provider._parse_structured_result(payload, "https://example.com")

    assert parsed.title == "Example"
    assert parsed.content == "Content"
    assert parsed.access_status == "partial"
    assert parsed.error == "Some sections were unavailable"


def test_browser_use_local_configured_backend_does_not_fall_through_to_firecrawl(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "hermes-home"
    home.mkdir()
    (home / "config.yaml").write_text(
        "web:\n  extract_backend: browser-use-local\nsecurity:\n  allow_lazy_installs: false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr("plugins.web.browser_use_local.provider._ensure_browser_use_available", lambda env=None: "uvx missing")

    from tools.web_tools import web_extract_tool

    raw = asyncio.run(web_extract_tool(["https://example.com"]))
    data = json.loads(raw)

    assert data["results"][0]["url"] == "https://example.com"
    assert data["results"][0]["error"] == "uvx missing"
    assert "Unauthorized" not in data["results"][0]["error"]


@pytest.mark.asyncio
async def test_browser_use_local_multi_url_setup_errors_are_per_url(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = BrowserUseLocalWebExtractProvider()
    monkeypatch.setattr("plugins.web.browser_use_local.provider._ensure_browser_use_available", lambda env=None: "uvx missing")

    results = await provider.extract(["https://example.com/one", "https://example.com/two"])

    assert [item["url"] for item in results] == ["https://example.com/one", "https://example.com/two"]
    assert all(item["error"] == "uvx missing" for item in results)


def test_browser_use_local_setup_checks_uvx_and_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    from plugins.web.browser_use_local import provider as module

    monkeypatch.setattr(module, "_uvx_available", lambda: False)
    assert "uvx is not installed" in (module._ensure_browser_use_available({}) or "")

    monkeypatch.setattr(module, "_uvx_available", lambda: True)
    assert "LLM credential" in (module._ensure_browser_use_available({}) or "")
    assert module._ensure_browser_use_available({"OPENAI_API_KEY": "x"}) is None


@pytest.mark.asyncio
async def test_browser_use_local_runs_uvx_subprocess_and_normalizes(monkeypatch: pytest.MonkeyPatch) -> None:
    from plugins.web.browser_use_local import provider as module

    seen: dict[str, object] = {}

    class FakeProcess:
        returncode = 0

        async def communicate(self, stdin: bytes):
            seen["stdin"] = json.loads(stdin.decode())
            out = BrowserUseExtractionEnvelope(
                result=BrowserUseExtractionResult(
                    url="https://example.com/article",
                    final_url="https://example.com/article",
                    title="Article",
                    content="Readable body",
                    access_status="ok",
                )
            ).model_dump_json()
            return (b"log line\n" + out.encode() + b"\n", b"")

    async def fake_create_subprocess_exec(*cmd, **kwargs):
        seen["cmd"] = cmd
        seen["env_has_key"] = bool(kwargs["env"].get("OPENAI_API_KEY"))
        return FakeProcess()

    monkeypatch.setattr(module, "_ensure_browser_use_available", lambda env=None: None)
    monkeypatch.setattr(module, "_subprocess_env", lambda: {"OPENAI_API_KEY": "x"})
    monkeypatch.setattr(module.asyncio, "create_subprocess_exec", fake_create_subprocess_exec)

    provider = BrowserUseLocalWebExtractProvider()
    result = await provider.extract(["https://example.com/article"])

    assert result[0]["title"] == "Article"
    assert result[0]["content"] == "Readable body"
    assert seen["cmd"][:4] == ("uvx", "--from", "browser-use==0.13.1", "python")
    assert seen["stdin"]["url"] == "https://example.com/article"
    assert seen["stdin"]["max_steps"] == 12
    assert seen["stdin"]["model"] == "gpt-5.4-mini"
    assert seen["env_has_key"] is True

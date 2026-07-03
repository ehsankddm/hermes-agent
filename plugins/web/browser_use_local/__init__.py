"""Browser Use local web extraction plugin — bundled, auto-loaded."""

from __future__ import annotations

from plugins.web.browser_use_local.provider import BrowserUseLocalWebExtractProvider


def register(ctx) -> None:
    """Register the Browser Use local extraction provider."""
    ctx.register_web_search_provider(BrowserUseLocalWebExtractProvider())

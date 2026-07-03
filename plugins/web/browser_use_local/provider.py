"""Browser Use local content extraction provider.

This provider is extract-only. It lets ``web_extract`` use Browser Use without
installing Browser Use into Hermes' core Python environment: extraction runs in
an isolated ``uvx --from browser-use`` subprocess and returns the normal Hermes
web provider result shape.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shlex
import shutil
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlparse

from dotenv import dotenv_values
from pydantic import BaseModel, Field, ValidationError

from agent.web_search_provider import WebSearchProvider

logger = logging.getLogger(__name__)


class BrowserUseExtractionResult(BaseModel):
    """Structured result Browser Use must return for one extracted page."""

    url: str = Field(description="The original requested URL.")
    final_url: str = Field(default="", description="The final browser URL after redirects, if known.")
    title: str = Field(default="", description="The page/document title.")
    content: str = Field(default="", description="Readable main page content in Markdown or clean plain text.")
    access_status: str = Field(
        default="ok",
        description="One of: ok, partial, login_required, paywall, captcha, blocked, timeout, error.",
    )
    error: str = Field(default="", description="Concise error if access_status is not ok/partial.")


class BrowserUseExtractionEnvelope(BaseModel):
    """Top-level structured output schema for Browser Use."""

    result: BrowserUseExtractionResult


def _load_web_config() -> dict[str, Any]:
    try:
        from hermes_cli.config import load_config

        cfg = load_config().get("web", {})
        return cfg if isinstance(cfg, dict) else {}
    except Exception:
        return {}


def _browser_use_local_config() -> dict[str, Any]:
    cfg = _load_web_config().get("browser_use_local", {})
    return cfg if isinstance(cfg, dict) else {}


def _int_config(name: str, default: int, minimum: int = 1) -> int:
    raw = _browser_use_local_config().get(name)
    if raw is None:
        return default
    try:
        return max(minimum, int(raw))
    except (TypeError, ValueError):
        return default


def _bool_or_auto_config(name: str, default: bool | str) -> bool | str:
    raw = _browser_use_local_config().get(name)
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    clean = str(raw).strip().lower()
    if clean == "auto":
        return "auto"
    return clean in {"1", "true", "yes", "on"}


def _str_config(name: str, default: str = "") -> str:
    raw = _browser_use_local_config().get(name)
    value = str(raw if raw is not None else default).strip()
    return value or default


def _uvx_command() -> list[str]:
    return shlex.split(_str_config("uvx_command", "uvx") or "uvx")


def _browser_use_package() -> str:
    return _str_config("package", "browser-use==0.13.1") or "browser-use==0.13.1"


def _uvx_available() -> bool:
    return shutil.which(_uvx_command()[0]) is not None


def _env_paths() -> list[Path]:
    paths: list[Path] = []
    explicit = _str_config("env_path", "")
    if explicit:
        paths.append(Path(explicit).expanduser())
    try:
        from hermes_constants import get_hermes_home

        paths.append(get_hermes_home() / ".env")
    except Exception:
        paths.append(Path.home() / ".hermes" / ".env")
    paths.append(Path.home() / "projects" / "telegram-utils" / ".env")
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in paths:
        resolved = path.expanduser()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(resolved)
    return unique


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    for path in _env_paths():
        if not path.exists():
            continue
        for key, value in dotenv_values(path).items():
            if value is not None and key not in env:
                env[key] = value
    return env


def _credential_available(env: dict[str, str]) -> bool:
    provider = _str_config("provider", "auto").lower() or "auto"
    if provider in {"auto", "browser-use", "browser_use", "browseruse"} and env.get("BROWSER_USE_API_KEY"):
        return True
    if provider in {"auto", "openai"} and env.get("OPENAI_API_KEY"):
        return True
    return False


def _ensure_browser_use_available(env: dict[str, str] | None = None) -> str | None:
    """Return a setup error when uvx or LLM credentials are unavailable."""

    if not _uvx_available():
        return "uvx is not installed or not on PATH. Install uv/uvx before using web.extract_backend=browser-use-local."
    resolved_env = env if env is not None else _subprocess_env()
    if not _credential_available(resolved_env):
        return (
            "Browser Use local extraction needs an LLM credential. Set BROWSER_USE_API_KEY "
            "or OPENAI_API_KEY in the Hermes environment or configured env file. Values are loaded "
            "from the process environment, ~/.hermes/.env, and web.browser_use_local.env_path when set."
        )
    return None


def _allowed_domain_patterns(url: str) -> list[str]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return []
    return [host, f"*.{host}"]


def _build_task(url: str) -> str:
    return f"""Extract readable content from exactly this URL: {url}

Rules:
1. Open the URL directly. Do not search the web.
2. Stay on the requested page/final redirected page. Do not click unrelated navigation, ads, sign-in, subscribe, account, newsletter, or external links.
3. Wait until the main content is loaded. If a cookie/privacy banner blocks reading, accept/dismiss it only when it is clearly safe and necessary.
4. Extract the page title and the main readable article/document/page body. Prefer article, main, documentation, or central content over nav/footer/sidebar text.
5. Return Markdown or clean plain text. Preserve headings, lists, code blocks, dates, author/source labels, and important links when visible.
6. If the page requires login, is paywalled, blocked by bot protection/CAPTCHA, times out, or cannot be read, return a concise access_status and error. Do not invent content.
7. Return only the structured output requested by the schema.
"""


def _runner_source() -> str:
    """Python source executed inside the isolated uvx Browser Use environment."""

    return r'''
import asyncio
import json
import os
import sys
from urllib.parse import urlparse

from browser_use import Agent, Browser, Tools
from pydantic import BaseModel, Field, ValidationError


class BrowserUseExtractionResult(BaseModel):
    url: str = Field(description="The original requested URL.")
    final_url: str = ""
    title: str = ""
    content: str = ""
    access_status: str = "ok"
    error: str = ""


class BrowserUseExtractionEnvelope(BaseModel):
    result: BrowserUseExtractionResult


def allowed_domain_patterns(url: str) -> list[str]:
    host = (urlparse(url).hostname or "").strip().lower()
    return [host, f"*.{host}"] if host else []


def build_task(url: str) -> str:
    return f"""Extract readable content from exactly this URL: {url}

Rules:
1. Open the URL directly. Do not search the web.
2. Stay on the requested page/final redirected page. Do not click unrelated navigation, ads, sign-in, subscribe, account, newsletter, or external links.
3. Wait until the main content is loaded. If a cookie/privacy banner blocks reading, accept/dismiss it only when it is clearly safe and necessary.
4. Extract the page title and the main readable article/document/page body. Prefer article, main, documentation, or central content over nav/footer/sidebar text.
5. Return Markdown or clean plain text. Preserve headings, lists, code blocks, dates, author/source labels, and important links when visible.
6. If the page requires login, is paywalled, blocked by bot protection/CAPTCHA, times out, or cannot be read, return a concise access_status and error. Do not invent content.
7. Return only the structured output requested by the schema.
"""


def build_llm(provider: str, model: str):
    provider = (provider or "auto").lower()
    if provider in {"auto", "browser-use", "browser_use", "browseruse"} and os.getenv("BROWSER_USE_API_KEY"):
        from browser_use import ChatBrowserUse
        return ChatBrowserUse(model=model or "bu-2-0")
    if provider in {"auto", "openai"} and os.getenv("OPENAI_API_KEY"):
        from browser_use import ChatOpenAI
        return ChatOpenAI(model=model or "gpt-5.4-mini")
    raise RuntimeError("Browser Use local extraction needs BROWSER_USE_API_KEY or OPENAI_API_KEY")


def parse_result(final, requested_url: str) -> BrowserUseExtractionResult:
    if not final:
        return BrowserUseExtractionResult(url=requested_url, access_status="error", error="Browser Use did not return a result")
    if isinstance(final, str):
        try:
            data = json.loads(final)
        except json.JSONDecodeError as exc:
            return BrowserUseExtractionResult(url=requested_url, content=final, access_status="partial", error=f"Structured output parse failed: {exc}")
    else:
        data = final
    try:
        return BrowserUseExtractionEnvelope.model_validate(data).result
    except ValidationError:
        return BrowserUseExtractionResult.model_validate(data)


async def direct_browser_extract(url: str) -> BrowserUseExtractionResult:
    browser = Browser(headless=True, allowed_domains=allowed_domain_patterns(url))
    try:
        await browser.start()
        page = await browser.new_page(url)
        await asyncio.sleep(2)
        raw = await page.evaluate("""() => JSON.stringify({
            title: document.title || '',
            final_url: location.href,
            content: (() => {
                const root = document.querySelector('main, article, [role=main], .content, #content') || document.body;
                return (root && root.innerText || document.body.innerText || '').trim();
            })()
        })""")
        data = json.loads(raw) if isinstance(raw, str) else raw
        return BrowserUseExtractionResult(
            url=url,
            final_url=data.get("final_url", url),
            title=data.get("title", ""),
            content=data.get("content", ""),
            access_status="ok" if data.get("content") else "partial",
            error="" if data.get("content") else "No readable text found",
        )
    finally:
        close = getattr(browser, "close", None) or getattr(browser, "kill", None)
        if close is not None:
            maybe = close()
            if hasattr(maybe, "__await__"):
                await maybe


async def extract_one(payload: dict) -> dict:
    url = payload["url"]
    tools = Tools()

    class ExtractionNote(BaseModel):
        status: str = Field(description="Short status label for extraction progress or access block.")
        detail: str = Field(default="", description="Short detail visible to the extraction agent.")

    @tools.action(
        description="Record a concise extraction status note for loaded, partial, blocked, login, paywall, CAPTCHA, timeout, or bot protection states.",
        param_model=ExtractionNote,
    )
    def record_extraction_note(note: ExtractionNote):
        from browser_use import ActionResult
        return ActionResult(extracted_content=f"Extraction status: {note.status}. {note.detail}".strip(), include_in_memory=True)

    browser = Browser(headless=True, allowed_domains=allowed_domain_patterns(url))
    try:
        agent = Agent(
            task=build_task(url),
            llm=build_llm(payload.get("provider", "auto"), payload.get("model", "")),
            browser=browser,
            tools=tools,
            output_model_schema=BrowserUseExtractionEnvelope,
            use_vision=payload.get("use_vision", "auto"),
            max_failures=int(payload.get("max_failures", 3)),
            step_timeout=int(payload.get("step_timeout", 60)),
            llm_timeout=int(payload.get("llm_timeout", 60)),
        )
        history = await asyncio.wait_for(
            agent.run(max_steps=int(payload.get("max_steps", 12))),
            timeout=int(payload.get("timeout_seconds", 120)),
        )
        final = history.final_result() if history else ""
        structured = getattr(history, "structured_output", None) if history else None
        if structured is not None:
            parsed = parse_result(structured, url)
        elif final:
            parsed = parse_result(final, url)
        else:
            extracted = history.extracted_content() if history and hasattr(history, "extracted_content") else []
            content = "\n\n".join(str(item) for item in extracted if item)
            if not content or content.startswith("🔗 Navigated to"):
                parsed = await direct_browser_extract(url)
            else:
                parsed = BrowserUseExtractionResult(
                    url=url,
                    content=content,
                    access_status="partial",
                    error="Browser Use did not return a final structured result",
                )
        return parsed.model_dump()
    finally:
        close = getattr(browser, "close", None) or getattr(browser, "kill", None)
        if close is not None:
            maybe = close()
            if hasattr(maybe, "__await__"):
                await maybe


async def main():
    payload = json.loads(sys.stdin.read())
    try:
        result = await extract_one(payload)
    except Exception as exc:
        result = {"url": payload.get("url", ""), "access_status": "error", "error": f"Browser Use extraction failed: {str(exc)[:500]}"}
    print(json.dumps(result, ensure_ascii=False))


asyncio.run(main())
'''


class BrowserUseLocalWebExtractProvider(WebSearchProvider):
    """Extract web pages using a uvx-isolated Browser Use agent."""

    @property
    def name(self) -> str:
        return "browser-use-local"

    @property
    def display_name(self) -> str:
        return "Browser Use Local"

    def is_available(self) -> bool:
        """Cheap local availability check; no network calls."""
        return _uvx_available()

    def supports_search(self) -> bool:
        return False

    def supports_extract(self) -> bool:
        return True

    async def extract(self, urls: List[str], **kwargs: Any) -> List[Dict[str, Any]]:
        env = _subprocess_env()
        setup_error = _ensure_browser_use_available(env)
        if setup_error:
            return [self._error_result(url, setup_error) for url in urls]

        results: list[Dict[str, Any]] = []
        for url in urls:
            try:
                results.append(await self._extract_one_uvx(url, env=env))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Browser Use local extract failed for %s: %s", url, exc)
                results.append(self._error_result(url, f"Browser Use extraction failed: {str(exc)[:300]}"))
        return results

    async def _extract_one_uvx(self, url: str, *, env: dict[str, str]) -> Dict[str, Any]:
        payload = {
            "url": url,
            "provider": _str_config("provider", "auto"),
            "model": _str_config("model", "gpt-5.4-mini"),
            "timeout_seconds": _int_config("timeout_seconds", 120, minimum=10),
            "max_steps": _int_config("max_steps", 12, minimum=1),
            "max_failures": _int_config("max_failures", 3, minimum=1),
            "step_timeout": _int_config("step_timeout", 60, minimum=5),
            "llm_timeout": _int_config("llm_timeout", 60, minimum=5),
            "use_vision": _bool_or_auto_config("use_vision", "auto"),
        }
        command = [*_uvx_command(), "--from", _browser_use_package(), "python", "-c", _runner_source()]
        proc = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(json.dumps(payload).encode("utf-8")),
            timeout=payload["timeout_seconds"] + 90,
        )
        if proc.returncode != 0:
            err_lines = stderr.decode("utf-8", "replace").strip().splitlines()
            msg = err_lines[-1] if err_lines else "uvx Browser Use runner failed"
            return self._error_result(url, f"Browser Use runner failed: {msg[:300]}")
        lines = [line for line in stdout.decode("utf-8", "replace").splitlines() if line.strip()]
        if not lines:
            return self._error_result(url, "Browser Use runner returned no output")
        parsed = self._parse_structured_result(lines[-1], url)
        return self._normalize_result(parsed, requested_url=url)

    def _parse_structured_result(self, final: Any, requested_url: str) -> BrowserUseExtractionResult:
        if isinstance(final, BrowserUseExtractionEnvelope):
            return final.result
        if isinstance(final, BrowserUseExtractionResult):
            return final
        if not final:
            return BrowserUseExtractionResult(
                url=requested_url,
                access_status="error",
                error="Browser Use did not return a structured extraction result.",
            )
        if isinstance(final, str):
            try:
                data = json.loads(final)
            except json.JSONDecodeError as exc:
                return BrowserUseExtractionResult(
                    url=requested_url,
                    content=final,
                    access_status="partial",
                    error=f"Structured output parse failed: {exc}",
                )
        else:
            data = final
        try:
            envelope = BrowserUseExtractionEnvelope.model_validate(data)
            return envelope.result
        except ValidationError:
            try:
                return BrowserUseExtractionResult.model_validate(data)
            except ValidationError as exc:
                return BrowserUseExtractionResult(
                    url=requested_url,
                    access_status="error",
                    error=f"Structured output validation failed: {exc.errors()[0].get('msg', str(exc))}",
                )

    def _normalize_result(self, result: BrowserUseExtractionResult, *, requested_url: str) -> Dict[str, Any]:
        final_url = result.final_url or result.url or requested_url
        content = result.content or ""
        error = result.error or ""
        if result.access_status not in {"ok", "partial"} and not error:
            error = result.access_status
        normalized: Dict[str, Any] = {
            "url": requested_url,
            "title": result.title or "",
            "content": content,
            "raw_content": content,
            "metadata": {
                "sourceURL": requested_url,
                "finalURL": final_url,
                "title": result.title or "",
                "access_status": result.access_status,
                "provider": self.name,
            },
        }
        if error:
            normalized["error"] = error
        return normalized

    def _error_result(self, url: str, error: str) -> Dict[str, Any]:
        return {
            "url": url,
            "title": "",
            "content": "",
            "raw_content": "",
            "error": error,
            "metadata": {"sourceURL": url, "provider": self.name},
        }

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "Browser Use Local",
            "badge": "local",
            "tag": "Extract-only backend. Runs Browser Use via uvx isolation; requires uvx plus BROWSER_USE_API_KEY or OPENAI_API_KEY.",
            "env_vars": [
                {
                    "key": "BROWSER_USE_API_KEY",
                    "prompt": "Browser Use API key (recommended for ChatBrowserUse)",
                    "url": "https://cloud.browser-use.com/settings?tab=api-keys&new=1",
                },
                {
                    "key": "OPENAI_API_KEY",
                    "prompt": "OpenAI API key (fallback for ChatOpenAI)",
                    "url": "https://platform.openai.com/api-keys",
                },
            ],
        }

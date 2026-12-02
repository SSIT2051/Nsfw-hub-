"""Optional headless-browser helper for JavaScript-gated download pages.

Only the sources that cannot be read without executing JavaScript use this
module (currently PCGamesTorrents). Playwright and a Chromium binary are
optional; when they are missing the source reports ``browser-required`` instead
of failing the whole build.
"""

from __future__ import annotations

import os
import threading

from .config import USER_AGENT


class BrowserUnavailable(RuntimeError):
    """Playwright or a Chromium binary is not available."""


class BrowserError(RuntimeError):
    """The browser started, but this particular page failed."""


_LOCK = threading.Lock()


def resolve_href(
    url: str,
    selector: str,
    *,
    timeout_ms: int = 20_000,
    wait_ms: int = 0,
    executable: str | None = None,
) -> str:
    """Load ``url`` and return the ``href`` of the first matching element."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise BrowserUnavailable(
            "Playwright is not installed; run `pip install playwright` and "
            "`python -m playwright install chromium`"
        ) from exc

    # The sync Playwright API is not safe to drive from several threads at once.
    with _LOCK:
        try:
            with sync_playwright() as playwright:
                executable = executable or os.environ.get("CHROMIUM_PATH")
                if not executable:
                    system = "/usr/bin/chromium"
                    executable = system if os.path.exists(system) else playwright.chromium.executable_path
                if not executable or not os.path.exists(executable):
                    raise BrowserUnavailable(f"Chromium binary not found at {executable}")

                try:
                    browser = playwright.chromium.launch(
                        executable_path=executable,
                        headless=True,
                        args=[
                            "--no-sandbox",
                            "--disable-dev-shm-usage",
                            "--disable-gpu",
                            "--disable-background-networking",
                        ],
                    )
                except Exception as exc:  # noqa: BLE001 - launch is environmental
                    raise BrowserUnavailable(f"cannot launch Chromium: {exc}") from exc
                page = browser.new_page(user_agent=USER_AGENT)
                try:
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                        page.wait_for_selector(selector, timeout=timeout_ms)
                        if wait_ms:
                            page.wait_for_timeout(wait_ms)
                        return page.eval_on_selector(selector, "el => el.href")
                    except Exception as exc:  # noqa: BLE001 - per-page failure
                        raise BrowserError(f"browser failed on {url}: {exc}") from exc
                finally:
                    browser.close()
        except (BrowserUnavailable, BrowserError):
            raise
        except Exception as exc:  # noqa: BLE001 - surface a clean source error
            raise BrowserUnavailable(f"browser failed on {url}: {exc}") from exc

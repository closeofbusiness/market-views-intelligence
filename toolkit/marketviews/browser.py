"""Pages that build their list with JavaScript: open them in a real browser and read the result.

Optional. Install with `pip install playwright` and `playwright install chromium`.
"""
from __future__ import annotations

from contextlib import contextmanager


@contextmanager
def chromium(user_agent: str, wait_ms: int = 8000):
    from playwright.sync_api import Error, sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        context = b.new_context(user_agent=user_agent)

        def open_page(url: str) -> tuple[str, str]:
            page = context.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45_000)
                page.wait_for_timeout(wait_ms)
                return page.content(), page.url
            except Error as e:
                raise OSError(str(e).splitlines()[0]) from e
            finally:
                page.close()

        try:
            yield open_page
        finally:
            b.close()

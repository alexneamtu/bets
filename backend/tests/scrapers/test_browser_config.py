"""Test browser configuration"""

import os
import pytest
from playwright.async_api import async_playwright

from app.scrapers.browser_config import (
    configure_page_stealth,
    create_stealth_context,
    get_browser_launch_options,
)

# Skip browser tests in CI where Playwright browsers aren't installed
pytestmark = pytest.mark.skipif(
    os.environ.get("CI") == "true",
    reason="Playwright browsers not installed in CI"
)


@pytest.mark.asyncio
async def test_browser_launches():
    """Test browser can launch with stealth config"""
    async with async_playwright() as p:
        options = get_browser_launch_options()
        browser = await p.chromium.launch(**options)

        context = await create_stealth_context(browser)
        page = await context.new_page()
        await configure_page_stealth(page)

        await page.goto("about:blank")

        assert page is not None

        await browser.close()


@pytest.mark.asyncio
async def test_stealth_settings_applied():
    """Test anti-detection settings are applied"""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await create_stealth_context(browser)
        page = await context.new_page()
        await configure_page_stealth(page)

        await page.goto("about:blank")

        webdriver = await page.evaluate("navigator.webdriver")
        assert webdriver is None

        await browser.close()

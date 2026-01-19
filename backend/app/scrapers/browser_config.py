"""Playwright browser configuration"""

import random
from typing import Any

from playwright.async_api import Browser, BrowserContext, Page

from app.config import settings


async def create_stealth_context(browser: Browser) -> BrowserContext:
    """
    Create browser context with anti-detection measures

    Args:
        browser: Playwright browser instance

    Returns:
        Configured browser context
    """
    user_agents = settings.get_user_agents()
    user_agent = random.choice(user_agents)

    context = await browser.new_context(
        user_agent=user_agent,
        viewport={
            "width": settings.playwright_viewport_width,
            "height": settings.playwright_viewport_height,
        },
        locale="ro-RO",
        timezone_id="Europe/Bucharest",
        screen={
            "width": settings.playwright_viewport_width,
            "height": settings.playwright_viewport_height,
        },
        java_script_enabled=True,
        bypass_csp=False,
    )

    return context


async def configure_page_stealth(page: Page) -> None:
    """
    Configure page with stealth settings

    Args:
        page: Playwright page instance
    """
    await page.set_extra_http_headers(
        {
            "Accept-Language": "ro-RO,ro;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
            ),
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }
    )

    await page.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });

        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5]
        });

        Object.defineProperty(navigator, 'languages', {
            get: () => ['ro-RO', 'ro', 'en-US', 'en']
        });
    """)


def get_browser_launch_options() -> dict[str, Any]:
    """
    Get browser launch options

    Returns:
        Dict of launch options
    """
    options: dict[str, Any] = {
        "headless": settings.scraping_headless,
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    }

    # Note: PLAYWRIGHT_BROWSERS_PATH env var is used by Playwright to find browsers.
    # Do NOT set executable_path here as it would override the env var behavior.

    return options

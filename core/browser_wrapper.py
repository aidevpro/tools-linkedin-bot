"""
Browser Wrapper - Unified interface for browser automation.

Handles Chrome 143+ compatibility by using nodriver when undetected_chromedriver fails.
Falls back gracefully and provides same interface.
"""
import asyncio
import time
from pathlib import Path
from typing import Optional, List, Any
from dataclasses import dataclass


@dataclass
class BrowserConfig:
    """Browser configuration."""
    headless: bool = False
    user_data_dir: Optional[Path] = None


class NodriverElementWrapper:
    """Wrapper for nodriver elements to provide synchronous selenium-like interface."""

    def __init__(self, element, run_func):
        self._element = element
        self._run = run_func

    def click(self):
        """Click the element synchronously."""
        async def _click():
            await self._element.click()
        return self._run(_click())

    def send_keys(self, text: str):
        """Send keys to element synchronously."""
        async def _send_keys():
            await self._element.send_keys(text)
        return self._run(_send_keys())

    def clear(self):
        """Clear the element."""
        async def _clear():
            await self._element.clear()
        return self._run(_clear())

    @property
    def text(self) -> str:
        """Get element text."""
        async def _get_text():
            return await self._element.get_text() if hasattr(self._element, 'get_text') else self._element.text
        try:
            return self._run(_get_text())
        except Exception:
            # Fallback for text property
            try:
                return self._element.text or ""
            except Exception:
                return ""

    def get_attribute(self, name: str) -> Optional[str]:
        """Get element attribute."""
        async def _get_attr():
            return await self._element.get_attribute(name) if hasattr(self._element, 'get_attribute') else None
        try:
            return self._run(_get_attr())
        except Exception:
            return None

    @property
    def tag_name(self) -> str:
        """Get element tag name."""
        try:
            return self._element.tag_name or ""
        except Exception:
            return ""

    def is_displayed(self) -> bool:
        """Check if element is displayed."""
        return True  # nodriver elements are typically displayed if found

    def is_enabled(self) -> bool:
        """Check if element is enabled."""
        return True  # nodriver elements are typically enabled if found


class NodriverWrapper:
    """Wrapper around nodriver to provide selenium-like interface."""

    def __init__(self, config: BrowserConfig = None):
        self.config = config or BrowserConfig()
        self.browser = None
        self.page = None
        self._loop = None

    def _get_loop(self):
        """Get or create event loop."""
        try:
            return asyncio.get_running_loop()
        except RuntimeError:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self._loop)
            return self._loop

    def _run(self, coro):
        """Run async coroutine synchronously."""
        loop = self._get_loop()
        return loop.run_until_complete(coro)

    def start(self):
        """Start the browser."""
        import nodriver as nd

        async def _start():
            browser_args = []
            if self.config.headless:
                browser_args.append("--headless=new")

            self.browser = await nd.start(
                browser_args=browser_args,
                user_data_dir=str(self.config.user_data_dir) if self.config.user_data_dir else None
            )
            self.page = await self.browser.get("about:blank")
            return self.browser

        return self._run(_start())

    def get(self, url: str):
        """Navigate to URL."""
        async def _get():
            self.page = await self.browser.get(url)
            return self.page

        return self._run(_get())

    @property
    def current_url(self) -> str:
        """Get current page URL."""
        if self.page:
            return self.page.url
        return ""

    @property
    def page_source(self) -> str:
        """Get page HTML source."""
        async def _get_source():
            if self.page:
                return await self.page.get_content()
            return ""
        try:
            return self._run(_get_source())
        except Exception:
            return ""

    def find_element(self, by: str, value: str):
        """Find single element using CSS selector or other method.

        Returns a wrapped element with synchronous click/send_keys methods.
        """
        async def _find():
            # nodriver uses select() for CSS selectors, find() for text
            by_str = str(by).lower()
            if "css" in by_str or by_str == "css selector":
                return await self.page.select(value)
            else:
                # Default to text search
                return await self.page.find(value)
        try:
            element = self._run(_find())
            if element:
                return NodriverElementWrapper(element, self._run)
            return None
        except Exception:
            return None

    def find_elements(self, by: str, value: str) -> List[Any]:
        """Find multiple elements using CSS selector or other method.

        Returns wrapped elements with synchronous click/send_keys methods.
        """
        async def _find_all():
            # nodriver uses select_all() for CSS selectors, find_all() for text
            by_str = str(by).lower()
            if "css" in by_str or by_str == "css selector":
                return await self.page.select_all(value, timeout=5)
            else:
                # Default to text search
                return await self.page.find_all(value)
        try:
            result = self._run(_find_all())
            if result:
                return [NodriverElementWrapper(el, self._run) for el in result]
            return []
        except Exception:
            return []

    def execute_script(self, script: str, *args):
        """Execute JavaScript."""
        async def _exec():
            return await self.page.evaluate(script)
        return self._run(_exec())

    def save_screenshot(self, path: str):
        """Save screenshot."""
        async def _screenshot():
            return await self.page.save_screenshot(path)
        return self._run(_screenshot())

    def get_cookies(self) -> List[dict]:
        """Get all cookies."""
        async def _cookies():
            return await self.browser.cookies.get_all()
        return self._run(_cookies())

    def add_cookie(self, cookie: dict):
        """Add a cookie."""
        async def _add():
            await self.browser.cookies.set(**cookie)
        return self._run(_add())

    def delete_all_cookies(self):
        """Delete all cookies."""
        async def _delete():
            await self.browser.cookies.clear()
        return self._run(_delete())

    def set_window_size(self, width: int, height: int):
        """Set window size."""
        async def _resize():
            if self.page and self.page.target:
                await self.page.set_window_size(width, height)
        try:
            return self._run(_resize())
        except Exception:
            pass  # Nodriver may not support this in all contexts

    def quit(self):
        """Close the browser."""
        async def _quit():
            if self.browser:
                await self.browser.stop()

        try:
            self._run(_quit())
        except Exception:
            pass

        if self._loop:
            try:
                self._loop.close()
            except Exception:
                pass


def create_browser(headless: bool = False, user_data_dir: Path = None):
    """
    Create a browser instance.

    Tries undetected_chromedriver first, falls back to nodriver for Chrome 143+.

    Args:
        headless: Run in headless mode
        user_data_dir: User data directory for session persistence

    Returns:
        Browser instance (either undetected_chromedriver.Chrome or NodriverWrapper)
    """
    # Try undetected_chromedriver first
    try:
        import undetected_chromedriver as uc

        options = uc.ChromeOptions()
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--disable-extensions")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-gpu")

        if headless:
            options.add_argument("--headless=new")

        driver = uc.Chrome(options=options, use_subprocess=True)

        # Test if it actually works
        driver.get("about:blank")
        time.sleep(1)
        _ = driver.current_url

        print("[+] Using undetected_chromedriver")
        return driver

    except Exception as e:
        print(f"[!] undetected_chromedriver failed: {e}")
        print("[*] Falling back to nodriver...")

    # Fall back to nodriver
    try:
        config = BrowserConfig(
            headless=headless,
            user_data_dir=user_data_dir
        )
        wrapper = NodriverWrapper(config)
        wrapper.start()
        print("[+] Using nodriver")
        return wrapper

    except Exception as e:
        print(f"[!] nodriver also failed: {e}")
        raise RuntimeError(f"No compatible browser driver available: {e}")


# Test
if __name__ == "__main__":
    print("[*] Testing browser wrapper...")
    browser = create_browser(headless=True)
    browser.get("https://google.com")
    print(f"[+] URL: {browser.current_url}")
    browser.quit()
    print("[+] Done")

"""
LinkedIn Bot Base - Driver setup and core utilities

Matches X bot approach:
- Uses undetected_chromedriver for stealth
- Cookie pickle file for session persistence (not Chrome profile)
- Fresh browser instance each time
- Stale process cleanup
"""

import sys
import subprocess
import threading
import pickle
from pathlib import Path
from datetime import datetime
from typing import Optional

import undetected_chromedriver as uc

from .config import Config, get_account, get_session_dir, get_debug_dir
from .human_behavior import get_random_viewport_size


def kill_stale_drivers(verbose: bool = False):
    """
    Kill stale chromedriver processes.

    CRITICAL for preventing "Failed to start Chrome" errors when
    previous sessions didn't clean up properly.
    """
    killed = []

    if sys.platform == 'win32':
        for proc in ['chromedriver.exe', 'undetected_chromedriver.exe']:
            try:
                result = subprocess.run(
                    ['taskkill', '/F', '/IM', proc],
                    capture_output=True,
                    timeout=5,
                    text=True
                )
                if result.returncode == 0:
                    killed.append(proc)
            except subprocess.TimeoutExpired:
                if verbose:
                    print(f"[!] Timeout killing {proc}")
            except Exception as e:
                if verbose:
                    print(f"[!] Error killing {proc}: {e}")
    else:
        for proc in ['chromedriver', 'undetected']:
            try:
                result = subprocess.run(
                    ['pkill', '-f', proc],
                    capture_output=True,
                    timeout=5
                )
                if result.returncode == 0:
                    killed.append(proc)
            except Exception:
                pass

    if killed and verbose:
        print(f"[*] Killed stale processes: {', '.join(killed)}")

    return killed


def quit_driver_with_timeout(driver, timeout: int = 10) -> bool:
    """
    Quit driver with timeout protection to prevent hanging.

    Returns True if quit succeeded, False if timed out/failed.
    """
    if not driver:
        return True

    result = {'success': False}

    def _quit():
        try:
            driver.quit()
            result['success'] = True
        except Exception as e:
            result['error'] = str(e)

    thread = threading.Thread(target=_quit)
    thread.daemon = True
    thread.start()
    thread.join(timeout=timeout)

    if thread.is_alive():
        print(f"[!] driver.quit() timed out after {timeout}s - process may be zombie")
        return False

    return result['success']


class LinkedInBase:
    """Base class for LinkedIn bot with driver management.

    Uses cookie pickle approach like X bot:
    - Fresh browser instance each run
    - Cookie injection for session persistence
    - No Chrome profile locking issues
    """

    def __init__(
        self,
        headless: bool = False,
        account_name: str = None,
        driver: Optional[uc.Chrome] = None,
        debug_port: Optional[int] = None
    ):
        # Browser session sharing support
        self.debug_port = debug_port

        if driver is not None:
            self.driver = driver
            self._owns_driver = False
        else:
            self.driver = None
            self._owns_driver = True

        self.headless = headless if headless is not None else Config.HEADLESS

        # Multi-account support
        self.account_name = account_name or "main"
        self.account = get_account(self.account_name)

        # Per-account session path (external data location)
        self.session_dir = get_session_dir(self.account_name)
        self.session_dir.mkdir(parents=True, exist_ok=True)

        # Debug screenshots go to external folder
        self.debug_path = get_debug_dir(self.account_name)

        # Cookie file for session persistence
        self.cookies_file = self.session_dir / "cookies.pkl"

    def _get_chrome_options(self, for_debug_attach: bool = False):
        """Create fresh ChromeOptions."""
        options = uc.ChromeOptions()
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-popup-blocking")
        options.add_argument("--disable-infobars")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--no-sandbox")
        options.add_argument("--lang=en-US,en")
        options.add_argument("--disable-gpu")

        if not for_debug_attach:
            if self.debug_port:
                options.add_argument(f"--remote-debugging-port={self.debug_port}")
            else:
                options.add_argument("--remote-debugging-port=0")

        options.add_argument("--no-first-run")
        options.add_argument("--no-default-browser-check")

        if self.headless:
            options.add_argument("--headless=new")

        return options

    def setup_driver(self, max_retries=5):
        """Initialize browser driver with Chrome 143+ compatibility.

        Uses browser_wrapper which falls back to nodriver when
        undetected_chromedriver fails with newer Chrome versions.
        """
        import time
        import os
        from .browser_wrapper import create_browser

        # Check for debug port env var
        env_debug_port = os.environ.get('LINKEDIN_DEBUG_PORT')
        attach_port = None

        if env_debug_port:
            attach_port = int(env_debug_port)
            print(f"[*] Found LINKEDIN_DEBUG_PORT={attach_port}, will attach to existing browser")
        elif self.debug_port and self.driver is None:
            attach_port = self.debug_port
            print(f"[*] Using debug_port={attach_port} from __init__")

        # Connect to existing browser if debug port specified
        if attach_port:
            print(f"[*] Connecting to existing Chrome on port {attach_port}...")
            try:
                options = self._get_chrome_options(for_debug_attach=True)
                options.debugger_address = f"127.0.0.1:{attach_port}"

                self.driver = uc.Chrome(options=options)
                self._owns_driver = False
                self.debug_port = attach_port

                if self.is_browser_alive():
                    print(f"[+] Connected to existing Chrome on port {attach_port}")
                    return self.driver
                else:
                    raise Exception("Browser not responding")
            except Exception as e:
                print(f"[!] Failed to connect to Chrome on port {attach_port}: {e}")
                raise RuntimeError(f"Failed to connect to existing Chrome: {e}")

        # Normal flow: create new browser using wrapper (handles Chrome 143+ compatibility)
        print("[*] Setting up browser driver...")
        try:
            self.driver = create_browser(
                headless=self.headless,
                user_data_dir=None  # Using cookies.pkl approach instead of profile
            )
            self._owns_driver = True

            # Set random viewport size
            width, height = get_random_viewport_size()
            try:
                self.driver.set_window_size(width, height)
            except Exception:
                pass  # Some drivers don't support this

            # Additional stealth via JavaScript (only works with undetected_chromedriver)
            try:
                self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                    "source": """
                        Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                        Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                        Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                        window.chrome = {runtime: {}};
                    """
                })
            except Exception:
                pass  # nodriver doesn't support CDP commands directly

            print(f"[+] Browser ready")
            return self.driver

        except Exception as e:
            print(f"[!] Failed to start browser: {e}")
            raise RuntimeError(f"Failed to start browser: {e}")

    def ensure_driver(self):
        """Ensure driver is initialized."""
        if not self.driver:
            self.setup_driver()

    def save_cookies(self) -> None:
        """Save session cookies for later use."""
        if self.driver and Config.SAVE_SESSION:
            try:
                cookies = self.driver.get_cookies()
                with open(self.cookies_file, 'wb') as f:
                    pickle.dump(cookies, f)
                print(f"[+] Cookies saved to {self.cookies_file}")
            except Exception as e:
                print(f"[!] Could not save cookies: {e}")

    def load_cookies(self) -> bool:
        """Load previously saved cookies."""
        if not self.cookies_file.exists():
            return False

        try:
            with open(self.cookies_file, 'rb') as f:
                cookies = pickle.load(f)

            # Must be on LinkedIn domain to set cookies
            self.driver.get(Config.BASE_URL)
            import time
            time.sleep(2)

            for cookie in cookies:
                try:
                    self.driver.add_cookie(cookie)
                except Exception:
                    continue

            print(f"[+] Loaded {len(cookies)} cookies from previous session")
            return True
        except Exception as e:
            print(f"[!] Failed to load cookies: {e}")
            return False

    def take_screenshot(self, name: str = "screenshot") -> Path:
        """Take a screenshot for debugging."""
        if not self.driver:
            raise RuntimeError("Driver not initialized")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        screenshot_path = self.debug_path / f"{name}_{timestamp}.png"

        self.driver.save_screenshot(str(screenshot_path))
        print(f"[DEBUG] Screenshot: {screenshot_path}")
        return screenshot_path

    def is_browser_alive(self) -> bool:
        """Check if the browser is still alive and responsive."""
        if not self.driver:
            return False
        try:
            _ = self.driver.current_url
            return True
        except Exception:
            return False

    def cleanup(self) -> None:
        """Close browser and cleanup with timeout protection."""
        if not self.driver:
            return

        # Don't close shared drivers
        if not self._owns_driver:
            print("[*] Shared browser session - not closing")
            return

        if self.driver:
            success = quit_driver_with_timeout(self.driver, timeout=10)

            if success:
                print("[*] Browser closed")
            else:
                print("[!] Browser close timed out, forcing cleanup...")
                kill_stale_drivers(verbose=True)

            self.driver = None
            kill_stale_drivers()

    def __enter__(self):
        """Context manager entry."""
        self.setup_driver()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit with cleanup."""
        self.cleanup()
        return False

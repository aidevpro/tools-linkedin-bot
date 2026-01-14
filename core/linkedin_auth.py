"""
LinkedIn Bot Authentication - Login, session management, lockout detection.

Matches X bot approach:
- Cookie pickle file for session persistence
- Fresh browser instance each time
- Login flow with human-like behavior
- Email/phone verification detection
- Account restriction detection
"""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from .linkedin_base import LinkedInBase
from .config import Config, get_account
from .human_behavior import random_delay, human_type


def wait_for_element(driver, selector: str, timeout: int = 10, by_id: bool = False):
    """
    Wait for an element to appear.

    Works with both Selenium WebDriver and NodriverWrapper.

    Args:
        driver: Browser driver instance
        selector: CSS selector or element ID
        timeout: Max seconds to wait
        by_id: If True, treats selector as element ID

    Returns:
        Element if found, None otherwise
    """
    start = time.time()
    while time.time() - start < timeout:
        try:
            if by_id:
                element = driver.find_element("css selector", f"#{selector}")
            else:
                element = driver.find_element("css selector", selector)
            if element:
                return element
        except Exception:
            pass
        time.sleep(0.5)
    return None


class LinkedInAuth(LinkedInBase):
    """Authentication handling for LinkedIn bot."""

    def __init__(
        self,
        headless: bool = False,
        account_name: str = None,
        driver = None,  # Can be undetected_chromedriver.Chrome or NodriverWrapper
        debug_port: Optional[int] = None
    ):
        super().__init__(headless, account_name, driver, debug_port)
        self.logged_in = False
        self._needs_verification = False
        self._credentials = get_account(self.account_name)
        self.lockout_file = self.session_dir / "account_locked.json"

    def _check_account_lockout(self) -> bool:
        """Check if account is locked out due to previous issues."""
        if self.lockout_file.exists():
            try:
                with open(self.lockout_file, 'r') as f:
                    lockout = json.load(f)
                print("\n" + "!" * 60)
                print("!!! ACCOUNT LOCKED OUT - HUMAN INTERVENTION REQUIRED !!!")
                print("!" * 60)
                print(f"[!] Reason: {lockout.get('reason', 'Unknown')}")
                print(f"[!] Since: {lockout.get('timestamp', 'Unknown')}")
                print("[!] Delete lockout file after resolving:")
                print(f"    {self.lockout_file}")
                print("!" * 60 + "\n")
                return True
            except Exception as e:
                print(f"[!] Error reading lockout file: {e}")
        return False

    def login(self) -> bool:
        """
        Log into LinkedIn.

        Follows X bot approach:
        1. Check for lockout file first
        2. Try saved cookies
        3. Fall back to full login

        Returns:
            True if login successful
        """
        # Check if account is locked out first
        if self._check_account_lockout():
            return False

        self.ensure_driver()

        # Try to use existing session via cookies
        if Config.SAVE_SESSION and self.load_cookies():
            self.driver.get(Config.BASE_URL + "/feed/")
            random_delay(3, 5)

            if self._is_logged_in():
                print("[+] Session is valid - logged in via cookies!")
                self.logged_in = True
                return True
            print("[*] Saved session expired, logging in fresh...")

        # Full login flow
        return self._do_login()

    def _do_login(self) -> bool:
        """
        Perform the full login flow.

        Works with both Selenium WebDriver and NodriverWrapper.

        Returns:
            True if login successful
        """
        email = self._credentials.get("email")
        password = self._credentials.get("password")

        if not email or not password:
            raise ValueError("Email and password are required for login")

        # Go to login page
        self.driver.get(Config.BASE_URL + "/login")
        random_delay(2, 3)

        try:
            # Check for account lockout
            if self._check_lockout():
                return False

            # Find and fill email - use our custom wait function
            email_field = wait_for_element(self.driver, "username", timeout=10, by_id=True)
            if not email_field:
                print("[!] Could not find email field")
                self.take_screenshot("login_no_email_field")
                return False
            human_type(self.driver, email_field, email)
            random_delay(0.5, 1)

            # Find and fill password
            password_field = wait_for_element(self.driver, "password", timeout=5, by_id=True)
            if not password_field:
                print("[!] Could not find password field")
                self.take_screenshot("login_no_password_field")
                return False
            human_type(self.driver, password_field, password)
            random_delay(0.5, 1)

            # Click sign in
            sign_in_btn = wait_for_element(self.driver, "button[type='submit']", timeout=5)
            if not sign_in_btn:
                print("[!] Could not find sign in button")
                self.take_screenshot("login_no_submit_btn")
                return False
            sign_in_btn.click()
            random_delay(3, 5)

            # Check for verification challenges
            if self._check_verification_required():
                self.take_screenshot("verification_required")
                # Return special value so CLI can handle it
                self._needs_verification = True
                return False

            # Check for lockout after login attempt
            if self._check_lockout():
                return False

            # Verify login success
            if self._is_logged_in():
                self.logged_in = True
                self.save_cookies()
                return True

            return False

        except Exception as e:
            print(f"[!] Login error: {e}")
            self.take_screenshot("login_error")
            raise

    def _is_logged_in(self) -> bool:
        """
        Check if currently logged in.

        Works with both Selenium WebDriver and NodriverWrapper.

        Returns:
            True if logged in
        """
        time.sleep(2)  # Give page time to load/redirect

        current_url = self.driver.current_url

        # Primary check: URL indicates logged in state
        if '/feed' in current_url or '/mynetwork' in current_url or '/messaging' in current_url:
            return True

        # Check if we're on a profile page (not login page)
        if '/in/' in current_url and '/login' not in current_url:
            return True

        # Check if redirected away from login page
        if '/login' not in current_url and '/checkpoint' not in current_url:
            # Try to find any logged-in indicator
            try:
                element = self.driver.find_element("css selector", "input[placeholder='Search']")
                if element:
                    return True
            except Exception:
                pass

        return False

    def _check_lockout(self) -> bool:
        """
        Check if account is locked/restricted.

        Creates a lockout file if detected.

        Returns:
            True if account is locked
        """
        # More specific indicators to avoid false positives from footer/policy text
        lockout_indicators = [
            "unusual activity detected",
            "we noticed unusual activity",
            "your account has been restricted",
            "account is temporarily restricted",
            "account has been suspended",
            "security verification required",
            "we've restricted your account",
            "complete a security check",
            "let's do a quick security check"
        ]

        page_source = self.driver.page_source.lower()

        for indicator in lockout_indicators:
            if indicator in page_source:
                self._create_lockout_file(indicator)
                self.take_screenshot("account_locked")
                return True

        return False

    def _check_verification_required(self) -> bool:
        """
        Check if email/phone verification is required.

        Returns:
            True if verification is needed
        """
        verification_indicators = [
            "enter the code",
            "verification code",
            "confirm your email",
            "verify your phone"
        ]

        page_source = self.driver.page_source.lower()

        for indicator in verification_indicators:
            if indicator in page_source:
                return True

        return False

    def _create_lockout_file(self, reason: str) -> None:
        """Create a lockout marker file."""
        lockout_file = self.session_dir / "account_locked.json"
        lockout_data = {
            "account": self.account_name,
            "reason": reason,
            "timestamp": datetime.now().isoformat()
        }

        with open(lockout_file, "w") as f:
            json.dump(lockout_data, f, indent=2)

    def is_locked_out(self) -> bool:
        """Check if there's a lockout marker file."""
        lockout_file = self.session_dir / "account_locked.json"
        return lockout_file.exists()

    def clear_lockout(self) -> None:
        """Remove the lockout marker file."""
        lockout_file = self.session_dir / "account_locked.json"
        if lockout_file.exists():
            lockout_file.unlink()

    def submit_verification_code(self, code: str) -> bool:
        """
        Submit a verification code.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            code: The verification code from email/SMS

        Returns:
            True if verification successful
        """
        if not self.driver:
            return False

        try:
            # Find the code input field - try multiple selectors
            code_input = None
            for selector in [
                "input[name='pin']",
                "input#input__email_verification_pin",
                "input[placeholder*='code']"
            ]:
                code_input = wait_for_element(self.driver, selector, timeout=3)
                if code_input:
                    break

            if not code_input:
                print("[!] Could not find verification code input")
                self.take_screenshot("verification_no_input")
                return False

            human_type(self.driver, code_input, code)
            random_delay(0.5, 1)

            # Click submit - try multiple selectors
            submit_btn = None
            for selector in [
                "button[type='submit']",
                "button#email-pin-submit-button"
            ]:
                submit_btn = wait_for_element(self.driver, selector, timeout=3)
                if submit_btn:
                    break

            if not submit_btn:
                print("[!] Could not find submit button")
                self.take_screenshot("verification_no_button")
                return False

            submit_btn.click()
            random_delay(3, 5)

            # Check if we're now logged in
            if self._is_logged_in():
                self.logged_in = True
                self._needs_verification = False
                self.save_cookies()
                return True

            return False

        except Exception as e:
            print(f"[!] Verification error: {e}")
            self.take_screenshot("verification_failed")
            return False

    def needs_verification(self) -> bool:
        """Check if verification is needed."""
        return self._needs_verification

    def logout(self) -> None:
        """Log out of LinkedIn."""
        if not self.driver or not self.logged_in:
            return

        try:
            # Navigate to logout
            self.driver.get(Config.BASE_URL + "/m/logout/")
            random_delay(1, 2)
            self.logged_in = False
        except Exception:
            pass

"""
LinkedIn Bot Engager - Like, follow, connect, and engagement actions.

Handles:
- Liking posts
- Following users
- Sending connection requests
- Accepting connection requests
"""

import time
from typing import Optional

from .linkedin_publisher import LinkedInPublisher
from .config import Config
from .human_behavior import random_delay, human_type


def wait_for_clickable(driver, selector: str, timeout: int = 10):
    """
    Wait for an element to be clickable.

    Works with both Selenium and NodriverWrapper.

    Args:
        driver: Browser driver
        selector: CSS selector
        timeout: Max wait time

    Returns:
        Element if found, None otherwise
    """
    start = time.time()
    while time.time() - start < timeout:
        try:
            element = driver.find_element("css selector", selector)
            if element:
                return element
        except Exception:
            pass
        time.sleep(0.5)
    return None


class LinkedInEngager(LinkedInPublisher):
    """Engagement actions for LinkedIn bot."""

    def like_post(self, post_url: str) -> bool:
        """
        Like a LinkedIn post.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            post_url: URL of the post to like

        Returns:
            True if like was successful
        """
        if not self.logged_in:
            return False

        try:
            self.driver.get(post_url)
            random_delay(2, 3)

            # Find like button - try multiple selectors
            like_btn = None
            for selector in [
                "[data-test-id='social-actions__react-button']",
                "button.react-button",
                "[aria-label*='Like']"
            ]:
                like_btn = wait_for_clickable(self.driver, selector, timeout=3)
                if like_btn:
                    break

            if not like_btn:
                print("[!] Could not find like button")
                return False

            # Check if already liked
            try:
                class_attr = like_btn.get_attribute("class") or ""
                if "active" in class_attr.lower():
                    return True  # Already liked
            except Exception:
                pass

            like_btn.click()
            random_delay(1, 2)

            return True

        except Exception as e:
            print(f"[!] Like error: {e}")
            self.take_screenshot("like_error")
            return False

    def follow_user(self, profile_url: str) -> bool:
        """
        Follow a LinkedIn user.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            profile_url: URL of the profile to follow

        Returns:
            True if follow was successful
        """
        if not self.logged_in:
            return False

        try:
            self.driver.get(profile_url)
            random_delay(2, 3)

            # Find follow button
            follow_btn = None
            for selector in ["[aria-label*='Follow']", "button.follow"]:
                follow_btn = wait_for_clickable(self.driver, selector, timeout=3)
                if follow_btn:
                    break

            if not follow_btn:
                return False  # Might already be following

            follow_btn.click()
            random_delay(1, 2)

            return True

        except Exception:
            return False

    def send_connection_request(
        self,
        profile_url: str,
        note: Optional[str] = None
    ) -> bool:
        """
        Send a connection request to a LinkedIn user.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            profile_url: URL of the profile
            note: Optional personalized message

        Returns:
            True if request was sent
        """
        if not self.logged_in:
            return False

        try:
            self.driver.get(profile_url)
            random_delay(2, 3)

            # Find connect button
            connect_btn = None
            for selector in ["[aria-label*='Connect']", "button.pvs-profile-actions__action"]:
                connect_btn = wait_for_clickable(self.driver, selector, timeout=3)
                if connect_btn:
                    break

            if not connect_btn:
                print("[!] Could not find connect button")
                return False

            connect_btn.click()
            random_delay(1, 2)

            # Add note if provided
            if note:
                try:
                    add_note_btn = None
                    for selector in ["[aria-label*='Add a note']", "button.artdeco-button--secondary"]:
                        add_note_btn = wait_for_clickable(self.driver, selector, timeout=3)
                        if add_note_btn:
                            break

                    if add_note_btn:
                        add_note_btn.click()
                        random_delay(0.5, 1)

                        note_input = None
                        for selector in ["textarea#custom-message", "textarea.connect-button-send-invite__custom-message"]:
                            note_input = wait_for_clickable(self.driver, selector, timeout=3)
                            if note_input:
                                break

                        if note_input:
                            human_type(self.driver, note_input, note)
                            random_delay(0.5, 1)
                except Exception:
                    pass  # Note option not available

            # Send request
            send_btn = None
            for selector in ["[aria-label*='Send']", "button.artdeco-button--primary"]:
                send_btn = wait_for_clickable(self.driver, selector, timeout=3)
                if send_btn:
                    break

            if send_btn:
                send_btn.click()
                random_delay(1, 2)
                return True

            return False

        except Exception as e:
            print(f"[!] Connection request error: {e}")
            self.take_screenshot("connection_error")
            return False

    def accept_pending_connections(self, limit: int = 10) -> int:
        """
        Accept pending connection requests.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            limit: Maximum number to accept

        Returns:
            Number of connections accepted
        """
        if not self.logged_in:
            return 0

        try:
            # Go to invitations page
            self.driver.get(Config.BASE_URL + "/mynetwork/invitation-manager/")
            random_delay(2, 3)

            accepted = 0

            while accepted < limit:
                try:
                    # Find accept buttons
                    accept_btns = self.driver.find_elements(
                        "css selector",
                        "[aria-label*='Accept'], button.invitation-card__action-btn--accept"
                    )

                    if not accept_btns:
                        break

                    btn = accept_btns[0]
                    btn.click()
                    random_delay(1, 2)
                    accepted += 1

                except (IndexError, Exception):
                    break

            return accepted

        except Exception:
            return 0

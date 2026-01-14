"""
LinkedIn Bot Publisher - Create posts, articles, and comments.
ROBUST VERSION: 8 retries, comprehensive verification, media upload.

Handles:
- Text posts
- Image/media/video posts
- Article publishing (TODO)
- Comments on posts
"""

import time
from pathlib import Path
from typing import Optional

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException

from .linkedin_auth import LinkedInAuth
from .config import Config
from .human_behavior import random_delay, human_type, human_click


class LinkedInPublisher(LinkedInAuth):
    """Post publishing functionality for LinkedIn bot - ROBUST VERSION."""

    def create_post(self, text: str, media_path: Optional[str] = None, retry_count: int = 3) -> Optional[str]:
        """
        Create a new LinkedIn post with optional media.

        Args:
            text: Post content
            media_path: Optional path to image/video file
            retry_count: Number of retry attempts

        Returns:
            Post URL if successful, None otherwise
        """
        if not self.logged_in:
            print("[!] Not logged in. Please login first.")
            return None

        print(f"\n{'='*60}")
        print(f"[*] POSTING TO LINKEDIN: {text[:50]}...")
        print(f"{'='*60}")

        # Handle media upload first if provided
        if media_path:
            media_file = Path(media_path)
            if media_file.exists():
                print(f"[*] Media upload requested: {media_path}")
                # Open composer first
                if not self._open_post_composer():
                    return None

                if not self._upload_media(media_path):
                    print("[!] Media upload failed - aborting")
                    return None
                print("[+] Media upload confirmed complete")

                # Now type text (composer already open)
                return self._complete_post_with_text(text)

        # No media - standard post flow
        for attempt in range(retry_count):
            try:
                result = self._do_create_post(text)
                if result:
                    return result
                random_delay(2, 4)
            except Exception as e:
                print(f"[!] Attempt {attempt + 1} failed: {e}")
                if attempt == retry_count - 1:
                    self.take_screenshot("post_error")
                    raise
                random_delay(2, 4)

        return None

    def _open_post_composer(self) -> bool:
        """Open the post composer modal."""
        try:
            # Go to feed
            self.driver.get(Config.BASE_URL + "/feed/")
            random_delay(2, 3)

            # Click "Start a post" button
            start_post_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((
                    By.CSS_SELECTOR,
                    "[data-test-id='share-box-feed-entry__top-bar'], "
                    ".share-box-feed-entry__top-bar, "
                    "button.artdeco-button--muted, "
                    ".share-box-feed-entry__trigger"
                ))
            )
            human_click(self.driver, start_post_btn)
            random_delay(1, 2)

            # Wait for modal
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((
                    By.CSS_SELECTOR,
                    ".share-creation-state__text-editor, .ql-editor, "
                    "[data-test-id='share-creation-text']"
                ))
            )
            return True
        except Exception as e:
            print(f"[!] Failed to open composer: {e}")
            self.take_screenshot("composer_error")
            return False

    def _upload_media(self, media_path: str) -> bool:
        """
        Upload media file. Returns True on success.
        ROBUST: Waits for Post button to be ENABLED (not just preview visible)
        """
        print(f"\n{'='*40}")
        print(f"[*] UPLOADING MEDIA: {Path(media_path).name}")
        print(f"{'='*40}")
        self.take_screenshot("upload_01_before")

        try:
            # Find file input - LinkedIn uses hidden file inputs
            file_input = self.driver.find_element(
                By.CSS_SELECTOR,
                'input[type="file"], '
                '[data-test-id="image-file-input"], '
                '.share-creation-state__file-input'
            )

            abs_path = str(Path(media_path).absolute())
            print(f"    [*] Sending file path: {abs_path}")
            file_input.send_keys(abs_path)

            print("[*] File selected, waiting for upload to complete...")
            self.take_screenshot("upload_02_file_selected")

            # Wait for upload completion
            return self._wait_for_upload_complete()

        except Exception as e:
            print(f"[!] Media upload failed: {e}")
            import traceback
            traceback.print_exc()
            self.take_screenshot("upload_error")
            return False

    def _wait_for_upload_complete(self, max_wait: int = 180) -> bool:
        """
        Wait for media upload to complete.
        ONLY trusts Post button enabled state.
        """
        print("[*] Waiting 10s for initial processing...")
        time.sleep(10)

        start_time = time.time()
        last_log = 0
        button_enabled_count = 0

        while time.time() - start_time < max_wait:
            elapsed = int(time.time() - start_time)

            # Log every 10 seconds
            if elapsed >= last_log + 10:
                last_log = elapsed
                self.take_screenshot(f"upload_progress_{elapsed}s")
                print(f"\n[*] Upload progress: {elapsed}s elapsed...")
                self._log_upload_state()

            # Check if Post button is enabled
            if self._check_post_button_enabled():
                button_enabled_count += 1
                print(f"    [+] Post button enabled! (check {button_enabled_count}/3)")

                if button_enabled_count >= 3:
                    print(f"[+] Upload COMPLETE! Button enabled 3x (took {elapsed}s)")
                    self.take_screenshot("upload_complete")
                    return True
            else:
                button_enabled_count = 0

            time.sleep(2)

        print(f"[!] Upload timed out after {max_wait}s")
        self.take_screenshot("upload_timeout")
        return False

    def _log_upload_state(self):
        """Log current state during upload."""
        try:
            btn = self._find_post_button()
            if btn:
                aria = btn.get_attribute("aria-disabled")
                disabled = btn.get_attribute("disabled")
                print(f"    [DEBUG] Post button aria-disabled={aria}, disabled={disabled}")
            else:
                print(f"    [DEBUG] Post button not found")

            # Check for progress indicators
            progress_selectors = [
                '[role="progressbar"]',
                '.progress-bar',
                '.upload-progress',
            ]
            for sel in progress_selectors:
                try:
                    prog = self.driver.find_element(By.CSS_SELECTOR, sel)
                    if prog.is_displayed():
                        print(f"    [DEBUG] Progress indicator visible: {sel}")
                except Exception:
                    pass

        except Exception as e:
            print(f"    [DEBUG] State logging error: {e}")

    def _check_post_button_enabled(self) -> bool:
        """Check if Post button is enabled."""
        btn = self._find_post_button()
        if not btn:
            return False

        try:
            aria_disabled = btn.get_attribute("aria-disabled")
            disabled = btn.get_attribute("disabled")
            is_enabled = btn.is_enabled()

            # Button is ready when not disabled
            if aria_disabled in [None, "false", ""] and disabled is None:
                if is_enabled:
                    return True
        except Exception:
            pass
        return False

    def _find_post_button(self):
        """Find the Post button element."""
        selectors = [
            '[data-test-id="share-actions__primary-action"]',
            'button.share-actions__primary-action',
            '.share-box__post-button',
            'button[aria-label*="Post"]',
            'button:contains("Post")',
        ]

        for selector in selectors:
            try:
                btn = self.driver.find_element(By.CSS_SELECTOR, selector)
                if btn and btn.is_displayed():
                    return btn
            except Exception:
                continue
        return None

    def _complete_post_with_text(self, text: str) -> Optional[str]:
        """Complete a post after media is uploaded (composer already open)."""
        try:
            # Find text area (should already be in modal)
            text_area = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((
                    By.CSS_SELECTOR,
                    ".ql-editor, [data-test-id='share-creation-text'], "
                    ".share-creation-state__text-editor"
                ))
            )

            # Type the post content
            human_type(self.driver, text_area, text)
            random_delay(1, 2)

            # ROBUST POST BUTTON CLICK - 8 RETRIES
            print("\n" + "="*40)
            print("[*] ATTEMPTING TO SUBMIT POST...")
            print("="*40)

            post_result = self._click_post_with_retries(max_attempts=8, wait_between=2)

            if not post_result:
                print("[!] FAILED: Could not submit post after all attempts")
                self.take_screenshot("error_post_failed")
                return None

            print(f"\n{'='*60}")
            print(f"[+] SUCCESS! Post submitted")
            print(f"{'='*60}")

            return self._get_latest_post_url() or "posted"

        except Exception as e:
            print(f"[!] Error completing post: {e}")
            self.take_screenshot("post_error")
            return None

    def _do_create_post(self, text: str) -> Optional[str]:
        """
        Execute the post creation flow (text only).
        """
        if not self._open_post_composer():
            return None

        try:
            # Wait for modal and find text area
            text_area = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((
                    By.CSS_SELECTOR,
                    ".ql-editor, [data-test-id='share-creation-text']"
                ))
            )

            # Type the post content
            human_type(self.driver, text_area, text)
            random_delay(1, 2)

            # ROBUST POST BUTTON CLICK - 8 RETRIES
            print("\n" + "="*40)
            print("[*] ATTEMPTING TO SUBMIT POST...")
            print("="*40)

            post_result = self._click_post_with_retries(max_attempts=8, wait_between=2)

            if not post_result:
                print("[!] FAILED: Could not submit post after all attempts")
                self.take_screenshot("error_post_failed")
                return None

            # Check for success
            if self._check_post_success():
                print(f"\n{'='*60}")
                print(f"[+] SUCCESS! Post confirmed")
                print(f"{'='*60}")
                return self._get_latest_post_url() or "posted"

            return None

        except TimeoutException:
            self.take_screenshot("post_timeout")
            return None

    def _click_post_with_retries(self, max_attempts: int = 8, wait_between: int = 2) -> bool:
        """
        Try clicking the Post button up to max_attempts times.
        Returns True on success, False otherwise.
        """
        print(f"[*] Will try up to {max_attempts} times with {wait_between}s waits")

        for attempt in range(1, max_attempts + 1):
            print(f"\n--- Attempt {attempt}/{max_attempts} ---")
            self.take_screenshot(f"attempt_{attempt}_before")

            # Check for success indicators
            if self._check_post_success():
                print(f"[+] Post success detected! SUCCESS on attempt {attempt}")
                return True

            # Check for DUPLICATE ERROR
            if self._check_duplicate_error():
                print(f"[!] DUPLICATE CONTENT - LinkedIn rejected")
                self.take_screenshot("error_duplicate_content")
                return False

            # Find and click Post button
            post_button = self._find_post_button()
            if not post_button:
                print(f"    [!] Could not find post button")
                time.sleep(wait_between)
                continue

            # Log button state
            self._log_button_state(post_button, attempt)

            # Only click if button is enabled
            if not self._check_post_button_enabled():
                print(f"    [*] Button disabled, waiting...")
                time.sleep(wait_between)
                continue

            # Try multiple click methods
            click_success = self._try_click_methods(post_button)

            if click_success:
                print(f"    [*] Click executed, waiting {wait_between}s to verify...")
                time.sleep(wait_between)

                # Check for success
                if self._check_post_success():
                    print(f"[+] SUCCESS on attempt {attempt}!")
                    return True

                print(f"    [*] Post button clicked, checking again...")
            else:
                print(f"    [!] Click failed on attempt {attempt}")
                time.sleep(wait_between)

        print(f"\n[!] All {max_attempts} attempts exhausted")
        self.take_screenshot("error_all_attempts_failed")
        return False

    def _log_button_state(self, button, attempt: int):
        """Log comprehensive button state for debugging."""
        try:
            aria_disabled = button.get_attribute("aria-disabled")
            disabled = button.get_attribute("disabled")
            is_enabled = button.is_enabled()
            is_displayed = button.is_displayed()
            text = button.text

            print(f"    [DEBUG] Button state:")
            print(f"           aria-disabled: {aria_disabled}")
            print(f"           disabled: {disabled}")
            print(f"           is_enabled: {is_enabled}")
            print(f"           is_displayed: {is_displayed}")
            print(f"           text: '{text}'")

        except Exception as e:
            print(f"    [DEBUG] Could not get button state: {e}")

    def _try_click_methods(self, button) -> bool:
        """Try multiple methods to click the button."""
        methods = [
            ("human_click", lambda: human_click(self.driver, button)),
            ("direct_click", lambda: button.click()),
            ("ActionChains_click", lambda: ActionChains(self.driver).move_to_element(button).click().perform()),
            ("JS_click", lambda: self.driver.execute_script("arguments[0].click();", button)),
            ("Enter_key", lambda: button.send_keys(Keys.ENTER)),
        ]

        for method_name, method_func in methods:
            try:
                print(f"    [*] Trying {method_name}...")
                method_func()
                print(f"    [+] {method_name} executed")
                return True
            except Exception as e:
                print(f"    [!] {method_name} failed: {e}")
                continue

        return False

    def _check_post_success(self) -> bool:
        """Check if post was successful."""
        try:
            # Check for success indicators in page
            page_source = self.driver.page_source.lower()

            # Success messages
            success_indicators = [
                "post successful",
                "your post was shared",
                "post shared",
                "posted to feed",
            ]

            for indicator in success_indicators:
                if indicator in page_source:
                    print(f"    [DEBUG] Found success indicator: {indicator}")
                    return True

            # Check if composer closed (success)
            try:
                composer = self.driver.find_element(
                    By.CSS_SELECTOR,
                    ".share-creation-state, .share-box__post-area"
                )
                if not composer.is_displayed():
                    print(f"    [DEBUG] Composer closed - likely success")
                    return True
            except Exception:
                # Composer not found = probably closed = success
                pass

            # Check for toast notifications
            toasts = self.driver.find_elements(
                By.CSS_SELECTOR,
                '[role="alert"], .artdeco-toast, .toast-message'
            )
            for toast in toasts:
                if toast.is_displayed():
                    text = toast.text.lower()
                    if "success" in text or "posted" in text or "shared" in text:
                        print(f"    [DEBUG] Found toast: {toast.text}")
                        return True

            return False
        except Exception:
            return False

    def _check_duplicate_error(self) -> bool:
        """Check for duplicate content error."""
        try:
            page_source = self.driver.page_source.lower()

            duplicate_indicators = [
                "already shared",
                "duplicate",
                "you already posted",
                "same content",
            ]

            for indicator in duplicate_indicators:
                if indicator in page_source:
                    print(f"    [!] DUPLICATE ERROR detected: {indicator}")
                    return True

            return False
        except Exception:
            return False

    def _get_latest_post_url(self) -> Optional[str]:
        """
        Get the URL of the most recent post.
        """
        try:
            # Navigate to activity page
            self.driver.get(Config.BASE_URL + "/in/me/recent-activity/")
            random_delay(2, 3)

            # Find first post link
            post_link = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((
                    By.CSS_SELECTOR,
                    "[data-urn*='activity'] a, .feed-shared-update-v2 a, "
                    "a[href*='/posts/'], a[href*='/activity/']"
                ))
            )

            return post_link.get_attribute("href")
        except TimeoutException:
            return None

    def comment_on_post(self, post_url: str, comment_text: str) -> bool:
        """
        Add a comment to a LinkedIn post.
        """
        if not self.logged_in:
            return False

        try:
            self.driver.get(post_url)
            random_delay(2, 3)

            # Click comment button to open input
            comment_btn = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((
                    By.CSS_SELECTOR,
                    "[data-test-id='social-actions__comments'], "
                    "button.comment-button, "
                    "[aria-label*='Comment']"
                ))
            )
            human_click(self.driver, comment_btn)
            random_delay(1, 2)

            # Find comment input
            comment_input = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((
                    By.CSS_SELECTOR,
                    ".ql-editor, .comments-comment-box__form input, "
                    "[data-test-id='comment-text-input']"
                ))
            )

            human_type(self.driver, comment_input, comment_text)
            random_delay(0.5, 1)

            # Submit comment
            submit_btn = self.driver.find_element(
                By.CSS_SELECTOR,
                "[data-test-id='comments-comment-box__submit-button'], "
                "button.comments-comment-box__submit-button, "
                "[aria-label*='Post comment']"
            )
            human_click(self.driver, submit_btn)
            random_delay(2, 3)

            return True

        except TimeoutException:
            self.take_screenshot("comment_error")
            return False

    def batch_verify_posts(self, posted_items: list) -> dict:
        """
        Verify multiple posted items by visiting activity page ONCE.

        Args:
            posted_items: List of dicts with 'id', 'text', 'type' keys

        Returns:
            Dict mapping item_id -> post_url (or None if not found)
        """
        results = {}

        if not posted_items:
            return results

        print(f"\n{'='*60}")
        print(f"[*] BATCH VERIFICATION: {len(posted_items)} items")
        print(f"{'='*60}")

        # Navigate to activity page ONCE
        activity_url = Config.BASE_URL + "/in/me/recent-activity/"
        print(f"[*] Navigating to activity: {activity_url}")
        self.driver.get(activity_url)
        random_delay(5, 7)
        self.take_screenshot("batch_verify_activity")

        try:
            # Get all recent posts from activity
            posts = self.driver.find_elements(
                By.CSS_SELECTOR,
                '.feed-shared-update-v2, [data-urn*="activity"]'
            )
            print(f"[*] Found {len(posts)} posts on activity page")

            # Build list of post data (text + URL)
            post_data = []
            for post in posts[:15]:  # Check first 15 posts
                try:
                    post_text = post.text.lower()
                    # Get the post URL
                    links = post.find_elements(
                        By.CSS_SELECTOR,
                        'a[href*="/posts/"], a[href*="/activity/"]'
                    )
                    for link in links:
                        href = link.get_attribute("href")
                        if href and ("/posts/" in href or "/activity/" in href):
                            post_url = href.split("?")[0]
                            post_data.append({'text': post_text, 'url': post_url})
                            break
                except Exception:
                    continue

            print(f"[*] Extracted {len(post_data)} post URLs")

            # Match each posted item to a post
            for item in posted_items:
                item_id = item['id']
                item_text = item['text'][:30].lower()

                print(f"\n[*] Looking for: '{item_text}...'")

                found = False
                for pd in post_data:
                    if item_text in pd['text']:
                        results[item_id] = pd['url']
                        print(f"    [+] FOUND: {pd['url']}")
                        found = True
                        break

                if not found:
                    results[item_id] = None
                    print(f"    [!] NOT FOUND on activity page")

        except Exception as e:
            print(f"[!] Batch verification error: {e}")
            import traceback
            traceback.print_exc()
            for item in posted_items:
                if item['id'] not in results:
                    results[item['id']] = None

        # Summary
        found_count = sum(1 for v in results.values() if v)
        print(f"\n{'='*60}")
        print(f"[*] VERIFICATION COMPLETE: {found_count}/{len(posted_items)} found")
        print(f"{'='*60}")

        return results

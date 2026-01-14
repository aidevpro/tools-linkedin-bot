"""Debug LinkedIn search to see what elements exist."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from core.linkedin_bot import LinkedInBot
from core.config import Config
from urllib.parse import quote
import time

def debug_search():
    bot = LinkedInBot(headless=False)  # Not headless so we can see
    try:
        bot.setup_driver()
        bot.login()

        if not bot.logged_in:
            print("[!] Not logged in!")
            return

        keyword = "hiring salesforce developer"
        search_url = f"{Config.BASE_URL}/search/results/content/?keywords={quote(keyword)}"
        print(f"[*] Navigating to: {search_url}")

        bot.driver.get(search_url)
        time.sleep(5)  # Wait for page to load

        # Take screenshot
        bot.take_screenshot("search_results")

        # Try to get page source and check what elements exist
        page_source = bot.driver.page_source
        print(f"[*] Page source length: {len(page_source)}")

        # Check for various selectors
        selectors_to_try = [
            "[data-urn*='activity']",
            ".feed-shared-update-v2",
            ".search-content__result",
            ".search-results__list",
            ".reusable-search__result-container",
            ".entity-result",
            ".scaffold-finite-scroll__content",
            "article",
            "[data-chameleon-result-urn]",
        ]

        for selector in selectors_to_try:
            try:
                elements = bot.driver.find_elements("css selector", selector)
                count = len(elements) if elements else 0
                print(f"  {selector}: {count} elements")
            except Exception as e:
                print(f"  {selector}: ERROR - {e}")

        # Wait a bit more
        print("[*] Waiting 10 more seconds for dynamic content...")
        time.sleep(10)

        # Try again
        print("[*] Trying selectors again after wait:")
        for selector in selectors_to_try:
            try:
                elements = bot.driver.find_elements("css selector", selector)
                count = len(elements) if elements else 0
                print(f"  {selector}: {count} elements")
            except Exception as e:
                print(f"  {selector}: ERROR - {e}")

        # Take another screenshot
        bot.take_screenshot("search_results_after_wait")

        input("Press Enter to close browser...")

    finally:
        bot.cleanup()

if __name__ == "__main__":
    debug_search()

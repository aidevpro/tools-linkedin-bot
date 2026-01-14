"""Debug LinkedIn search to see what HTML is returned."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from core.linkedin_bot import LinkedInBot
from urllib.parse import quote
import time

def debug_search():
    bot = LinkedInBot(headless=False)
    try:
        bot.setup_driver()
        print('[+] Driver setup OK')

        bot.login()
        print(f'[*] Logged in: {bot.logged_in}')

        if not bot.logged_in:
            print('[!] Login failed')
            return

        # Navigate to search
        keyword = "hiring salesforce developer"
        search_url = f"https://www.linkedin.com/search/results/content/?keywords={quote(keyword)}"
        print(f'[*] Navigating to: {search_url}')

        bot.driver.get(search_url)
        time.sleep(5)  # Wait for page to load

        # Get page source
        page_source = bot.driver.page_source
        print(f'[*] Page source length: {len(page_source)}')

        # Save to file for inspection
        debug_path = Path('C:/Users/ocean/workspace/tools-linkedin-bot/debug_search_output.html')
        debug_path.write_text(page_source, encoding='utf-8')
        print(f'[+] Saved HTML to: {debug_path}')

        # Look for activity URNs
        import re
        urns = re.findall(r'data-urn="([^"]+)"', page_source)
        print(f'[*] Found {len(urns)} data-urn attributes:')
        for urn in urns[:10]:
            print(f'  - {urn}')

        # Look for known LinkedIn post classes
        patterns = [
            (r'feed-shared-update-v2', 'feed-shared-update-v2'),
            (r'search-content__result', 'search-content__result'),
            (r'reusable-search__result', 'reusable-search__result'),
            (r'entity-result', 'entity-result'),
            (r'update-components', 'update-components'),
            (r'urn:li:activity', 'urn:li:activity'),
            (r'urn:li:ugcPost', 'urn:li:ugcPost'),
            (r'urn:li:share', 'urn:li:share'),
        ]

        print('[*] Checking for patterns:')
        for pattern, name in patterns:
            count = len(re.findall(pattern, page_source))
            print(f'  {name}: {count} occurrences')

        # Take a screenshot
        bot.take_screenshot('debug_search')

        # Wait and try again after scroll
        print('[*] Scrolling and waiting...')
        bot.driver.execute_script("window.scrollBy(0, 500)")
        time.sleep(3)

        page_source2 = bot.driver.page_source
        urns2 = re.findall(r'data-urn="([^"]+)"', page_source2)
        print(f'[*] After scroll: {len(urns2)} data-urn attributes')

        input('Press Enter to close...')

    except Exception as e:
        print(f'[!] Error: {e}')
        import traceback
        traceback.print_exc()
    finally:
        bot.cleanup()

if __name__ == "__main__":
    debug_search()

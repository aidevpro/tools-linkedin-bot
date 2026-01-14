"""Debug script - save page HTML to see what LinkedIn returns."""
import sys
sys.path.insert(0, '.')

from core.linkedin_bot import LinkedInBot
from core.config import Config
from core.human_behavior import random_delay
from urllib.parse import quote
from pathlib import Path

print('[*] Starting LinkedIn bot in HEADED mode...')
print('[*] Watch the browser window!')
print()

bot = LinkedInBot(headless=False)

try:
    print('[*] Logging in...')
    if not bot.login():
        print('[!] Login failed!')
        sys.exit(1)

    print('[+] Logged in!')

    keyword = "hiring salesforce developer"
    search_url = f"{Config.BASE_URL}/search/results/content/?keywords={quote(keyword)}"

    print(f'[*] Navigating to: {search_url}')
    bot.driver.get(search_url)

    print('[*] Waiting 5 seconds for page to load...')
    random_delay(5, 6)

    # Save page source
    page_source = bot.driver.page_source
    output_file = Path('debug_search_page.html')
    output_file.write_text(page_source, encoding='utf-8')
    print(f'[+] Saved page HTML to: {output_file.absolute()}')
    print(f'[+] HTML size: {len(page_source)} chars')

    # Quick check what selectors find
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(page_source, 'html.parser')

    print()
    print('=== SELECTOR CHECK ===')

    # Check various selectors
    selectors = [
        '[data-urn*="activity"]',
        '.feed-shared-update-v2',
        '.search-results__list',
        '.reusable-search__result-container',
        '.update-components-text',
        '[class*="search-result"]',
        '[class*="feed-shared"]',
    ]

    for sel in selectors:
        found = soup.select(sel)
        print(f'{sel}: {len(found)} found')

    print()
    print('[*] Keeping browser open for 30 seconds so you can see...')
    print('[*] Look at the browser - does it show search results?')
    random_delay(30, 31)

finally:
    print('[*] Closing browser...')
    bot.cleanup()

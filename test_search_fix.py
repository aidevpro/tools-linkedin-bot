"""Test LinkedIn search after fixes."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from core.linkedin_bot import LinkedInBot

def test_search():
    # Test with headless=False so we can see what's happening
    bot = LinkedInBot(headless=False)
    try:
        bot.setup_driver()
        print('[+] Driver setup OK')

        # Try login
        bot.login()
        print(f'[*] Logged in: {bot.logged_in}')

        if bot.logged_in:
            # Try search
            results = bot.search_posts('hiring salesforce developer', max_results=5)
            print(f'[+] Search returned {len(results)} results')
            for r in results[:3]:
                author = r.get("author", "Unknown")
                text = r.get("text", "")[:50]
                print(f'  - {author}: {text}...')
        else:
            print('[!] Login failed - check cookies or credentials')

    except Exception as e:
        print(f'[!] Error: {e}')
        import traceback
        traceback.print_exc()
    finally:
        bot.cleanup()

if __name__ == "__main__":
    test_search()

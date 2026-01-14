"""
LinkedIn Collector Worker - Scrapes high-engagement posts from LinkedIn.
Collects from feed and search for engagement-worthy posts to analyze.
"""
import json
import sys
import re
import time
import random
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.linkedin_bot import LinkedInBot
from pipeline.queues.queue_manager import QueueManager, LinkedInPost, PostStatus

# Daemon state path (for reading enabled sites)
DAEMON_STATE_PATH = Path(__file__).parent.parent.parent.parent / 'tools-web-ui' / 'daemon' / 'linkedin_daemon_state.json'


def get_enabled_sites():
    """Get list of enabled sites from daemon state."""
    if DAEMON_STATE_PATH.exists():
        try:
            with open(DAEMON_STATE_PATH, 'r', encoding='utf-8') as f:
                state = json.load(f)
            sites = state.get('sites', {})
            return [key for key, config in sites.items() if config.get('enabled', False)]
        except Exception as e:
            print(f"[Collector] Warning: Could not read daemon state: {e}")
    return None


class PostCollector:
    """Collects and scores posts from LinkedIn feed/search."""

    def __init__(self, bot: LinkedInBot = None):
        self.bot = bot
        self.queue = QueueManager()

    def _ensure_bot(self):
        """Initialize bot if not provided."""
        if not self.bot:
            self.bot = LinkedInBot()
            self.bot.login()

    def _parse_count(self, text: str) -> int:
        """Parse engagement count from text (handles K, M suffixes)."""
        if not text:
            return 0
        text = text.strip().upper()
        try:
            if 'K' in text:
                return int(float(text.replace('K', '').replace(',', '')) * 1000)
            elif 'M' in text:
                return int(float(text.replace('M', '').replace(',', '')) * 1000000)
            return int(text.replace(',', ''))
        except (ValueError, AttributeError):
            return 0

    def _extract_post_data(self, post_element) -> dict | None:
        """Extract full data from a LinkedIn post element."""
        try:
            from selenium.webdriver.common.by import By

            # Get post text
            text = ""
            try:
                text_el = post_element.find_element(
                    By.CSS_SELECTOR,
                    '.feed-shared-update-v2__description, '
                    '.feed-shared-text, '
                    '[data-test-id="main-feed-activity-card__commentary"]'
                )
                text = text_el.text if text_el else ""
            except Exception:
                pass

            if not text:
                return None

            # Get post URL (activity/post link)
            url = ""
            post_id = ""
            try:
                link_el = post_element.find_element(
                    By.CSS_SELECTOR,
                    'a[href*="/posts/"], a[href*="/activity/"]'
                )
                url = link_el.get_attribute('href') if link_el else ""
                # Extract post ID from URL
                if '/posts/' in url:
                    post_id = url.split('/posts/')[-1].split('?')[0].split('/')[0]
                elif '/activity/' in url:
                    post_id = url.split('/activity/')[-1].split('?')[0].split('/')[0]
            except Exception:
                pass

            if not post_id:
                # Generate a pseudo-ID from text hash
                post_id = str(hash(text[:100]))[-10:]

            # Get author info
            author = ""
            author_url = ""
            try:
                author_el = post_element.find_element(
                    By.CSS_SELECTOR,
                    '.feed-shared-actor__name, '
                    '.update-components-actor__name, '
                    '[data-test-id="update-components-actor__name"]'
                )
                author = author_el.text.split('\n')[0] if author_el else ""

                author_link = post_element.find_element(
                    By.CSS_SELECTOR,
                    '.feed-shared-actor__container a, '
                    '.update-components-actor__container a'
                )
                author_url = author_link.get_attribute('href') if author_link else ""
            except Exception:
                pass

            # Get engagement counts
            likes = 0
            comments = 0
            reposts = 0

            try:
                # LinkedIn shows reactions count
                reactions_el = post_element.find_element(
                    By.CSS_SELECTOR,
                    '.social-details-social-counts__reactions-count, '
                    '[data-test-id="social-actions__reactions-count"]'
                )
                likes = self._parse_count(reactions_el.text)
            except Exception:
                pass

            try:
                # Comments count
                comments_el = post_element.find_element(
                    By.CSS_SELECTOR,
                    '.social-details-social-counts__comments, '
                    'button[aria-label*="comment"]'
                )
                # Parse "X comments" text
                comments_text = comments_el.get_attribute('aria-label') or comments_el.text
                match = re.search(r'(\d[\d,KkMm]*)', comments_text)
                if match:
                    comments = self._parse_count(match.group(1))
            except Exception:
                pass

            try:
                # Reposts count
                reposts_el = post_element.find_element(
                    By.CSS_SELECTOR,
                    '.social-details-social-counts__reposts, '
                    'button[aria-label*="repost"]'
                )
                reposts_text = reposts_el.get_attribute('aria-label') or reposts_el.text
                match = re.search(r'(\d[\d,KkMm]*)', reposts_text)
                if match:
                    reposts = self._parse_count(match.group(1))
            except Exception:
                pass

            return {
                'post_id': post_id,
                'text': text,
                'author': author,
                'author_url': author_url,
                'likes': likes,
                'comments': comments,
                'reposts': reposts,
                'url': url
            }

        except Exception as e:
            print(f"Error extracting post: {e}")
            return None

    def collect_from_feed(self, count: int = 20, min_engagement: int = 50, site: str = None) -> list[LinkedInPost]:
        """
        Collect posts from LinkedIn home feed.

        Args:
            count: Target number of posts to collect
            min_engagement: Minimum likes to include
            site: Site this collection belongs to

        Returns: List of LinkedInPost objects added to queue
        """
        from selenium.webdriver.common.by import By

        if not site:
            raise ValueError("site is required for collecting posts")

        self._ensure_bot()
        print(f"[Collector] Scraping LinkedIn feed for {count} posts (min: {min_engagement} engagement)...")

        # Navigate to home feed
        self.bot.driver.get("https://www.linkedin.com/feed/")
        time.sleep(3)

        collected = []
        seen_ids = set()
        scroll_attempts = 0
        max_scrolls = 20

        while len(collected) < count and scroll_attempts < max_scrolls:
            # Find all post elements
            posts = self.bot.driver.find_elements(
                By.CSS_SELECTOR,
                '.feed-shared-update-v2, '
                '[data-id*="activity"], '
                '.feed-shared-post'
            )

            for post in posts:
                data = self._extract_post_data(post)
                if not data:
                    continue

                if data['post_id'] in seen_ids:
                    continue
                seen_ids.add(data['post_id'])

                # Filter by engagement
                engagement = data['likes']
                if engagement < min_engagement:
                    continue

                linkedin_post = LinkedInPost(
                    post_id=data['post_id'],
                    text=data['text'],
                    author=data['author'],
                    author_url=data['author_url'],
                    likes=data['likes'],
                    comments=data['comments'],
                    reposts=data['reposts'],
                    url=data['url'],
                    collected_at=datetime.now().isoformat(),
                    status=PostStatus.PENDING,
                    site=site
                )

                if self.queue.add_post(linkedin_post):
                    collected.append(linkedin_post)
                    # Safe text preview for Windows console
                    text_preview = linkedin_post.text[:50].encode('ascii', errors='replace').decode('ascii')
                    print(f"  + {linkedin_post.likes}L {linkedin_post.comments}C - {text_preview}...")

                if len(collected) >= count:
                    break

            # Scroll down for more posts
            self.bot.driver.execute_script("window.scrollBy(0, 800)")
            time.sleep(random.uniform(1.5, 3))
            scroll_attempts += 1

        print(f"[Collector] Done. Collected {len(collected)} posts.")
        return collected

    def collect_from_search(self, query: str, count: int = 20, min_engagement: int = 50, site: str = None) -> list[LinkedInPost]:
        """
        Collect posts from LinkedIn search results.

        Args:
            query: Search query
            count: Target number of posts
            min_engagement: Minimum engagement threshold
            site: Site this collection belongs to

        Returns: List of LinkedInPost objects
        """
        from selenium.webdriver.common.by import By
        import urllib.parse

        if not site:
            raise ValueError("site is required for collecting posts")

        self._ensure_bot()
        print(f"[Collector] Searching LinkedIn for '{query}' ({count} posts, min: {min_engagement})...")

        # Navigate to search - posts tab
        encoded_query = urllib.parse.quote(query)
        search_url = f"https://www.linkedin.com/search/results/content/?keywords={encoded_query}&origin=GLOBAL_SEARCH_HEADER"
        self.bot.driver.get(search_url)
        time.sleep(3)

        collected = []
        seen_ids = set()
        scroll_attempts = 0
        max_scrolls = 20

        while len(collected) < count and scroll_attempts < max_scrolls:
            posts = self.bot.driver.find_elements(
                By.CSS_SELECTOR,
                '.feed-shared-update-v2, '
                '[data-id*="activity"], '
                '.search-results__content-update'
            )

            for post in posts:
                data = self._extract_post_data(post)
                if not data or data['post_id'] in seen_ids:
                    continue
                seen_ids.add(data['post_id'])

                engagement = data['likes']
                if engagement < min_engagement:
                    continue

                linkedin_post = LinkedInPost(
                    post_id=data['post_id'],
                    text=data['text'],
                    author=data['author'],
                    author_url=data['author_url'],
                    likes=data['likes'],
                    comments=data['comments'],
                    reposts=data['reposts'],
                    url=data['url'],
                    collected_at=datetime.now().isoformat(),
                    status=PostStatus.PENDING,
                    site=site
                )

                if self.queue.add_post(linkedin_post):
                    collected.append(linkedin_post)
                    text_preview = linkedin_post.text[:50].encode('ascii', errors='replace').decode('ascii')
                    print(f"  + {linkedin_post.likes}L - {text_preview}...")

                if len(collected) >= count:
                    break

            self.bot.driver.execute_script("window.scrollBy(0, 800)")
            time.sleep(random.uniform(1.5, 3))
            scroll_attempts += 1

        print(f"[Collector] Done. Collected {len(collected)} posts from search.")
        return collected

    def collect_from_profile(self, profile_url: str, count: int = 20, site: str = None) -> list[LinkedInPost]:
        """
        Collect posts from a specific LinkedIn profile.
        Good for studying high-performers in your niche.

        Args:
            profile_url: LinkedIn profile URL
            count: Target number of posts
            site: Site this collection belongs to

        Returns: List of LinkedInPost objects
        """
        from selenium.webdriver.common.by import By

        if not site:
            raise ValueError("site is required for collecting posts")

        self._ensure_bot()

        # Extract username from URL
        username = profile_url.rstrip('/').split('/')[-1]
        print(f"[Collector] Collecting from {username}...")

        # Navigate to profile's activity page
        activity_url = f"https://www.linkedin.com/in/{username}/recent-activity/all/"
        self.bot.driver.get(activity_url)
        time.sleep(3)

        collected = []
        seen_ids = set()
        scroll_attempts = 0

        while len(collected) < count and scroll_attempts < 15:
            posts = self.bot.driver.find_elements(
                By.CSS_SELECTOR,
                '.feed-shared-update-v2, [data-id*="activity"]'
            )

            for post in posts:
                data = self._extract_post_data(post)
                if not data or data['post_id'] in seen_ids:
                    continue
                seen_ids.add(data['post_id'])

                linkedin_post = LinkedInPost(
                    post_id=data['post_id'],
                    text=data['text'],
                    author=username,
                    author_url=profile_url,
                    likes=data['likes'],
                    comments=data['comments'],
                    reposts=data['reposts'],
                    url=data['url'],
                    collected_at=datetime.now().isoformat(),
                    status=PostStatus.PENDING,
                    site=site
                )

                if self.queue.add_post(linkedin_post):
                    collected.append(linkedin_post)
                    text_preview = linkedin_post.text[:60].encode('ascii', errors='replace').decode('ascii')
                    print(f"  + {linkedin_post.likes}L - {text_preview}...")

                if len(collected) >= count:
                    break

            self.bot.driver.execute_script("window.scrollBy(0, 800)")
            time.sleep(random.uniform(1.5, 3))
            scroll_attempts += 1

        print(f"[Collector] Done. Collected {len(collected)} posts from {username}.")
        return collected

    def close(self):
        """Close the browser."""
        if self.bot:
            self.bot.cleanup()


def main():
    """CLI for LinkedIn collector."""
    import argparse
    parser = argparse.ArgumentParser(description="Collect high-engagement posts from LinkedIn")
    parser.add_argument('--source', choices=['feed', 'search', 'profile'], default='feed')
    parser.add_argument('--query', help="Search query (for search mode)")
    parser.add_argument('--profile', help="Profile URL (for profile mode)")
    parser.add_argument('--count', type=int, default=20, help="Posts to collect")
    parser.add_argument('--min-engagement', type=int, default=50, help="Min likes to include")
    parser.add_argument('--site', required=True, help="Site identifier (required)")

    args = parser.parse_args()

    collector = PostCollector()
    try:
        if args.source == 'feed':
            collector.collect_from_feed(args.count, args.min_engagement, args.site)
        elif args.source == 'search':
            if not args.query:
                print("Error: --query required for search mode")
                return
            collector.collect_from_search(args.query, args.count, args.min_engagement, args.site)
        elif args.source == 'profile':
            if not args.profile:
                print("Error: --profile required for profile mode")
                return
            collector.collect_from_profile(args.profile, args.count, args.site)

        # Show stats
        stats = collector.queue.get_stats()
        print(f"\nQueue stats: {stats['posts_collected']} posts collected")
    finally:
        collector.close()


if __name__ == "__main__":
    main()

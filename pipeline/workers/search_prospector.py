"""
Search Prospector Worker - Searches LinkedIn and creates prospects.
Executes saved searches and extracts profiles for outreach.
"""
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, List

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager, LinkedInPost

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None


class SearchProspector:
    """Searches LinkedIn and creates prospects from results."""

    def __init__(self, queues_dir: Path = None, bot=None):
        """Initialize search prospector.

        Args:
            queues_dir: Directory for queue files
            bot: Optional LinkedInBot instance (for testing)
        """
        self.bot = bot
        self.queue = QueueManager(queues_dir=queues_dir)
        self._last_run = None

    def _ensure_bot(self):
        """Initialize bot if not provided."""
        if not self.bot and LinkedInBot:
            self.bot = LinkedInBot()
            self.bot.login()

    def run_search(self, keyword: str, site: str, max_results: int = 50) -> dict:
        """Run a LinkedIn search for keyword.

        Args:
            keyword: Search term
            site: REQUIRED - Site context
            max_results: Maximum results to fetch

        Returns:
            Dict with posts/profiles found

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("site is required for run_search")

        # Real search - initialize bot and search
        self._ensure_bot()

        posts = []
        if self.bot and hasattr(self.bot, 'search_posts'):
            posts = self.bot.search_posts(keyword, max_results=max_results)

        return {
            'search_keyword': keyword,
            'site': site,
            'posts': posts,
            'profiles': [],
            'total_results': len(posts),
            'searched_at': datetime.now().isoformat()
        }

    def run_saved_search(self, search_id: str) -> dict:
        """Run a saved search by ID.

        Args:
            search_id: Saved search ID

        Returns:
            Search results dict
        """
        searches = self.queue.get_saved_searches()
        search = next((s for s in searches if s['search_id'] == search_id), None)

        if not search:
            return {'error': f'Search {search_id} not found'}

        results = self.run_search(
            keyword=search['keyword'],
            site=search['site']
        )

        # Update last run
        self.queue.update_search_last_run(
            search_id,
            results_count=results.get('total_results', 0)
        )

        results['search_id'] = search_id
        return results

    def extract_profiles_from_posts(self, posts: List[dict]) -> List[dict]:
        """Extract unique author profiles from posts.

        Args:
            posts: List of post dicts

        Returns:
            List of unique profile dicts
        """
        seen_urls = set()
        profiles = []

        for post in posts:
            author_url = post.get('author_url', '')
            if author_url and author_url not in seen_urls:
                seen_urls.add(author_url)

                # Get author name, fallback to extracting from URL
                display_name = post.get('author', '')
                if not display_name or display_name == 'Unknown':
                    display_name = self._extract_name_from_url(author_url)

                profiles.append({
                    'display_name': display_name,
                    'profile_url': author_url,
                    'headline': post.get('author_headline', ''),
                    'location': post.get('author_location', ''),
                    'source_post_id': post.get('post_id')
                })

        return profiles

    def _extract_name_from_url(self, url: str) -> str:
        """Extract name from LinkedIn profile URL.

        Args:
            url: Profile URL like '/in/john-smith-12345'

        Returns:
            Formatted name like 'John Smith'
        """
        import re
        if not url:
            return "Unknown"

        try:
            match = re.search(r'/in/([^?/]+)', url)
            if not match:
                return "Unknown"

            username = match.group(1)
            # Remove trailing alphanumeric IDs (like -71404149 or -a0a594104)
            name_part = re.sub(r'-[a-f0-9]{6,}$', '', username, flags=re.IGNORECASE)
            name_part = re.sub(r'-\d+$', '', name_part)
            # Convert hyphens to spaces and title case
            name = name_part.replace('-', ' ').title()
            return name if name else "Unknown"
        except Exception:
            return "Unknown"

    def save_posts(self, posts: List[dict], site: str, source_search_id: str = None) -> int:
        """Save posts to the queue.

        Args:
            posts: List of post dicts from search
            site: REQUIRED - Site context
            source_search_id: Search that found these posts

        Returns:
            Count of new posts saved
        """
        if not site:
            raise ValueError("site is required for save_posts")

        saved = 0
        for post_data in posts:
            post_id = post_data.get('post_id')
            if not post_id:
                continue

            post = LinkedInPost(
                post_id=post_id,
                text=post_data.get('text', ''),
                author=post_data.get('author', 'Unknown'),
                author_url=post_data.get('author_url', ''),
                likes=post_data.get('likes', 0),
                comments=post_data.get('comments', 0),
                reposts=post_data.get('reposts', 0),
                url=post_data.get('url', ''),
                collected_at=datetime.now().isoformat(),
                site=site,
                source_search_id=source_search_id,
                author_headline=post_data.get('author_headline', ''),
                author_location=post_data.get('author_location', '')
            )

            if self.queue.add_post(post):
                saved += 1

        return saved

    def create_prospects(self, profiles: List[dict], site: str,
                         source_search_id: str = None) -> int:
        """Create prospects from profile list.

        Args:
            profiles: List of profile dicts
            site: REQUIRED - Site context
            source_search_id: Search that found these profiles

        Returns:
            Count of new prospects created

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("site is required for create_prospects")

        created = 0
        for profile in profiles:
            profile_url = profile.get('profile_url')
            if not profile_url:
                continue

            # Check if already exists
            existing = self.queue.get_prospects()
            if any(p.get('profile_url') == profile_url for p in existing):
                continue

            self.queue.add_prospect(
                profile_url=profile_url,
                site=site,
                display_name=profile.get('display_name'),
                headline=profile.get('headline'),
                company=profile.get('company'),
                location=profile.get('location'),
                source_search_id=source_search_id,
                source_post_id=profile.get('source_post_id')
            )
            created += 1

        return created

    def run_all_searches(self, site: str) -> List[dict]:
        """Run all enabled searches for a site.

        Args:
            site: Site to run searches for

        Returns:
            List of search results
        """
        searches = self.queue.get_saved_searches(site=site, enabled_only=True)
        results = []

        for search in searches:
            result = self.run_saved_search(search['search_id'])
            results.append(result)

        self._last_run = {
            'site': site,
            'searches_run': len(results),
            'completed_at': datetime.now().isoformat()
        }

        return results

    def search_and_prospect(self, search_id: str) -> dict:
        """Run search and create prospects in one operation.

        Args:
            search_id: Saved search to run

        Returns:
            Dict with search results and prospects created
        """
        # Run the search
        results = self.run_saved_search(search_id)

        if 'error' in results:
            return results

        posts = results.get('posts', [])
        site = results['site']

        # Save posts to queue (for Posts tab)
        posts_saved = self.save_posts(posts, site=site, source_search_id=search_id)

        # Extract profiles
        profiles = self.extract_profiles_from_posts(posts)

        # Create prospects (for Connections tab)
        prospects_created = self.create_prospects(
            profiles,
            site=site,
            source_search_id=search_id
        )

        return {
            'search_id': search_id,
            'keyword': results.get('search_keyword'),
            'site': site,
            'posts_found': len(posts),
            'posts_saved': posts_saved,
            'profiles_extracted': len(profiles),
            'prospects_created': prospects_created,
            'completed_at': datetime.now().isoformat()
        }

    def get_stats(self) -> dict:
        """Get search prospector statistics.

        Returns:
            Dict with stats
        """
        searches = self.queue.get_saved_searches()
        prospects = self.queue.get_prospects()

        return {
            'searches_total': len(searches),
            'searches_enabled': len([s for s in searches if s.get('enabled', True)]),
            'prospects_total': len(prospects),
            'last_run': self._last_run
        }

    def close(self):
        """Close the browser."""
        if self.bot and hasattr(self.bot, 'close'):
            self.bot.close()


def main():
    """CLI for search prospector."""
    import argparse
    parser = argparse.ArgumentParser(description="Search LinkedIn and create prospects")
    parser.add_argument('action', choices=['search', 'run-all', 'stats'])
    parser.add_argument('--keyword', help="Search keyword")
    parser.add_argument('--search-id', help="Saved search ID")
    parser.add_argument('--site', required=True, help="Site context")

    args = parser.parse_args()
    prospector = SearchProspector()

    try:
        if args.action == 'search':
            if args.search_id:
                result = prospector.search_and_prospect(args.search_id)
            elif args.keyword:
                result = prospector.run_search(args.keyword, args.site)
            else:
                print("Error: --keyword or --search-id required")
                return

            print(f"Results: {result}")

        elif args.action == 'run-all':
            # Run all searches AND create prospects
            searches = prospector.queue.get_saved_searches(site=args.site, enabled_only=True)
            total_prospects = 0
            for search in searches:
                result = prospector.search_and_prospect(search['search_id'])
                total_prospects += result.get('prospects_created', 0)
                print(f"  {search['keyword']}: {result.get('prospects_created', 0)} prospects")
            print(f"Ran {len(searches)} searches, created {total_prospects} prospects")

        elif args.action == 'stats':
            stats = prospector.get_stats()
            for k, v in stats.items():
                print(f"{k}: {v}")

    finally:
        prospector.close()


if __name__ == "__main__":
    main()

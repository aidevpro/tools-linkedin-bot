"""
LinkedIn Engagement Worker - Handles liking posts and connection requests.

This module:
- Manages like queue for algorithm training
- Manages connection request queue
- Executes likes/connections with rate limiting
- Respects site segmentation
"""
import sys
import json
import time
import random
from datetime import datetime
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None


QUEUES_DIR = Path(__file__).parent.parent / "queues"


class EngagementWorker:
    """Manages liking posts and sending connection requests."""

    def __init__(self, queues_dir: Path = None, bot=None):
        """Initialize engagement worker.

        Args:
            queues_dir: Directory for queue files (default: pipeline/queues)
            bot: Optional LinkedInBot instance (for testing/injection)
        """
        self.queues_dir = queues_dir or QUEUES_DIR
        self.bot = bot
        self.likes_queue_file = self.queues_dir / "likes_queue.json"
        self.collected_file = self.queues_dir / "collected_posts.json"
        self._ensure_queue()

    def _ensure_queue(self):
        """Create queue file if it doesn't exist."""
        self.queues_dir.mkdir(parents=True, exist_ok=True)
        if not self.likes_queue_file.exists():
            self._write_queue({
                "to_like": [],
                "liked": [],
                "stats": {"total_liked": 0, "last_like": None}
            })

    def _read_queue(self) -> dict:
        """Read likes queue from file."""
        try:
            with open(self.likes_queue_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return {"to_like": [], "liked": [], "stats": {}}

    def _write_queue(self, data: dict):
        """Write likes queue to file atomically."""
        temp_file = self.likes_queue_file.with_suffix('.tmp')
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        temp_file.replace(self.likes_queue_file)

    def _ensure_bot(self):
        """Ensure bot is initialized."""
        if not self.bot and LinkedInBot:
            self.bot = LinkedInBot()
            self.bot.login()

    def add_post_to_like(self, post_url: str, site: str, post_id: str = None,
                         text: str = None, likes: int = None) -> bool:
        """Add a post URL to the like queue.

        Args:
            post_url: LinkedIn post URL
            site: REQUIRED - Site this action belongs to
            post_id: Optional post ID
            text: Optional post text preview
            likes: Optional like count

        Returns:
            True if added, False if duplicate

        Raises:
            ValueError: If site is not provided
        """
        if not site:
            raise ValueError("add_post_to_like requires site parameter")

        data = self._read_queue()

        # Check if already in queue or liked
        all_urls = [p['url'] for p in data['to_like']] + [p['url'] for p in data['liked']]
        if post_url in all_urls:
            return False

        data['to_like'].append({
            'url': post_url,
            'post_id': post_id or self._extract_post_id(post_url),
            'site': site,
            'text': (text or '')[:100],
            'likes': likes or 0,
            'added_at': datetime.now().isoformat()
        })
        self._write_queue(data)
        return True

    def _extract_post_id(self, url: str) -> str:
        """Extract post ID from LinkedIn URL."""
        # LinkedIn URLs: linkedin.com/feed/update/urn:li:activity:123
        if 'activity:' in url:
            return url.split('activity:')[-1].split('?')[0]
        if '/update/' in url:
            return url.split('/update/')[-1].split('?')[0]
        return url.split('/')[-1].split('?')[0]

    def add_posts_by_criteria(self, min_likes: int = 100, site: str = None,
                              limit: int = 20, topic: str = None) -> int:
        """Add posts from collected_posts.json to like queue based on criteria.

        Args:
            min_likes: Minimum likes threshold
            site: REQUIRED - Filter by site
            limit: Max posts to add
            topic: Optional topic filter

        Returns:
            Number of posts added
        """
        if not site:
            return 0

        data = self._read_queue()

        # Read collected posts
        try:
            with open(self.collected_file, 'r', encoding='utf-8') as f:
                collected = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return 0

        existing_urls = set(p['url'] for p in data['to_like']) | set(p['url'] for p in data['liked'])

        added = 0
        for post in collected.get('posts', []):
            if added >= limit:
                break

            url = post.get('url', '')
            if url in existing_urls:
                continue

            # Filter by site
            if post.get('site') != site:
                continue

            # Filter by min likes
            if post.get('likes', 0) < min_likes:
                continue

            # Filter by topic (optional)
            if topic and topic not in post.get('topics', []):
                continue

            data['to_like'].append({
                'url': url,
                'post_id': post.get('post_id', ''),
                'site': site,
                'text': post.get('text', '')[:100],
                'likes': post.get('likes', 0),
                'added_at': datetime.now().isoformat()
            })
            added += 1

        self._write_queue(data)
        return added

    def like_from_queue(self, count: int = 10, delay_min: int = 20,
                        delay_max: int = 60) -> int:
        """Like posts from queue with rate limiting.

        Args:
            count: Max posts to like
            delay_min: Min seconds between likes
            delay_max: Max seconds between likes

        Returns:
            Number of posts successfully liked
        """
        self._ensure_bot()
        data = self._read_queue()

        if not data['to_like']:
            print("[EngagementWorker] No posts in like queue")
            return 0

        liked = 0
        for _ in range(min(count, len(data['to_like']))):
            if not data['to_like']:
                break

            post = data['to_like'].pop(0)
            url = post['url']
            print(f"\n[EngagementWorker] Liking post: {url[:60]}...")

            try:
                success = self.bot.like_post(url) if self.bot else False
                if success:
                    post['liked_at'] = datetime.now().isoformat()
                    data['liked'].append(post)
                    data['stats']['total_liked'] = len(data['liked'])
                    data['stats']['last_like'] = datetime.now().isoformat()
                    liked += 1
                    text_preview = post.get('text', '')[:40]
                    print(f"  + Liked ({liked}/{count}): {text_preview}...")
                else:
                    # Put back at end of queue for retry
                    data['to_like'].append(post)
                    print(f"  - Failed, will retry later")
            except Exception as e:
                print(f"  ! Error: {e}")
                data['to_like'].append(post)

            self._write_queue(data)

            # Wait between likes
            if data['to_like'] and liked < count:
                delay = random.uniform(delay_min, delay_max)
                print(f"  ... waiting {delay:.0f}s before next like")
                time.sleep(delay)

        print(f"\n[EngagementWorker] Done. Liked {liked} posts.")
        return liked

    def add_connection_to_queue(self, profile_url: str, site: str,
                                name: str = None, headline: str = None,
                                note: str = None) -> bool:
        """Add a profile to connection request queue.

        Args:
            profile_url: LinkedIn profile URL
            site: REQUIRED - Site this connection belongs to
            name: Display name
            headline: Profile headline
            note: Optional connection note

        Returns:
            True if added, False if duplicate

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("add_connection_to_queue requires site parameter")

        # Read connections queue (stored in suggested_connections.json)
        conn_file = self.queues_dir / "suggested_connections.json"
        try:
            with open(conn_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"connections": [], "stats": {"total": 0, "sent": 0}}

        # Check for duplicates
        existing_urls = {c.get('profile_url') for c in data.get('connections', [])}
        if profile_url in existing_urls:
            return False

        data['connections'].append({
            'profile_url': profile_url,
            'display_name': name or '',
            'headline': headline or '',
            'site': site,
            'status': 'pending',
            'note': note,
            'added_at': datetime.now().isoformat()
        })
        data['stats']['total'] = len(data['connections'])

        # Write atomically
        temp_file = conn_file.with_suffix('.tmp')
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        temp_file.replace(conn_file)

        return True

    def get_stats(self) -> dict:
        """Get engagement statistics.

        Returns:
            Dict with queue counts and stats
        """
        data = self._read_queue()
        return {
            "to_like": len(data.get('to_like', [])),
            "liked": len(data.get('liked', [])),
            **data.get('stats', {})
        }

    def close(self):
        """Close bot connection."""
        if self.bot and hasattr(self.bot, 'close'):
            self.bot.close()


def main():
    """CLI for engagement worker."""
    import argparse
    parser = argparse.ArgumentParser(description="Manage post liking for algorithm training")
    parser.add_argument('action', choices=['add', 'like', 'stats'])
    parser.add_argument('--count', type=int, default=10)
    parser.add_argument('--min-likes', type=int, default=100)
    parser.add_argument('--site', required=True, help="Site (required)")
    parser.add_argument('--url', help="Single URL to add")

    args = parser.parse_args()

    worker = EngagementWorker()

    try:
        if args.action == 'add':
            if args.url:
                if worker.add_post_to_like(args.url, site=args.site):
                    print(f"Added: {args.url}")
                else:
                    print("Already in queue")
            else:
                added = worker.add_posts_by_criteria(
                    min_likes=args.min_likes,
                    site=args.site,
                    limit=args.count
                )
                print(f"Added {added} posts to like queue")
        elif args.action == 'like':
            worker.like_from_queue(args.count)
        elif args.action == 'stats':
            stats = worker.get_stats()
            print(f"Like queue: {stats['to_like']} pending | {stats['liked']} liked")
    finally:
        worker.close()


if __name__ == "__main__":
    main()

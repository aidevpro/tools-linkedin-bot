"""
Post Cluster Replies - Posts approved replies from replies_queue.json

Uses LinkedInBot.comment_on_post() to post replies to cluster posts.
Also handles reply generation from clusters using GPT-4o.
"""

import sys
import os
import io
import time
import random
import hashlib
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List

# Fix Windows console encoding for emojis (only when running as main script)
def _setup_windows_encoding():
    if sys.platform == 'win32' and hasattr(sys.stdout, 'buffer'):
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
        except Exception:
            pass  # Already wrapped or in test environment

# Setup logging to file
LOG_FILE = Path(__file__).parent / "replies.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
log = logging.getLogger(__name__)

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.queues.queue_manager import QueueManager

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None


def write_reply(post_text: str, post_author: str, brand_voice: str = None) -> str:
    """Generate a reply using GPT-4o API.

    Args:
        post_text: Text of the post to reply to
        post_author: Author of the post
        brand_voice: Optional brand voice guidelines

    Returns:
        Generated reply text
    """
    try:
        from core.gpt_writer import write_post, _load_writing_config, _clean_output
        config = _load_writing_config()
        reply_config = config.get('reply', config.get('post', {}))

        from openai import OpenAI
        client = OpenAI()

        brand = brand_voice or os.getenv('BRAND_CONTEXT', 'Professional, insightful, adds value')

        prompt = f"""Write a SHORT reply comment to this LinkedIn post.

Post by @{post_author}:
{post_text[:500]}

Brand voice: {brand}

RULES:
- Keep it SHORT (1-2 sentences max)
- Be genuine and add value
- NO emojis
- NO hashtags
- NO self-promotion
- Sound like a real person, not a bot

Write ONLY the reply comment:"""

        response = client.chat.completions.create(
            model=reply_config.get('model', 'gpt-4o'),
            messages=[{"role": "user", "content": prompt}],
            max_tokens=150
        )
        reply = response.choices[0].message.content.strip()

        # Remove quotes if GPT wrapped it
        if reply.startswith('"') and reply.endswith('"'):
            reply = reply[1:-1]

        # Clean forbidden patterns
        reply = _clean_output(reply, reply_config)

        return reply

    except ImportError:
        # Fallback for testing
        return f"Great insights on this topic!"
    except Exception as e:
        log.error(f"Error generating reply: {e}")
        return None


class ReplyPoster:
    """Posts approved replies from the queue."""

    def __init__(self, queues_dir: Path = None, bot=None):
        """Initialize reply poster.

        Args:
            queues_dir: Directory for queue files
            bot: Optional LinkedInBot instance (for testing)
        """
        self.bot = bot
        self.queue = QueueManager(queues_dir=queues_dir)
        self.queues_dir = queues_dir or self.queue.queues_dir
        self.posted_count = 0
        self.failed_count = 0

    def _is_browser_alive(self) -> bool:
        """Check if browser session is still alive."""
        try:
            if self.bot and hasattr(self.bot, 'driver') and self.bot.driver:
                _ = self.bot.driver.current_url
                return True
        except Exception:
            pass
        return False

    def _cleanup_bot(self):
        """Cleanup bot resources."""
        if self.bot and hasattr(self.bot, 'close'):
            try:
                self.bot.close()
            except Exception:
                pass
            self.bot = None

    def _strip_non_bmp(self, text: str) -> str:
        """Strip non-BMP characters (emojis) that ChromeDriver can't type."""
        return ''.join(c for c in text if ord(c) <= 0xFFFF)

    def get_approved_replies(self, limit: int = 10) -> list:
        """Get approved replies ready for posting."""
        return self.queue.get_approved_replies(limit)

    def post_reply(self, reply: dict) -> bool:
        """Post a single reply. Returns True on success."""
        reply_id = reply['reply_id']
        post_url = reply['post_url']
        text = self._strip_non_bmp(reply['text'])

        log.info(f"[REPLY] Posting reply {reply_id[:8]} to {post_url}")
        log.info(f"    Text: {text[:60]}...")

        try:
            success = False
            if self.bot and hasattr(self.bot, 'comment_on_post'):
                success = self.bot.comment_on_post(post_url, text)

            if success:
                log.info(f"    [+] Reply posted!")
                self.queue.mark_reply_posted(reply_id)
                self.posted_count += 1
                return True
            else:
                log.error(f"    [!] Failed to post reply")
                self.queue.mark_reply_failed(reply_id, "comment_on_post returned False")
                self.failed_count += 1
                return False

        except Exception as e:
            log.error(f"    [!] Error: {e}")
            self.queue.mark_reply_failed(reply_id, str(e))
            self.failed_count += 1
            return False

    def generate_reply(self, post_text: str, post_author: str, site: str,
                       brand_voice: str = None) -> Optional[str]:
        """Generate a reply for a post.

        Args:
            post_text: Text of post to reply to
            post_author: Author of the post
            site: Site context
            brand_voice: Optional brand voice

        Returns:
            Generated reply text or None
        """
        return write_reply(post_text, post_author, brand_voice)

    def generate_replies_for_cluster(self, cluster_id: str, site: str, account: str,
                                     max_replies: int = None) -> int:
        """Generate replies for all posts in a cluster.

        Args:
            cluster_id: ID of cluster to generate replies for
            site: Site this belongs to
            account: Account to post from
            max_replies: Optional limit on replies

        Returns:
            Number of replies generated
        """
        clusters = self.queue.get_clusters()
        cluster = next((c for c in clusters if c.get('cluster_id') == cluster_id), None)

        if not cluster:
            log.warning(f"Cluster {cluster_id} not found")
            return 0

        posts = cluster.get('posts', [])
        if max_replies:
            posts = posts[:max_replies]

        count = 0
        for post in posts:
            post_text = post.get('text', '')
            post_author = post.get('author', 'unknown')
            post_url = post.get('url', '')

            if not post_url:
                continue

            reply_text = self.generate_reply(post_text, post_author, site)
            if reply_text:
                reply_id = hashlib.md5(f"{post_url}{datetime.now().isoformat()}".encode()).hexdigest()[:12]
                self.queue.add_reply(
                    reply_id=reply_id,
                    post_url=post_url,
                    post_author=post_author,
                    text=reply_text,
                    site=site,
                    account=account,
                    cluster_id=cluster_id
                )
                count += 1
                log.info(f"Generated reply for @{post_author}: {reply_text[:40]}...")

        return count

    def get_stats(self) -> dict:
        """Get reply queue statistics."""
        replies = self.queue.get_replies()
        return {
            "total": len(replies),
            "pending": len([r for r in replies if r.get('status') == 'pending']),
            "approved": len([r for r in replies if r.get('status') == 'approved']),
            "posted": len([r for r in replies if r.get('status') == 'posted']),
            "failed": len([r for r in replies if r.get('status') == 'failed'])
        }

    def show_queue(self):
        """Display current reply queue."""
        replies = self.get_approved_replies(50)

        print("\n" + "=" * 60)
        print("LINKEDIN REPLY QUEUE")
        print("=" * 60)

        print(f"\nApproved Replies: {len(replies)}")
        for r in replies:
            print(f"  - [{r['reply_id'][:8]}] @{r.get('post_author', '?')}: {r['text'][:40]}...")

        print("=" * 60)

    def run_once(self, max_replies: int = None):
        """Post all approved replies once."""
        replies = self.get_approved_replies(max_replies or 50)

        if not replies:
            print("\n[*] No approved replies to post.")
            return

        if max_replies:
            replies = replies[:max_replies]

        print(f"\n[*] Starting reply poster...")
        print(f"[*] {len(replies)} replies in queue")

        if LinkedInBot and not self.bot:
            self.bot = LinkedInBot()
            try:
                print("\n[1] Logging in...")
                if not self.bot.login():
                    print("[!] Login failed!")
                    return
            except Exception as e:
                print(f"[!] Login error: {e}")
                return

        try:
            for i, reply in enumerate(replies):
                print(f"\n[{i+1}/{len(replies)}] Processing reply...")

                self.post_reply(reply)

                # Check if browser died
                if not self._is_browser_alive():
                    log.warning("Browser died - stopping")
                    break

                # Delay between replies (skip after last)
                if i < len(replies) - 1:
                    delay = random.uniform(20, 45)  # 20-45 sec between replies
                    print(f"[*] Waiting {delay:.0f}s before next reply...")
                    time.sleep(delay)

            print(f"\n{'=' * 60}")
            print(f"DONE! Posted: {self.posted_count} | Failed: {self.failed_count}")
            print(f"{'=' * 60}")

        finally:
            self._cleanup_bot()


def main():
    _setup_windows_encoding()
    import argparse

    parser = argparse.ArgumentParser(description="LinkedIn Reply Poster")
    parser.add_argument('action', choices=['queue', 'post', 'generate', 'stats'],
                        help="queue=show queue, post=post approved, generate=generate for cluster")
    parser.add_argument('--max', type=int, help="Max replies to post/generate")
    parser.add_argument('--cluster-id', help="Cluster ID for generate action")
    parser.add_argument('--site', help="Site (required for generate)")
    parser.add_argument('--account', default='main', help="Account name")

    args = parser.parse_args()
    poster = ReplyPoster()

    if args.action == 'queue':
        poster.show_queue()
    elif args.action == 'post':
        poster.run_once(args.max)
    elif args.action == 'generate':
        if not args.cluster_id or not args.site:
            print("Error: --cluster-id and --site required for generate")
            return
        count = poster.generate_replies_for_cluster(
            args.cluster_id, args.site, args.account, args.max
        )
        print(f"Generated {count} replies")
    elif args.action == 'stats':
        stats = poster.get_stats()
        print(f"Replies: {stats['total']} total | {stats['approved']} approved | {stats['posted']} posted")


if __name__ == "__main__":
    main()

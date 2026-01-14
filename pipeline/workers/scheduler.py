"""
Scheduler Worker - Manages LinkedIn post scheduling and posting.
Integrates with linkedin_bot.py for actual posting.
"""
import sys
import time
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager, DraftStatus

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None


class PostScheduler:
    """Schedules and posts approved LinkedIn drafts."""

    def __init__(self, queues_dir: Path = None, bot=None):
        """Initialize scheduler.

        Args:
            queues_dir: Directory for queue files
            bot: Optional LinkedInBot instance (for testing)
        """
        self.bot = bot
        self.queue = QueueManager(queues_dir=queues_dir)

    def _ensure_bot(self):
        """Initialize bot if not provided."""
        if not self.bot and LinkedInBot:
            self.bot = LinkedInBot()
            self.bot.login()

    def approve_draft(self, draft_id: str) -> bool:
        """Approve a draft for scheduling.

        Args:
            draft_id: Draft ID to approve

        Returns:
            True if approved
        """
        self.queue.approve_draft(draft_id)
        print(f"[Scheduler] Draft {draft_id} approved.")
        return True

    def approve_all_pending(self, site: str = None) -> int:
        """Approve all pending drafts.

        Args:
            site: Optional site filter

        Returns:
            Count of drafts approved
        """
        pending = self.queue.get_drafts(status=DraftStatus.PENDING)

        if site:
            pending = [d for d in pending if d.get('site') == site]

        for d in pending:
            self.queue.approve_draft(d['draft_id'])

        print(f"[Scheduler] Approved {len(pending)} drafts.")
        return len(pending)

    def schedule_draft(self, draft_id: str, when: datetime = None) -> bool:
        """Schedule a draft for posting.

        Args:
            draft_id: The draft to schedule
            when: Datetime to post. Defaults to now + random 1-30 min

        Returns:
            True if scheduled
        """
        if when is None:
            # Random delay 1-30 minutes
            delay = random.randint(1, 30)
            when = datetime.now() + timedelta(minutes=delay)

        self.queue.schedule_draft(draft_id, when.isoformat())
        print(f"[Scheduler] Scheduled {draft_id} for {when.strftime('%H:%M')}")
        return True

    def schedule_batch(self, draft_ids: List[str], start_time: datetime = None,
                       interval_minutes: int = 60) -> int:
        """Schedule multiple drafts with intervals.

        Args:
            draft_ids: List of draft IDs to schedule
            start_time: When to start posting. Defaults to now + 5min
            interval_minutes: Minutes between posts

        Returns:
            Count scheduled
        """
        if start_time is None:
            start_time = datetime.now() + timedelta(minutes=5)

        scheduled = 0
        for i, draft_id in enumerate(draft_ids):
            post_time = start_time + timedelta(minutes=i * interval_minutes)
            if self.schedule_draft(draft_id, post_time):
                scheduled += 1

        print(f"[Scheduler] Scheduled {scheduled} posts, starting at {start_time.strftime('%H:%M')}")
        return scheduled

    def post_now(self, draft_id: str) -> Optional[str]:
        """Post a draft immediately.

        Args:
            draft_id: Draft to post

        Returns:
            Post URL if successful, None if failed
        """
        self._ensure_bot()

        # Get draft
        drafts = self.queue.get_drafts()
        draft = next((d for d in drafts if d['draft_id'] == draft_id), None)

        if not draft:
            print(f"[Scheduler] Draft {draft_id} not found.")
            return None

        print(f"[Scheduler] Posting: {draft['text'][:50]}...")

        try:
            post_url = None
            if self.bot and hasattr(self.bot, 'post'):
                post_url = self.bot.post(draft['text'])

            if post_url:
                self.queue.mark_posted(draft_id, post_url)
                print(f"[Scheduler] Posted! URL: {post_url}")
                return post_url
            else:
                print(f"[Scheduler] Post failed - no URL returned")
                return None
        except Exception as e:
            print(f"[Scheduler] Post failed: {e}")
            return None

    def get_due_posts(self) -> List[dict]:
        """Get posts that are due for posting.

        Returns:
            List of due scheduled posts
        """
        return self.queue.get_due_posts()

    def process_due_posts(self) -> int:
        """Process all posts that are due for posting.

        Returns:
            Count of successful posts
        """
        due = self.get_due_posts()
        if not due:
            print("[Scheduler] No posts due.")
            return 0

        print(f"[Scheduler] {len(due)} posts due. Starting...")
        self._ensure_bot()

        posted = 0
        for post in due:
            url = self.post_now(post['draft_id'])
            if url:
                posted += 1
            else:
                # Mark as failed
                self._mark_scheduled_failed(post['draft_id'])

            # Delay between posts (anti-spam)
            if posted < len(due):
                delay = random.randint(30, 90)
                print(f"[Scheduler] Waiting {delay}s before next post...")
                time.sleep(delay)

        print(f"[Scheduler] Done. Posted {posted}/{len(due)} posts.")
        return posted

    def _mark_scheduled_failed(self, draft_id: str):
        """Mark a scheduled post as failed."""
        scheduled_data = self.queue._read_json(self.queue.scheduled_file)
        for p in scheduled_data.get('scheduled', []):
            if p['draft_id'] == draft_id:
                p['status'] = 'failed'
                p['failed_at'] = datetime.now().isoformat()
                break
        self.queue._write_json(self.queue.scheduled_file, scheduled_data)

    def run_daemon(self, check_interval: int = 60):
        """Run as a daemon, checking for due posts periodically.

        Args:
            check_interval: Seconds between checks
        """
        print(f"[Scheduler] Starting daemon. Checking every {check_interval}s...")
        print("[Scheduler] Press Ctrl+C to stop.\n")

        try:
            while True:
                due = self.get_due_posts()
                if due:
                    print(f"[Scheduler] {len(due)} posts due. Processing...")
                    self.process_due_posts()

                # Show next scheduled
                scheduled = self.queue._read_json(self.queue.scheduled_file)
                pending = [s for s in scheduled.get('scheduled', []) if s['status'] == 'pending']
                if pending:
                    next_post = min(pending, key=lambda x: x['scheduled_time'])
                    print(f"[Scheduler] Next post at {next_post['scheduled_time'][:16]}")

                time.sleep(check_interval)

        except KeyboardInterrupt:
            print("\n[Scheduler] Daemon stopped.")

    def show_queue(self):
        """Display the current posting queue."""
        scheduled = self.queue._read_json(self.queue.scheduled_file)
        posts = scheduled.get('scheduled', [])

        if not posts:
            print("[Scheduler] No scheduled posts.")
            return

        print(f"\n{'='*70}")
        print("SCHEDULED POSTS")
        print(f"{'='*70}")

        for status in ['pending', 'posted', 'failed']:
            filtered = [p for p in posts if p['status'] == status]
            if filtered:
                print(f"\n{status.upper()} ({len(filtered)}):")
                for p in sorted(filtered, key=lambda x: x['scheduled_time']):
                    print(f"  [{p['scheduled_time'][:16]}] {p['text'][:50]}...")
                    if p.get('post_url'):
                        print(f"    URL: {p['post_url']}")

    def get_queue_stats(self) -> dict:
        """Get queue statistics.

        Returns:
            Dict with pending, scheduled, posted counts
        """
        drafts = self.queue.get_drafts()
        scheduled_data = self.queue._read_json(self.queue.scheduled_file)
        scheduled = scheduled_data.get('scheduled', [])

        return {
            'pending': len([d for d in drafts if d.get('status') == DraftStatus.PENDING]),
            'approved': len([d for d in drafts if d.get('status') == DraftStatus.APPROVED]),
            'scheduled': len([s for s in scheduled if s.get('status') == 'pending']),
            'posted': len([s for s in scheduled if s.get('status') == 'posted']),
            'failed': len([s for s in scheduled if s.get('status') == 'failed'])
        }

    def close(self):
        """Close the browser."""
        if self.bot and hasattr(self.bot, 'close'):
            self.bot.close()


def main():
    """CLI for scheduler."""
    import argparse
    parser = argparse.ArgumentParser(description="Schedule and post LinkedIn posts")
    parser.add_argument('action', choices=['approve', 'schedule', 'post', 'process', 'daemon', 'queue', 'stats'])
    parser.add_argument('--draft-id', help="Draft ID for approve/schedule/post")
    parser.add_argument('--all', action='store_true', help="Approve all pending")
    parser.add_argument('--site', help="Filter by site")
    parser.add_argument('--interval', type=int, default=60, help="Daemon check interval (seconds)")

    args = parser.parse_args()
    scheduler = PostScheduler()

    try:
        if args.action == 'approve':
            if args.all:
                scheduler.approve_all_pending(site=args.site)
            elif args.draft_id:
                scheduler.approve_draft(args.draft_id)
            else:
                print("Error: --draft-id or --all required")

        elif args.action == 'schedule':
            if args.draft_id:
                scheduler.schedule_draft(args.draft_id)
            else:
                # Schedule all approved but unscheduled
                drafts = scheduler.queue.get_drafts(status=DraftStatus.APPROVED)
                if args.site:
                    drafts = [d for d in drafts if d.get('site') == args.site]
                if drafts:
                    scheduler.schedule_batch([d['draft_id'] for d in drafts])
                else:
                    print("No approved drafts to schedule")

        elif args.action == 'post':
            if args.draft_id:
                scheduler.post_now(args.draft_id)
            else:
                print("Error: --draft-id required")

        elif args.action == 'process':
            scheduler.process_due_posts()

        elif args.action == 'daemon':
            scheduler.run_daemon(args.interval)

        elif args.action == 'queue':
            scheduler.show_queue()

        elif args.action == 'stats':
            stats = scheduler.get_queue_stats()
            print(f"Pending: {stats['pending']}")
            print(f"Approved: {stats['approved']}")
            print(f"Scheduled: {stats['scheduled']}")
            print(f"Posted: {stats['posted']}")
            print(f"Failed: {stats['failed']}")

    finally:
        scheduler.close()


if __name__ == "__main__":
    main()

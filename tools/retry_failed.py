"""
Retry Failed - Retry failed posts, replies, and connections.
"""
import sys
from pathlib import Path
from datetime import datetime

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.queues.queue_manager import QueueManager, DraftStatus


class FailedRetrier:
    """Handles retrying failed operations."""

    def __init__(self, queues_dir: Path = None):
        """Initialize retrier.

        Args:
            queues_dir: Optional queues directory
        """
        self.queue = QueueManager(queues_dir=queues_dir)

    def get_failed_drafts(self) -> list:
        """Get all failed drafts."""
        drafts = self.queue.get_drafts()
        return [d for d in drafts if d.get('status') == DraftStatus.FAILED]

    def get_failed_replies(self) -> list:
        """Get all failed replies."""
        return self.queue.get_replies(status='failed')

    def retry_draft(self, draft_id: str) -> bool:
        """Reset a failed draft to pending status.

        Args:
            draft_id: Draft to retry

        Returns:
            True if reset successfully
        """
        drafts_file = self.queue.drafts_file
        data = self.queue._read_json(drafts_file)

        for draft in data.get('drafts', []):
            if draft['draft_id'] == draft_id:
                if draft.get('status') == DraftStatus.FAILED:
                    draft['status'] = DraftStatus.PENDING
                    draft['retried_at'] = datetime.now().isoformat()
                    draft.pop('error', None)
                    self.queue._write_json(drafts_file, data)
                    print(f"[RetryFailed] Reset draft {draft_id} to pending")
                    return True
        return False

    def retry_reply(self, reply_id: str) -> bool:
        """Reset a failed reply to pending status.

        Args:
            reply_id: Reply to retry

        Returns:
            True if reset successfully
        """
        replies_file = self.queue.queues_dir / "replies_queue.json"
        data = self.queue._read_json(replies_file)

        for reply in data.get('replies', []):
            if reply['reply_id'] == reply_id:
                if reply.get('status') == 'failed':
                    reply['status'] = 'pending'
                    reply['retried_at'] = datetime.now().isoformat()
                    reply.pop('error', None)
                    self.queue._write_json(replies_file, data)
                    print(f"[RetryFailed] Reset reply {reply_id} to pending")
                    return True
        return False

    def retry_all_drafts(self) -> int:
        """Retry all failed drafts.

        Returns:
            Count of retried drafts
        """
        failed = self.get_failed_drafts()
        retried = 0

        for draft in failed:
            if self.retry_draft(draft['draft_id']):
                retried += 1

        print(f"[RetryFailed] Retried {retried} failed drafts")
        return retried

    def retry_all_replies(self) -> int:
        """Retry all failed replies.

        Returns:
            Count of retried replies
        """
        failed = self.get_failed_replies()
        retried = 0

        for reply in failed:
            if self.retry_reply(reply['reply_id']):
                retried += 1

        print(f"[RetryFailed] Retried {retried} failed replies")
        return retried

    def show_failed(self):
        """Display all failed items."""
        failed_drafts = self.get_failed_drafts()
        failed_replies = self.get_failed_replies()

        print("\n" + "=" * 60)
        print("FAILED ITEMS")
        print("=" * 60)

        if failed_drafts:
            print(f"\nFAILED DRAFTS ({len(failed_drafts)}):")
            for d in failed_drafts:
                print(f"  [{d['draft_id']}] {d.get('text', '')[:40]}...")
                if d.get('error'):
                    print(f"    Error: {d['error']}")
        else:
            print("\nNo failed drafts")

        if failed_replies:
            print(f"\nFAILED REPLIES ({len(failed_replies)}):")
            for r in failed_replies:
                print(f"  [{r['reply_id']}] {r.get('text', '')[:40]}...")
                if r.get('error'):
                    print(f"    Error: {r['error']}")
        else:
            print("\nNo failed replies")

        print("=" * 60 + "\n")


def main():
    """CLI entry point."""
    import argparse
    parser = argparse.ArgumentParser(description="Retry failed operations")
    parser.add_argument('action', choices=['show', 'retry-drafts', 'retry-replies', 'retry-all'])
    parser.add_argument('--draft-id', help="Specific draft to retry")
    parser.add_argument('--reply-id', help="Specific reply to retry")

    args = parser.parse_args()
    retrier = FailedRetrier()

    if args.action == 'show':
        retrier.show_failed()

    elif args.action == 'retry-drafts':
        if args.draft_id:
            retrier.retry_draft(args.draft_id)
        else:
            retrier.retry_all_drafts()

    elif args.action == 'retry-replies':
        if args.reply_id:
            retrier.retry_reply(args.reply_id)
        else:
            retrier.retry_all_replies()

    elif args.action == 'retry-all':
        retrier.retry_all_drafts()
        retrier.retry_all_replies()


if __name__ == "__main__":
    main()

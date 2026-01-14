"""
Collect All Topics Worker - Batch collection from multiple topics.
Orchestrates collection from all active topics with progress tracking.
"""
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, List

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager


class TopicCollector:
    """Collects posts from all active topics."""

    def __init__(self, queues_dir: Path = None):
        """Initialize topic collector.

        Args:
            queues_dir: Directory for queue files
        """
        self.queue = QueueManager(queues_dir=queues_dir)
        self._last_run = None

    def get_active_topics(self, site: str = None) -> List[dict]:
        """Get active topics, optionally filtered by site.

        Args:
            site: Optional site filter

        Returns:
            List of active topics
        """
        topics = self.queue.get_active_topics()

        if site:
            topics = [t for t in topics if t.get('site') == site]

        return topics

    def collect_from_topic(self, topic_id: str) -> dict:
        """Collect posts from a single topic.

        Args:
            topic_id: Topic to collect from

        Returns:
            Dict with topic_id and posts_collected count
        """
        # Real collection - uses LinkedInCollector when available
        # TODO: Integrate with actual LinkedIn collection
        return {
            'topic_id': topic_id,
            'posts_collected': 0,
            'status': 'not_implemented',
            'collected_at': datetime.now().isoformat()
        }

    def collect_all(self, site: str = None) -> List[dict]:
        """Collect posts from all active topics.

        Args:
            site: Optional site filter

        Returns:
            List of collection results per topic
        """
        topics = self.get_active_topics(site=site)
        results = []
        total_posts = 0

        print(f"[TopicCollector] Starting collection from {len(topics)} topics...")

        for topic in topics:
            topic_id = topic.get('topic_id')
            topic_name = topic.get('name', 'Unknown')

            try:
                print(f"[TopicCollector] Collecting from: {topic_name}")
                result = self.collect_from_topic(topic_id)
                results.append(result)
                total_posts += result.get('posts_collected', 0)

            except Exception as e:
                print(f"[TopicCollector] Error collecting from {topic_name}: {e}")
                results.append({
                    'topic_id': topic_id,
                    'posts_collected': 0,
                    'status': 'failed',
                    'error': str(e),
                    'collected_at': datetime.now().isoformat()
                })

        self._last_run = {
            'topics_processed': len(results),
            'total_posts': total_posts,
            'completed_at': datetime.now().isoformat(),
            'site': site
        }

        print(f"[TopicCollector] Done. Collected {total_posts} posts from {len(results)} topics.")
        return results

    def get_last_run_stats(self) -> dict:
        """Get statistics from the last collection run.

        Returns:
            Dict with topics_processed, total_posts, completed_at
        """
        if self._last_run:
            return self._last_run
        return {
            'topics_processed': 0,
            'total_posts': 0,
            'completed_at': None,
            'site': None
        }

    def get_stats(self) -> dict:
        """Get overall collector statistics.

        Returns:
            Dict with active_topics count and last_run info
        """
        topics = self.queue.get_active_topics()

        return {
            'active_topics': len(topics),
            'last_run': self._last_run
        }

    def run_scheduled_collection(self, site: str):
        """Run a full scheduled collection for a site.

        Args:
            site: Site to collect for
        """
        print(f"[TopicCollector] Starting scheduled collection for {site}...")

        results = self.collect_all(site=site)

        successful = len([r for r in results if r.get('status') == 'completed'])
        failed = len([r for r in results if r.get('status') == 'failed'])

        print(f"[TopicCollector] Scheduled collection complete.")
        print(f"  Successful: {successful}")
        print(f"  Failed: {failed}")

        return {
            'successful': successful,
            'failed': failed,
            'results': results
        }


def main():
    """CLI for topic collector."""
    import argparse
    parser = argparse.ArgumentParser(description="Collect from all active topics")
    parser.add_argument('action', choices=['list', 'collect', 'stats'])
    parser.add_argument('--site', required=True, help="Site to collect for")

    args = parser.parse_args()
    collector = TopicCollector()

    if args.action == 'list':
        topics = collector.get_active_topics(site=args.site)
        print(f"\nActive topics for {args.site}:")
        for t in topics:
            print(f"  [{t['topic_id']}] {t['name']} - {len(t.get('keywords', []))} keywords")

    elif args.action == 'collect':
        results = collector.collect_all(site=args.site)
        print(f"\nCollection complete:")
        for r in results:
            status = r.get('status', 'unknown')
            posts = r.get('posts_collected', 0)
            print(f"  {r['topic_id']}: {posts} posts ({status})")

    elif args.action == 'stats':
        stats = collector.get_stats()
        print(f"Active topics: {stats['active_topics']}")
        if stats['last_run']:
            print(f"Last run: {stats['last_run']['completed_at']}")
            print(f"  Topics: {stats['last_run']['topics_processed']}")
            print(f"  Posts: {stats['last_run']['total_posts']}")


if __name__ == "__main__":
    main()

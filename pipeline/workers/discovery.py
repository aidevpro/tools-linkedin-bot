"""
Topic Discovery Worker - Discovers new topics from collected posts.
Manages discovery sessions and topic extraction workflow.
"""
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, List
import re

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager


class TopicDiscovery:
    """Discovers new topics from LinkedIn posts."""

    def __init__(self, queues_dir: Path = None):
        """Initialize discovery worker.

        Args:
            queues_dir: Directory for queue files
        """
        self.queue = QueueManager(queues_dir=queues_dir)
        self._session_posts = {}  # session_id -> [post_ids]

    def start_session(self, source_topic: str, site: str) -> str:
        """Start a new discovery session.

        Args:
            source_topic: The topic being explored
            site: REQUIRED - Site context

        Returns:
            session_id

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("site is required for start_session")

        session_id = self.queue.create_discovery_session(source_topic, site)
        self._session_posts[session_id] = []
        print(f"[Discovery] Started session {session_id} for topic: {source_topic}")
        return session_id

    def end_session(self, session_id: str):
        """End a discovery session.

        Args:
            session_id: Session to end
        """
        self.queue.update_discovery_session(session_id, status='completed')
        print(f"[Discovery] Ended session {session_id}")

    def list_sessions(self, status: str = None) -> List[dict]:
        """List discovery sessions.

        Args:
            status: Optional status filter ('active', 'completed')

        Returns:
            List of sessions
        """
        return self.queue.get_discovery_sessions(status=status)

    def extract_topics(self, session_id: str, seed_keywords: List[str]) -> List[dict]:
        """Extract topics from posts using seed keywords.

        Args:
            session_id: Session for context
            seed_keywords: Keywords to look for

        Returns:
            List of extracted topics with relevance scores
        """
        posts = self.queue.get_posts()
        extracted = []

        for kw in seed_keywords:
            pattern = re.compile(re.escape(kw), re.IGNORECASE)
            matching_posts = [p for p in posts if pattern.search(p.get('text', ''))]

            if matching_posts:
                # Calculate relevance based on frequency and engagement
                total_engagement = sum(
                    p.get('likes', 0) + p.get('comments', 0)
                    for p in matching_posts
                )
                relevance = min(1.0, len(matching_posts) / 10 + total_engagement / 1000)

                extracted.append({
                    'name': kw.title(),
                    'keywords': [kw],
                    'post_count': len(matching_posts),
                    'relevance_score': round(relevance, 2)
                })

        print(f"[Discovery] Extracted {len(extracted)} topics from {len(posts)} posts")
        return extracted

    def save_topic(self, session_id: str, topic: dict) -> str:
        """Save a discovered topic.

        Args:
            session_id: Session that discovered this topic
            topic: Topic data (name, keywords, relevance_score)

        Returns:
            topic_id
        """
        topic_id = self.queue.save_discovered_topic(session_id, topic)
        print(f"[Discovery] Saved topic: {topic.get('name')} ({topic_id})")
        return topic_id

    def list_topics(self, session_id: str = None, approved_only: bool = False) -> List[dict]:
        """List discovered topics.

        Args:
            session_id: Optional filter by session
            approved_only: Only return approved topics

        Returns:
            List of discovered topics
        """
        return self.queue.get_discovered_topics(
            session_id=session_id,
            approved_only=approved_only
        )

    def approve_topic(self, topic_id: str):
        """Approve a discovered topic for use.

        Args:
            topic_id: Topic to approve
        """
        self.queue.approve_topic(topic_id)
        print(f"[Discovery] Approved topic {topic_id}")

    def reject_topic(self, topic_id: str):
        """Reject a discovered topic.

        Args:
            topic_id: Topic to reject
        """
        self.queue.reject_topic(topic_id)
        print(f"[Discovery] Rejected topic {topic_id}")

    def get_session_posts(self, session_id: str) -> List[dict]:
        """Get posts associated with a session.

        Args:
            session_id: Session ID

        Returns:
            List of posts
        """
        post_ids = self._session_posts.get(session_id, [])
        if not post_ids:
            return []

        posts = self.queue.get_posts()
        return [p for p in posts if p.get('post_id') in post_ids]

    def add_post_to_session(self, session_id: str, post_id: str):
        """Track a post as part of a discovery session.

        Args:
            session_id: Session ID
            post_id: Post ID to add
        """
        if session_id not in self._session_posts:
            self._session_posts[session_id] = []

        if post_id not in self._session_posts[session_id]:
            self._session_posts[session_id].append(post_id)
            self.queue.update_discovery_session(
                session_id,
                posts_collected=len(self._session_posts[session_id])
            )

    def get_stats(self) -> dict:
        """Get discovery statistics.

        Returns:
            Dict with sessions_total, topics_discovered, etc.
        """
        sessions = self.queue.get_discovery_sessions()
        topics = self.queue.get_discovered_topics()

        return {
            'sessions_total': len(sessions),
            'sessions_active': len([s for s in sessions if s.get('status') == 'active']),
            'sessions_completed': len([s for s in sessions if s.get('status') == 'completed']),
            'topics_discovered': len(topics),
            'topics_approved': len([t for t in topics if t.get('status') == 'approved']),
            'topics_pending': len([t for t in topics if t.get('status') == 'pending'])
        }

    def run_discovery(self, source_topic: str, site: str, keywords: List[str]) -> dict:
        """Run a full discovery workflow.

        Args:
            source_topic: Topic to explore
            site: Site context
            keywords: Keywords to search for

        Returns:
            Dict with session_id and discovered topics
        """
        session_id = self.start_session(source_topic, site)

        try:
            topics = self.extract_topics(session_id, keywords)

            saved_topics = []
            for topic in topics:
                topic_id = self.save_topic(session_id, topic)
                saved_topics.append({'topic_id': topic_id, **topic})

            self.end_session(session_id)

            return {
                'session_id': session_id,
                'topics': saved_topics,
                'status': 'completed'
            }

        except Exception as e:
            print(f"[Discovery] Error: {e}")
            self.queue.update_discovery_session(session_id, status='failed', error=str(e))
            return {
                'session_id': session_id,
                'topics': [],
                'status': 'failed',
                'error': str(e)
            }


def main():
    """CLI for discovery worker."""
    import argparse
    parser = argparse.ArgumentParser(description="Discover new topics from posts")
    parser.add_argument('action', choices=['start', 'end', 'list', 'extract', 'approve', 'reject', 'stats'])
    parser.add_argument('--topic', help="Source topic for session")
    parser.add_argument('--site', required=True, help="Site context")
    parser.add_argument('--session-id', help="Session ID")
    parser.add_argument('--topic-id', help="Topic ID for approve/reject")
    parser.add_argument('--keywords', nargs='+', help="Keywords to search")

    args = parser.parse_args()
    discovery = TopicDiscovery()

    if args.action == 'start':
        if args.topic:
            session_id = discovery.start_session(args.topic, args.site)
            print(f"Session ID: {session_id}")
        else:
            print("Error: --topic required")

    elif args.action == 'end':
        if args.session_id:
            discovery.end_session(args.session_id)
        else:
            print("Error: --session-id required")

    elif args.action == 'list':
        sessions = discovery.list_sessions()
        for s in sessions:
            print(f"[{s['session_id']}] {s['source_topic']} - {s['status']}")

    elif args.action == 'extract':
        if args.session_id and args.keywords:
            topics = discovery.extract_topics(args.session_id, args.keywords)
            for t in topics:
                print(f"  {t['name']}: {t['relevance_score']}")
        else:
            print("Error: --session-id and --keywords required")

    elif args.action == 'approve':
        if args.topic_id:
            discovery.approve_topic(args.topic_id)
        else:
            print("Error: --topic-id required")

    elif args.action == 'reject':
        if args.topic_id:
            discovery.reject_topic(args.topic_id)
        else:
            print("Error: --topic-id required")

    elif args.action == 'stats':
        stats = discovery.get_stats()
        for k, v in stats.items():
            print(f"{k}: {v}")


if __name__ == "__main__":
    main()

"""
TDD Tests for Topic Discovery Worker.

Tests ensure:
1. Discovery session management
2. Topic extraction from posts
3. Topic approval workflow
4. Site segmentation
"""
import pytest
import sys
from pathlib import Path
from datetime import datetime

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestDiscoveryInit:
    """Test TopicDiscovery initialization."""

    def test_discovery_can_be_initialized(self, tmp_path):
        """Should create discovery worker without error."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        assert discovery is not None

    def test_discovery_has_queue_manager(self, tmp_path):
        """Discovery should have queue manager."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        assert discovery.queue is not None


class TestSessionManagement:
    """Test discovery session management."""

    def test_start_session(self, tmp_path):
        """Should start a new discovery session."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI Tools", "testsite")

        assert session_id is not None

    def test_start_session_requires_site(self, tmp_path):
        """Should raise error without site."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        with pytest.raises(ValueError, match="site"):
            discovery.start_session("AI Tools", "")

    def test_list_sessions(self, tmp_path):
        """Should list all sessions."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        discovery.start_session("Topic 1", "testsite")
        discovery.start_session("Topic 2", "testsite")

        sessions = discovery.list_sessions()
        assert len(sessions) == 2

    def test_end_session(self, tmp_path):
        """Should end a session."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("Topic", "testsite")
        discovery.end_session(session_id)

        sessions = discovery.list_sessions(status='completed')
        assert len(sessions) == 1


class TestTopicExtraction:
    """Test topic extraction from posts."""

    def test_extract_topics_from_posts(self, tmp_path):
        """Should extract topics from collected posts."""
        from pipeline.workers.discovery import TopicDiscovery
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1",
            text="AI and machine learning are transforming software development",
            author="tech_author",
            author_url="https://linkedin.com/in/tech",
            likes=100,
            comments=20,
            reposts=5,
            url="https://linkedin.com/post/1",
            collected_at=datetime.now().isoformat(),
            site="testsite"
        )
        qm.add_post(post)

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI", "testsite")
        topics = discovery.extract_topics(session_id, ["AI", "machine learning", "software"])

        assert len(topics) >= 1

    def test_save_discovered_topic(self, tmp_path):
        """Should save discovered topic."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI", "testsite")

        topic_id = discovery.save_topic(session_id, {
            "name": "LLM Development",
            "keywords": ["LLM", "GPT", "Claude"],
            "relevance_score": 0.85
        })

        assert topic_id is not None


class TestTopicApproval:
    """Test topic approval workflow."""

    def test_list_discovered_topics(self, tmp_path):
        """Should list topics discovered in session."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI", "testsite")
        discovery.save_topic(session_id, {"name": "Topic 1", "keywords": ["k1"]})
        discovery.save_topic(session_id, {"name": "Topic 2", "keywords": ["k2"]})

        topics = discovery.list_topics(session_id)
        assert len(topics) == 2

    def test_approve_topic(self, tmp_path):
        """Should approve a discovered topic."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI", "testsite")
        topic_id = discovery.save_topic(session_id, {"name": "Topic", "keywords": ["k"]})

        discovery.approve_topic(topic_id)

        topics = discovery.list_topics(approved_only=True)
        assert len(topics) == 1

    def test_reject_topic(self, tmp_path):
        """Should reject a discovered topic."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI", "testsite")
        topic_id = discovery.save_topic(session_id, {"name": "Topic", "keywords": ["k"]})

        discovery.reject_topic(topic_id)

        topics = discovery.queue.get_discovered_topics()
        assert topics[0]['status'] == 'rejected'


class TestSessionPosts:
    """Test session post management."""

    def test_get_session_posts(self, tmp_path):
        """Should get posts collected during session."""
        from pipeline.workers.discovery import TopicDiscovery
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1",
            text="Test post about AI",
            author="author",
            author_url="https://linkedin.com/in/author",
            likes=50,
            comments=10,
            reposts=2,
            url="https://linkedin.com/post/1",
            collected_at=datetime.now().isoformat(),
            site="testsite"
        )
        qm.add_post(post)

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI", "testsite")

        posts = discovery.get_session_posts(session_id)
        # Should return posts (may be empty if no filter applied yet)
        assert isinstance(posts, list)

    def test_add_posts_to_session(self, tmp_path):
        """Should track posts added to a session."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        session_id = discovery.start_session("AI", "testsite")

        discovery.add_post_to_session(session_id, "post_1")
        discovery.add_post_to_session(session_id, "post_2")

        sessions = discovery.list_sessions()
        session = next(s for s in sessions if s['session_id'] == session_id)
        assert session.get('posts_collected', 0) >= 2


class TestDiscoveryStats:
    """Test discovery statistics."""

    def test_get_discovery_stats(self, tmp_path):
        """Should return discovery statistics."""
        from pipeline.workers.discovery import TopicDiscovery

        discovery = TopicDiscovery(queues_dir=tmp_path)
        discovery.start_session("Topic 1", "testsite")

        stats = discovery.get_stats()

        assert 'sessions_total' in stats
        assert 'topics_discovered' in stats


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

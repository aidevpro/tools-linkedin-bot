"""
TDD Tests for Collect All Topics Worker.

Tests ensure:
1. Batch collection from multiple topics
2. Site-specific collection
3. Progress tracking
4. Error handling
"""
import pytest
import sys
from pathlib import Path
from datetime import datetime

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestCollectAllTopicsInit:
    """Test TopicCollector initialization."""

    def test_collector_can_be_initialized(self, tmp_path):
        """Should create collector without error."""
        from pipeline.workers.collect_all_topics import TopicCollector

        collector = TopicCollector(queues_dir=tmp_path)
        assert collector is not None

    def test_collector_has_queue_manager(self, tmp_path):
        """Collector should have queue manager."""
        from pipeline.workers.collect_all_topics import TopicCollector

        collector = TopicCollector(queues_dir=tmp_path)
        assert collector.queue is not None


class TestTopicListing:
    """Test topic listing functionality."""

    def test_get_active_topics(self, tmp_path):
        """Should get active topics."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("AI Tools", ["AI", "tools"], "testsite")
        qm.add_topic("ML News", ["ML", "news"], "testsite")

        collector = TopicCollector(queues_dir=tmp_path)
        topics = collector.get_active_topics()

        assert len(topics) == 2

    def test_filter_topics_by_site(self, tmp_path):
        """Should filter topics by site."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Topic A", ["a"], "site_a")
        qm.add_topic("Topic B", ["b"], "site_b")

        collector = TopicCollector(queues_dir=tmp_path)
        topics = collector.get_active_topics(site="site_a")

        assert len(topics) == 1
        assert topics[0]['name'] == "Topic A"


class TestBatchCollection:
    """Test batch collection from topics."""

    def test_collect_from_topic(self, tmp_path):
        """Should collect posts from a single topic."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        topic_id = qm.add_topic("AI", ["artificial intelligence"], "testsite")

        collector = TopicCollector(queues_dir=tmp_path)
        # Collection (real operation)
        result = collector.collect_from_topic(topic_id)

        assert 'posts_collected' in result
        assert result['topic_id'] == topic_id

    def test_collect_all_topics(self, tmp_path):
        """Should collect from all active topics."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Topic 1", ["kw1"], "testsite")
        qm.add_topic("Topic 2", ["kw2"], "testsite")

        collector = TopicCollector(queues_dir=tmp_path)
        results = collector.collect_all(site="testsite")

        assert len(results) == 2

    def test_collect_all_respects_site(self, tmp_path):
        """Should only collect from specified site."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Topic A", ["a"], "site_a")
        qm.add_topic("Topic B", ["b"], "site_b")

        collector = TopicCollector(queues_dir=tmp_path)
        results = collector.collect_all(site="site_a")

        assert len(results) == 1


class TestProgressTracking:
    """Test collection progress tracking."""

    def test_track_collection_progress(self, tmp_path):
        """Should track progress during collection."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Topic", ["kw"], "testsite")

        collector = TopicCollector(queues_dir=tmp_path)
        collector.collect_all(site="testsite", mock=True)

        progress = collector.get_last_run_stats()
        assert 'topics_processed' in progress
        assert 'total_posts' in progress

    def test_get_collection_stats(self, tmp_path):
        """Should return overall collection statistics."""
        from pipeline.workers.collect_all_topics import TopicCollector

        collector = TopicCollector(queues_dir=tmp_path)
        stats = collector.get_stats()

        assert 'active_topics' in stats
        assert 'last_run' in stats


class TestErrorHandling:
    """Test error handling during collection."""

    def test_skip_inactive_topics(self, tmp_path):
        """Should skip inactive topics."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Active", ["a"], "testsite")
        inactive_id = qm.add_topic("Inactive", ["b"], "testsite")
        qm.toggle_topic_active(inactive_id)

        collector = TopicCollector(queues_dir=tmp_path)
        results = collector.collect_all(site="testsite")

        assert len(results) == 1

    def test_continue_on_error(self, tmp_path):
        """Should continue collecting even if one topic fails."""
        from pipeline.workers.collect_all_topics import TopicCollector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Topic 1", ["kw1"], "testsite")
        qm.add_topic("Topic 2", ["kw2"], "testsite")

        collector = TopicCollector(queues_dir=tmp_path)
        # Even if one fails, should process all
        results = collector.collect_all(site="testsite")

        assert len(results) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

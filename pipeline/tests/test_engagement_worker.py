"""
TDD Tests for LinkedIn Engagement Worker.

Tests ensure:
1. Like queue management (add/remove/process)
2. Connection request queue management
3. Rate limiting behavior
4. Site segmentation
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, MagicMock

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestEngagementWorkerInit:
    """Test EngagementWorker initialization."""

    def test_worker_can_be_initialized(self, tmp_path):
        """Should create worker without error."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        assert worker is not None

    def test_worker_creates_queue_file(self, tmp_path):
        """Should create likes_queue.json if missing."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        assert (tmp_path / "likes_queue.json").exists()

    def test_queue_file_has_correct_structure(self, tmp_path):
        """Queue file should have to_like, liked, stats."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        with open(tmp_path / "likes_queue.json") as f:
            data = json.load(f)

        assert "to_like" in data
        assert "liked" in data
        assert "stats" in data


class TestAddPostToLike:
    """Test adding posts to like queue."""

    def test_add_post_to_like_queue(self, tmp_path):
        """Should add post URL to queue."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        result = worker.add_post_to_like(
            post_url="https://linkedin.com/feed/update/123",
            site="testsite"
        )

        assert result is True

    def test_add_post_requires_site(self, tmp_path):
        """Should raise ValueError without site."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            worker.add_post_to_like(
                post_url="https://linkedin.com/feed/update/123",
                site=""
            )

    def test_add_duplicate_post_returns_false(self, tmp_path):
        """Should return False for duplicate URL."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        worker.add_post_to_like("https://linkedin.com/feed/update/123", site="testsite")
        result = worker.add_post_to_like("https://linkedin.com/feed/update/123", site="testsite")

        assert result is False

    def test_added_post_has_required_fields(self, tmp_path):
        """Post in queue should have url, site, added_at."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        worker.add_post_to_like("https://linkedin.com/feed/update/123", site="testsite")

        with open(tmp_path / "likes_queue.json") as f:
            data = json.load(f)

        post = data["to_like"][0]
        assert "url" in post
        assert "site" in post
        assert "added_at" in post
        assert post["site"] == "testsite"


class TestAddPostsByCriteria:
    """Test adding posts by engagement criteria."""

    def test_add_posts_from_collected(self, tmp_path):
        """Should add posts from collected_posts.json by criteria."""
        from pipeline.workers.engagement_worker import EngagementWorker

        # Create collected posts
        collected = {
            "posts": [
                {"post_id": "p1", "url": "https://linkedin.com/1", "likes": 200, "site": "testsite"},
                {"post_id": "p2", "url": "https://linkedin.com/2", "likes": 50, "site": "testsite"},
                {"post_id": "p3", "url": "https://linkedin.com/3", "likes": 300, "site": "testsite"},
            ]
        }
        with open(tmp_path / "collected_posts.json", "w") as f:
            json.dump(collected, f)

        worker = EngagementWorker(queues_dir=tmp_path)
        added = worker.add_posts_by_criteria(min_likes=100, site="testsite", limit=10)

        assert added == 2  # Only posts with likes >= 100

    def test_add_posts_respects_limit(self, tmp_path):
        """Should not add more than limit posts."""
        from pipeline.workers.engagement_worker import EngagementWorker

        collected = {
            "posts": [
                {"post_id": f"p{i}", "url": f"https://linkedin.com/{i}", "likes": 200, "site": "testsite"}
                for i in range(20)
            ]
        }
        with open(tmp_path / "collected_posts.json", "w") as f:
            json.dump(collected, f)

        worker = EngagementWorker(queues_dir=tmp_path)
        added = worker.add_posts_by_criteria(min_likes=100, site="testsite", limit=5)

        assert added == 5

    def test_add_posts_filters_by_site(self, tmp_path):
        """Should only add posts from specified site."""
        from pipeline.workers.engagement_worker import EngagementWorker

        collected = {
            "posts": [
                {"post_id": "p1", "url": "https://linkedin.com/1", "likes": 200, "site": "site_a"},
                {"post_id": "p2", "url": "https://linkedin.com/2", "likes": 200, "site": "site_b"},
            ]
        }
        with open(tmp_path / "collected_posts.json", "w") as f:
            json.dump(collected, f)

        worker = EngagementWorker(queues_dir=tmp_path)
        added = worker.add_posts_by_criteria(min_likes=100, site="site_a", limit=10)

        assert added == 1


class TestLikeFromQueue:
    """Test processing like queue."""

    @patch('pipeline.workers.engagement_worker.LinkedInBot')
    def test_like_from_queue_calls_bot(self, mock_bot_class, tmp_path):
        """Should call bot.like_post for queued posts."""
        from pipeline.workers.engagement_worker import EngagementWorker

        mock_bot = MagicMock()
        mock_bot.like_post.return_value = True
        mock_bot_class.return_value = mock_bot

        # Pre-populate queue
        queue_data = {
            "to_like": [{"url": "https://linkedin.com/1", "site": "testsite", "added_at": "2024-01-01"}],
            "liked": [],
            "stats": {}
        }
        with open(tmp_path / "likes_queue.json", "w") as f:
            json.dump(queue_data, f)

        worker = EngagementWorker(queues_dir=tmp_path, bot=mock_bot)
        liked = worker.like_from_queue(count=1, delay_min=0, delay_max=0)

        assert liked == 1
        mock_bot.like_post.assert_called_once()

    @patch('pipeline.workers.engagement_worker.LinkedInBot')
    def test_liked_posts_move_to_liked_list(self, mock_bot_class, tmp_path):
        """Successfully liked posts should move to liked list."""
        from pipeline.workers.engagement_worker import EngagementWorker

        mock_bot = MagicMock()
        mock_bot.like_post.return_value = True
        mock_bot_class.return_value = mock_bot

        queue_data = {
            "to_like": [{"url": "https://linkedin.com/1", "site": "testsite", "added_at": "2024-01-01"}],
            "liked": [],
            "stats": {}
        }
        with open(tmp_path / "likes_queue.json", "w") as f:
            json.dump(queue_data, f)

        worker = EngagementWorker(queues_dir=tmp_path, bot=mock_bot)
        worker.like_from_queue(count=1, delay_min=0, delay_max=0)

        with open(tmp_path / "likes_queue.json") as f:
            data = json.load(f)

        assert len(data["to_like"]) == 0
        assert len(data["liked"]) == 1

    @patch('pipeline.workers.engagement_worker.LinkedInBot')
    def test_failed_like_stays_in_queue(self, mock_bot_class, tmp_path):
        """Failed likes should stay in queue for retry."""
        from pipeline.workers.engagement_worker import EngagementWorker

        mock_bot = MagicMock()
        mock_bot.like_post.return_value = False
        mock_bot_class.return_value = mock_bot

        queue_data = {
            "to_like": [{"url": "https://linkedin.com/1", "site": "testsite", "added_at": "2024-01-01"}],
            "liked": [],
            "stats": {}
        }
        with open(tmp_path / "likes_queue.json", "w") as f:
            json.dump(queue_data, f)

        worker = EngagementWorker(queues_dir=tmp_path, bot=mock_bot)
        worker.like_from_queue(count=1, delay_min=0, delay_max=0)

        with open(tmp_path / "likes_queue.json") as f:
            data = json.load(f)

        assert len(data["to_like"]) == 1  # Still in queue
        assert len(data["liked"]) == 0


class TestConnectionQueue:
    """Test connection request queue management."""

    def test_add_connection_to_queue(self, tmp_path):
        """Should add profile to connection queue."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        result = worker.add_connection_to_queue(
            profile_url="https://linkedin.com/in/johndoe",
            site="testsite"
        )

        assert result is True

    def test_add_connection_requires_site(self, tmp_path):
        """Should raise ValueError without site."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            worker.add_connection_to_queue(
                profile_url="https://linkedin.com/in/johndoe",
                site=""
            )

    def test_duplicate_connection_returns_false(self, tmp_path):
        """Should return False for duplicate profile."""
        from pipeline.workers.engagement_worker import EngagementWorker

        worker = EngagementWorker(queues_dir=tmp_path)
        worker.add_connection_to_queue("https://linkedin.com/in/johndoe", site="testsite")
        result = worker.add_connection_to_queue("https://linkedin.com/in/johndoe", site="testsite")

        assert result is False


class TestGetStats:
    """Test statistics retrieval."""

    def test_get_stats_returns_counts(self, tmp_path):
        """Should return queue counts."""
        from pipeline.workers.engagement_worker import EngagementWorker

        queue_data = {
            "to_like": [{"url": "url1"}, {"url": "url2"}],
            "liked": [{"url": "url3"}],
            "stats": {"total_liked": 1}
        }
        with open(tmp_path / "likes_queue.json", "w") as f:
            json.dump(queue_data, f)

        worker = EngagementWorker(queues_dir=tmp_path)
        stats = worker.get_stats()

        assert stats["to_like"] == 2
        assert stats["liked"] == 1
        assert stats["total_liked"] == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

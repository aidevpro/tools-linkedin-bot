"""
TDD Tests for LinkedIn Reply Poster.

Tests ensure:
1. Reply queue management (CRUD)
2. Reply generation from clusters
3. Reply posting with rate limiting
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


class TestReplyQueueManager:
    """Test reply queue in QueueManager."""

    def test_add_reply_to_queue(self, tmp_path):
        """Should add reply to replies queue."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        result = qm.add_reply(
            reply_id="r123",
            post_url="https://linkedin.com/feed/update/123",
            post_author="johndoe",
            text="Great insights!",
            site="testsite",
            account="main"
        )

        assert result is True

    def test_add_reply_requires_site(self, tmp_path):
        """Should raise ValueError without site."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            qm.add_reply(
                reply_id="r123",
                post_url="https://linkedin.com/feed/update/123",
                post_author="johndoe",
                text="Great insights!",
                site="",
                account="main"
            )

    def test_add_reply_requires_account(self, tmp_path):
        """Should raise ValueError without account."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="account"):
            qm.add_reply(
                reply_id="r123",
                post_url="https://linkedin.com/feed/update/123",
                post_author="johndoe",
                text="Great insights!",
                site="testsite",
                account=""
            )

    def test_get_replies_returns_list(self, tmp_path):
        """Should return list of replies."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        replies = qm.get_replies()

        assert isinstance(replies, list)

    def test_get_approved_replies(self, tmp_path):
        """Should filter to approved replies only."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "author1", "text1", "testsite", "main")
        qm.add_reply("r2", "url2", "author2", "text2", "testsite", "main")
        qm.approve_reply("r1")

        approved = qm.get_approved_replies()

        assert len(approved) == 1
        assert approved[0]["reply_id"] == "r1"

    def test_approve_reply(self, tmp_path):
        """Should mark reply as approved."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "author1", "text1", "testsite", "main")
        qm.approve_reply("r1")

        replies = qm.get_replies()
        assert replies[0]["status"] == "approved"

    def test_mark_reply_posted(self, tmp_path):
        """Should mark reply as posted."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "author1", "text1", "testsite", "main")
        qm.mark_reply_posted("r1")

        replies = qm.get_replies()
        assert replies[0]["status"] == "posted"

    def test_mark_reply_failed(self, tmp_path):
        """Should mark reply as failed with reason."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "author1", "text1", "testsite", "main")
        qm.mark_reply_failed("r1", "Bot error")

        replies = qm.get_replies()
        assert replies[0]["status"] == "failed"
        assert "Bot error" in replies[0].get("error", "")

    def test_delete_reply(self, tmp_path):
        """Should delete reply from queue."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "author1", "text1", "testsite", "main")
        qm.delete_reply("r1")

        replies = qm.get_replies()
        assert len(replies) == 0


class TestReplyPosterInit:
    """Test ReplyPoster initialization."""

    def test_poster_can_be_initialized(self, tmp_path):
        """Should create poster without error."""
        from pipeline.post_cluster_replies import ReplyPoster

        poster = ReplyPoster(queues_dir=tmp_path)
        assert poster is not None

    def test_poster_has_queue_manager(self, tmp_path):
        """Poster should have queue manager."""
        from pipeline.post_cluster_replies import ReplyPoster

        poster = ReplyPoster(queues_dir=tmp_path)
        assert poster.queue is not None


class TestReplyPosterPost:
    """Test posting replies."""

    @patch('pipeline.post_cluster_replies.LinkedInBot')
    def test_post_reply_calls_bot(self, mock_bot_class, tmp_path):
        """Should call bot.comment_on_post for reply."""
        from pipeline.post_cluster_replies import ReplyPoster
        from pipeline.queues.queue_manager import QueueManager

        mock_bot = MagicMock()
        mock_bot.comment_on_post.return_value = True
        mock_bot_class.return_value = mock_bot

        # Setup queue
        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "https://linkedin.com/post/1", "author", "Great post!", "testsite", "main")
        qm.approve_reply("r1")

        poster = ReplyPoster(queues_dir=tmp_path, bot=mock_bot)
        reply = qm.get_approved_replies()[0]
        result = poster.post_reply(reply)

        assert result is True
        mock_bot.comment_on_post.assert_called_once()

    @patch('pipeline.post_cluster_replies.LinkedInBot')
    def test_successful_reply_marked_posted(self, mock_bot_class, tmp_path):
        """Successful reply should be marked as posted."""
        from pipeline.post_cluster_replies import ReplyPoster
        from pipeline.queues.queue_manager import QueueManager

        mock_bot = MagicMock()
        mock_bot.comment_on_post.return_value = True

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "author", "text", "testsite", "main")
        qm.approve_reply("r1")

        poster = ReplyPoster(queues_dir=tmp_path, bot=mock_bot)
        reply = qm.get_approved_replies()[0]
        poster.post_reply(reply)

        replies = qm.get_replies()
        assert replies[0]["status"] == "posted"

    @patch('pipeline.post_cluster_replies.LinkedInBot')
    def test_failed_reply_marked_failed(self, mock_bot_class, tmp_path):
        """Failed reply should be marked as failed."""
        from pipeline.post_cluster_replies import ReplyPoster
        from pipeline.queues.queue_manager import QueueManager

        mock_bot = MagicMock()
        mock_bot.comment_on_post.return_value = False

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "author", "text", "testsite", "main")
        qm.approve_reply("r1")

        poster = ReplyPoster(queues_dir=tmp_path, bot=mock_bot)
        reply = qm.get_approved_replies()[0]
        poster.post_reply(reply)

        replies = qm.get_replies()
        assert replies[0]["status"] == "failed"


class TestReplyGeneration:
    """Test generating replies from clusters."""

    @patch('pipeline.post_cluster_replies.write_reply')
    def test_generate_reply_for_post(self, mock_write_reply, tmp_path):
        """Should generate reply using GPT."""
        from pipeline.post_cluster_replies import ReplyPoster

        mock_write_reply.return_value = "Interesting perspective on this!"

        poster = ReplyPoster(queues_dir=tmp_path)
        reply_text = poster.generate_reply(
            post_text="AI is changing everything",
            post_author="johndoe",
            site="testsite"
        )

        assert reply_text is not None
        mock_write_reply.assert_called_once()

    @patch('pipeline.post_cluster_replies.write_reply')
    def test_generate_replies_for_cluster(self, mock_write_reply, tmp_path):
        """Should generate replies for all posts in cluster."""
        from pipeline.post_cluster_replies import ReplyPoster
        from pipeline.queues.queue_manager import QueueManager, Cluster
        from datetime import datetime

        mock_write_reply.return_value = "Great point!"

        # Create cluster with posts
        qm = QueueManager(queues_dir=tmp_path)
        cluster = Cluster(
            cluster_id="c1",
            theme="AI Discussion",
            summary="Posts about AI",
            why_related="All AI related",
            post_ids=["p1", "p2"],
            posts=[
                {"post_id": "p1", "text": "AI is great", "author": "user1", "url": "url1"},
                {"post_id": "p2", "text": "ML trends", "author": "user2", "url": "url2"}
            ],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_cluster(cluster)

        poster = ReplyPoster(queues_dir=tmp_path)
        count = poster.generate_replies_for_cluster("c1", site="testsite", account="main")

        assert count == 2  # One reply per post


class TestReplyStats:
    """Test reply statistics."""

    def test_get_reply_stats(self, tmp_path):
        """Should return reply queue statistics."""
        from pipeline.post_cluster_replies import ReplyPoster
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "a1", "t1", "testsite", "main")
        qm.add_reply("r2", "url2", "a2", "t2", "testsite", "main")
        qm.approve_reply("r1")

        poster = ReplyPoster(queues_dir=tmp_path)
        stats = poster.get_stats()

        assert stats["total"] == 2
        assert stats["approved"] == 1
        assert stats["pending"] == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

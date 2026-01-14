"""
TDD Tests for LinkedIn Post Scheduler.

Tests ensure:
1. Draft approval workflow
2. Scheduling with timestamps
3. Batch scheduling
4. Posting execution
5. Due post processing
6. Site segmentation
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestSchedulerInit:
    """Test PostScheduler initialization."""

    def test_scheduler_can_be_initialized(self, tmp_path):
        """Should create scheduler without error."""
        from pipeline.workers.scheduler import PostScheduler

        scheduler = PostScheduler(queues_dir=tmp_path)
        assert scheduler is not None

    def test_scheduler_has_queue_manager(self, tmp_path):
        """Scheduler should have queue manager."""
        from pipeline.workers.scheduler import PostScheduler

        scheduler = PostScheduler(queues_dir=tmp_path)
        assert scheduler.queue is not None


class TestDraftApproval:
    """Test draft approval workflow."""

    def test_approve_draft(self, tmp_path):
        """Should approve a pending draft."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path)
        result = scheduler.approve_draft("d1")

        assert result is True
        drafts = qm.get_drafts()
        assert drafts[0]['status'] == DraftStatus.APPROVED

    def test_approve_all_pending(self, tmp_path):
        """Should approve all pending drafts."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        for i in range(3):
            draft = PostDraft(
                draft_id=f"d{i}",
                text=f"Post {i}",
                created_at=datetime.now().isoformat(),
                site="testsite",
                account="main"
            )
            qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path)
        count = scheduler.approve_all_pending()

        assert count == 3


class TestScheduling:
    """Test draft scheduling."""

    def test_schedule_draft_with_time(self, tmp_path):
        """Should schedule draft with specific time."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime, timedelta

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path)
        post_time = datetime.now() + timedelta(hours=1)
        result = scheduler.schedule_draft("d1", post_time)

        assert result is True

    def test_schedule_draft_default_time(self, tmp_path):
        """Should schedule with default random delay if no time specified."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path)
        result = scheduler.schedule_draft("d1")

        assert result is True

    def test_schedule_batch(self, tmp_path):
        """Should schedule multiple drafts with intervals."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime, timedelta

        qm = QueueManager(queues_dir=tmp_path)
        for i in range(3):
            draft = PostDraft(
                draft_id=f"d{i}",
                text=f"Post {i}",
                created_at=datetime.now().isoformat(),
                site="testsite",
                account="main",
                status=DraftStatus.APPROVED
            )
            qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path)
        start = datetime.now() + timedelta(hours=1)
        count = scheduler.schedule_batch(["d0", "d1", "d2"], start, interval_minutes=30)

        assert count == 3


class TestPosting:
    """Test actual posting."""

    @patch('pipeline.workers.scheduler.LinkedInBot')
    def test_post_now_calls_bot(self, mock_bot_class, tmp_path):
        """Should call bot.post for immediate posting."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime

        mock_bot = MagicMock()
        mock_bot.post.return_value = "https://linkedin.com/post/123"

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path, bot=mock_bot)
        url = scheduler.post_now("d1")

        assert url is not None
        mock_bot.post.assert_called_once()

    @patch('pipeline.workers.scheduler.LinkedInBot')
    def test_post_now_marks_posted(self, mock_bot_class, tmp_path):
        """Successful post should be marked as posted."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime

        mock_bot = MagicMock()
        mock_bot.post.return_value = "https://linkedin.com/post/123"

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path, bot=mock_bot)
        scheduler.post_now("d1")

        drafts = qm.get_drafts()
        assert drafts[0]['status'] == DraftStatus.POSTED

    @patch('pipeline.workers.scheduler.LinkedInBot')
    def test_post_now_returns_none_on_failure(self, mock_bot_class, tmp_path):
        """Failed post should return None."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime

        mock_bot = MagicMock()
        mock_bot.post.return_value = None

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path, bot=mock_bot)
        url = scheduler.post_now("d1")

        assert url is None


class TestDuePosts:
    """Test due post processing."""

    def test_get_due_posts_empty(self, tmp_path):
        """Should return empty list when no posts due."""
        from pipeline.workers.scheduler import PostScheduler

        scheduler = PostScheduler(queues_dir=tmp_path)
        due = scheduler.get_due_posts()

        assert due == []

    def test_get_due_posts_returns_due(self, tmp_path):
        """Should return posts with past scheduled times."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime, timedelta

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        # Schedule in the past
        past_time = datetime.now() - timedelta(minutes=5)
        qm.schedule_draft("d1", past_time.isoformat())

        scheduler = PostScheduler(queues_dir=tmp_path)
        due = scheduler.get_due_posts()

        assert len(due) == 1

    @patch('pipeline.workers.scheduler.LinkedInBot')
    def test_process_due_posts(self, mock_bot_class, tmp_path):
        """Should process all due posts."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime, timedelta

        mock_bot = MagicMock()
        mock_bot.post.return_value = "https://linkedin.com/post/123"

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)
        qm.schedule_draft("d1", (datetime.now() - timedelta(minutes=5)).isoformat())

        scheduler = PostScheduler(queues_dir=tmp_path, bot=mock_bot)
        posted = scheduler.process_due_posts()

        assert posted == 1


class TestQueueDisplay:
    """Test queue display methods."""

    def test_show_queue_no_posts(self, tmp_path):
        """Should handle empty queue."""
        from pipeline.workers.scheduler import PostScheduler

        scheduler = PostScheduler(queues_dir=tmp_path)
        # Should not raise
        scheduler.show_queue()

    def test_get_queue_stats(self, tmp_path):
        """Should return queue statistics."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test post",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_draft(draft)

        scheduler = PostScheduler(queues_dir=tmp_path)
        stats = scheduler.get_queue_stats()

        assert 'pending' in stats
        assert 'scheduled' in stats


class TestSiteFiltering:
    """Test site-based filtering."""

    def test_approve_by_site(self, tmp_path):
        """Should only approve drafts for specified site."""
        from pipeline.workers.scheduler import PostScheduler
        from pipeline.queues.queue_manager import QueueManager, PostDraft
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        draft_a = PostDraft(
            draft_id="da",
            text="Post A",
            created_at=datetime.now().isoformat(),
            site="site_a",
            account="main"
        )
        draft_b = PostDraft(
            draft_id="db",
            text="Post B",
            created_at=datetime.now().isoformat(),
            site="site_b",
            account="main"
        )
        qm.add_draft(draft_a)
        qm.add_draft(draft_b)

        scheduler = PostScheduler(queues_dir=tmp_path)
        count = scheduler.approve_all_pending(site="site_a")

        assert count == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

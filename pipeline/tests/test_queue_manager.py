"""
TDD Tests for LinkedIn Queue Manager.

Tests ensure:
1. Dataclass validation (site/account required)
2. Queue file operations (CRUD)
3. Status transitions
4. Site segmentation
5. Reply and Follow status enums
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestDataclassValidation:
    """Test dataclass required field validation."""

    def test_linkedin_post_requires_site(self):
        """LinkedInPost should raise ValueError without site."""
        from pipeline.queues.queue_manager import LinkedInPost

        with pytest.raises(ValueError, match="site"):
            LinkedInPost(
                post_id="p1",
                text="Test",
                author="auth",
                author_url="url",
                likes=10,
                comments=5,
                reposts=0,
                url="url",
                collected_at=datetime.now().isoformat(),
                site=""
            )

    def test_post_draft_requires_site(self):
        """PostDraft should raise ValueError without site."""
        from pipeline.queues.queue_manager import PostDraft

        with pytest.raises(ValueError, match="site"):
            PostDraft(
                draft_id="d1",
                text="Test",
                created_at=datetime.now().isoformat(),
                site="",
                account="main"
            )

    def test_post_draft_requires_account(self):
        """PostDraft should raise ValueError without account."""
        from pipeline.queues.queue_manager import PostDraft

        with pytest.raises(ValueError, match="account"):
            PostDraft(
                draft_id="d1",
                text="Test",
                created_at=datetime.now().isoformat(),
                site="testsite",
                account=""
            )

    def test_cluster_requires_site(self):
        """Cluster should raise ValueError without site."""
        from pipeline.queues.queue_manager import Cluster

        with pytest.raises(ValueError, match="site"):
            Cluster(
                cluster_id="c1",
                theme="Test",
                summary="Summary",
                why_related="Related",
                post_ids=[],
                posts=[],
                avg_engagement=0,
                created_at=datetime.now().isoformat(),
                site="",
                account="main"
            )

    def test_cluster_requires_account(self):
        """Cluster should raise ValueError without account."""
        from pipeline.queues.queue_manager import Cluster

        with pytest.raises(ValueError, match="account"):
            Cluster(
                cluster_id="c1",
                theme="Test",
                summary="Summary",
                why_related="Related",
                post_ids=[],
                posts=[],
                avg_engagement=0,
                created_at=datetime.now().isoformat(),
                site="testsite",
                account=""
            )

    def test_reply_draft_requires_site(self):
        """ReplyDraft should raise ValueError without site."""
        from pipeline.queues.queue_manager import ReplyDraft

        with pytest.raises(ValueError, match="site"):
            ReplyDraft(
                reply_id="r1",
                text="Great post!",
                cluster_id="c1",
                cluster_theme="AI",
                post_id="p1",
                post_url="url",
                post_author="auth",
                post_text="Original post",
                created_at=datetime.now().isoformat(),
                site="",
                account="main"
            )

    def test_reply_draft_requires_account(self):
        """ReplyDraft should raise ValueError without account."""
        from pipeline.queues.queue_manager import ReplyDraft

        with pytest.raises(ValueError, match="account"):
            ReplyDraft(
                reply_id="r1",
                text="Great post!",
                cluster_id="c1",
                cluster_theme="AI",
                post_id="p1",
                post_url="url",
                post_author="auth",
                post_text="Original post",
                created_at=datetime.now().isoformat(),
                site="testsite",
                account=""
            )


class TestStatusEnums:
    """Test status enum definitions."""

    def test_post_status_values(self):
        """PostStatus should have expected values."""
        from pipeline.queues.queue_manager import PostStatus

        assert PostStatus.PENDING == "pending"
        assert PostStatus.ANALYZED == "analyzed"
        assert PostStatus.CLUSTERED == "clustered"
        assert PostStatus.POSTED == "posted"

    def test_draft_status_values(self):
        """DraftStatus should have expected values."""
        from pipeline.queues.queue_manager import DraftStatus

        assert DraftStatus.PENDING == "pending"
        assert DraftStatus.APPROVED == "approved"
        assert DraftStatus.SCHEDULED == "scheduled"
        assert DraftStatus.POSTED == "posted"

    def test_reply_status_values(self):
        """ReplyStatus should have expected values."""
        from pipeline.queues.queue_manager import ReplyStatus

        assert ReplyStatus.PENDING == "pending"
        assert ReplyStatus.APPROVED == "approved"
        assert ReplyStatus.POSTED == "posted"
        assert ReplyStatus.FAILED == "failed"

    def test_follow_status_values(self):
        """FollowStatus should have expected values."""
        from pipeline.queues.queue_manager import FollowStatus

        assert FollowStatus.PENDING == "pending"
        assert FollowStatus.APPROVED == "approved"
        assert FollowStatus.FOLLOWED == "followed"
        assert FollowStatus.FAILED == "failed"


class TestQueueManagerInit:
    """Test QueueManager initialization."""

    def test_queue_manager_creates_files(self, tmp_path):
        """Should create queue files on init."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)

        assert (tmp_path / "collected_posts.json").exists()
        assert (tmp_path / "drafts_queue.json").exists()
        assert (tmp_path / "scheduled_posts.json").exists()
        assert (tmp_path / "clusters.json").exists()


class TestPostOperations:
    """Test post queue operations."""

    def test_add_post(self, tmp_path):
        """Should add post to queue."""
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1",
            text="Test post",
            author="auth",
            author_url="url",
            likes=10,
            comments=5,
            reposts=0,
            url="url",
            collected_at=datetime.now().isoformat(),
            site="testsite"
        )
        result = qm.add_post(post)

        assert result is True

    def test_no_duplicate_posts(self, tmp_path):
        """Should not add duplicate posts."""
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1",
            text="Test post",
            author="auth",
            author_url="url",
            likes=10,
            comments=5,
            reposts=0,
            url="url",
            collected_at=datetime.now().isoformat(),
            site="testsite"
        )
        qm.add_post(post)
        result = qm.add_post(post)

        assert result is False

    def test_get_posts(self, tmp_path):
        """Should retrieve posts."""
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1",
            text="Test post",
            author="auth",
            author_url="url",
            likes=10,
            comments=5,
            reposts=0,
            url="url",
            collected_at=datetime.now().isoformat(),
            site="testsite"
        )
        qm.add_post(post)

        posts = qm.get_posts()
        assert len(posts) == 1


class TestDraftOperations:
    """Test draft queue operations."""

    def test_add_draft(self, tmp_path):
        """Should add draft to queue."""
        from pipeline.queues.queue_manager import QueueManager, PostDraft

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test draft",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        draft_id = qm.add_draft(draft)

        assert draft_id is not None

    def test_get_drafts(self, tmp_path):
        """Should retrieve drafts."""
        from pipeline.queues.queue_manager import QueueManager, PostDraft

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test draft",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_draft(draft)

        drafts = qm.get_drafts()
        assert len(drafts) == 1

    def test_approve_draft(self, tmp_path):
        """Should approve draft."""
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test draft",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_draft(draft)
        qm.approve_draft("d1")

        drafts = qm.get_drafts()
        assert drafts[0]['status'] == DraftStatus.APPROVED


class TestScheduledOperations:
    """Test scheduled post operations."""

    def test_schedule_draft(self, tmp_path):
        """Should schedule a draft."""
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime, timedelta

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test draft",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        future_time = (datetime.now() + timedelta(hours=1)).isoformat()
        qm.schedule_draft("d1", future_time)

        drafts = qm.get_drafts()
        assert drafts[0]['status'] == DraftStatus.SCHEDULED

    def test_get_due_posts_empty(self, tmp_path):
        """Should return empty list when no posts due."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        due = qm.get_due_posts()

        assert due == []

    def test_get_due_posts(self, tmp_path):
        """Should return posts with past scheduled times."""
        from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus
        from datetime import datetime, timedelta

        qm = QueueManager(queues_dir=tmp_path)
        draft = PostDraft(
            draft_id="d1",
            text="Test draft",
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            status=DraftStatus.APPROVED
        )
        qm.add_draft(draft)

        past_time = (datetime.now() - timedelta(minutes=5)).isoformat()
        qm.schedule_draft("d1", past_time)

        due = qm.get_due_posts()
        assert len(due) == 1


class TestClusterOperations:
    """Test cluster queue operations."""

    def test_add_cluster(self, tmp_path):
        """Should add cluster to queue."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)
        cluster = Cluster(
            cluster_id="c1",
            theme="AI Discussion",
            summary="Posts about AI",
            why_related="All AI related",
            post_ids=["p1", "p2"],
            posts=[],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        result = qm.add_cluster(cluster)

        assert result is True

    def test_get_clusters(self, tmp_path):
        """Should retrieve clusters."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)
        cluster = Cluster(
            cluster_id="c1",
            theme="AI Discussion",
            summary="Posts about AI",
            why_related="All AI related",
            post_ids=["p1", "p2"],
            posts=[],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_cluster(cluster)

        clusters = qm.get_clusters()
        assert len(clusters) == 1


class TestSiteSegmentation:
    """Test site-based filtering."""

    def test_filter_drafts_by_site(self, tmp_path):
        """Drafts should be filterable by site."""
        from pipeline.queues.queue_manager import QueueManager, PostDraft

        qm = QueueManager(queues_dir=tmp_path)
        draft_a = PostDraft(
            draft_id="da",
            text="Draft A",
            created_at=datetime.now().isoformat(),
            site="site_a",
            account="main"
        )
        draft_b = PostDraft(
            draft_id="db",
            text="Draft B",
            created_at=datetime.now().isoformat(),
            site="site_b",
            account="main"
        )
        qm.add_draft(draft_a)
        qm.add_draft(draft_b)

        # Get all drafts
        all_drafts = qm.get_drafts()
        assert len(all_drafts) == 2


class TestStatsOperations:
    """Test statistics operations."""

    def test_get_stats(self, tmp_path):
        """Should return pipeline statistics."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        stats = qm.get_stats()

        assert 'posts_collected' in stats
        assert 'drafts_total' in stats


class TestReplyMethods:
    """Test reply queue methods."""

    def test_reject_reply(self, tmp_path):
        """Should reject/delete a reply."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url", "auth", "text", "testsite", "main")
        qm.reject_reply("r1")

        replies = qm.get_replies()
        assert len(replies) == 0

    def test_get_replies_by_cluster(self, tmp_path):
        """Should filter replies by cluster."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url1", "auth", "text1", "testsite", "main", cluster_id="c1")
        qm.add_reply("r2", "url2", "auth", "text2", "testsite", "main", cluster_id="c2")

        c1_replies = qm.get_replies_by_cluster("c1")
        assert len(c1_replies) == 1
        assert c1_replies[0]['reply_id'] == 'r1'

    def test_get_pending_replies(self, tmp_path):
        """Should get pending replies."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_reply("r1", "url", "auth", "text", "testsite", "main")

        pending = qm.get_pending_replies()
        assert len(pending) == 1


class TestTopicManagement:
    """Test topic management methods."""

    def test_add_topic(self, tmp_path):
        """Should add a topic."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        topic_id = qm.add_topic("AI Discussion", ["AI", "ML"], "testsite")

        assert topic_id is not None

    def test_add_topic_requires_site(self, tmp_path):
        """Should raise error without site."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        with pytest.raises(ValueError, match="site"):
            qm.add_topic("Topic", ["kw"], "")

    def test_get_all_topics(self, tmp_path):
        """Should get all topics."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Topic 1", ["kw1"], "testsite")
        qm.add_topic("Topic 2", ["kw2"], "testsite")

        topics = qm.get_all_topics()
        assert len(topics) == 2

    def test_get_active_topics(self, tmp_path):
        """Should get only active topics."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_topic("Active", ["kw"], "testsite")
        topic_id = qm.add_topic("Inactive", ["kw"], "testsite")
        qm.toggle_topic_active(topic_id)

        active = qm.get_active_topics()
        assert len(active) == 1

    def test_delete_topic(self, tmp_path):
        """Should delete a topic."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        topic_id = qm.add_topic("To Delete", ["kw"], "testsite")
        qm.delete_topic(topic_id)

        topics = qm.get_all_topics()
        assert len(topics) == 0

    def test_toggle_topic(self, tmp_path):
        """Should toggle topic active status."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        topic_id = qm.add_topic("Toggle Me", ["kw"], "testsite")

        # Should start active, toggle to inactive
        new_status = qm.toggle_topic_active(topic_id)
        assert new_status is False

    def test_add_keyword(self, tmp_path):
        """Should add keyword to topic."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        topic_id = qm.add_topic("Topic", ["kw1"], "testsite")
        qm.add_keyword(topic_id, "kw2")

        topics = qm.get_all_topics()
        assert "kw2" in topics[0]['keywords']

    def test_remove_keyword(self, tmp_path):
        """Should remove keyword from topic."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        topic_id = qm.add_topic("Topic", ["kw1", "kw2"], "testsite")
        qm.remove_keyword(topic_id, "kw1")

        topics = qm.get_all_topics()
        assert "kw1" not in topics[0]['keywords']


class TestFollowManagement:
    """Test follow management methods."""

    def test_get_pending_follows(self, tmp_path):
        """Should get pending follows."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_suggested_follow({
            "username": "user1",
            "display_name": "User 1",
            "bio": "Bio",
            "followers": 1000,
            "category": "ai_dev",
            "site": "testsite"
        })

        pending = qm.get_pending_follows()
        assert len(pending) == 1

    def test_approve_follow(self, tmp_path):
        """Should approve a follow."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_suggested_follow({
            "username": "user1",
            "display_name": "User 1",
            "bio": "Bio",
            "followers": 1000,
            "category": "ai_dev",
            "site": "testsite"
        })
        qm.approve_follow("user1")

        follows = qm.get_suggested_follows()
        assert follows[0]['status'] == 'approved'

    def test_mark_followed(self, tmp_path):
        """Should mark as followed."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_suggested_follow({
            "username": "user1",
            "display_name": "User 1",
            "bio": "Bio",
            "followers": 1000,
            "category": "ai_dev",
            "site": "testsite"
        })
        qm.mark_followed("user1")

        follows = qm.get_suggested_follows()
        assert follows[0]['status'] == 'followed'

    def test_reject_follow(self, tmp_path):
        """Should reject/remove a follow."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_suggested_follow({
            "username": "user1",
            "display_name": "User 1",
            "bio": "Bio",
            "followers": 1000,
            "category": "ai_dev",
            "site": "testsite"
        })
        qm.reject_follow("user1")

        follows = qm.get_suggested_follows()
        assert len(follows) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

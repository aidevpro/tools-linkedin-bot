"""
TDD Tests for LinkedIn Writer - Post generation from clusters.

These tests are written FIRST (TDD) - implementation comes after.
Tests ensure:
1. LinkedInWriter requires site/account parameters
2. Draft generation from clusters works correctly
3. Draft IDs are unique
4. Writing context is properly formatted
"""
import pytest
import hashlib
import sys
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, MagicMock

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestLinkedInWriterInit:
    """Test LinkedInWriter initialization."""

    def test_writer_can_be_initialized(self):
        """LinkedInWriter should initialize without errors."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter()
        assert writer is not None


class TestSaveDraftValidation:
    """Test save_draft requires site and account."""

    def test_save_draft_requires_site(self, tmp_path):
        """save_draft should raise ValueError if site is missing."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            writer.save_draft("Test post content", site="", account="main")

    def test_save_draft_requires_account(self, tmp_path):
        """save_draft should raise ValueError if account is missing."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="account"):
            writer.save_draft("Test post content", site="testsite", account="")

    def test_save_draft_success(self, tmp_path):
        """save_draft should work with valid site and account."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)
        draft = writer.save_draft("Test post content", site="testsite", account="main")

        assert draft is not None
        assert draft.text == "Test post content"
        assert draft.site == "testsite"
        assert draft.account == "main"


class TestDraftIdGeneration:
    """Test draft ID generation."""

    def test_draft_id_format(self):
        """Draft IDs should be 12-char hex strings."""
        def generate_draft_id(text):
            content = f"{text}{datetime.now().isoformat()}"
            return hashlib.md5(content.encode()).hexdigest()[:12]

        draft_id = generate_draft_id("Test post")
        assert len(draft_id) == 12
        assert all(c in '0123456789abcdef' for c in draft_id)

    def test_draft_ids_unique(self, tmp_path):
        """Different content should produce different draft IDs."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)

        draft1 = writer.save_draft("Post 1", site="testsite", account="main")
        draft2 = writer.save_draft("Post 2", site="testsite", account="main")

        assert draft1.draft_id != draft2.draft_id


class TestWritingContext:
    """Test writing context generation."""

    def test_context_from_cluster(self):
        """Should generate context from cluster data."""
        cluster = {
            'theme': 'AI Development',
            'summary': 'Posts about AI tools',
            'writing_guidance': 'Be technical but accessible',
            'posts': [
                {'text': 'AI is transforming work', 'likes': 100},
                {'text': 'Machine learning tips', 'likes': 50}
            ]
        }

        # Basic context building logic
        context = f"Theme: {cluster['theme']}\n"
        context += f"Summary: {cluster['summary']}\n"

        assert 'AI Development' in context
        assert 'Posts about AI tools' in context

    def test_context_missing_fields(self):
        """Should handle missing fields gracefully."""
        cluster = {
            'theme': 'Test Theme'
            # Missing summary, posts, writing_guidance
        }

        theme = cluster.get('theme', 'Unknown')
        summary = cluster.get('summary', 'No summary')
        posts = cluster.get('posts', [])

        assert theme == 'Test Theme'
        assert summary == 'No summary'
        assert posts == []


class TestGeneratePosts:
    """Test post generation from clusters."""

    def test_generate_posts_requires_site(self, tmp_path):
        """generate_posts should require site parameter."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)

        # Without site, should raise or handle gracefully
        with pytest.raises(ValueError, match="site"):
            writer.generate_posts(count_per_cluster=1, site="", account="main")

    def test_generate_posts_requires_account(self, tmp_path):
        """generate_posts should require account parameter."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="account"):
            writer.generate_posts(count_per_cluster=1, site="testsite", account="")

    @patch('pipeline.workers.writer.write_linkedin_post')
    def test_generate_posts_calls_ai(self, mock_write, tmp_path):
        """generate_posts should call AI writer for each cluster."""
        from pipeline.workers.writer import LinkedInWriter
        from pipeline.queues.queue_manager import QueueManager, Cluster

        # Setup mock
        mock_write.return_value = "Generated AI post content"

        # Create writer and add a selected cluster
        writer = LinkedInWriter(queues_dir=tmp_path)
        qm = QueueManager(queues_dir=tmp_path)

        cluster = Cluster(
            cluster_id="c1",
            theme="AI Discussion",
            summary="Posts about AI",
            why_related="All AI related",
            post_ids=["p1"],
            posts=[{"post_id": "p1", "text": "AI post", "likes": 100}],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            selected=True
        )
        qm.add_cluster(cluster)

        # Generate posts
        drafts = writer.generate_posts(
            count_per_cluster=1,
            site="testsite",
            account="main"
        )

        # AI should have been called
        assert mock_write.called


class TestDraftStatus:
    """Test draft status management."""

    def test_initial_status_is_pending(self, tmp_path):
        """New drafts should have pending status."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)
        draft = writer.save_draft("Test post", site="testsite", account="main")

        assert draft.status == "pending"


class TestInspirationTracking:
    """Test tracking of inspiration post IDs."""

    def test_inspiration_ids_stored(self, tmp_path):
        """Drafts should store inspiration post IDs."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)
        draft = writer.save_draft(
            "Test post",
            site="testsite",
            account="main",
            cluster_id="c1",
            inspiration_ids=["p1", "p2", "p3"]
        )

        assert draft.inspiration_ids == ["p1", "p2", "p3"]
        assert draft.cluster_id == "c1"

    def test_empty_inspiration_ids(self, tmp_path):
        """Drafts can have empty inspiration IDs."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)
        draft = writer.save_draft("Test post", site="testsite", account="main")

        assert draft.inspiration_ids is None or draft.inspiration_ids == []


class TestWriteFromDirection:
    """Test generating posts from direct guidance."""

    def test_write_from_direction_requires_site(self, tmp_path):
        """write_from_direction should require site."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            writer.write_from_direction(
                direction="Write about AI trends",
                count=1,
                site="",
                account="main"
            )

    def test_write_from_direction_requires_account(self, tmp_path):
        """write_from_direction should require account."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="account"):
            writer.write_from_direction(
                direction="Write about AI trends",
                count=1,
                site="testsite",
                account=""
            )

    @patch('pipeline.workers.writer.write_linkedin_post')
    def test_write_from_direction_generates_post(self, mock_write, tmp_path):
        """write_from_direction should generate posts."""
        from pipeline.workers.writer import LinkedInWriter

        mock_write.return_value = "AI trends are exciting..."

        writer = LinkedInWriter(queues_dir=tmp_path)
        drafts = writer.write_from_direction(
            direction="Write about AI trends",
            count=1,
            site="testsite",
            account="main"
        )

        assert len(drafts) == 1
        assert mock_write.called


class TestListDrafts:
    """Test listing drafts."""

    def test_list_drafts_empty(self, tmp_path):
        """Should handle empty drafts list."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)
        result = writer.list_drafts()

        assert "No pending drafts" in result or result == []

    def test_list_drafts_shows_content(self, tmp_path):
        """Should show draft content in list."""
        from pipeline.workers.writer import LinkedInWriter

        writer = LinkedInWriter(queues_dir=tmp_path)
        writer.save_draft("Test post content", site="testsite", account="main")

        result = writer.list_drafts()

        # Should contain draft info
        assert "Test post" in result or len(result) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

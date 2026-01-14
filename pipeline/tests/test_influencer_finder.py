"""
TDD Tests for LinkedIn Influencer Finder.

Tests ensure:
1. Search topic management
2. Account categorization
3. Follower count parsing
4. Suggested follow saving
5. Site segmentation
"""
import pytest
import json
import sys
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, MagicMock

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestSearchTopics:
    """Test search topic retrieval."""

    def test_get_search_topics_with_fallback(self, tmp_path):
        """Should return fallback topics when no topics file."""
        from tools.influencer_finder import get_search_topics, FALLBACK_TOPICS
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        topics = get_search_topics(qm)

        assert len(topics) > 0
        assert all('name' in t for t in topics)

    def test_fallback_topics_exist(self):
        """Should have fallback topics defined."""
        from tools.influencer_finder import FALLBACK_TOPICS

        assert len(FALLBACK_TOPICS) > 0

    def test_fallback_topics_are_linkedin_relevant(self):
        """Fallback topics should be LinkedIn/professional."""
        from tools.influencer_finder import FALLBACK_TOPICS

        # Should contain professional/business terms
        combined = " ".join(FALLBACK_TOPICS).lower()
        assert any(term in combined for term in ['ai', 'developer', 'engineer', 'leadership', 'professional'])


class TestAccountCategorization:
    """Test account categorization logic."""

    def test_categorize_founder(self):
        """Should categorize founders correctly."""
        from tools.influencer_finder import categorize_account

        result = categorize_account("CEO & Founder of AI Startup", "John Doe")
        assert result == "ai_leader"

    def test_categorize_developer(self):
        """Should categorize developers correctly."""
        from tools.influencer_finder import categorize_account

        result = categorize_account("Software Engineer building ML tools", "Jane Dev")
        assert result == "ai_dev"

    def test_categorize_company(self):
        """Should categorize companies correctly."""
        from tools.influencer_finder import categorize_account

        result = categorize_account("AI Research Labs - Building the future", "OpenAI")
        assert result == "ai_company"

    def test_categorize_content_creator(self):
        """Should categorize content creators correctly."""
        from tools.influencer_finder import categorize_account

        result = categorize_account("Content creator teaching AI concepts", "AI Teacher")
        assert result == "ai_influencer"

    def test_categorize_default(self):
        """Should default to ai_dev for unclear bios."""
        from tools.influencer_finder import categorize_account

        result = categorize_account("Enthusiast about technology", "Random User")
        assert result == "ai_dev"


class TestFollowerParsing:
    """Test follower count parsing."""

    def test_parse_plain_number(self):
        """Should parse plain numbers."""
        from tools.influencer_finder import parse_count

        assert parse_count("500") == 500

    def test_parse_thousands(self):
        """Should parse K suffix."""
        from tools.influencer_finder import parse_count

        assert parse_count("1.2K") == 1200

    def test_parse_millions(self):
        """Should parse M suffix."""
        from tools.influencer_finder import parse_count

        assert parse_count("2.5M") == 2500000

    def test_parse_with_commas(self):
        """Should parse numbers with commas."""
        from tools.influencer_finder import parse_count

        assert parse_count("1,234") == 1234

    def test_parse_invalid(self):
        """Should return 0 for invalid input."""
        from tools.influencer_finder import parse_count

        assert parse_count("invalid") == 0


class TestAccountExists:
    """Test duplicate checking."""

    def test_account_not_exists(self, tmp_path):
        """Should return False for new account."""
        from tools.influencer_finder import account_exists
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        result = account_exists("newuser", qm)

        assert result is False

    def test_account_exists(self, tmp_path):
        """Should return True for existing account."""
        from tools.influencer_finder import account_exists, save_suggested_follow
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)

        # Add account first
        account = {
            "username": "existinguser",
            "display_name": "Existing User",
            "bio": "Test bio",
            "followers": 1000,
            "category": "ai_dev",
            "source": "test",
            "site": "testsite"
        }
        save_suggested_follow(account, qm)

        result = account_exists("existinguser", qm)
        assert result is True

    def test_account_exists_case_insensitive(self, tmp_path):
        """Should be case insensitive."""
        from tools.influencer_finder import account_exists, save_suggested_follow
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)

        account = {
            "username": "TestUser",
            "display_name": "Test User",
            "bio": "Bio",
            "followers": 100,
            "category": "ai_dev",
            "source": "test",
            "site": "testsite"
        }
        save_suggested_follow(account, qm)

        # Should match regardless of case
        assert account_exists("testuser", qm) is True
        assert account_exists("TESTUSER", qm) is True


class TestSaveSuggestedFollow:
    """Test saving suggested follows."""

    def test_save_suggested_follow(self, tmp_path):
        """Should save suggested follow."""
        from tools.influencer_finder import save_suggested_follow
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)

        account = {
            "username": "newuser",
            "display_name": "New User",
            "bio": "AI Developer",
            "followers": 5000,
            "category": "ai_dev",
            "source": "search:AI",
            "site": "testsite"
        }
        result = save_suggested_follow(account, qm)

        assert result is True

    def test_save_requires_site(self, tmp_path):
        """Should require site field."""
        from tools.influencer_finder import save_suggested_follow
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)

        account = {
            "username": "user",
            "display_name": "User",
            "bio": "Bio",
            "followers": 100,
            "category": "ai_dev",
            "source": "test"
            # No site field
        }
        result = save_suggested_follow(account, qm)

        assert result is False


class TestQueueManagerSuggestedFollows:
    """Test QueueManager suggested follow methods."""

    def test_add_suggested_follow(self, tmp_path):
        """Should add suggested follow to queue."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        result = qm.add_suggested_follow({
            "username": "testuser",
            "display_name": "Test User",
            "bio": "Bio",
            "followers": 1000,
            "category": "ai_dev",
            "site": "testsite"
        })

        assert result is True

    def test_get_suggested_follows(self, tmp_path):
        """Should retrieve suggested follows."""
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

        follows = qm.get_suggested_follows()
        assert len(follows) == 1
        assert follows[0]["username"] == "user1"

    def test_no_duplicate_follows(self, tmp_path):
        """Should not add duplicate follows."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        account = {
            "username": "dupuser",
            "display_name": "Dup User",
            "bio": "Bio",
            "followers": 1000,
            "category": "ai_dev",
            "site": "testsite"
        }

        first = qm.add_suggested_follow(account)
        second = qm.add_suggested_follow(account)

        assert first is True
        assert second is False

    def test_filter_by_site(self, tmp_path):
        """Should filter follows by site."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_suggested_follow({
            "username": "user_a",
            "display_name": "User A",
            "bio": "Bio",
            "followers": 1000,
            "category": "ai_dev",
            "site": "site_a"
        })
        qm.add_suggested_follow({
            "username": "user_b",
            "display_name": "User B",
            "bio": "Bio",
            "followers": 2000,
            "category": "ai_dev",
            "site": "site_b"
        })

        site_a_follows = qm.get_suggested_follows(site="site_a")
        assert len(site_a_follows) == 1
        assert site_a_follows[0]["username"] == "user_a"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

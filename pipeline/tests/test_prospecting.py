"""
TDD Tests for LinkedIn Prospecting System.

Tests ensure:
1. SavedSearch dataclass and validation
2. Prospect dataclass and validation
3. ProspectStatus enum values
4. MessageStatus enum values
5. Queue manager prospecting methods
6. Site segmentation enforcement
"""
import pytest
import sys
from pathlib import Path
from datetime import datetime

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestProspectingEnums:
    """Test prospecting status enums."""

    def test_prospect_status_values(self):
        """Should have all prospect workflow states."""
        from pipeline.queues.queue_manager import ProspectStatus

        assert ProspectStatus.DISCOVERED == "discovered"
        assert ProspectStatus.CONNECTION_SENT == "connection_sent"
        assert ProspectStatus.CONNECTED == "connected"
        assert ProspectStatus.MESSAGED == "messaged"
        assert ProspectStatus.REPLIED == "replied"
        assert ProspectStatus.REJECTED == "rejected"

    def test_message_status_values(self):
        """Should have all message states."""
        from pipeline.queues.queue_manager import MessageStatus

        assert MessageStatus.QUEUED == "queued"
        assert MessageStatus.SENT == "sent"
        assert MessageStatus.DELIVERED == "delivered"
        assert MessageStatus.READ == "read"
        assert MessageStatus.REPLIED == "replied"
        assert MessageStatus.FAILED == "failed"


class TestSavedSearchDataclass:
    """Test SavedSearch dataclass."""

    def test_saved_search_requires_site(self):
        """Should raise error without site."""
        from pipeline.queues.queue_manager import SavedSearch

        with pytest.raises(ValueError, match="site"):
            SavedSearch(
                search_id="s1",
                keyword="AI engineering",
                site="",
                created_at=datetime.now().isoformat()
            )

    def test_saved_search_requires_keyword(self):
        """Should raise error without keyword."""
        from pipeline.queues.queue_manager import SavedSearch

        with pytest.raises(ValueError, match="keyword"):
            SavedSearch(
                search_id="s1",
                keyword="",
                site="testsite",
                created_at=datetime.now().isoformat()
            )

    def test_saved_search_valid(self):
        """Should create valid search."""
        from pipeline.queues.queue_manager import SavedSearch

        search = SavedSearch(
            search_id="s1",
            keyword="AI engineering",
            site="testsite",
            created_at=datetime.now().isoformat()
        )
        assert search.search_id == "s1"
        assert search.keyword == "AI engineering"
        assert search.enabled is True  # Default

    def test_saved_search_has_defaults(self):
        """Should have sensible defaults."""
        from pipeline.queues.queue_manager import SavedSearch

        search = SavedSearch(
            search_id="s1",
            keyword="AI",
            site="testsite",
            created_at=datetime.now().isoformat()
        )
        assert search.enabled is True
        assert search.last_run is None
        assert search.results_count == 0


class TestProspectDataclass:
    """Test Prospect dataclass."""

    def test_prospect_requires_site(self):
        """Should raise error without site."""
        from pipeline.queues.queue_manager import Prospect

        with pytest.raises(ValueError, match="site"):
            Prospect(
                prospect_id="p1",
                profile_url="https://linkedin.com/in/test",
                site="",
                discovered_at=datetime.now().isoformat()
            )

    def test_prospect_requires_profile_url(self):
        """Should raise error without profile_url."""
        from pipeline.queues.queue_manager import Prospect

        with pytest.raises(ValueError, match="profile_url"):
            Prospect(
                prospect_id="p1",
                profile_url="",
                site="testsite",
                discovered_at=datetime.now().isoformat()
            )

    def test_prospect_valid(self):
        """Should create valid prospect."""
        from pipeline.queues.queue_manager import Prospect, ProspectStatus

        prospect = Prospect(
            prospect_id="p1",
            profile_url="https://linkedin.com/in/johndoe",
            site="testsite",
            discovered_at=datetime.now().isoformat(),
            display_name="John Doe",
            headline="AI Engineer at TechCo"
        )
        assert prospect.prospect_id == "p1"
        assert prospect.status == ProspectStatus.DISCOVERED

    def test_prospect_has_all_fields(self):
        """Should have all tracking fields."""
        from pipeline.queues.queue_manager import Prospect

        prospect = Prospect(
            prospect_id="p1",
            profile_url="https://linkedin.com/in/test",
            site="testsite",
            discovered_at=datetime.now().isoformat(),
            display_name="Test User",
            headline="Developer",
            company="TestCo",
            location="NYC",
            source_search_id="search1",
            source_post_id="post1"
        )
        assert prospect.company == "TestCo"
        assert prospect.location == "NYC"
        assert prospect.source_search_id == "search1"


class TestProspectMessageDataclass:
    """Test ProspectMessage dataclass."""

    def test_message_requires_site(self):
        """Should raise error without site."""
        from pipeline.queues.queue_manager import ProspectMessage

        with pytest.raises(ValueError, match="site"):
            ProspectMessage(
                message_id="m1",
                prospect_id="p1",
                site="",
                text="Hello!",
                created_at=datetime.now().isoformat()
            )

    def test_message_requires_text(self):
        """Should raise error without text."""
        from pipeline.queues.queue_manager import ProspectMessage

        with pytest.raises(ValueError, match="text"):
            ProspectMessage(
                message_id="m1",
                prospect_id="p1",
                site="testsite",
                text="",
                created_at=datetime.now().isoformat()
            )

    def test_message_valid(self):
        """Should create valid message."""
        from pipeline.queues.queue_manager import ProspectMessage, MessageStatus

        msg = ProspectMessage(
            message_id="m1",
            prospect_id="p1",
            site="testsite",
            text="Hello, I'd like to connect!",
            created_at=datetime.now().isoformat()
        )
        assert msg.status == MessageStatus.QUEUED


class TestQueueManagerProspectingMethods:
    """Test QueueManager prospecting methods."""

    def test_add_saved_search(self, tmp_path):
        """Should add a saved search."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        search_id = qm.add_saved_search("AI engineering", "testsite")

        assert search_id is not None

    def test_add_saved_search_requires_site(self, tmp_path):
        """Should raise error without site."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        with pytest.raises(ValueError, match="site"):
            qm.add_saved_search("AI", "")

    def test_get_saved_searches(self, tmp_path):
        """Should get saved searches."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_saved_search("AI", "testsite")
        qm.add_saved_search("ML", "testsite")

        searches = qm.get_saved_searches()
        assert len(searches) == 2

    def test_get_saved_searches_by_site(self, tmp_path):
        """Should filter searches by site."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_saved_search("AI", "site_a")
        qm.add_saved_search("ML", "site_b")

        searches = qm.get_saved_searches(site="site_a")
        assert len(searches) == 1
        assert searches[0]['keyword'] == "AI"

    def test_get_enabled_searches(self, tmp_path):
        """Should get only enabled searches."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_saved_search("AI", "testsite")
        search_id = qm.add_saved_search("ML", "testsite")
        qm.toggle_search_enabled(search_id)

        enabled = qm.get_saved_searches(enabled_only=True)
        assert len(enabled) == 1

    def test_update_search_last_run(self, tmp_path):
        """Should update last run timestamp."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        search_id = qm.add_saved_search("AI", "testsite")
        qm.update_search_last_run(search_id, results_count=25)

        searches = qm.get_saved_searches()
        assert searches[0]['last_run'] is not None
        assert searches[0]['results_count'] == 25

    def test_delete_saved_search(self, tmp_path):
        """Should delete a search."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        search_id = qm.add_saved_search("AI", "testsite")
        qm.delete_saved_search(search_id)

        searches = qm.get_saved_searches()
        assert len(searches) == 0


class TestQueueManagerProspectMethods:
    """Test QueueManager prospect methods."""

    def test_add_prospect(self, tmp_path):
        """Should add a prospect."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect(
            profile_url="https://linkedin.com/in/test",
            site="testsite",
            display_name="Test User"
        )

        assert prospect_id is not None

    def test_add_prospect_requires_site(self, tmp_path):
        """Should raise error without site."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        with pytest.raises(ValueError, match="site"):
            qm.add_prospect(
                profile_url="https://linkedin.com/in/test",
                site=""
            )

    def test_add_prospect_no_duplicates(self, tmp_path):
        """Should not add duplicate prospects."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_prospect("https://linkedin.com/in/test", "testsite")
        qm.add_prospect("https://linkedin.com/in/test", "testsite")

        prospects = qm.get_prospects()
        assert len(prospects) == 1

    def test_get_prospects_by_status(self, tmp_path):
        """Should filter prospects by status."""
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_prospect("https://linkedin.com/in/test1", "testsite")
        prospect_id = qm.add_prospect("https://linkedin.com/in/test2", "testsite")
        qm.update_prospect_status(prospect_id, ProspectStatus.CONNECTION_SENT)

        discovered = qm.get_prospects(status=ProspectStatus.DISCOVERED)
        assert len(discovered) == 1

    def test_get_prospects_by_site(self, tmp_path):
        """Should filter prospects by site."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_prospect("https://linkedin.com/in/test1", "site_a")
        qm.add_prospect("https://linkedin.com/in/test2", "site_b")

        site_a = qm.get_prospects(site="site_a")
        assert len(site_a) == 1

    def test_update_prospect_status(self, tmp_path):
        """Should update prospect status."""
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        qm.update_prospect_status(prospect_id, ProspectStatus.CONNECTED)

        prospects = qm.get_prospects()
        assert prospects[0]['status'] == ProspectStatus.CONNECTED

    def test_update_prospect_connection_sent(self, tmp_path):
        """Should track when connection was sent."""
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        qm.mark_connection_sent_to_prospect(prospect_id, note="Hi, let's connect!")

        prospects = qm.get_prospects()
        assert prospects[0]['status'] == ProspectStatus.CONNECTION_SENT
        assert prospects[0]['connection_note'] == "Hi, let's connect!"
        assert prospects[0]['connection_sent_at'] is not None

    def test_mark_prospect_connected(self, tmp_path):
        """Should mark prospect as connected."""
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        qm.mark_prospect_connected(prospect_id)

        prospects = qm.get_prospects()
        assert prospects[0]['status'] == ProspectStatus.CONNECTED
        assert prospects[0]['connected_at'] is not None


class TestQueueManagerMessageMethods:
    """Test QueueManager message methods."""

    def test_add_message_to_queue(self, tmp_path):
        """Should add message to queue."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        message_id = qm.queue_message(prospect_id, "Hello!", "testsite")

        assert message_id is not None

    def test_get_queued_messages(self, tmp_path):
        """Should get queued messages."""
        from pipeline.queues.queue_manager import QueueManager, MessageStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        qm.queue_message(prospect_id, "Hello!", "testsite")

        messages = qm.get_messages(status=MessageStatus.QUEUED)
        assert len(messages) == 1

    def test_mark_message_sent(self, tmp_path):
        """Should mark message as sent."""
        from pipeline.queues.queue_manager import QueueManager, MessageStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        message_id = qm.queue_message(prospect_id, "Hello!", "testsite")
        qm.mark_message_sent(message_id)

        messages = qm.get_messages()
        assert messages[0]['status'] == MessageStatus.SENT


class TestProspectingStats:
    """Test prospecting statistics."""

    def test_get_prospecting_stats(self, tmp_path):
        """Should return prospecting statistics."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_saved_search("AI", "testsite")
        qm.add_prospect("https://linkedin.com/in/test", "testsite")

        stats = qm.get_prospecting_stats()

        assert 'searches_total' in stats
        assert 'prospects_total' in stats
        assert 'prospects_by_status' in stats


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

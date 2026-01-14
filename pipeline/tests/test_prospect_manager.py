"""
TDD Tests for Prospect Manager Worker.

Tests ensure:
1. Connection request workflow
2. Message sending workflow
3. Status tracking
4. Site segmentation
5. Rate limiting
"""
import pytest
import sys
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, MagicMock

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestProspectManagerInit:
    """Test ProspectManager initialization."""

    def test_manager_can_be_initialized(self, tmp_path):
        """Should create manager without error."""
        from pipeline.workers.prospect_manager import ProspectManager

        manager = ProspectManager(queues_dir=tmp_path)
        assert manager is not None

    def test_manager_has_queue_manager(self, tmp_path):
        """Manager should have queue manager."""
        from pipeline.workers.prospect_manager import ProspectManager

        manager = ProspectManager(queues_dir=tmp_path)
        assert manager.queue is not None


class TestConnectionWorkflow:
    """Test connection request workflow."""

    def test_get_prospects_to_connect(self, tmp_path):
        """Should get discovered prospects ready for connection."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_prospect("https://linkedin.com/in/test1", "testsite")
        qm.add_prospect("https://linkedin.com/in/test2", "testsite")

        manager = ProspectManager(queues_dir=tmp_path)
        to_connect = manager.get_prospects_to_connect("testsite")

        assert len(to_connect) == 2

    def test_send_connection_request(self, tmp_path):
        """Should send connection request and update status."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")

        manager = ProspectManager(queues_dir=tmp_path)
        result = manager.send_connection(prospect_id, note="Hi!", mock=True)

        assert result['success'] is True
        prospects = qm.get_prospects()
        assert prospects[0]['status'] == ProspectStatus.CONNECTION_SENT

    def test_send_connection_with_note(self, tmp_path):
        """Should save connection note."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")

        manager = ProspectManager(queues_dir=tmp_path)
        manager.send_connection(prospect_id, note="Great profile!", mock=True)

        prospects = qm.get_prospects()
        assert prospects[0]['connection_note'] == "Great profile!"

    def test_batch_send_connections(self, tmp_path):
        """Should send connections in batch with limit."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        for i in range(5):
            qm.add_prospect(f"https://linkedin.com/in/test{i}", "testsite")

        manager = ProspectManager(queues_dir=tmp_path)
        results = manager.batch_send_connections("testsite", limit=3, mock=True)

        assert results['sent'] == 3
        assert results['remaining'] == 2


class TestConnectionAcceptance:
    """Test connection acceptance tracking."""

    def test_mark_connection_accepted(self, tmp_path):
        """Should mark prospect as connected."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        qm.mark_connection_sent_to_prospect(prospect_id)

        manager = ProspectManager(queues_dir=tmp_path)
        manager.mark_connected(prospect_id)

        prospects = qm.get_prospects()
        assert prospects[0]['status'] == ProspectStatus.CONNECTED

    def test_get_pending_connections(self, tmp_path):
        """Should get prospects with pending connection requests."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        p1 = qm.add_prospect("https://linkedin.com/in/test1", "testsite")
        p2 = qm.add_prospect("https://linkedin.com/in/test2", "testsite")
        qm.mark_connection_sent_to_prospect(p1)

        manager = ProspectManager(queues_dir=tmp_path)
        pending = manager.get_pending_connections("testsite")

        assert len(pending) == 1


class TestMessagingWorkflow:
    """Test messaging workflow."""

    def test_get_prospects_to_message(self, tmp_path):
        """Should get connected prospects ready for messaging."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager, ProspectStatus

        qm = QueueManager(queues_dir=tmp_path)
        p1 = qm.add_prospect("https://linkedin.com/in/test1", "testsite")
        p2 = qm.add_prospect("https://linkedin.com/in/test2", "testsite")
        qm.mark_prospect_connected(p1)

        manager = ProspectManager(queues_dir=tmp_path)
        to_message = manager.get_prospects_to_message("testsite")

        assert len(to_message) == 1

    def test_queue_message(self, tmp_path):
        """Should queue a message for a prospect."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        qm.mark_prospect_connected(prospect_id)

        manager = ProspectManager(queues_dir=tmp_path)
        message_id = manager.queue_message(prospect_id, "Hello!", "testsite")

        assert message_id is not None
        messages = qm.get_messages()
        assert len(messages) == 1

    def test_send_queued_message(self, tmp_path):
        """Should send a queued message."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager, MessageStatus

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect("https://linkedin.com/in/test", "testsite")
        message_id = qm.queue_message(prospect_id, "Hello!", "testsite")

        manager = ProspectManager(queues_dir=tmp_path)
        result = manager.send_message(message_id, mock=True)

        assert result['success'] is True
        messages = qm.get_messages()
        assert messages[0]['status'] == MessageStatus.SENT

    def test_batch_send_messages(self, tmp_path):
        """Should send messages in batch with limit."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        for i in range(5):
            prospect_id = qm.add_prospect(f"https://linkedin.com/in/test{i}", "testsite")
            qm.queue_message(prospect_id, f"Hello {i}!", "testsite")

        manager = ProspectManager(queues_dir=tmp_path)
        results = manager.batch_send_messages("testsite", limit=3, mock=True)

        assert results['sent'] == 3


class TestMessageTemplates:
    """Test message templating."""

    def test_personalize_message(self, tmp_path):
        """Should personalize message with prospect data."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect(
            "https://linkedin.com/in/test",
            "testsite",
            display_name="John Doe",
            company="TechCo"
        )

        manager = ProspectManager(queues_dir=tmp_path)
        template = "Hi {name}, I noticed you work at {company}!"
        message = manager.personalize_message(template, prospect_id)

        assert "John Doe" in message
        assert "TechCo" in message

    def test_personalize_handles_missing_fields(self, tmp_path):
        """Should handle missing prospect fields gracefully."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        prospect_id = qm.add_prospect(
            "https://linkedin.com/in/test",
            "testsite",
            display_name="John"
        )

        manager = ProspectManager(queues_dir=tmp_path)
        template = "Hi {name}, I noticed you work at {company}!"
        message = manager.personalize_message(template, prospect_id)

        assert "John" in message
        # Missing company should be handled


class TestProspectStats:
    """Test prospect statistics."""

    def test_get_prospect_stats(self, tmp_path):
        """Should return prospect statistics."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_prospect("https://linkedin.com/in/test", "testsite")

        manager = ProspectManager(queues_dir=tmp_path)
        stats = manager.get_stats("testsite")

        assert 'prospects_total' in stats
        assert 'by_status' in stats


class TestWorkflowOrchestration:
    """Test full workflow orchestration."""

    def test_run_daily_prospecting(self, tmp_path):
        """Should run full daily prospecting workflow."""
        from pipeline.workers.prospect_manager import ProspectManager
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        # Add some prospects at different stages
        p1 = qm.add_prospect("https://linkedin.com/in/discovered", "testsite")
        p2 = qm.add_prospect("https://linkedin.com/in/connected", "testsite")
        qm.mark_prospect_connected(p2)

        manager = ProspectManager(queues_dir=tmp_path)
        result = manager.run_daily_workflow(
            "testsite",
            connection_limit=5,
            message_limit=3,
            mock=True
        )

        assert 'connections_sent' in result
        assert 'messages_sent' in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

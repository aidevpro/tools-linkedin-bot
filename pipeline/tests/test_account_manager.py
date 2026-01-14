"""
TDD Tests for LinkedIn Account Manager.

Tests ensure:
1. Connection queue management
2. Seed account loading
3. Connection sending with rate limiting
4. Discovery from profile connections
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


class TestAccountManagerInit:
    """Test AccountManager initialization."""

    def test_manager_can_be_initialized(self, tmp_path):
        """Should create manager without error."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        assert manager is not None

    def test_manager_creates_queue_file(self, tmp_path):
        """Should create accounts_queue.json if missing."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        assert (tmp_path / "accounts_queue.json").exists()

    def test_queue_file_has_correct_structure(self, tmp_path):
        """Queue file should have to_connect, connected, discovered, stats."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        with open(tmp_path / "accounts_queue.json") as f:
            data = json.load(f)

        assert "to_connect" in data
        assert "connected" in data
        assert "discovered" in data
        assert "stats" in data


class TestSeedAccounts:
    """Test seed account loading."""

    def test_has_seed_accounts(self):
        """Should have predefined seed accounts."""
        from pipeline.workers.account_manager import SEED_ACCOUNTS

        assert len(SEED_ACCOUNTS) > 0

    def test_seed_accounts_are_linkedin_urls(self):
        """Seed accounts should be LinkedIn profile URLs."""
        from pipeline.workers.account_manager import SEED_ACCOUNTS

        for account in SEED_ACCOUNTS:
            assert 'linkedin.com/in/' in account or account.startswith('https://')

    def test_load_seed_accounts(self, tmp_path):
        """Should add seed accounts to queue."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        added = manager.load_seed_accounts(site="testsite")

        assert added > 0

    def test_load_seed_requires_site(self, tmp_path):
        """Should raise ValueError without site."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            manager.load_seed_accounts(site="")

    def test_seed_accounts_have_site(self, tmp_path):
        """Loaded seed accounts should have site field."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        manager.load_seed_accounts(site="testsite")

        with open(tmp_path / "accounts_queue.json") as f:
            data = json.load(f)

        assert len(data["to_connect"]) > 0
        assert data["to_connect"][0].get("site") == "testsite"

    def test_no_duplicate_seed_accounts(self, tmp_path):
        """Loading seeds twice should not create duplicates."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        first = manager.load_seed_accounts(site="testsite")
        second = manager.load_seed_accounts(site="testsite")

        assert second == 0  # No new accounts added


class TestAddConnection:
    """Test adding connections to queue."""

    def test_add_connection_to_queue(self, tmp_path):
        """Should add profile to queue."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        result = manager.add_connection(
            profile_url="https://linkedin.com/in/johndoe",
            name="John Doe",
            headline="AI Engineer",
            site="testsite"
        )

        assert result is True

    def test_add_connection_requires_site(self, tmp_path):
        """Should raise ValueError without site."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            manager.add_connection(
                profile_url="https://linkedin.com/in/johndoe",
                site=""
            )

    def test_add_duplicate_connection_returns_false(self, tmp_path):
        """Should return False for duplicate profile."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        manager.add_connection("https://linkedin.com/in/johndoe", site="testsite")
        result = manager.add_connection("https://linkedin.com/in/johndoe", site="testsite")

        assert result is False

    def test_connection_has_required_fields(self, tmp_path):
        """Connection should have profile_url, site, added_at."""
        from pipeline.workers.account_manager import AccountManager

        manager = AccountManager(queues_dir=tmp_path)
        manager.add_connection(
            "https://linkedin.com/in/johndoe",
            name="John Doe",
            site="testsite"
        )

        with open(tmp_path / "accounts_queue.json") as f:
            data = json.load(f)

        conn = data["to_connect"][0]
        assert "profile_url" in conn
        assert "site" in conn
        assert "added_at" in conn
        assert conn["site"] == "testsite"


class TestConnectFromQueue:
    """Test sending connection requests from queue."""

    @patch('pipeline.workers.account_manager.LinkedInBot')
    def test_connect_from_queue_calls_bot(self, mock_bot_class, tmp_path):
        """Should call bot.send_connection for queued profiles."""
        from pipeline.workers.account_manager import AccountManager

        mock_bot = MagicMock()
        mock_bot.send_connection.return_value = True
        mock_bot_class.return_value = mock_bot

        # Pre-populate queue
        queue_data = {
            "to_connect": [{"profile_url": "https://linkedin.com/in/johndoe", "site": "testsite", "added_at": "2024-01-01"}],
            "connected": [],
            "discovered": [],
            "stats": {}
        }
        with open(tmp_path / "accounts_queue.json", "w") as f:
            json.dump(queue_data, f)

        manager = AccountManager(queues_dir=tmp_path, bot=mock_bot)
        sent = manager.connect_from_queue(count=1, delay_min=0, delay_max=0)

        assert sent == 1
        mock_bot.send_connection.assert_called_once()

    @patch('pipeline.workers.account_manager.LinkedInBot')
    def test_successful_connect_moves_to_connected(self, mock_bot_class, tmp_path):
        """Successfully connected profiles should move to connected list."""
        from pipeline.workers.account_manager import AccountManager

        mock_bot = MagicMock()
        mock_bot.send_connection.return_value = True

        queue_data = {
            "to_connect": [{"profile_url": "https://linkedin.com/in/johndoe", "site": "testsite", "added_at": "2024-01-01"}],
            "connected": [],
            "discovered": [],
            "stats": {}
        }
        with open(tmp_path / "accounts_queue.json", "w") as f:
            json.dump(queue_data, f)

        manager = AccountManager(queues_dir=tmp_path, bot=mock_bot)
        manager.connect_from_queue(count=1, delay_min=0, delay_max=0)

        with open(tmp_path / "accounts_queue.json") as f:
            data = json.load(f)

        assert len(data["to_connect"]) == 0
        assert len(data["connected"]) == 1

    @patch('pipeline.workers.account_manager.LinkedInBot')
    def test_failed_connect_stays_in_queue(self, mock_bot_class, tmp_path):
        """Failed connections should stay in queue for retry."""
        from pipeline.workers.account_manager import AccountManager

        mock_bot = MagicMock()
        mock_bot.send_connection.return_value = False

        queue_data = {
            "to_connect": [{"profile_url": "https://linkedin.com/in/johndoe", "site": "testsite", "added_at": "2024-01-01"}],
            "connected": [],
            "discovered": [],
            "stats": {}
        }
        with open(tmp_path / "accounts_queue.json", "w") as f:
            json.dump(queue_data, f)

        manager = AccountManager(queues_dir=tmp_path, bot=mock_bot)
        manager.connect_from_queue(count=1, delay_min=0, delay_max=0)

        with open(tmp_path / "accounts_queue.json") as f:
            data = json.load(f)

        assert len(data["to_connect"]) == 1  # Still in queue


class TestDiscovery:
    """Test discovering accounts from connections."""

    def test_promote_discovered(self, tmp_path):
        """Should move discovered to to_connect queue."""
        from pipeline.workers.account_manager import AccountManager

        queue_data = {
            "to_connect": [],
            "connected": [],
            "discovered": [
                {"profile_url": "url1", "site": "testsite"},
                {"profile_url": "url2", "site": "testsite"}
            ],
            "stats": {}
        }
        with open(tmp_path / "accounts_queue.json", "w") as f:
            json.dump(queue_data, f)

        manager = AccountManager(queues_dir=tmp_path)
        moved = manager.promote_discovered(count=1)

        assert moved == 1

        with open(tmp_path / "accounts_queue.json") as f:
            data = json.load(f)

        assert len(data["to_connect"]) == 1
        assert len(data["discovered"]) == 1


class TestGetStats:
    """Test statistics retrieval."""

    def test_get_stats_returns_counts(self, tmp_path):
        """Should return queue counts."""
        from pipeline.workers.account_manager import AccountManager

        queue_data = {
            "to_connect": [{"profile_url": "url1"}, {"profile_url": "url2"}],
            "connected": [{"profile_url": "url3"}],
            "discovered": [{"profile_url": "url4"}],
            "stats": {"total_connected": 1}
        }
        with open(tmp_path / "accounts_queue.json", "w") as f:
            json.dump(queue_data, f)

        manager = AccountManager(queues_dir=tmp_path)
        stats = manager.get_stats()

        assert stats["to_connect"] == 2
        assert stats["connected"] == 1
        assert stats["discovered"] == 1


class TestSiteFiltering:
    """Test site-based filtering."""

    def test_get_connections_by_site(self, tmp_path):
        """Should filter connections by site."""
        from pipeline.workers.account_manager import AccountManager

        queue_data = {
            "to_connect": [
                {"profile_url": "url1", "site": "site_a"},
                {"profile_url": "url2", "site": "site_b"}
            ],
            "connected": [],
            "discovered": [],
            "stats": {}
        }
        with open(tmp_path / "accounts_queue.json", "w") as f:
            json.dump(queue_data, f)

        manager = AccountManager(queues_dir=tmp_path)
        connections = manager.get_to_connect(site="site_a")

        assert len(connections) == 1
        assert connections[0]["profile_url"] == "url1"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

"""
TDD Tests for Search Prospector Worker.

Tests ensure:
1. Search execution from saved searches
2. Profile extraction from search results
3. Prospect creation from discovered profiles
4. Site segmentation
5. Integration with queue manager
"""
import pytest
import sys
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, MagicMock

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestSearchProspectorInit:
    """Test SearchProspector initialization."""

    def test_prospector_can_be_initialized(self, tmp_path):
        """Should create prospector without error."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        assert prospector is not None

    def test_prospector_has_queue_manager(self, tmp_path):
        """Prospector should have queue manager."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        assert prospector.queue is not None


class TestSearchExecution:
    """Test search execution."""

    def test_run_search_requires_site(self, tmp_path):
        """Should raise error without site."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        with pytest.raises(ValueError, match="site"):
            prospector.run_search("AI engineering", "")

    def test_run_search_returns_results(self, tmp_path):
        """Should return search results."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        # Mock search - returns simulated results
        results = prospector.run_search("AI engineering", "testsite", mock=True)

        assert 'posts' in results or 'profiles' in results
        assert results['search_keyword'] == "AI engineering"

    def test_run_saved_search(self, tmp_path):
        """Should run a saved search by ID."""
        from pipeline.workers.search_prospector import SearchProspector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        search_id = qm.add_saved_search("AI tools", "testsite")

        prospector = SearchProspector(queues_dir=tmp_path)
        results = prospector.run_saved_search(search_id, mock=True)

        assert results is not None

    def test_run_saved_search_updates_last_run(self, tmp_path):
        """Should update last_run timestamp after search."""
        from pipeline.workers.search_prospector import SearchProspector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        search_id = qm.add_saved_search("AI tools", "testsite")

        prospector = SearchProspector(queues_dir=tmp_path)
        prospector.run_saved_search(search_id, mock=True)

        searches = qm.get_saved_searches()
        assert searches[0]['last_run'] is not None


class TestProfileExtraction:
    """Test profile extraction from search results."""

    def test_extract_profiles_from_posts(self, tmp_path):
        """Should extract author profiles from posts."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        posts = [
            {
                'post_id': 'p1',
                'author': 'John Doe',
                'author_url': 'https://linkedin.com/in/johndoe',
                'text': 'Great AI content'
            },
            {
                'post_id': 'p2',
                'author': 'Jane Smith',
                'author_url': 'https://linkedin.com/in/janesmith',
                'text': 'ML insights'
            }
        ]

        profiles = prospector.extract_profiles_from_posts(posts)
        assert len(profiles) == 2
        assert profiles[0]['profile_url'] == 'https://linkedin.com/in/johndoe'

    def test_extract_profiles_deduplicates(self, tmp_path):
        """Should deduplicate profiles."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        posts = [
            {'author': 'John', 'author_url': 'https://linkedin.com/in/john'},
            {'author': 'John', 'author_url': 'https://linkedin.com/in/john'},
        ]

        profiles = prospector.extract_profiles_from_posts(posts)
        assert len(profiles) == 1


class TestProspectCreation:
    """Test prospect creation from discovered profiles."""

    def test_create_prospects_from_profiles(self, tmp_path):
        """Should create prospects from profiles."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        profiles = [
            {
                'display_name': 'John Doe',
                'profile_url': 'https://linkedin.com/in/johndoe',
                'headline': 'AI Engineer'
            }
        ]

        count = prospector.create_prospects(profiles, "testsite", source_search_id="s1")
        assert count == 1

        # Verify prospect was created
        prospects = prospector.queue.get_prospects()
        assert len(prospects) == 1
        assert prospects[0]['source_search_id'] == 's1'

    def test_create_prospects_skips_duplicates(self, tmp_path):
        """Should skip duplicate prospects."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        profiles = [
            {'display_name': 'John', 'profile_url': 'https://linkedin.com/in/john'}
        ]

        prospector.create_prospects(profiles, "testsite")
        count = prospector.create_prospects(profiles, "testsite")

        assert count == 0  # No new prospects

    def test_create_prospects_requires_site(self, tmp_path):
        """Should raise error without site."""
        from pipeline.workers.search_prospector import SearchProspector

        prospector = SearchProspector(queues_dir=tmp_path)
        with pytest.raises(ValueError, match="site"):
            prospector.create_prospects([{'profile_url': 'test'}], "")


class TestBatchOperations:
    """Test batch search operations."""

    def test_run_all_enabled_searches(self, tmp_path):
        """Should run all enabled searches for a site."""
        from pipeline.workers.search_prospector import SearchProspector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_saved_search("AI", "testsite")
        qm.add_saved_search("ML", "testsite")
        disabled_id = qm.add_saved_search("Disabled", "testsite")
        qm.toggle_search_enabled(disabled_id)

        prospector = SearchProspector(queues_dir=tmp_path)
        results = prospector.run_all_searches("testsite", mock=True)

        assert len(results) == 2  # Only enabled searches

    def test_run_all_searches_by_site(self, tmp_path):
        """Should only run searches for specified site."""
        from pipeline.workers.search_prospector import SearchProspector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_saved_search("AI", "site_a")
        qm.add_saved_search("ML", "site_b")

        prospector = SearchProspector(queues_dir=tmp_path)
        results = prospector.run_all_searches("site_a", mock=True)

        assert len(results) == 1


class TestSearchStats:
    """Test search statistics."""

    def test_get_search_stats(self, tmp_path):
        """Should return search statistics."""
        from pipeline.workers.search_prospector import SearchProspector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        qm.add_saved_search("AI", "testsite")

        prospector = SearchProspector(queues_dir=tmp_path)
        stats = prospector.get_stats()

        assert 'searches_total' in stats
        assert 'last_run' in stats


class TestFullWorkflow:
    """Test full search-to-prospect workflow."""

    def test_search_and_create_prospects(self, tmp_path):
        """Should search and create prospects in one call."""
        from pipeline.workers.search_prospector import SearchProspector
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        search_id = qm.add_saved_search("AI engineering", "testsite")

        prospector = SearchProspector(queues_dir=tmp_path)
        result = prospector.search_and_prospect(search_id, mock=True)

        assert 'prospects_created' in result
        assert result['search_id'] == search_id


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

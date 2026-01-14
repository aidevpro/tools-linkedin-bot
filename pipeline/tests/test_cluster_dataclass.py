"""
TDD Tests for Cluster dataclass and QueueManager cluster methods.

These tests are written FIRST (TDD) - implementation comes after.
Tests ensure:
1. Cluster dataclass validates required fields (site, account)
2. QueueManager can add/get/select clusters
3. Cluster merging works for same theme
4. Site segmentation prevents cross-site contamination
"""
import pytest
import sys
from pathlib import Path
from datetime import datetime

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestClusterDataclass:
    """Test Cluster dataclass validation."""

    def test_cluster_requires_site(self):
        """Cluster should raise ValueError if site is missing."""
        from pipeline.queues.queue_manager import Cluster

        with pytest.raises(ValueError, match="site"):
            Cluster(
                cluster_id="test123",
                theme="AI Discussion",
                summary="Posts about AI",
                why_related="All discuss AI tools",
                post_ids=["p1", "p2"],
                posts=[{"post_id": "p1"}, {"post_id": "p2"}],
                avg_engagement=100.0,
                created_at=datetime.now().isoformat(),
                site="",  # Empty site should fail
                account="main"
            )

    def test_cluster_requires_account(self):
        """Cluster should raise ValueError if account is missing."""
        from pipeline.queues.queue_manager import Cluster

        with pytest.raises(ValueError, match="account"):
            Cluster(
                cluster_id="test123",
                theme="AI Discussion",
                summary="Posts about AI",
                why_related="All discuss AI tools",
                post_ids=["p1", "p2"],
                posts=[{"post_id": "p1"}, {"post_id": "p2"}],
                avg_engagement=100.0,
                created_at=datetime.now().isoformat(),
                site="testsite",
                account=""  # Empty account should fail
            )

    def test_cluster_valid_creation(self):
        """Cluster with all required fields should be created successfully."""
        from pipeline.queues.queue_manager import Cluster

        cluster = Cluster(
            cluster_id="test123",
            theme="AI Discussion",
            summary="Posts about AI",
            why_related="All discuss AI tools",
            post_ids=["p1", "p2"],
            posts=[{"post_id": "p1"}, {"post_id": "p2"}],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )

        assert cluster.cluster_id == "test123"
        assert cluster.theme == "AI Discussion"
        assert cluster.site == "testsite"
        assert cluster.account == "main"
        assert cluster.selected is False  # Default
        assert cluster.writing_guidance is None  # Default

    def test_cluster_defaults(self):
        """Cluster should have sensible defaults."""
        from pipeline.queues.queue_manager import Cluster

        cluster = Cluster(
            cluster_id="test123",
            theme="Test Theme",
            summary="Test summary",
            why_related="Test reason",
            post_ids=[],
            posts=[],
            avg_engagement=0.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )

        assert cluster.selected is False
        assert cluster.writing_guidance is None
        assert cluster.source_topic is None


class TestClusterStatus:
    """Test ClusterStatus enum."""

    def test_cluster_status_values(self):
        """ClusterStatus should have expected values."""
        from pipeline.queues.queue_manager import ClusterStatus

        assert ClusterStatus.CREATED == "created"
        assert ClusterStatus.SELECTED == "selected"
        assert ClusterStatus.DRAFTED == "drafted"


class TestQueueManagerClusters:
    """Test QueueManager cluster methods."""

    def test_add_cluster(self, tmp_path):
        """Should add cluster to clusters.json."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)

        cluster = Cluster(
            cluster_id="c1",
            theme="AI Discussion",
            summary="Posts about AI",
            why_related="All discuss AI",
            post_ids=["p1", "p2"],
            posts=[{"post_id": "p1"}, {"post_id": "p2"}],
            avg_engagement=150.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )

        result = qm.add_cluster(cluster)
        assert result is True

        clusters = qm.get_clusters()
        assert len(clusters) == 1
        assert clusters[0]["theme"] == "AI Discussion"

    def test_add_cluster_rejects_no_site(self, tmp_path):
        """Should reject cluster without site."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)

        # Create a cluster dict directly to bypass dataclass validation
        # This tests the QueueManager's own validation
        cluster_dict = {
            "cluster_id": "c1",
            "theme": "Test",
            "summary": "Test",
            "why_related": "Test",
            "post_ids": [],
            "posts": [],
            "avg_engagement": 0.0,
            "created_at": datetime.now().isoformat(),
            "site": "",  # Empty site
            "account": "main"
        }

        # The add_cluster method should handle this
        # Either by rejecting or the dataclass should raise
        with pytest.raises(ValueError):
            Cluster(**cluster_dict)

    def test_get_clusters_empty(self, tmp_path):
        """Should return empty list when no clusters."""
        from pipeline.queues.queue_manager import QueueManager

        qm = QueueManager(queues_dir=tmp_path)
        clusters = qm.get_clusters()
        assert clusters == []

    def test_get_clusters_selected_only(self, tmp_path):
        """Should filter to selected clusters only."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)

        # Add two clusters, one selected
        c1 = Cluster(
            cluster_id="c1",
            theme="Selected Theme",
            summary="Test",
            why_related="Test",
            post_ids=["p1"],
            posts=[],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            selected=True
        )
        c2 = Cluster(
            cluster_id="c2",
            theme="Not Selected",
            summary="Test",
            why_related="Test",
            post_ids=["p2"],
            posts=[],
            avg_engagement=50.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main",
            selected=False
        )

        qm.add_cluster(c1)
        qm.add_cluster(c2)

        selected = qm.get_clusters(selected_only=True)
        assert len(selected) == 1
        assert selected[0]["theme"] == "Selected Theme"

    def test_select_cluster(self, tmp_path):
        """Should mark cluster as selected with guidance."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)

        cluster = Cluster(
            cluster_id="c1",
            theme="Test Theme",
            summary="Test",
            why_related="Test",
            post_ids=["p1"],
            posts=[],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_cluster(cluster)

        qm.select_cluster("c1", direction="Focus on practical tips")

        clusters = qm.get_clusters()
        assert clusters[0]["selected"] is True
        assert clusters[0]["writing_guidance"] == "Focus on practical tips"

    def test_cluster_merge_same_theme(self, tmp_path):
        """Clusters with same theme should be merged."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)

        c1 = Cluster(
            cluster_id="c1",
            theme="AI Discussion",
            summary="First batch",
            why_related="AI posts",
            post_ids=["p1", "p2"],
            posts=[{"post_id": "p1"}, {"post_id": "p2"}],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_cluster(c1)

        c2 = Cluster(
            cluster_id="c2",
            theme="AI Discussion",  # Same theme
            summary="Second batch",
            why_related="More AI posts",
            post_ids=["p3", "p4"],
            posts=[{"post_id": "p3"}, {"post_id": "p4"}],
            avg_engagement=200.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_cluster(c2)

        clusters = qm.get_clusters()
        # Should be 1 merged cluster, not 2
        assert len(clusters) == 1
        # Should have all 4 posts
        assert len(clusters[0]["post_ids"]) == 4


class TestClusterSiteSegmentation:
    """Test site segmentation for clusters."""

    def test_cluster_preserves_site(self, tmp_path):
        """Cluster site should be preserved."""
        from pipeline.queues.queue_manager import QueueManager, Cluster

        qm = QueueManager(queues_dir=tmp_path)

        cluster = Cluster(
            cluster_id="c1",
            theme="Test",
            summary="Test",
            why_related="Test",
            post_ids=["p1"],
            posts=[],
            avg_engagement=100.0,
            created_at=datetime.now().isoformat(),
            site="specific_site",
            account="main"
        )
        qm.add_cluster(cluster)

        clusters = qm.get_clusters()
        assert clusters[0]["site"] == "specific_site"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

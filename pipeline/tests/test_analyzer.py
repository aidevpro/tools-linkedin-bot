"""
TDD Tests for LinkedIn Post Analyzer.

Tests ensure:
1. Getting posts for analysis
2. Saving analysis results
3. Saving clusters
4. Cluster summary generation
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


class TestAnalyzerInit:
    """Test PostAnalyzer initialization."""

    def test_analyzer_can_be_initialized(self, tmp_path):
        """Should create analyzer without error."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        assert analyzer is not None

    def test_analyzer_has_queue_manager(self, tmp_path):
        """Analyzer should have queue manager."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        assert analyzer.queue is not None


class TestGetPostsForAnalysis:
    """Test getting posts for analysis."""

    def test_get_posts_for_analysis_returns_string(self, tmp_path):
        """Should return formatted string."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.get_posts_for_analysis()

        assert isinstance(result, str)

    def test_get_posts_returns_no_posts_message(self, tmp_path):
        """Should indicate when no posts available."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.get_posts_for_analysis()

        assert "No pending posts" in result or "no" in result.lower()

    def test_get_posts_formats_pending_posts(self, tmp_path):
        """Should format pending posts for analysis."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost
        from datetime import datetime

        # Create pending posts
        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1",
            text="AI is changing the future of work",
            author="johndoe",
            author_url="https://linkedin.com/in/johndoe",
            url="https://linkedin.com/post/1",
            likes=100,
            comments=50,
            reposts=10,
            collected_at=datetime.now().isoformat(),
            site="testsite"
        )
        qm.add_post(post)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.get_posts_for_analysis()

        assert "p1" in result
        assert "AI is changing" in result


class TestSaveAnalysis:
    """Test saving analysis results."""

    def test_save_analysis_updates_post(self, tmp_path):
        """Should update post with analysis data."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1", text="Test post", author="author", author_url="url",
            url="url", likes=10, comments=5, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        qm.add_post(post)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        analyzer.save_analysis(
            post_id="p1",
            topics=["AI", "Tech"],
            tone="informative",
            hook_type="question"
        )

        # Verify update
        posts = qm.get_posts()
        post = next((p for p in posts if p['post_id'] == 'p1'), None)
        assert post is not None
        assert post.get('topics') == ["AI", "Tech"]

    def test_save_analysis_marks_as_analyzed(self, tmp_path):
        """Should mark post as analyzed."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost, PostStatus
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1", text="Test post", author="author", author_url="url",
            url="url", likes=10, comments=5, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        qm.add_post(post)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        analyzer.save_analysis("p1", ["AI"], "neutral", "statement")

        posts = qm.get_posts()
        post = next((p for p in posts if p['post_id'] == 'p1'), None)
        assert post['status'] == PostStatus.ANALYZED


class TestSaveCluster:
    """Test saving clusters."""

    def test_save_cluster_creates_cluster(self, tmp_path):
        """Should create cluster from post IDs."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        post1 = LinkedInPost(
            post_id="p1", text="AI post 1", author="auth1", author_url="url1",
            url="url1", likes=100, comments=10, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        post2 = LinkedInPost(
            post_id="p2", text="AI post 2", author="auth2", author_url="url2",
            url="url2", likes=200, comments=20, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        qm.add_post(post1)
        qm.add_post(post2)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        cluster = analyzer.save_cluster(
            theme="AI Discussion",
            summary="Posts about AI trends",
            post_ids=["p1", "p2"],
            site="testsite"
        )

        assert cluster is not None
        assert cluster.theme == "AI Discussion"

    def test_save_cluster_requires_site(self, tmp_path):
        """Should raise error without site."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)

        with pytest.raises(ValueError, match="site"):
            analyzer.save_cluster(
                theme="Theme",
                summary="Summary",
                post_ids=["p1"],
                site=""
            )

    def test_save_cluster_calculates_avg_engagement(self, tmp_path):
        """Should calculate average engagement."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        post1 = LinkedInPost(
            post_id="p1", text="Post 1", author="auth", author_url="url",
            url="url1", likes=100, comments=10, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        post2 = LinkedInPost(
            post_id="p2", text="Post 2", author="auth", author_url="url",
            url="url2", likes=200, comments=20, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        qm.add_post(post1)
        qm.add_post(post2)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        cluster = analyzer.save_cluster(
            theme="Theme",
            summary="Summary",
            post_ids=["p1", "p2"],
            site="testsite"
        )

        # Avg = (110 + 220) / 2 = 165
        assert cluster.avg_engagement == 165.0

    def test_save_cluster_updates_post_status(self, tmp_path):
        """Should mark posts as clustered."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost, PostStatus
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1", text="Post 1", author="auth", author_url="url",
            url="url1", likes=100, comments=10, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        qm.add_post(post)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        cluster = analyzer.save_cluster(
            theme="Theme",
            summary="Summary",
            post_ids=["p1"],
            site="testsite"
        )

        posts = qm.get_posts()
        post = next((p for p in posts if p['post_id'] == 'p1'), None)
        assert post['status'] == PostStatus.CLUSTERED


class TestClusterSummary:
    """Test cluster summary generation."""

    def test_get_cluster_summary_returns_string(self, tmp_path):
        """Should return formatted string."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.get_cluster_summary()

        assert isinstance(result, str)

    def test_get_cluster_summary_no_clusters(self, tmp_path):
        """Should indicate when no clusters available."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.get_cluster_summary()

        assert "No clusters" in result or "no" in result.lower()

    def test_get_cluster_summary_formats_clusters(self, tmp_path):
        """Should format clusters for review."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, Cluster
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        cluster = Cluster(
            cluster_id="c1",
            theme="AI Trends",
            summary="Discussion about AI",
            why_related="All AI related",
            post_ids=["p1", "p2"],
            posts=[],
            avg_engagement=150.0,
            created_at=datetime.now().isoformat(),
            site="testsite",
            account="main"
        )
        qm.add_cluster(cluster)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.get_cluster_summary()

        assert "AI Trends" in result
        assert "c1" in result


class TestAnalyzeBatch:
    """Test batch analysis."""

    def test_analyze_batch_returns_string(self, tmp_path):
        """Should return formatted string."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.analyze_batch()

        assert isinstance(result, str)

    def test_analyze_batch_with_posts(self, tmp_path):
        """Should format posts for batch analysis."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        post = LinkedInPost(
            post_id="p1", text="Test post about AI", author="auth", author_url="url",
            url="url", likes=50, comments=10, reposts=0,
            collected_at=datetime.now().isoformat(), site="testsite"
        )
        qm.add_post(post)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.analyze_batch()

        assert "p1" in result or "1 posts" in result.lower() or "1 post" in result.lower()


class TestClusterPosts:
    """Test post clustering."""

    def test_cluster_posts_returns_string(self, tmp_path):
        """Should return formatted string."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.cluster_posts()

        assert isinstance(result, str)

    def test_cluster_posts_needs_minimum(self, tmp_path):
        """Should require minimum analyzed posts."""
        from pipeline.workers.analyzer import PostAnalyzer

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.cluster_posts(min_size=3)

        assert "Need" in result or "0" in result


class TestSiteFiltering:
    """Test site-based filtering."""

    def test_get_posts_by_site(self, tmp_path):
        """Should filter posts by site."""
        from pipeline.workers.analyzer import PostAnalyzer
        from pipeline.queues.queue_manager import QueueManager, LinkedInPost
        from datetime import datetime

        qm = QueueManager(queues_dir=tmp_path)
        post1 = LinkedInPost(
            post_id="p1", text="Post for site A", author="auth", author_url="url",
            url="url1", likes=10, comments=5, reposts=0,
            collected_at=datetime.now().isoformat(), site="site_a"
        )
        post2 = LinkedInPost(
            post_id="p2", text="Post for site B", author="auth", author_url="url",
            url="url2", likes=20, comments=10, reposts=0,
            collected_at=datetime.now().isoformat(), site="site_b"
        )
        qm.add_post(post1)
        qm.add_post(post2)

        analyzer = PostAnalyzer(queues_dir=tmp_path)
        result = analyzer.get_posts_for_analysis(site="site_a")

        assert "p1" in result
        assert "p2" not in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

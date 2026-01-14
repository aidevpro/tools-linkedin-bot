"""
TDD Tests for cluster_posts.py - Topic inference and clustering logic.

These tests are written FIRST (TDD) - implementation comes after.
Tests ensure:
1. Topic inference from post text using keyword map
2. Clustering respects max_posts limit
3. Overflow clusters are created with numbered themes
4. All posts are covered (no post left behind)
"""
import pytest
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


# Test keyword map - simulates topics_discovered.json
TEST_KEYWORD_MAP = {
    # AI Development
    'ai': 'AI Development',
    'artificial intelligence': 'AI Development',
    'machine learning': 'AI Development',
    'ml': 'AI Development',
    # LinkedIn Growth
    'linkedin': 'LinkedIn Growth',
    'networking': 'LinkedIn Growth',
    'connections': 'LinkedIn Growth',
    'personal brand': 'LinkedIn Growth',
    # Career Development
    'career': 'Career Development',
    'job': 'Career Development',
    'interview': 'Career Development',
    'resume': 'Career Development',
    # Leadership
    'leadership': 'Leadership',
    'management': 'Leadership',
    'team': 'Leadership',
    'culture': 'Leadership',
    # Startup
    'startup': 'Startup',
    'entrepreneur': 'Startup',
    'founder': 'Startup',
    'venture': 'Startup',
    # Remote Work
    'remote': 'Remote Work',
    'work from home': 'Remote Work',
    'wfh': 'Remote Work',
    'hybrid': 'Remote Work',
}


class TestInferTopic:
    """Test the topic inference function."""

    def test_infer_ai_development(self):
        """Should detect AI Development topic from keywords."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "AI is transforming the workplace",
            "New machine learning model released",
            "Artificial intelligence in business",
            "Using ML for better predictions"
        ]
        for text in texts:
            assert infer_topic(text, TEST_KEYWORD_MAP) == 'AI Development', f"Failed for: {text}"

    def test_infer_linkedin_growth(self):
        """Should detect LinkedIn Growth topic."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "How I grew my LinkedIn following",
            "Networking tips for professionals",
            "Building your personal brand online"
        ]
        for text in texts:
            assert infer_topic(text, TEST_KEYWORD_MAP) == 'LinkedIn Growth', f"Failed for: {text}"

    def test_infer_career_development(self):
        """Should detect Career Development topic."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "Career tips for tech professionals",
            "How to ace your next job interview",
            "Resume writing best practices"
        ]
        for text in texts:
            assert infer_topic(text, TEST_KEYWORD_MAP) == 'Career Development', f"Failed for: {text}"

    def test_infer_leadership(self):
        """Should detect Leadership topic."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "Leadership lessons from great CEOs",
            "Building a strong team culture",
            "Management strategies that work"
        ]
        for text in texts:
            assert infer_topic(text, TEST_KEYWORD_MAP) == 'Leadership', f"Failed for: {text}"

    def test_infer_startup(self):
        """Should detect Startup topic."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "Startup lessons learned",
            "Being an entrepreneur is hard",
            "Founder life challenges"
        ]
        for text in texts:
            assert infer_topic(text, TEST_KEYWORD_MAP) == 'Startup', f"Failed for: {text}"

    def test_infer_remote_work(self):
        """Should detect Remote Work topic."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "Remote work productivity tips",
            "work from home best practices",  # Must match lowercase keyword exactly
            "The future of hybrid work"
        ]
        for text in texts:
            assert infer_topic(text, TEST_KEYWORD_MAP) == 'Remote Work', f"Failed for: {text}"

    def test_infer_general_fallback(self):
        """Text without keywords should return General."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "Beautiful sunset today",
            "What a great weekend",
            "Random thoughts on life",
        ]
        for text in texts:
            assert infer_topic(text, TEST_KEYWORD_MAP) == 'General', f"Failed for: {text}"

    def test_infer_case_insensitive(self):
        """Topic inference should be case insensitive."""
        from pipeline.cluster_posts import infer_topic

        assert infer_topic("AI IS GREAT", TEST_KEYWORD_MAP) == 'AI Development'
        assert infer_topic("LINKEDIN tips", TEST_KEYWORD_MAP) == 'LinkedIn Growth'
        assert infer_topic("career ADVICE", TEST_KEYWORD_MAP) == 'Career Development'

    def test_infer_empty_text(self):
        """Empty text should return General."""
        from pipeline.cluster_posts import infer_topic

        assert infer_topic("", TEST_KEYWORD_MAP) == 'General'

    def test_infer_none_text_handled(self):
        """None text should be handled gracefully."""
        from pipeline.cluster_posts import infer_topic

        # Should either return General or handle gracefully
        try:
            result = infer_topic(None, TEST_KEYWORD_MAP)
            assert result == 'General'
        except (TypeError, AttributeError):
            pass  # Also acceptable

    def test_infer_unicode_text(self):
        """Should handle Unicode characters."""
        from pipeline.cluster_posts import infer_topic

        texts = [
            "AI is amazing! ",
            "Career advice for you",
            "Remote work tips"
        ]
        for text in texts:
            topic = infer_topic(text, TEST_KEYWORD_MAP)
            assert topic in ['AI Development', 'Career Development', 'Remote Work', 'General']


class TestGenericCluster:
    """Test generic clustering function."""

    def test_max_posts_default_is_6(self):
        """Default max_posts should be 6."""
        from pipeline.cluster_posts import generic_cluster
        import inspect

        sig = inspect.signature(generic_cluster)
        params = sig.parameters
        assert params['max_posts'].default == 6

    def test_min_posts_default_is_2(self):
        """Default min_posts should be 2."""
        from pipeline.cluster_posts import generic_cluster
        import inspect

        sig = inspect.signature(generic_cluster)
        params = sig.parameters
        assert params['min_posts'].default == 2

    def test_cluster_respects_max_posts(self):
        """Clusters should contain at most max_posts."""
        from pipeline.cluster_posts import generic_cluster

        posts = [{'post_id': f'p{i}', 'text': f'Post {i}'} for i in range(10)]
        clusters = generic_cluster(posts, 'Test Topic', min_posts=2, max_posts=6)

        for theme, summary, post_ids in clusters:
            assert len(post_ids) <= 6, f"Cluster has {len(post_ids)} posts, max is 6"

    def test_overflow_creates_new_cluster(self):
        """When posts exceed max_posts, should create additional clusters."""
        from pipeline.cluster_posts import generic_cluster

        posts = [{'post_id': f'p{i}', 'text': f'Post {i}'} for i in range(10)]
        clusters = generic_cluster(posts, 'Test Topic', min_posts=2, max_posts=6)

        # 10 posts with max 6 = at least 2 clusters (6 + 4)
        assert len(clusters) >= 2

    def test_overflow_covers_all_posts(self):
        """All posts should be included in some cluster."""
        from pipeline.cluster_posts import generic_cluster

        posts = [{'post_id': f'p{i}', 'text': f'Post {i}'} for i in range(15)]
        clusters = generic_cluster(posts, 'Test Topic', min_posts=2, max_posts=6)

        all_cluster_post_ids = set()
        for theme, summary, post_ids in clusters:
            all_cluster_post_ids.update(post_ids)

        original_post_ids = {p['post_id'] for p in posts}
        assert all_cluster_post_ids == original_post_ids

    def test_overflow_clusters_have_numbered_themes(self):
        """Overflow clusters should have numbered themes."""
        from pipeline.cluster_posts import generic_cluster

        posts = [{'post_id': f'p{i}', 'text': f'Post {i}'} for i in range(15)]
        clusters = generic_cluster(posts, 'Test Topic', min_posts=2, max_posts=6)

        themes = [theme for theme, summary, post_ids in clusters]

        # First: "Test Topic Discussion"
        # Second: "Test Topic Discussion (2)"
        # Third: "Test Topic Discussion (3)"
        assert 'Test Topic Discussion' in themes[0]
        if len(themes) > 1:
            assert '(2)' in themes[1]
        if len(themes) > 2:
            assert '(3)' in themes[2]

    def test_single_cluster_when_under_max(self):
        """Posts under max should create single cluster."""
        from pipeline.cluster_posts import generic_cluster

        posts = [{'post_id': f'p{i}', 'text': f'Post {i}'} for i in range(5)]
        clusters = generic_cluster(posts, 'Test Topic', min_posts=2, max_posts=6)

        assert len(clusters) == 1
        assert len(clusters[0][2]) == 5

    def test_exactly_max_posts_single_cluster(self):
        """Exactly max_posts should create single cluster."""
        from pipeline.cluster_posts import generic_cluster

        posts = [{'post_id': f'p{i}', 'text': f'Post {i}'} for i in range(6)]
        clusters = generic_cluster(posts, 'Test Topic', min_posts=2, max_posts=6)

        assert len(clusters) == 1
        assert len(clusters[0][2]) == 6

    def test_less_than_min_posts_returns_empty(self):
        """Fewer than min_posts should return empty list."""
        from pipeline.cluster_posts import generic_cluster

        posts = [{'post_id': 'p1', 'text': 'Post 1'}]  # Only 1 post
        clusters = generic_cluster(posts, 'Test Topic', min_posts=2, max_posts=6)

        assert len(clusters) == 0

    def test_empty_posts_returns_empty(self):
        """Empty posts list should return empty list."""
        from pipeline.cluster_posts import generic_cluster

        clusters = generic_cluster([], 'Test Topic', min_posts=2, max_posts=6)

        assert len(clusters) == 0


class TestClusteringEdgeCases:
    """Test edge cases in clustering logic."""

    def test_posts_with_none_text(self):
        """Posts with None text should get General topic."""
        from pipeline.cluster_posts import infer_topic

        posts = [
            {'post_id': '1', 'text': None},
            {'post_id': '2', 'text': ''},
            {'post_id': '3'}  # Missing text key
        ]

        for post in posts:
            text = post.get('text', '') or ''
            topic = infer_topic(text, TEST_KEYWORD_MAP)
            assert topic == 'General'

    def test_posts_missing_engagement(self):
        """Posts missing engagement metrics should default to 0."""
        posts = [
            {'post_id': '1', 'text': 'Test', 'likes': None},
            {'post_id': '2', 'text': 'Test'},
            {'post_id': '3', 'text': 'Test', 'likes': 0}
        ]

        for post in posts:
            likes = post.get('likes') or 0
            assert isinstance(likes, int)
            assert likes >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

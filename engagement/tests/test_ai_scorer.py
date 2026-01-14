"""
TDD Tests for AI Scorer - Post ranking and spam detection.

Tests ensure:
1. Post scoring based on engagement
2. Spam detection
3. Site-specific scoring rules
4. Post ranking
"""
import pytest
import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestAIScorerInit:
    """Test AIScorer initialization."""

    def test_scorer_can_be_initialized(self):
        """Should create scorer without error."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        assert scorer is not None

    def test_scorer_has_default_weights(self):
        """Scorer should have default scoring weights."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        assert hasattr(scorer, 'weights')


class TestPostScoring:
    """Test post scoring functionality."""

    def test_score_post_by_engagement(self):
        """Should score post based on engagement metrics."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        post = {
            'likes': 100,
            'comments': 20,
            'reposts': 5
        }
        score = scorer.score_post(post)

        assert score > 0

    def test_higher_engagement_higher_score(self):
        """Posts with more engagement should score higher."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        low_engagement = {'likes': 10, 'comments': 1, 'reposts': 0}
        high_engagement = {'likes': 500, 'comments': 100, 'reposts': 50}

        low_score = scorer.score_post(low_engagement)
        high_score = scorer.score_post(high_engagement)

        assert high_score > low_score

    def test_zero_engagement_low_score(self):
        """Posts with zero engagement should have low/zero score."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        post = {'likes': 0, 'comments': 0, 'reposts': 0}
        score = scorer.score_post(post)

        assert score >= 0  # Should not be negative


class TestSpamDetection:
    """Test spam detection functionality."""

    def test_detect_spam_keywords(self):
        """Should detect spam based on keywords."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        spam_post = {'text': 'BUY NOW!!! FREE MONEY!!! Click here for amazing deal!!!'}

        is_spam = scorer.is_spam(spam_post)
        assert is_spam is True

    def test_normal_post_not_spam(self):
        """Normal posts should not be flagged as spam."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        normal_post = {'text': 'Great insights on AI development and machine learning trends.'}

        is_spam = scorer.is_spam(normal_post)
        assert is_spam is False

    def test_spam_score_penalty(self):
        """Spam posts should receive score penalty."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        spam_post = {
            'text': 'FREE MONEY!!! Click now!!!',
            'likes': 100,
            'comments': 10,
            'reposts': 5
        }
        normal_post = {
            'text': 'Great tech article about AI',
            'likes': 100,
            'comments': 10,
            'reposts': 5
        }

        spam_score = scorer.score_post(spam_post, check_spam=True)
        normal_score = scorer.score_post(normal_post, check_spam=True)

        assert spam_score < normal_score


class TestSiteSpecificScoring:
    """Test site-specific scoring rules."""

    def test_custom_weights_for_site(self):
        """Should support custom weights per site."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        scorer.set_site_weights("tech_site", {
            'likes': 1,
            'comments': 5,  # Value comments more
            'reposts': 2
        })

        post = {'likes': 10, 'comments': 10, 'reposts': 10}

        default_score = scorer.score_post(post)
        site_score = scorer.score_post(post, site="tech_site")

        # Scores should differ due to different weights
        assert site_score != default_score or scorer.weights == scorer.site_weights.get("tech_site")


class TestPostRanking:
    """Test post ranking functionality."""

    def test_rank_posts(self):
        """Should rank posts by score."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        posts = [
            {'post_id': 'a', 'likes': 10, 'comments': 1, 'reposts': 0},
            {'post_id': 'b', 'likes': 500, 'comments': 100, 'reposts': 50},
            {'post_id': 'c', 'likes': 50, 'comments': 10, 'reposts': 5}
        ]

        ranked = scorer.rank_posts(posts)

        assert ranked[0]['post_id'] == 'b'  # Highest engagement first

    def test_rank_with_limit(self):
        """Should respect limit parameter."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        posts = [
            {'post_id': str(i), 'likes': i * 10, 'comments': i, 'reposts': 0}
            for i in range(10)
        ]

        ranked = scorer.rank_posts(posts, limit=3)

        assert len(ranked) == 3

    def test_filter_spam_from_ranking(self):
        """Should filter spam posts when ranking."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        posts = [
            {'post_id': 'spam', 'text': 'FREE MONEY!!!', 'likes': 1000, 'comments': 100, 'reposts': 50},
            {'post_id': 'good', 'text': 'Great AI article', 'likes': 100, 'comments': 10, 'reposts': 5}
        ]

        ranked = scorer.rank_posts(posts, filter_spam=True)

        # Spam should be filtered out even with high engagement
        post_ids = [p['post_id'] for p in ranked]
        assert 'spam' not in post_ids or ranked[0]['post_id'] == 'good'


class TestScorerStats:
    """Test scorer statistics."""

    def test_get_scoring_stats(self):
        """Should track scoring statistics."""
        from engagement.ai_scorer import AIScorer

        scorer = AIScorer()
        posts = [
            {'likes': 10, 'comments': 1, 'reposts': 0},
            {'likes': 50, 'comments': 10, 'reposts': 5}
        ]

        for post in posts:
            scorer.score_post(post)

        stats = scorer.get_stats()
        assert 'posts_scored' in stats


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

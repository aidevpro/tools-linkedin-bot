"""
AI Scorer - Post ranking and spam detection for LinkedIn engagement.
Scores posts based on engagement metrics and content quality.
"""
import re
from typing import List, Optional


# Common spam indicators
SPAM_KEYWORDS = [
    'free money', 'click here', 'buy now', 'limited time',
    'act now', 'guaranteed', 'no risk', 'winner', 'congratulations',
    'million dollars', 'make money fast', 'work from home scam',
    'crypto giveaway', 'dm me for'
]

SPAM_PATTERNS = [
    r'!!!+',  # Multiple exclamation marks
    r'\$\$\$+',  # Multiple dollar signs
    r'(?:click|tap)\s+(?:here|link|bio)',  # Click bait
    r'(?:dm|message)\s+me\s+(?:now|for)',  # DM spam
]


class AIScorer:
    """Scores and ranks LinkedIn posts for engagement potential."""

    def __init__(self):
        """Initialize scorer with default weights."""
        self.weights = {
            'likes': 2,
            'comments': 3,
            'reposts': 1
        }
        self.site_weights = {}
        self._posts_scored = 0
        self._spam_detected = 0

    def set_site_weights(self, site: str, weights: dict):
        """Set custom scoring weights for a specific site.

        Args:
            site: Site identifier
            weights: Dict with likes, comments, reposts weights
        """
        self.site_weights[site] = weights

    def score_post(self, post: dict, site: str = None, check_spam: bool = False) -> float:
        """Score a post based on engagement metrics.

        Args:
            post: Post dict with likes, comments, reposts
            site: Optional site for custom weights
            check_spam: If True, penalize spam posts

        Returns:
            Engagement score
        """
        weights = self.site_weights.get(site, self.weights) if site else self.weights

        likes = post.get('likes', 0)
        comments = post.get('comments', 0)
        reposts = post.get('reposts', 0)

        score = (
            likes * weights.get('likes', 2) +
            comments * weights.get('comments', 3) +
            reposts * weights.get('reposts', 1)
        )

        # Apply spam penalty
        if check_spam and self.is_spam(post):
            score *= 0.1  # 90% penalty for spam

        self._posts_scored += 1
        return score

    def is_spam(self, post: dict) -> bool:
        """Detect if a post is spam.

        Args:
            post: Post dict with text content

        Returns:
            True if spam detected
        """
        text = post.get('text', '').lower()

        # Check keywords
        for keyword in SPAM_KEYWORDS:
            if keyword in text:
                self._spam_detected += 1
                return True

        # Check patterns
        for pattern in SPAM_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                self._spam_detected += 1
                return True

        return False

    def rank_posts(self, posts: List[dict], limit: int = None,
                   site: str = None, filter_spam: bool = False) -> List[dict]:
        """Rank posts by engagement score.

        Args:
            posts: List of posts to rank
            limit: Optional max number to return
            site: Optional site for custom weights
            filter_spam: If True, exclude spam posts

        Returns:
            Sorted list of posts (highest score first)
        """
        # Filter spam if requested
        if filter_spam:
            posts = [p for p in posts if not self.is_spam(p)]

        # Score and sort
        scored = []
        for post in posts:
            score = self.score_post(post, site=site, check_spam=False)
            scored.append({**post, '_score': score})

        ranked = sorted(scored, key=lambda x: x['_score'], reverse=True)

        # Remove internal score field
        for p in ranked:
            p.pop('_score', None)

        if limit:
            return ranked[:limit]

        return ranked

    def get_stats(self) -> dict:
        """Get scorer statistics.

        Returns:
            Dict with posts_scored, spam_detected
        """
        return {
            'posts_scored': self._posts_scored,
            'spam_detected': self._spam_detected
        }

    def reset_stats(self):
        """Reset scoring statistics."""
        self._posts_scored = 0
        self._spam_detected = 0

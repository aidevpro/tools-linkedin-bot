"""
Engagement Simulation - Natural browsing and interaction patterns.
Simulates human-like behavior for likes, follows, and browsing.
"""
import random
import uuid
from datetime import datetime, timedelta
from typing import Optional


class EngagementSimulator:
    """Simulates natural engagement patterns on LinkedIn."""

    def __init__(self):
        """Initialize engagement simulator."""
        self.rate_limits = {
            'likes_per_hour': 30,
            'follows_per_hour': 10,
            'comments_per_hour': 5
        }
        self._session_id = None
        self._session_start = None
        self._actions = []
        self._session_status = 'inactive'

    def start_session(self) -> str:
        """Start a new engagement session.

        Returns:
            session_id
        """
        self._session_id = str(uuid.uuid4())[:8]
        self._session_start = datetime.now()
        self._actions = []
        self._session_status = 'active'
        return self._session_id

    def end_session(self):
        """End the current engagement session."""
        self._session_status = 'ended'

    def get_browse_delay(self) -> float:
        """Get a natural delay between browse actions.

        Returns:
            Delay in seconds
        """
        # Natural reading/browsing time varies
        base_delay = random.uniform(2.0, 8.0)
        variance = random.uniform(-1.0, 3.0)
        return max(1.0, base_delay + variance)

    def get_scroll_pattern(self) -> dict:
        """Generate a natural scroll pattern.

        Returns:
            Dict with scroll_count and pause_duration
        """
        return {
            'scroll_count': random.randint(2, 6),
            'pause_duration': random.uniform(1.0, 4.0)
        }

    def should_like(self, post: dict) -> bool:
        """Decide whether to like a post.

        Args:
            post: Post data with engagement metrics

        Returns:
            True if should like
        """
        # Check rate limits first
        if not self.can_perform_action('like'):
            return False

        # Base probability
        prob = 0.3

        # Increase for high engagement
        likes = post.get('likes', 0)
        comments = post.get('comments', 0)

        if likes > 100:
            prob += 0.2
        if comments > 20:
            prob += 0.1

        # Content length bonus
        text = post.get('text', '')
        if len(text) > 200:
            prob += 0.1

        return random.random() < min(prob, 0.8)

    def should_follow(self, account: dict) -> bool:
        """Decide whether to follow an account.

        Args:
            account: Account data

        Returns:
            True if should follow
        """
        if not self.can_perform_action('follow'):
            return False

        prob = 0.2

        # Increase for relevant accounts
        relevance = account.get('relevance', 0.5)
        prob += relevance * 0.3

        # Established accounts more likely
        followers = account.get('followers', 0)
        if followers > 1000:
            prob += 0.1
        if followers > 10000:
            prob += 0.1

        return random.random() < min(prob, 0.6)

    def can_perform_action(self, action_type: str) -> bool:
        """Check if action is within rate limits.

        Args:
            action_type: 'like', 'follow', or 'comment'

        Returns:
            True if action is allowed
        """
        limit_key = f'{action_type}s_per_hour'
        limit = self.rate_limits.get(limit_key, 30)

        # Count actions in last hour
        one_hour_ago = datetime.now() - timedelta(hours=1)
        recent_actions = [
            a for a in self._actions
            if a['type'] == action_type and a['time'] > one_hour_ago
        ]

        return len(recent_actions) < limit

    def record_action(self, action_type: str, target_id: str):
        """Record an engagement action.

        Args:
            action_type: 'like', 'follow', or 'comment'
            target_id: ID of post or account
        """
        self._actions.append({
            'type': action_type,
            'target': target_id,
            'time': datetime.now()
        })

    def get_session_stats(self) -> dict:
        """Get statistics for current session.

        Returns:
            Dict with likes, follows, comments counts
        """
        likes = len([a for a in self._actions if a['type'] == 'like'])
        follows = len([a for a in self._actions if a['type'] == 'follow'])
        comments = len([a for a in self._actions if a['type'] == 'comment'])

        duration = 0
        if self._session_start:
            duration = (datetime.now() - self._session_start).total_seconds()

        return {
            'session_id': self._session_id,
            'likes': likes,
            'follows': follows,
            'comments': comments,
            'total_actions': len(self._actions),
            'duration': duration,
            'status': self._session_status
        }

    def get_break_duration(self) -> float:
        """Get duration for a natural engagement break.

        Returns:
            Break duration in seconds
        """
        # Take breaks between 30 seconds and 5 minutes
        return random.uniform(30, 300)

    def simulate_human_delay(self) -> float:
        """Get a delay that simulates human reaction time.

        Returns:
            Delay in seconds
        """
        # Human reaction + thinking time
        return random.uniform(0.5, 2.5)

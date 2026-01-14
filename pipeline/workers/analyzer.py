"""
Analyzer Worker - Data handling for LinkedIn post analysis.

AI analysis happens via Claude Code Task agents, not here.
This module:
- Reads posts from queue
- Formats data for Claude Code analysis
- Saves analysis results back to queue
- Creates clusters from analyzed posts

The actual AI analysis is done by Opus spawning haiku agents.
"""
import sys
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Optional
from collections import Counter

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager, Cluster, PostStatus


class PostAnalyzer:
    """Data handler for post analysis. AI work done via Claude Code."""

    def __init__(self, queues_dir: Path = None):
        """Initialize analyzer.

        Args:
            queues_dir: Directory for queue files
        """
        self.queue = QueueManager(queues_dir=queues_dir)

    def get_posts_for_analysis(self, limit: int = 30, site: str = None) -> str:
        """Get pending posts formatted for Claude Code analysis.

        Args:
            limit: Max posts to return
            site: Optional site filter

        Returns:
            Formatted string for Opus/haiku to analyze
        """
        pending = self.queue.get_pending_posts(limit, site=site)
        if not pending:
            return "No pending posts to analyze."

        lines = [f"## {len(pending)} Posts for Analysis\n"]
        for i, p in enumerate(pending, 1):
            lines.append(f"### Post {i} (ID: {p['post_id']})")
            lines.append(f"Text: {p['text'][:300]}")
            lines.append(f"Engagement: {p.get('likes', 0)}L, {p.get('comments', 0)}C, {p.get('reposts', 0)}R")
            lines.append(f"Author: {p['author']}\n")

        return "\n".join(lines)

    def save_analysis(self, post_id: str, topics: list, tone: str, hook_type: str):
        """Save analysis results from Claude Code back to queue.

        Args:
            post_id: Post ID to update
            topics: List of topics identified
            tone: Tone of the post (informative, provocative, etc.)
            hook_type: Type of hook used (question, statement, etc.)
        """
        self.queue.update_post_status(
            post_id,
            PostStatus.ANALYZED,
            topics=topics,
            tone=tone,
            hook_type=hook_type
        )

    def save_cluster(self, theme: str, summary: str, post_ids: list,
                     site: str, account: str = "main",
                     direction: str = None, why_related: str = None,
                     source_topic: str = None) -> Cluster:
        """Save a cluster created by Claude Code.

        Args:
            theme: Cluster theme/title
            summary: Brief summary of the cluster
            post_ids: List of post IDs in this cluster
            site: REQUIRED - Site this cluster belongs to
            account: Account name (default: main)
            direction: Optional writing guidance
            why_related: Optional explanation of relatedness
            source_topic: Optional source topic

        Returns:
            Created Cluster object

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("site is required for save_cluster")

        # Get posts and calculate avg engagement
        all_posts = self.queue.get_posts(limit=500)
        cluster_posts = [p for p in all_posts if p['post_id'] in post_ids]

        # Calculate average engagement (likes + comments)
        avg_eng = 0.0
        if cluster_posts:
            avg_eng = sum(
                p.get('likes', 0) + p.get('comments', 0)
                for p in cluster_posts
            ) / len(cluster_posts)

        # Determine source_topic from posts if not provided
        if not source_topic and cluster_posts:
            topics = [p.get('source_topic') for p in cluster_posts if p.get('source_topic')]
            if topics:
                source_topic = Counter(topics).most_common(1)[0][0]

        cluster = Cluster(
            cluster_id=hashlib.md5(theme.encode()).hexdigest()[:8],
            theme=theme,
            summary=summary,
            why_related=why_related or summary,
            post_ids=post_ids,
            posts=cluster_posts,
            avg_engagement=avg_eng,
            created_at=datetime.now().isoformat(),
            site=site,
            account=account,
            selected=False,
            writing_guidance=direction,
            source_topic=source_topic
        )
        self.queue.add_cluster(cluster)

        # Update post statuses
        for pid in post_ids:
            self.queue.update_post_status(pid, PostStatus.CLUSTERED, cluster_id=cluster.cluster_id)

        return cluster

    def analyze_batch(self, limit: int = 30, site: str = None) -> str:
        """Get posts ready for Claude Code analysis.

        Args:
            limit: Max posts to analyze
            site: Optional site filter

        Returns:
            Formatted data - actual analysis done by Opus spawning haiku
        """
        pending = self.queue.get_pending_posts(limit, site=site)
        if not pending:
            return "No pending posts to analyze."

        return self.get_posts_for_analysis(limit, site)

    def cluster_posts(self, min_size: int = 2, site: str = None) -> str:
        """Get analyzed posts ready for Claude Code clustering.

        Args:
            min_size: Minimum posts required for clustering
            site: Optional site filter

        Returns:
            Formatted data - actual clustering done by Opus spawning haiku
        """
        analyzed = self.queue.get_analyzed_posts(limit=100, site=site)

        if len(analyzed) < min_size:
            return f"Need {min_size}+ analyzed posts. Have {len(analyzed)}."

        lines = [f"## {len(analyzed)} Analyzed Posts for Clustering\n"]
        for p in analyzed:
            lines.append(f"- ID: {p['post_id']}")
            lines.append(f"  Text: {p['text'][:150]}...")
            lines.append(f"  Topics: {p.get('topics', [])}")
            lines.append(f"  Engagement: {p.get('likes', 0)}L, {p.get('comments', 0)}C\n")

        return "\n".join(lines)

    def get_cluster_summary(self) -> str:
        """Get clusters formatted for Opus review.

        Returns:
            Formatted string with cluster summaries
        """
        clusters = self.queue.get_clusters()
        if not clusters:
            return "No clusters available."

        lines = ["## Clusters for Review\n"]
        for c in sorted(clusters, key=lambda x: x.get('avg_engagement', 0), reverse=True):
            lines.append(f"### {c['theme']} (ID: {c['cluster_id']})")
            lines.append(f"- Posts: {len(c['post_ids'])}")
            lines.append(f"- Avg engagement: {c.get('avg_engagement', 0):.0f}")
            lines.append(f"- Summary: {c['summary']}")
            if c.get('writing_guidance'):
                lines.append(f"- Angle: {c['writing_guidance']}")
            lines.append("")

        return "\n".join(lines)


def main():
    """CLI for data operations only."""
    import argparse
    parser = argparse.ArgumentParser(description="Analyzer data handler")
    parser.add_argument('action', choices=['pending', 'clusters', 'analyzed'])
    parser.add_argument('--limit', type=int, default=30)
    parser.add_argument('--site', help="Filter by site")

    args = parser.parse_args()
    analyzer = PostAnalyzer()

    if args.action == 'pending':
        print(analyzer.get_posts_for_analysis(args.limit, args.site))
    elif args.action == 'clusters':
        print(analyzer.get_cluster_summary())
    elif args.action == 'analyzed':
        print(analyzer.cluster_posts(site=args.site))


if __name__ == "__main__":
    main()

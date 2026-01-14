"""
LinkedIn Writer Worker - Post generation using GPT-4o.

This module:
- Generates LinkedIn posts from cluster context using GPT-4o API
- Saves drafts automatically
- Lists pending drafts

No character limit like Twitter - LinkedIn posts can be longer.
"""
import sys
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional, List

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager, PostDraft, DraftStatus


def write_linkedin_post(context: str, brand_voice: str = None) -> str:
    """Generate a LinkedIn post using GPT-4o API.

    Args:
        context: Context about what to write (theme, summary, reference posts)
        brand_voice: Optional brand voice guidelines

    Returns:
        Generated post text
    """
    try:
        from core.gpt_writer import write_post
        return write_post(context, brand_voice=brand_voice)
    except ImportError:
        # Fallback for testing when gpt_writer not available
        return f"Generated post about: {context[:50]}..."


class LinkedInWriter:
    """LinkedIn post writer using GPT-4o API."""

    def __init__(self, queues_dir: Path = None):
        self.queue = QueueManager(queues_dir=queues_dir)

    def generate_posts(self, count_per_cluster: int = 2, cluster_id: str = None,
                       site: str = None, account: str = None) -> List[PostDraft]:
        """Generate LinkedIn posts using GPT-4o for selected clusters.

        Args:
            count_per_cluster: How many posts per cluster
            cluster_id: Optional specific cluster ID
            site: REQUIRED - Site this draft belongs to
            account: REQUIRED - Account this draft belongs to

        Returns:
            List of saved draft objects

        Raises:
            ValueError: If site/account not provided
        """
        if not site:
            raise ValueError("generate_posts requires site parameter")
        if not account:
            raise ValueError("generate_posts requires account parameter")

        if cluster_id:
            clusters = [c for c in self.queue.get_clusters() if c['cluster_id'] == cluster_id]
        else:
            clusters = self.queue.get_clusters(selected_only=True)

        if not clusters:
            return []

        drafts = []
        for cluster in clusters:
            # Get site/account from cluster or use provided values
            cluster_site = site or cluster.get('site')
            cluster_account = account or cluster.get('account')

            # Build context for GPT
            context = f"Theme: {cluster.get('theme', 'N/A')}\n"
            context += f"Summary: {cluster.get('summary', 'N/A')}\n"

            if cluster.get('writing_guidance'):
                context += f"Writing Guidance: {cluster['writing_guidance']}\n"

            posts = cluster.get('posts', [])
            if posts:
                context += "\nReference posts for inspiration:\n"
                for p in posts[:5]:
                    text = p.get('text', '')[:300]
                    likes = p.get('likes', 0)
                    context += f"- ({likes} likes) {text}\n"

            # Generate posts
            for i in range(count_per_cluster):
                varied_context = context
                if i > 0:
                    varied_context += f"\n(Generate a DIFFERENT angle than previous posts)"

                post_text = write_linkedin_post(varied_context)
                if post_text:
                    draft = self.save_draft(
                        post_text,
                        site=cluster_site,
                        account=cluster_account,
                        cluster_id=cluster.get('cluster_id'),
                        inspiration_ids=[p.get('post_id') for p in posts[:5]]
                    )
                    drafts.append(draft)

        return drafts

    def get_writing_context(self, cluster_id: str = None) -> str:
        """Get full context for manual review.

        Args:
            cluster_id: Optional specific cluster ID

        Returns:
            Formatted context string
        """
        if cluster_id:
            clusters = [c for c in self.queue.get_clusters() if c['cluster_id'] == cluster_id]
        else:
            clusters = self.queue.get_clusters(selected_only=True)

        if not clusters:
            return "No clusters selected. Run clustering and select clusters first."

        lines = ["## Writing Context\n"]

        for cluster in clusters:
            lines.append(f"### Cluster: {cluster['theme']}")
            lines.append(f"Summary: {cluster['summary']}")
            lines.append(f"Why Related: {cluster.get('why_related', 'N/A')}")
            if cluster.get('writing_guidance'):
                lines.append(f"Writing Guidance: {cluster['writing_guidance']}")

            posts = cluster.get('posts', [])
            if posts:
                lines.append(f"\n**All {len(posts)} Reference Posts:**")
                for i, p in enumerate(posts, 1):
                    likes = p.get('likes', 0)
                    author = p.get('author', 'unknown')
                    text = p.get('text', '')
                    lines.append(f"\n[{i}] @{author} ({likes:,} likes)")
                    lines.append(f"    {text[:500]}")
            lines.append("\n" + "=" * 50 + "\n")

        return "\n".join(lines)

    def save_draft(self, text: str, site: str = None, account: str = None,
                   cluster_id: str = None, inspiration_ids: List[str] = None) -> PostDraft:
        """Save a draft.

        Args:
            text: Draft text content
            site: REQUIRED - Site this draft belongs to
            account: REQUIRED - Account this draft belongs to
            cluster_id: Optional cluster ID this draft was generated from
            inspiration_ids: Optional list of post IDs that inspired this

        Returns:
            PostDraft object

        Raises:
            ValueError: If site or account is not provided
        """
        if not site:
            raise ValueError("save_draft requires site parameter")
        if not account:
            raise ValueError("save_draft requires account parameter")

        draft = PostDraft(
            draft_id=hashlib.md5(f"{text}{datetime.now().isoformat()}".encode()).hexdigest()[:12],
            text=text,
            created_at=datetime.now().isoformat(),
            site=site,
            account=account,
            status=DraftStatus.PENDING,
            inspiration_ids=inspiration_ids or []
        )

        # Store cluster_id in a way that doesn't break PostDraft
        # We can add it as extra data when saving
        self.queue.add_draft(draft)

        # Add cluster_id attribute for return value
        draft.cluster_id = cluster_id

        return draft

    def write_from_direction(self, direction: str, count: int = 3,
                             site: str = None, account: str = None) -> List[PostDraft]:
        """Generate posts from direct guidance.

        Args:
            direction: Direct guidance/prompt for post generation
            count: Number of posts to generate
            site: REQUIRED - Site this draft belongs to
            account: REQUIRED - Account this draft belongs to

        Returns:
            List of PostDraft objects

        Raises:
            ValueError: If site or account not provided
        """
        if not site:
            raise ValueError("write_from_direction requires site parameter")
        if not account:
            raise ValueError("write_from_direction requires account parameter")

        drafts = []
        for i in range(count):
            context = f"Direction: {direction}"
            if i > 0:
                context += f"\n(Generate a DIFFERENT angle than previous)"

            post_text = write_linkedin_post(context)
            if post_text:
                draft = self.save_draft(post_text, site=site, account=account)
                drafts.append(draft)

        return drafts

    def list_pending_drafts(self) -> str:
        """Alias for list_drafts()."""
        return self.list_drafts()

    def list_drafts(self) -> str:
        """List pending drafts for review.

        Returns:
            Formatted string of pending drafts
        """
        pending = self.queue.get_drafts(status=DraftStatus.PENDING)
        if not pending:
            return "No pending drafts."

        lines = [f"## {len(pending)} Pending Drafts\n"]
        for i, d in enumerate(pending, 1):
            lines.append(f"[{i}] ID: {d['draft_id']}")
            lines.append(f"    {d['text'][:100]}...")
            lines.append(f"    Created: {d['created_at'][:16]}")
            lines.append(f"    Site: {d.get('site', 'unknown')}")
            lines.append("")

        return "\n".join(lines)


def main():
    """CLI for LinkedIn writing."""
    import argparse
    parser = argparse.ArgumentParser(description="LinkedIn Writer (GPT-4o)")
    parser.add_argument('action', choices=['generate', 'context', 'drafts', 'direction'])
    parser.add_argument('--count', type=int, default=2, help="Posts per cluster")
    parser.add_argument('--cluster-id', help="Specific cluster")
    parser.add_argument('--text', help="Direction text for 'direction' action")
    parser.add_argument('--site', required=True, help="Site (required)")
    parser.add_argument('--account', default='main', help="Account name")

    args = parser.parse_args()
    writer = LinkedInWriter()

    if args.action == 'generate':
        drafts = writer.generate_posts(
            args.count,
            args.cluster_id,
            site=args.site,
            account=args.account
        )
        print(f"Generated {len(drafts)} drafts")
    elif args.action == 'context':
        print(writer.get_writing_context(args.cluster_id))
    elif args.action == 'drafts':
        print(writer.list_drafts())
    elif args.action == 'direction':
        if not args.text:
            print("Error: --text required for direction action")
        else:
            drafts = writer.write_from_direction(
                args.text,
                args.count,
                site=args.site,
                account=args.account
            )
            print(f"Generated {len(drafts)} drafts")


if __name__ == "__main__":
    main()

"""
Cluster posts from collected queue by source_topic.

Posts are tagged with source_topic during collection.
This script groups posts by topic and creates clusters.
If source_topic is missing, infers from keywords in topics_discovered.json.
"""
import hashlib
import sys
from pathlib import Path
from collections import defaultdict
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.queues.queue_manager import QueueManager, Cluster, PostStatus


# Initialize queue manager
queue = QueueManager()


def load_keyword_to_topic_map():
    """Load topics and build keyword -> topic name mapping."""
    data = queue._read_json(queue.topics_file)
    topics = data.get('topics', [])
    keyword_map = {}
    for topic in topics:
        topic_name = topic.get('name', '')
        for kw in topic.get('keywords', []):
            keyword_map[kw.lower()] = topic_name
    return keyword_map


def infer_topic(text, keyword_map):
    """Infer topic from post text using keyword map.

    Args:
        text: Post text to analyze
        keyword_map: Dict mapping lowercase keywords to topic names

    Returns:
        Topic name or 'General' if no keywords match
    """
    if text is None:
        return 'General'

    text_lower = text.lower()
    for keyword, topic_name in keyword_map.items():
        if keyword in text_lower:
            return topic_name
    return 'General'


def generic_cluster(posts_list, topic_name, min_posts=2, max_posts=6):
    """
    Generic clustering function for any topic.
    Groups posts into clusters, respecting max_posts limit.

    Creates multiple clusters when posts exceed max_posts limit.
    Each overflow cluster gets a numbered suffix like "(2)", "(3)", etc.

    Args:
        posts_list: List of post dicts with 'post_id' key
        topic_name: Name of the topic for cluster theme
        min_posts: Minimum posts required to form a cluster (default: 2)
        max_posts: Maximum posts per cluster (default: 6)

    Returns:
        List of tuples: (theme, summary, post_ids)
    """
    if len(posts_list) < min_posts:
        return []

    clusters = []
    remaining_posts = posts_list.copy()
    cluster_num = 1

    while len(remaining_posts) >= min_posts:
        # Take up to max_posts for this cluster
        batch = remaining_posts[:max_posts]
        remaining_posts = remaining_posts[max_posts:]

        post_ids = [p['post_id'] for p in batch]

        # First cluster: "Topic Discussion"
        # Subsequent clusters: "Topic Discussion (2)", "Topic Discussion (3)", etc.
        if cluster_num == 1:
            theme = f"{topic_name} Discussion"
        else:
            theme = f"{topic_name} Discussion ({cluster_num})"

        summary = f"Posts discussing {topic_name} topics and trends."

        clusters.append((theme, summary, post_ids))
        cluster_num += 1

    return clusters


def save_cluster(theme, summary, post_ids, source_topic, posts, site=None, account=None):
    """Save cluster to queue. Requires site - skips if missing.

    Args:
        theme: Cluster theme name
        summary: Cluster summary
        post_ids: List of post IDs in this cluster
        source_topic: The topic these posts were collected from
        posts: Full list of all posts (to extract cluster_posts)
        site: Site this cluster belongs to
        account: Account to post from

    Returns:
        Cluster object or None if missing site
    """
    cluster_posts = [p for p in posts if p['post_id'] in post_ids]
    avg_eng = sum(
        p.get('likes', 0) + p.get('comments', 0)
        for p in cluster_posts
    ) / len(cluster_posts) if cluster_posts else 0

    # Inherit site from posts if not explicitly provided
    if not site and cluster_posts:
        site = cluster_posts[0].get('site')

    # Default account
    if not account:
        account = 'main'

    # STRICT: Require site - skip if missing
    if not site:
        print(f"[Clustering] SKIPPING cluster '{theme}' - no site")
        return None

    cluster = Cluster(
        cluster_id=hashlib.md5(theme.encode()).hexdigest()[:8],
        theme=theme,
        summary=summary,
        why_related=summary,
        post_ids=post_ids,
        posts=cluster_posts,
        avg_engagement=avg_eng,
        created_at=datetime.now().isoformat(),
        site=site,
        account=account,
        selected=False,
        writing_guidance=None,
        source_topic=source_topic
    )
    queue.add_cluster(cluster)

    for pid in post_ids:
        queue.update_post_status(pid, PostStatus.CLUSTERED, cluster_id=cluster.cluster_id)

    return cluster


def main():
    """Main clustering logic."""
    # Read collected posts
    data = queue._read_json(queue.posts_file)
    posts = data.get('posts', [])

    if not posts:
        print("[Clustering] No posts in collected queue.")
        return

    # Load keyword map from topics file
    keyword_map = load_keyword_to_topic_map()

    # Group by source_topic
    by_topic = defaultdict(list)
    for post in posts:
        # Skip already clustered posts
        if post.get('status') == 'clustered':
            continue

        source_topic = post.get('source_topic')
        if not source_topic or source_topic == 'unknown':
            source_topic = infer_topic(post.get('text', ''), keyword_map)
        by_topic[source_topic].append(post)

    if not by_topic:
        print("[Clustering] No pending posts to cluster.")
        return

    print("Creating clusters from collected posts...")
    print("=" * 70)

    clusters_created = []

    # Process each topic
    for topic_name in sorted([t for t in by_topic.keys() if t is not None]):
        topic_posts = by_topic[topic_name]
        print(f"\n[{topic_name}] {len(topic_posts)} posts")

        # Use generic clustering
        clusters = generic_cluster(topic_posts, topic_name)

        for theme, summary, post_ids in clusters:
            try:
                site = topic_posts[0].get('site') if topic_posts else None
                cluster = save_cluster(theme, summary, post_ids, topic_name, posts, site=site)
                if cluster:
                    clusters_created.append({
                        'theme': theme,
                        'summary': summary,
                        'post_count': len(post_ids),
                        'source_topic': topic_name
                    })
                    print(f"  [OK] Created: {theme} ({len(post_ids)} posts)")
            except Exception as e:
                print(f"  [ERROR] Error creating cluster for {theme}: {e}")

    print("=" * 70)
    print(f"\nTotal clusters created: {len(clusters_created)}")

    # Summary by topic
    topic_counts = defaultdict(int)
    for cluster in clusters_created:
        topic_counts[cluster['source_topic']] += 1

    print("\nClusters by topic:")
    for topic in sorted(topic_counts.keys()):
        print(f"  {topic}: {topic_counts[topic]} clusters")


if __name__ == '__main__':
    main()

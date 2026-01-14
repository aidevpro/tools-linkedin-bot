"""
Influencer Finder - Searches LinkedIn for professional accounts to connect with.
Reads topics from topics_discovered.json or uses fallback topics.
"""

import time
import random
import re
import sys
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional, List

# Add parent directory to path for core imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None

from pipeline.queues.queue_manager import QueueManager

# Fallback topics if no topics file configured - LinkedIn/professional focused
FALLBACK_TOPICS = [
    "AI developer",
    "machine learning engineer",
    "data scientist",
    "tech leadership",
    "startup founder AI",
    "software architect",
]


def get_search_topics(queue_manager: QueueManager = None) -> List[dict]:
    """Get search topics from topics_discovered.json.

    Args:
        queue_manager: Optional QueueManager instance

    Returns:
        List of dicts with 'name' and 'keywords' fields.
        Falls back to FALLBACK_TOPICS if no topics available.
    """
    qm = queue_manager or QueueManager()

    # Try to get active topics from topics_discovered.json
    try:
        topics_file = qm.queues_dir / "topics_discovered.json"
        if topics_file.exists():
            import json
            with open(topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            active = [t for t in data.get('topics', []) if t.get('active', True)]
            if active:
                return active
    except Exception:
        pass

    # Return fallback as topic-like dicts
    return [{'name': t, 'keywords': [t]} for t in FALLBACK_TOPICS]


def categorize_account(bio: str, name: str) -> str:
    """Categorize an account based on bio and name.

    Args:
        bio: Profile bio/headline
        name: Display name

    Returns:
        Category string (ai_leader, ai_company, ai_dev, ai_influencer, ai_tools)
    """
    bio_lower = (bio + " " + name).lower()

    if any(x in bio_lower for x in ['founder', 'ceo', 'co-founder', 'cto', 'president']):
        return 'ai_leader'
    elif any(x in bio_lower for x in ['company', 'inc', 'labs', 'research', 'corp']):
        return 'ai_company'
    elif any(x in bio_lower for x in ['developer', 'engineer', 'builder', 'coding', 'programming', 'architect']):
        return 'ai_dev'
    elif any(x in bio_lower for x in ['content', 'creator', 'educator', 'teaching', 'coach']):
        return 'ai_influencer'
    elif any(x in bio_lower for x in ['tool', 'platform', 'product', 'saas']):
        return 'ai_tools'
    else:
        return 'ai_dev'  # Default


def parse_count(text: str) -> int:
    """Parse follower/connection count like '1.2K' or '500'.

    Args:
        text: Count string (e.g., "1.2K", "500", "2.5M")

    Returns:
        Integer count
    """
    text = text.replace(",", "").strip()

    multiplier = 1
    if text.endswith('K'):
        multiplier = 1000
        text = text[:-1]
    elif text.endswith('M'):
        multiplier = 1000000
        text = text[:-1]
    elif text.endswith('B'):
        multiplier = 1000000000
        text = text[:-1]

    try:
        return int(float(text) * multiplier)
    except Exception:
        return 0


def account_exists(username: str, queue_manager: QueueManager = None) -> bool:
    """Check if account already in suggested_follows.json.

    Args:
        username: LinkedIn username to check
        queue_manager: Optional QueueManager instance

    Returns:
        True if account exists in queue
    """
    qm = queue_manager or QueueManager()
    accounts = qm.get_suggested_follows()
    return any(a.get('username', '').lower() == username.lower() for a in accounts)


def save_suggested_follow(account: dict, queue_manager: QueueManager = None) -> bool:
    """Save to suggested_follows.json via QueueManager.

    Args:
        account: Account dict with username, display_name, bio, followers, etc.
        queue_manager: Optional QueueManager instance

    Returns:
        True if saved successfully
    """
    qm = queue_manager or QueueManager()
    return qm.add_suggested_follow(account)


def extract_account_info(profile_data: dict, source_topic: str) -> Optional[dict]:
    """Extract account info from LinkedIn profile data.

    Args:
        profile_data: Raw profile data
        source_topic: Topic that led to this profile

    Returns:
        Normalized account dict or None
    """
    try:
        username = profile_data.get('username', profile_data.get('public_id', ''))
        if not username:
            return None

        display_name = profile_data.get('display_name', profile_data.get('name', username))
        bio = profile_data.get('headline', profile_data.get('bio', ''))
        followers = profile_data.get('followers', profile_data.get('connections', 0))

        if isinstance(followers, str):
            followers = parse_count(followers)

        category = categorize_account(bio, display_name)

        return {
            'username': username,
            'display_name': display_name,
            'bio': bio,
            'followers': followers,
            'category': category,
            'source': f"search:{source_topic}",
            'profile_url': f"https://linkedin.com/in/{username}"
        }

    except Exception:
        return None


def find_influencers(max_per_topic: int = 5, use_topics: bool = False,
                     queue_manager: QueueManager = None, site: str = None):
    """Search for influencers to connect with.

    Args:
        max_per_topic: Max accounts to find per topic/keyword
        use_topics: If True, read topics from topics_discovered.json
        queue_manager: Optional QueueManager instance
        site: Site/brand context (required for saving)
    """
    if not site:
        print("[!] Site parameter required")
        return

    qm = queue_manager or QueueManager()

    if not LinkedInBot:
        print("[!] LinkedInBot not available")
        return

    bot = LinkedInBot()

    if not bot.login():
        print("[!] Login failed")
        return

    print(f"\n{'='*50}")
    print("LINKEDIN INFLUENCER FINDER")
    print(f"{'='*50}\n")

    found_count = 0

    try:
        if use_topics:
            topics = get_search_topics(qm)
            print(f"[*] Found {len(topics)} active topics")

            for topic in topics:
                topic_name = topic['name']
                keywords = topic.get('keywords', [topic_name])
                print(f"\n[*] Topic: {topic_name} ({len(keywords)} keywords)")

                for keyword in keywords:
                    print(f"  [*] Searching: '{keyword}'")
                    accounts = search_topic_for_accounts(bot, keyword, max_per_topic)

                    for account in accounts:
                        account['source_topic'] = topic_name
                        account['site'] = site
                        if save_suggested_follow(account, qm):
                            found_count += 1
                            print(f"    [+] Added: {account['username']} ({account['followers']} connections)")

                    # Wait between keyword searches
                    wait = random.randint(5, 15)
                    time.sleep(wait)

                # Wait between topics
                wait = random.randint(10, 25)
                print(f"[*] Waiting {wait}s...")
                time.sleep(wait)
        else:
            # Use fallback topics
            topics = FALLBACK_TOPICS.copy()
            random.shuffle(topics)

            for topic in topics[:5]:
                print(f"\n[*] Searching: '{topic}'")
                accounts = search_topic_for_accounts(bot, topic, max_per_topic)

                for account in accounts:
                    account['site'] = site
                    if save_suggested_follow(account, qm):
                        found_count += 1
                        print(f"  [+] Added: {account['username']} ({account['followers']} connections)")

                wait = random.randint(10, 25)
                print(f"[*] Waiting {wait}s...")
                time.sleep(wait)

        print(f"\n{'='*50}")
        print(f"Found {found_count} new accounts to connect with")
        print(f"{'='*50}\n")

    finally:
        if hasattr(bot, 'close'):
            bot.close()


def search_topic_for_accounts(bot, topic: str, max_accounts: int = 5) -> List[dict]:
    """Search a topic and extract account info.

    Args:
        bot: LinkedInBot instance
        topic: Search topic
        max_accounts: Max accounts to extract

    Returns:
        List of account dicts
    """
    accounts = []

    try:
        # This would use LinkedIn's search - implementation depends on bot methods
        if hasattr(bot, 'search_people'):
            results = bot.search_people(topic, limit=max_accounts * 2)
            for result in results[:max_accounts]:
                account = extract_account_info(result, topic)
                if account and account.get('username'):
                    if not account_exists(account['username']):
                        accounts.append(account)
    except Exception as e:
        print(f"[!] Search error: {e}")

    return accounts


def main():
    """CLI for influencer finder."""
    parser = argparse.ArgumentParser(description="Find LinkedIn influencer accounts to connect with")
    parser.add_argument('--source', choices=['legacy', 'topics'], default='legacy',
                        help="Source for search topics: 'legacy' (hardcoded) or 'topics' (from topics_discovered.json)")
    parser.add_argument('--count', type=int, default=5,
                        help="Max accounts to find per topic/keyword")
    parser.add_argument('--site', required=True,
                        help="Site/brand context (required)")

    args = parser.parse_args()
    use_topics = args.source == 'topics'
    find_influencers(max_per_topic=args.count, use_topics=use_topics, site=args.site)


if __name__ == "__main__":
    main()

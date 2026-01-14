"""Fix author names in existing posts and prospects by extracting from profile URLs."""
import json
import re
from pathlib import Path


def extract_name_from_url(url: str) -> str:
    """Extract name from LinkedIn profile URL."""
    if not url:
        return "Unknown"

    try:
        match = re.search(r'/in/([^?/]+)', url)
        if not match:
            return "Unknown"

        username = match.group(1)

        # Remove trailing alphanumeric IDs (like -71404149 or -a0a594104)
        # These can be numbers or hex-like strings
        name_part = re.sub(r'-[a-f0-9]{6,}$', '', username, flags=re.IGNORECASE)
        name_part = re.sub(r'-\d+$', '', name_part)

        # Convert hyphens to spaces and title case
        name = name_part.replace('-', ' ').title()
        return name if name else "Unknown"
    except Exception:
        return "Unknown"


def fix_prospects():
    """Update prospects.json with extracted names."""
    prospects_file = Path(__file__).parent / "pipeline/queues/prospects.json"

    if not prospects_file.exists():
        print("No prospects.json found")
        return

    with open(prospects_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    updated = 0
    for prospect in data.get('prospects', []):
        # Always re-extract name from URL to fix any bad extractions
        profile_url = prospect.get('profile_url', '')
        new_name = extract_name_from_url(profile_url)
        old_name = prospect.get('display_name', 'Unknown')
        if new_name != 'Unknown' and new_name != old_name:
            prospect['display_name'] = new_name
            updated += 1
            print(f"  Updated: {old_name} -> {new_name}")

    if updated > 0:
        with open(prospects_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        print(f"Updated {updated} prospects")
    else:
        print("No prospects needed updating")


def fix_posts():
    """Update collected_posts.json with extracted names."""
    posts_file = Path(__file__).parent / "pipeline/queues/collected_posts.json"

    if not posts_file.exists():
        print("No collected_posts.json found")
        return

    with open(posts_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    updated = 0
    for post in data.get('posts', []):
        old_name = post.get('author', 'Unknown')
        # Only fix if name is "Unknown" or has trailing hex-like IDs
        needs_fix = (
            old_name == 'Unknown' or
            re.search(r'[A-F0-9]{6,}$', old_name, re.IGNORECASE)
        )
        if needs_fix:
            author_url = post.get('author_url', '')
            new_name = extract_name_from_url(author_url)
            if new_name != 'Unknown' and new_name != old_name:
                post['author'] = new_name
                updated += 1
                print(f"  Updated post author: {old_name} -> {new_name}")

    if updated > 0:
        with open(posts_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        print(f"Updated {updated} posts")
    else:
        print("No posts needed updating")


if __name__ == "__main__":
    print("Fixing author names from profile URLs...")
    print("\n--- Fixing Prospects ---")
    fix_prospects()
    print("\n--- Fixing Posts ---")
    fix_posts()
    print("\nDone!")

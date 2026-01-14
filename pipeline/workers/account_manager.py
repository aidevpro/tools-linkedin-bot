"""
LinkedIn Account Manager - Manages connection queue and discovery.

Handles:
1. Seed account loading (influencer profiles to connect with)
2. Connection queue management (to_connect, connected, discovered)
3. Sending connection requests via LinkedInBot
4. Discovery from profile connections
5. Site segmentation for multi-brand support
"""

import json
import time
import random
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None

log = logging.getLogger(__name__)

# Seed accounts - LinkedIn influencer profiles to bootstrap the network
# These are public profiles that can help discover more relevant connections
SEED_ACCOUNTS = [
    "https://linkedin.com/in/satyanadella",
    "https://linkedin.com/in/jeffweiner08",
    "https://linkedin.com/in/garyvaynerchuk",
    "https://linkedin.com/in/raborenstein",
    "https://linkedin.com/in/williamhgates",
]


class AccountManager:
    """Manages LinkedIn connection queue and discovery."""

    def __init__(self, queues_dir: Path = None, bot=None):
        """Initialize account manager.

        Args:
            queues_dir: Directory for queue files
            bot: Optional LinkedInBot instance (for testing)
        """
        self.bot = bot
        self.queues_dir = queues_dir or Path(__file__).parent.parent / "queues"
        self.queues_dir = Path(self.queues_dir)
        self.queue_file = self.queues_dir / "accounts_queue.json"

        # Ensure queue file exists with proper structure
        self._init_queue_file()

    def _init_queue_file(self):
        """Initialize queue file if it doesn't exist."""
        if not self.queue_file.exists():
            self.queues_dir.mkdir(parents=True, exist_ok=True)
            self._save_queue({
                "to_connect": [],
                "connected": [],
                "discovered": [],
                "stats": {
                    "total_connected": 0,
                    "total_discovered": 0,
                    "last_run": None
                }
            })

    def _load_queue(self) -> dict:
        """Load queue data from file."""
        try:
            with open(self.queue_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {
                "to_connect": [],
                "connected": [],
                "discovered": [],
                "stats": {}
            }

    def _save_queue(self, data: dict):
        """Save queue data to file."""
        self.queues_dir.mkdir(parents=True, exist_ok=True)
        with open(self.queue_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _normalize_url(self, url: str) -> str:
        """Normalize LinkedIn profile URL for deduplication."""
        # Remove trailing slashes and query params
        url = url.split('?')[0].rstrip('/')
        return url.lower()

    def _is_duplicate(self, profile_url: str, queue_data: dict) -> bool:
        """Check if profile already exists in any queue."""
        normalized = self._normalize_url(profile_url)
        all_urls = (
            [self._normalize_url(p.get('profile_url', '')) for p in queue_data.get('to_connect', [])] +
            [self._normalize_url(p.get('profile_url', '')) for p in queue_data.get('connected', [])] +
            [self._normalize_url(p.get('profile_url', '')) for p in queue_data.get('discovered', [])]
        )
        return normalized in all_urls

    def load_seed_accounts(self, site: str) -> int:
        """Load seed accounts into the connection queue.

        Args:
            site: Site/brand this belongs to (required)

        Returns:
            Number of accounts added
        """
        if not site:
            raise ValueError("site is required")

        queue_data = self._load_queue()
        added = 0

        for url in SEED_ACCOUNTS:
            if not self._is_duplicate(url, queue_data):
                queue_data['to_connect'].append({
                    "profile_url": url,
                    "site": site,
                    "source": "seed",
                    "added_at": datetime.now().isoformat()
                })
                added += 1

        if added > 0:
            self._save_queue(queue_data)
            log.info(f"Added {added} seed accounts for site '{site}'")

        return added

    def add_connection(self, profile_url: str, site: str,
                       name: str = None, headline: str = None,
                       source: str = None) -> bool:
        """Add a profile to the connection queue.

        Args:
            profile_url: LinkedIn profile URL
            site: Site/brand this belongs to (required)
            name: Optional display name
            headline: Optional profile headline
            source: Where this profile was discovered

        Returns:
            True if added, False if duplicate
        """
        if not site:
            raise ValueError("site is required")

        queue_data = self._load_queue()

        if self._is_duplicate(profile_url, queue_data):
            return False

        connection = {
            "profile_url": profile_url,
            "site": site,
            "added_at": datetime.now().isoformat()
        }

        if name:
            connection["name"] = name
        if headline:
            connection["headline"] = headline
        if source:
            connection["source"] = source

        queue_data['to_connect'].append(connection)
        self._save_queue(queue_data)
        return True

    def connect_from_queue(self, count: int = 5,
                           delay_min: int = 30, delay_max: int = 60,
                           site: str = None) -> int:
        """Send connection requests from the queue.

        Args:
            count: Maximum connections to send
            delay_min: Minimum delay between requests (seconds)
            delay_max: Maximum delay between requests (seconds)
            site: Optional site filter

        Returns:
            Number of successful connections sent
        """
        queue_data = self._load_queue()
        to_connect = queue_data.get('to_connect', [])

        # Filter by site if specified
        if site:
            to_connect = [p for p in to_connect if p.get('site') == site]

        if not to_connect:
            log.info("No profiles in connection queue")
            return 0

        to_connect = to_connect[:count]
        sent = 0

        for profile in to_connect:
            profile_url = profile.get('profile_url')

            try:
                success = False
                if self.bot and hasattr(self.bot, 'send_connection'):
                    success = self.bot.send_connection(profile_url)

                if success:
                    # Move to connected list
                    profile['connected_at'] = datetime.now().isoformat()
                    queue_data['connected'].append(profile)
                    queue_data['to_connect'] = [
                        p for p in queue_data['to_connect']
                        if self._normalize_url(p.get('profile_url', '')) != self._normalize_url(profile_url)
                    ]
                    queue_data['stats']['total_connected'] = queue_data['stats'].get('total_connected', 0) + 1
                    sent += 1
                    log.info(f"Connected to: {profile_url}")
                else:
                    # Increment retry count
                    for p in queue_data['to_connect']:
                        if self._normalize_url(p.get('profile_url', '')) == self._normalize_url(profile_url):
                            p['retry_count'] = p.get('retry_count', 0) + 1
                            break
                    log.warning(f"Failed to connect to: {profile_url}")

            except Exception as e:
                log.error(f"Error connecting to {profile_url}: {e}")

            # Delay between requests (skip after last)
            if delay_max > 0 and profile != to_connect[-1]:
                delay = random.uniform(delay_min, delay_max)
                time.sleep(delay)

        queue_data['stats']['last_run'] = datetime.now().isoformat()
        self._save_queue(queue_data)
        return sent

    def add_discovered(self, profile_url: str, site: str,
                       name: str = None, headline: str = None,
                       discovered_from: str = None) -> bool:
        """Add a discovered profile (to be promoted to queue later).

        Args:
            profile_url: LinkedIn profile URL
            site: Site/brand context
            name: Optional display name
            headline: Optional profile headline
            discovered_from: Profile URL where this was discovered

        Returns:
            True if added, False if duplicate
        """
        if not site:
            raise ValueError("site is required")

        queue_data = self._load_queue()

        if self._is_duplicate(profile_url, queue_data):
            return False

        discovered = {
            "profile_url": profile_url,
            "site": site,
            "discovered_at": datetime.now().isoformat()
        }

        if name:
            discovered["name"] = name
        if headline:
            discovered["headline"] = headline
        if discovered_from:
            discovered["discovered_from"] = discovered_from

        queue_data['discovered'].append(discovered)
        queue_data['stats']['total_discovered'] = queue_data['stats'].get('total_discovered', 0) + 1
        self._save_queue(queue_data)
        return True

    def promote_discovered(self, count: int = 10, site: str = None) -> int:
        """Move discovered profiles to the connection queue.

        Args:
            count: Maximum profiles to promote
            site: Optional site filter

        Returns:
            Number of profiles promoted
        """
        queue_data = self._load_queue()
        discovered = queue_data.get('discovered', [])

        # Filter by site if specified
        if site:
            discovered = [p for p in discovered if p.get('site') == site]

        if not discovered:
            return 0

        to_promote = discovered[:count]
        promoted = 0

        for profile in to_promote:
            profile_url = profile.get('profile_url')
            profile['added_at'] = datetime.now().isoformat()
            profile['source'] = 'discovered'

            queue_data['to_connect'].append(profile)
            queue_data['discovered'] = [
                p for p in queue_data['discovered']
                if self._normalize_url(p.get('profile_url', '')) != self._normalize_url(profile_url)
            ]
            promoted += 1

        if promoted > 0:
            self._save_queue(queue_data)
            log.info(f"Promoted {promoted} discovered profiles to connection queue")

        return promoted

    def get_to_connect(self, site: str = None, limit: int = 50) -> List[dict]:
        """Get profiles from the connection queue.

        Args:
            site: Optional site filter
            limit: Maximum profiles to return

        Returns:
            List of profiles to connect with
        """
        queue_data = self._load_queue()
        to_connect = queue_data.get('to_connect', [])

        if site:
            to_connect = [p for p in to_connect if p.get('site') == site]

        return to_connect[:limit]

    def get_connected(self, site: str = None, limit: int = 50) -> List[dict]:
        """Get connected profiles.

        Args:
            site: Optional site filter
            limit: Maximum profiles to return

        Returns:
            List of connected profiles
        """
        queue_data = self._load_queue()
        connected = queue_data.get('connected', [])

        if site:
            connected = [p for p in connected if p.get('site') == site]

        return connected[:limit]

    def get_discovered(self, site: str = None, limit: int = 50) -> List[dict]:
        """Get discovered profiles.

        Args:
            site: Optional site filter
            limit: Maximum profiles to return

        Returns:
            List of discovered profiles
        """
        queue_data = self._load_queue()
        discovered = queue_data.get('discovered', [])

        if site:
            discovered = [p for p in discovered if p.get('site') == site]

        return discovered[:limit]

    def get_stats(self) -> dict:
        """Get queue statistics.

        Returns:
            Dictionary with queue counts and stats
        """
        queue_data = self._load_queue()
        return {
            "to_connect": len(queue_data.get('to_connect', [])),
            "connected": len(queue_data.get('connected', [])),
            "discovered": len(queue_data.get('discovered', [])),
            "total_connected": queue_data.get('stats', {}).get('total_connected', 0),
            "total_discovered": queue_data.get('stats', {}).get('total_discovered', 0),
            "last_run": queue_data.get('stats', {}).get('last_run')
        }


def main():
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="LinkedIn Account Manager")
    parser.add_argument('action', choices=['load-seeds', 'connect', 'promote', 'stats', 'list'],
                        help="Action to perform")
    parser.add_argument('--site', required=True, help="Site/brand context")
    parser.add_argument('--count', type=int, default=5, help="Number of connections/promotions")
    parser.add_argument('--delay-min', type=int, default=30, help="Min delay between requests")
    parser.add_argument('--delay-max', type=int, default=60, help="Max delay between requests")

    args = parser.parse_args()
    manager = AccountManager()

    if args.action == 'load-seeds':
        added = manager.load_seed_accounts(site=args.site)
        print(f"Added {added} seed accounts")

    elif args.action == 'connect':
        if LinkedInBot:
            bot = LinkedInBot()
            if bot.login():
                manager.bot = bot
                sent = manager.connect_from_queue(
                    count=args.count,
                    delay_min=args.delay_min,
                    delay_max=args.delay_max,
                    site=args.site
                )
                print(f"Sent {sent} connection requests")
            else:
                print("Login failed")
        else:
            print("LinkedInBot not available")

    elif args.action == 'promote':
        promoted = manager.promote_discovered(count=args.count, site=args.site)
        print(f"Promoted {promoted} discovered profiles")

    elif args.action == 'stats':
        stats = manager.get_stats()
        print(f"To Connect: {stats['to_connect']}")
        print(f"Connected: {stats['connected']}")
        print(f"Discovered: {stats['discovered']}")
        print(f"Total Connected: {stats['total_connected']}")

    elif args.action == 'list':
        profiles = manager.get_to_connect(site=args.site)
        print(f"\nProfiles to connect ({len(profiles)}):")
        for p in profiles[:10]:
            print(f"  - {p.get('profile_url')} ({p.get('source', 'unknown')})")


if __name__ == "__main__":
    main()

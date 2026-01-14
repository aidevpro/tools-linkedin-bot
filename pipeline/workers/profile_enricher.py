"""
Profile Enricher Worker - Visits LinkedIn profiles to extract detailed info.

This worker enriches prospect data by visiting individual profile pages
to extract headline, location, and other details that aren't available
in search results.

Pattern learned from X bot: search results have limited data, so we need
to visit individual profiles to get the full picture.
"""
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, List

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None


class ProfileEnricher:
    """Enriches prospect profiles by visiting LinkedIn profile pages."""

    def __init__(self, queues_dir: Path = None, bot=None):
        """Initialize profile enricher.

        Args:
            queues_dir: Directory for queue files
            bot: Optional LinkedInBot instance (for testing)
        """
        self.bot = bot
        self.queue = QueueManager(queues_dir=queues_dir)
        self._stats = {
            'enriched': 0,
            'failed': 0,
            'skipped': 0
        }

    def _ensure_bot(self):
        """Initialize bot if not provided."""
        if not self.bot and LinkedInBot:
            self.bot = LinkedInBot()
            self.bot.login()

    def enrich_prospect(self, prospect: dict) -> dict:
        """Enrich a single prospect by visiting their profile.

        Args:
            prospect: Prospect dict with profile_url

        Returns:
            Updated prospect data
        """
        profile_url = prospect.get('profile_url')
        if not profile_url:
            self._stats['skipped'] += 1
            return prospect

        self._ensure_bot()

        if not self.bot or not hasattr(self.bot, 'enrich_profile'):
            print("[!] Bot not available for enrichment")
            self._stats['failed'] += 1
            return prospect

        try:
            # Get enrichment data from profile page
            enrichment = self.bot.enrich_profile(profile_url)

            if enrichment.get('enriched'):
                # Update prospect with enriched data
                if enrichment.get('display_name'):
                    prospect['display_name'] = enrichment['display_name']
                if enrichment.get('headline'):
                    prospect['headline'] = enrichment['headline']
                if enrichment.get('location'):
                    prospect['location'] = enrichment['location']

                # Update in queue
                self.queue.update_prospect(
                    profile_url=profile_url,
                    display_name=enrichment.get('display_name'),
                    headline=enrichment.get('headline'),
                    location=enrichment.get('location')
                )

                self._stats['enriched'] += 1
                print(f"[+] Enriched: {enrichment.get('display_name', 'Unknown')}")
            else:
                self._stats['skipped'] += 1
                print(f"[*] No new data for: {profile_url}")

            return prospect

        except Exception as e:
            print(f"[!] Error enriching {profile_url}: {e}")
            self._stats['failed'] += 1
            return prospect

    def enrich_unenriched(self, site: str, limit: int = 10) -> dict:
        """Enrich prospects that haven't been enriched yet.

        Args:
            site: Site to filter prospects by
            limit: Maximum prospects to enrich

        Returns:
            Stats dict with enrichment results
        """
        if not site:
            raise ValueError("site is required for enrich_unenriched")

        # Get unenriched prospects
        prospects = self.queue.get_unenriched_prospects(site=site, limit=limit)

        if not prospects:
            print(f"[*] No unenriched prospects for site: {site}")
            return self._stats

        print(f"[*] Found {len(prospects)} prospects to enrich")

        # Enrich each one
        for i, prospect in enumerate(prospects):
            print(f"\n[{i+1}/{len(prospects)}] Enriching: {prospect.get('display_name', 'Unknown')}")
            self.enrich_prospect(prospect)

        return self._stats

    def enrich_all_for_site(self, site: str, batch_size: int = 10) -> dict:
        """Enrich all unenriched prospects for a site in batches.

        Args:
            site: Site to enrich prospects for
            batch_size: Number to process per batch

        Returns:
            Final stats dict
        """
        if not site:
            raise ValueError("site is required")

        total_enriched = 0
        batch_num = 0

        while True:
            batch_num += 1
            print(f"\n=== Batch {batch_num} ===")

            prospects = self.queue.get_unenriched_prospects(site=site, limit=batch_size)
            if not prospects:
                print("[*] No more prospects to enrich")
                break

            for i, prospect in enumerate(prospects):
                print(f"\n[{i+1}/{len(prospects)}] {prospect.get('display_name', 'Unknown')}")
                result = self.enrich_prospect(prospect)
                if result.get('headline') or result.get('location'):
                    total_enriched += 1

        self._stats['total_enriched'] = total_enriched
        return self._stats

    def get_stats(self) -> dict:
        """Get enrichment statistics."""
        return self._stats

    def close(self):
        """Close the browser."""
        if self.bot and hasattr(self.bot, 'close'):
            self.bot.close()


def main():
    """CLI for profile enricher."""
    import argparse
    parser = argparse.ArgumentParser(description="Enrich LinkedIn prospect profiles")
    parser.add_argument('action', choices=['enrich', 'stats'])
    parser.add_argument('--site', required=True, help="Site context")
    parser.add_argument('--limit', type=int, default=10, help="Max profiles to enrich")
    parser.add_argument('--all', action='store_true', help="Enrich all unenriched")

    args = parser.parse_args()
    enricher = ProfileEnricher()

    try:
        if args.action == 'enrich':
            if args.all:
                stats = enricher.enrich_all_for_site(args.site, batch_size=args.limit)
            else:
                stats = enricher.enrich_unenriched(args.site, limit=args.limit)

            print(f"\n=== Results ===")
            for k, v in stats.items():
                print(f"{k}: {v}")

        elif args.action == 'stats':
            # Show current enrichment status
            queue = QueueManager()
            prospects = queue.get_prospects(site=args.site)
            enriched = len([p for p in prospects if p.get('headline') or p.get('location')])
            unenriched = len([p for p in prospects if not p.get('headline') and not p.get('location')])

            print(f"Site: {args.site}")
            print(f"Total prospects: {len(prospects)}")
            print(f"Enriched: {enriched}")
            print(f"Unenriched: {unenriched}")

    finally:
        enricher.close()


if __name__ == "__main__":
    main()

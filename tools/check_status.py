"""
Check Status - Display overall bot status and queue health.
"""
import sys
from pathlib import Path
from datetime import datetime

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from pipeline.queues.queue_manager import QueueManager


def check_status(queues_dir: Path = None):
    """Check and display bot status.

    Args:
        queues_dir: Optional queues directory
    """
    qm = QueueManager(queues_dir=queues_dir)
    stats = qm.get_pipeline_stats()

    print("\n" + "=" * 60)
    print("LINKEDIN BOT STATUS")
    print("=" * 60)
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    print("POSTS:")
    print(f"  Collected: {stats.get('posts_collected', 0)}")

    print("\nDRAFTS:")
    print(f"  Total: {stats.get('drafts_total', 0)}")
    print(f"  Pending: {stats.get('drafts_pending', 0)}")

    print("\nSCHEDULED:")
    print(f"  Pending: {stats.get('scheduled_pending', 0)}")
    print(f"  Posted: {stats.get('posted', 0)}")

    print("\nCONNECTIONS:")
    print(f"  Total: {stats.get('connections_total', 0)}")
    print(f"  Sent: {stats.get('connections_sent', 0)}")

    # Check queue health
    print("\n" + "-" * 60)
    print("QUEUE HEALTH:")

    issues = []
    if stats.get('drafts_pending', 0) > 50:
        issues.append("High number of pending drafts")
    if stats.get('scheduled_pending', 0) > 20:
        issues.append("High number of scheduled posts")

    if issues:
        for issue in issues:
            print(f"  [!] {issue}")
    else:
        print("  [OK] All queues healthy")

    print("=" * 60 + "\n")

    return stats


def main():
    """CLI entry point."""
    import argparse
    parser = argparse.ArgumentParser(description="Check bot status")
    parser.add_argument('--json', action='store_true', help="Output as JSON")
    args = parser.parse_args()

    stats = check_status()

    if args.json:
        import json
        print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()

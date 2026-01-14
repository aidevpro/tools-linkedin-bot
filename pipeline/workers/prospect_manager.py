"""
Prospect Manager Worker - Manages prospect outreach workflow.
Handles connection requests, messaging, and status tracking.
"""
import sys
import time
import random
from datetime import datetime
from pathlib import Path
from typing import Optional, List

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager, ProspectStatus, MessageStatus

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
except ImportError:
    LinkedInBot = None


class ProspectManager:
    """Manages prospect outreach workflow."""

    def __init__(self, queues_dir: Path = None, bot=None):
        """Initialize prospect manager.

        Args:
            queues_dir: Directory for queue files
            bot: Optional LinkedInBot instance (for testing)
        """
        self.bot = bot
        self.queue = QueueManager(queues_dir=queues_dir)

    def _ensure_bot(self):
        """Initialize bot if not provided."""
        if not self.bot and LinkedInBot:
            self.bot = LinkedInBot()
            self.bot.login()

    # === Connection Workflow ===

    def get_prospects_to_connect(self, site: str) -> List[dict]:
        """Get discovered prospects ready for connection request.

        Args:
            site: Site filter

        Returns:
            List of prospects with status DISCOVERED
        """
        return self.queue.get_prospects(
            site=site,
            status=ProspectStatus.DISCOVERED
        )

    def get_pending_connections(self, site: str) -> List[dict]:
        """Get prospects with pending connection requests.

        Args:
            site: Site filter

        Returns:
            List of prospects with status CONNECTION_SENT
        """
        return self.queue.get_prospects(
            site=site,
            status=ProspectStatus.CONNECTION_SENT
        )

    def send_connection(self, prospect_id: str, note: str = None) -> dict:
        """Send connection request to a prospect.

        Args:
            prospect_id: Prospect to connect with
            note: Optional connection note

        Returns:
            Dict with success status
        """
        prospects = self.queue.get_prospects()
        prospect = next((p for p in prospects if p['prospect_id'] == prospect_id), None)

        if not prospect:
            return {'success': False, 'error': 'Prospect not found'}

        self._ensure_bot()
        if self.bot and hasattr(self.bot, 'send_connection_request'):
            try:
                self.bot.send_connection_request(
                    profile_url=prospect['profile_url'],
                    note=note
                )
            except Exception as e:
                return {'success': False, 'error': str(e)}

        # Update prospect status
        self.queue.mark_connection_sent_to_prospect(prospect_id, note=note)

        return {
            'success': True,
            'prospect_id': prospect_id,
            'profile_url': prospect['profile_url'],
            'note': note
        }

    def batch_send_connections(self, site: str, limit: int = 10,
                               note_template: str = None) -> dict:
        """Send connection requests in batch.

        Args:
            site: Site filter
            limit: Maximum connections to send
            note_template: Optional note template

        Returns:
            Dict with sent count and remaining
        """
        to_connect = self.get_prospects_to_connect(site)
        sent = 0

        for prospect in to_connect[:limit]:
            note = None
            if note_template:
                note = self.personalize_message(note_template, prospect['prospect_id'])

            result = self.send_connection(prospect['prospect_id'], note=note)

            if result.get('success'):
                sent += 1

            # Rate limiting
            if sent < limit:
                time.sleep(random.uniform(30, 60))

        return {
            'sent': sent,
            'remaining': len(to_connect) - sent,
            'site': site
        }

    def mark_connected(self, prospect_id: str):
        """Mark a prospect as connected (connection accepted).

        Args:
            prospect_id: Prospect to update
        """
        self.queue.mark_prospect_connected(prospect_id)

    # === Messaging Workflow ===

    def get_prospects_to_message(self, site: str) -> List[dict]:
        """Get connected prospects ready for messaging.

        Args:
            site: Site filter

        Returns:
            List of prospects with status CONNECTED
        """
        return self.queue.get_prospects(
            site=site,
            status=ProspectStatus.CONNECTED
        )

    def queue_message(self, prospect_id: str, text: str, site: str) -> str:
        """Queue a message for a prospect.

        Args:
            prospect_id: Prospect to message
            text: Message text
            site: Site context

        Returns:
            message_id
        """
        return self.queue.queue_message(prospect_id, text, site)

    def send_message(self, message_id: str) -> dict:
        """Send a queued message.

        Args:
            message_id: Message to send

        Returns:
            Dict with success status
        """
        messages = self.queue.get_messages()
        message = next((m for m in messages if m['message_id'] == message_id), None)

        if not message:
            return {'success': False, 'error': 'Message not found'}

        # Get prospect for profile URL
        prospects = self.queue.get_prospects()
        prospect = next(
            (p for p in prospects if p['prospect_id'] == message['prospect_id']),
            None
        )

        self._ensure_bot()
        if self.bot and hasattr(self.bot, 'send_direct_message'):
            try:
                self.bot.send_direct_message(
                    profile_url=prospect['profile_url'] if prospect else None,
                    text=message['text']
                )
            except Exception as e:
                return {'success': False, 'error': str(e)}

        # Update message status
        self.queue.mark_message_sent(message_id)

        # Update prospect status
        if prospect:
            self.queue.update_prospect_status(
                prospect['prospect_id'],
                ProspectStatus.MESSAGED
            )

        return {
            'success': True,
            'message_id': message_id,
            'prospect_id': message['prospect_id']
        }

    def batch_send_messages(self, site: str, limit: int = 10) -> dict:
        """Send queued messages in batch.

        Args:
            site: Site filter
            limit: Maximum messages to send

        Returns:
            Dict with sent count
        """
        messages = self.queue.get_messages(site=site, status=MessageStatus.QUEUED)
        sent = 0

        for message in messages[:limit]:
            result = self.send_message(message['message_id'])

            if result.get('success'):
                sent += 1

            # Rate limiting
            if sent < limit:
                time.sleep(random.uniform(60, 120))

        return {
            'sent': sent,
            'total_queued': len(messages),
            'site': site
        }

    # === Message Personalization ===

    def personalize_message(self, template: str, prospect_id: str) -> str:
        """Personalize a message template with prospect data.

        Args:
            template: Message template with {placeholders}
            prospect_id: Prospect to get data from

        Returns:
            Personalized message
        """
        prospects = self.queue.get_prospects()
        prospect = next((p for p in prospects if p['prospect_id'] == prospect_id), None)

        if not prospect:
            return template

        # Replace placeholders (ensure all values are strings)
        replacements = {
            '{name}': prospect.get('display_name') or 'there',
            '{first_name}': ((prospect.get('display_name') or 'there').split()[0]),
            '{company}': prospect.get('company') or 'your company',
            '{headline}': prospect.get('headline') or '',
            '{location}': prospect.get('location') or ''
        }

        message = template
        for placeholder, value in replacements.items():
            message = message.replace(placeholder, str(value))

        return message

    # === Statistics ===

    def get_stats(self, site: str = None) -> dict:
        """Get prospect manager statistics.

        Args:
            site: Optional site filter

        Returns:
            Dict with stats
        """
        prospects = self.queue.get_prospects(site=site)
        messages = self.queue.get_messages(site=site)

        by_status = {}
        for status in ProspectStatus:
            count = len([p for p in prospects if p.get('status') == status])
            if count > 0:
                by_status[status.value] = count

        return {
            'prospects_total': len(prospects),
            'by_status': by_status,
            'messages_queued': len([m for m in messages if m.get('status') == MessageStatus.QUEUED]),
            'messages_sent': len([m for m in messages if m.get('status') == MessageStatus.SENT])
        }

    # === Workflow Orchestration ===

    def run_daily_workflow(self, site: str, connection_limit: int = 10,
                           message_limit: int = 5) -> dict:
        """Run full daily prospecting workflow.

        Args:
            site: Site to process
            connection_limit: Max connections to send
            message_limit: Max messages to send

        Returns:
            Dict with workflow results
        """
        print(f"[ProspectManager] Running daily workflow for {site}...")

        # Step 1: Send connection requests to discovered prospects
        print("[ProspectManager] Sending connection requests...")
        conn_results = self.batch_send_connections(site, limit=connection_limit)

        # Step 2: Send messages to connected prospects
        print("[ProspectManager] Sending messages...")
        msg_results = self.batch_send_messages(site, limit=message_limit)

        results = {
            'site': site,
            'connections_sent': conn_results['sent'],
            'connections_remaining': conn_results['remaining'],
            'messages_sent': msg_results['sent'],
            'completed_at': datetime.now().isoformat()
        }

        print(f"[ProspectManager] Workflow complete: {results}")
        return results

    def close(self):
        """Close the browser."""
        if self.bot and hasattr(self.bot, 'close'):
            self.bot.close()


def main():
    """CLI for prospect manager."""
    import argparse
    parser = argparse.ArgumentParser(description="Manage prospect outreach")
    parser.add_argument('action', choices=[
        'connect', 'message', 'batch-connect', 'batch-message', 'workflow', 'stats'
    ])
    parser.add_argument('--prospect-id', help="Prospect ID")
    parser.add_argument('--message-id', help="Message ID")
    parser.add_argument('--site', required=True, help="Site context")
    parser.add_argument('--note', help="Connection note")
    parser.add_argument('--text', help="Message text")
    parser.add_argument('--limit', type=int, default=10, help="Batch limit")

    args = parser.parse_args()
    manager = ProspectManager()

    try:
        if args.action == 'connect':
            if args.prospect_id:
                result = manager.send_connection(args.prospect_id, note=args.note)
                print(f"Result: {result}")
            else:
                print("Error: --prospect-id required")

        elif args.action == 'message':
            if args.prospect_id and args.text:
                message_id = manager.queue_message(args.prospect_id, args.text, args.site)
                result = manager.send_message(message_id)
                print(f"Result: {result}")
            else:
                print("Error: --prospect-id and --text required")

        elif args.action == 'batch-connect':
            results = manager.batch_send_connections(args.site, limit=args.limit)
            print(f"Sent {results['sent']} connections, {results['remaining']} remaining")

        elif args.action == 'batch-message':
            results = manager.batch_send_messages(args.site, limit=args.limit)
            print(f"Sent {results['sent']} messages")

        elif args.action == 'workflow':
            results = manager.run_daily_workflow(args.site)
            print(f"Workflow results: {results}")

        elif args.action == 'stats':
            stats = manager.get_stats(args.site)
            for k, v in stats.items():
                print(f"{k}: {v}")

    finally:
        manager.close()


if __name__ == "__main__":
    main()

"""
Message Sync Worker - Fetches LinkedIn inbox messages.

This worker:
1. Scrapes the LinkedIn messaging inbox
2. Stores conversations in prospect_messages.json
3. Auto-adds unknown senders as connected prospects
"""
import sys
import time
import re
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict

# Add parent dir for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from pipeline.queues.queue_manager import QueueManager, ProspectStatus, MessageStatus

# Import bot conditionally for testing
try:
    from core.linkedin_bot import LinkedInBot
    from core.human_behavior import random_delay
except ImportError:
    LinkedInBot = None
    def random_delay(a, b):
        import random
        time.sleep(random.uniform(a, b))


class MessageSync:
    """Syncs LinkedIn inbox messages to local storage."""

    def __init__(self, queues_dir: Path = None, bot=None, site: str = "default"):
        """Initialize message sync.

        Args:
            queues_dir: Directory for queue files
            bot: Optional LinkedInBot instance (for testing)
            site: Site context for prospects
        """
        self.bot = bot
        self.site = site
        self.queue = QueueManager(queues_dir=queues_dir)

    def _ensure_bot(self):
        """Initialize bot if not provided."""
        if not self.bot and LinkedInBot:
            self.bot = LinkedInBot()
            self.bot.login()

    def _generate_prospect_id(self, profile_url: str) -> str:
        """Generate a deterministic prospect ID from profile URL."""
        # Use first 8 chars of md5 hash
        return hashlib.md5(profile_url.encode()).hexdigest()[:8]

    def _generate_message_id(self, prospect_id: str, text: str, timestamp: str) -> str:
        """Generate a deterministic message ID."""
        content = f"{prospect_id}:{text[:50]}:{timestamp}"
        return hashlib.md5(content.encode()).hexdigest()[:12]

    def _extract_name_from_url(self, url: str) -> str:
        """Extract display name from LinkedIn profile URL."""
        if not url:
            return "Unknown"
        try:
            match = re.search(r'/in/([^?/]+)', url)
            if not match:
                return "Unknown"
            username = match.group(1)
            # Remove trailing IDs
            name_part = re.sub(r'-[a-f0-9]{6,}$', '', username, flags=re.IGNORECASE)
            name_part = re.sub(r'-\d+$', '', name_part)
            name = name_part.replace('-', ' ').title()
            return name if name else "Unknown"
        except Exception:
            return "Unknown"

    def _find_or_create_prospect(self, profile_url: str, display_name: str = None,
                                  headline: str = None) -> str:
        """Find existing prospect or create new one as connected.

        Args:
            profile_url: LinkedIn profile URL
            display_name: Person's name
            headline: Their headline

        Returns:
            prospect_id
        """
        # Check if prospect exists
        prospects = self.queue.get_prospects(site=self.site)

        # Normalize URLs for matching
        base_url = profile_url.split('?')[0] if profile_url else ''

        for p in prospects:
            p_url = p.get('profile_url', '')
            p_base = p_url.split('?')[0] if p_url else ''
            if p_base == base_url or p_url == profile_url:
                # Found existing prospect - update if we have new info
                if display_name or headline:
                    self.queue.update_prospect(
                        prospect_id=p['prospect_id'],
                        display_name=display_name or p.get('display_name'),
                        headline=headline or p.get('headline'),
                        status=ProspectStatus.CONNECTED  # Mark as connected since we're messaging
                    )
                return p['prospect_id']

        # Create new prospect as connected (they messaged us or we them)
        name = display_name or self._extract_name_from_url(profile_url)

        # Add to prospects file (will return existing ID if duplicate)
        prospect_id = self.queue.add_prospect(
            profile_url=profile_url,
            display_name=name,
            site=self.site,
            headline=headline
        )

        # Mark as connected since we have messages with them
        self.queue.mark_prospect_connected(prospect_id)

        return prospect_id

    def sync_inbox(self, limit: int = 50) -> Dict:
        """Sync messages from LinkedIn inbox.

        Args:
            limit: Maximum conversations to sync

        Returns:
            Dict with sync results
        """
        self._ensure_bot()

        if not self.bot:
            return {'success': False, 'error': 'No bot available'}

        results = {
            'conversations_synced': 0,
            'messages_synced': 0,
            'new_prospects': 0,
            'errors': []
        }

        try:
            # Navigate to messaging
            print("[MessageSync] Navigating to messaging...")
            self.bot.driver.get("https://www.linkedin.com/messaging/")
            random_delay(3, 5)

            # Get conversation list
            conversations = self._scrape_conversation_list(limit)
            print(f"[MessageSync] Found {len(conversations)} conversations")

            for idx, conv in enumerate(conversations):
                try:
                    print(f"[MessageSync] Processing conversation {idx+1}/{len(conversations)}: {conv.get('name', 'Unknown')}", flush=True)

                    # Click into conversation to get messages AND profile URL
                    messages, profile_url = self._scrape_conversation_messages(conv)

                    # Use profile_url from conversation or from header
                    final_profile_url = profile_url or conv.get('profile_url')

                    if not final_profile_url:
                        print(f"[MessageSync] Skipping - no profile URL found for {conv.get('name', 'Unknown')}", flush=True)
                        results['errors'].append(f"No profile URL for {conv.get('name', 'Unknown')}")
                        continue

                    # Find or create prospect
                    prospect_id = self._find_or_create_prospect(
                        profile_url=final_profile_url,
                        display_name=conv.get('name'),
                        headline=conv.get('headline')
                    )

                    print(f"[MessageSync] Found/created prospect {prospect_id}, syncing {len(messages)} messages", flush=True)

                    # Store messages
                    for msg in messages:
                        self._store_message(
                            prospect_id=prospect_id,
                            text=msg.get('text', ''),
                            is_outgoing=msg.get('is_outgoing', False),
                            timestamp=msg.get('timestamp')
                        )
                        results['messages_synced'] += 1

                    results['conversations_synced'] += 1
                    random_delay(1, 2)

                except Exception as e:
                    print(f"[MessageSync] Error: {e}", flush=True)
                    results['errors'].append(f"Error syncing conversation: {e}")

            results['success'] = True

        except Exception as e:
            results['success'] = False
            results['error'] = str(e)

        return results

    def _scrape_conversation_list(self, limit: int) -> List[Dict]:
        """Scrape the conversation list from messaging page.

        Args:
            limit: Max conversations to return

        Returns:
            List of conversation dicts with name, profile_url, preview
        """
        conversations = []

        try:
            # Wait for conversation list to load
            time.sleep(2)

            # Find conversation items - LinkedIn messaging structure
            # Try multiple selectors for different LinkedIn UI versions
            selectors = [
                ".msg-conversation-listitem",
                ".msg-conversations-container__convo-item",
                ".msg-conversation-card",
                "li[class*='msg-conversation']"
            ]

            conv_elements = []
            for selector in selectors:
                conv_elements = self.bot.driver.find_elements("css selector", selector)
                if conv_elements:
                    print(f"[MessageSync] Found conversations using selector: {selector}", flush=True)
                    break

            for elem in conv_elements[:limit]:
                try:
                    conv = {}

                    # Get name - try multiple selectors
                    name_selectors = [
                        ".msg-conversation-card__participant-names",
                        ".msg-conversation-listitem__participant-names",
                        ".msg-selectable-entity__title",
                        "[class*='participant-name']",
                        "h3"
                    ]
                    conv['name'] = 'Unknown'
                    for sel in name_selectors:
                        try:
                            name_elem = elem.find_element("css selector", sel)
                            name = name_elem.text.strip()
                            if name:
                                conv['name'] = name
                                break
                        except Exception:
                            continue

                    # Get profile URL from the link - try multiple patterns
                    url_selectors = [
                        "a[href*='/in/']",
                        "a[href*='linkedin.com/in/']",
                        ".msg-selectable-entity__entity a",
                        "a.msg-conversation-card__link"
                    ]
                    conv['profile_url'] = ''
                    for sel in url_selectors:
                        try:
                            link_elem = elem.find_element("css selector", sel)
                            url = link_elem.get_attribute('href')
                            if url and '/in/' in url:
                                conv['profile_url'] = url
                                break
                        except Exception:
                            continue

                    # Get preview text - try multiple selectors
                    preview_selectors = [
                        ".msg-conversation-card__message-snippet",
                        ".msg-conversation-listitem__message-snippet",
                        ".msg-conversation-card__message-snippet-body",
                        "[class*='message-snippet']"
                    ]
                    conv['preview'] = ''
                    for sel in preview_selectors:
                        try:
                            preview_elem = elem.find_element("css selector", sel)
                            conv['preview'] = preview_elem.text.strip()
                            if conv['preview']:
                                break
                        except Exception:
                            continue

                    # Get timestamp - try multiple selectors
                    time_selectors = [
                        ".msg-conversation-card__time-stamp",
                        ".msg-conversation-listitem__time-stamp",
                        "time",
                        "[class*='time-stamp']"
                    ]
                    conv['last_activity'] = ''
                    for sel in time_selectors:
                        try:
                            time_elem = elem.find_element("css selector", sel)
                            conv['last_activity'] = time_elem.text.strip()
                            if conv['last_activity']:
                                break
                        except Exception:
                            continue

                    # Store element reference for clicking
                    conv['_element'] = elem

                    conversations.append(conv)

                except Exception as e:
                    print(f"[MessageSync] Error parsing conversation: {e}", flush=True)

        except Exception as e:
            print(f"[MessageSync] Error scraping conversation list: {e}", flush=True)

        return conversations

    def _scrape_conversation_messages(self, conv: Dict) -> tuple:
        """Scrape messages from a specific conversation.

        Args:
            conv: Conversation dict with _element reference

        Returns:
            Tuple of (messages list, profile_url if found)
        """
        messages = []
        profile_url = conv.get('profile_url', '')

        try:
            # Click into conversation
            elem = conv.get('_element')
            if elem:
                elem.click()
                random_delay(1, 2)

            # Wait for messages to load
            time.sleep(2)

            # Try to get profile URL from conversation header if we don't have it
            if not profile_url:
                header_url_selectors = [
                    ".msg-thread__link-to-profile",
                    ".msg-s-message-group__profile-link",
                    ".msg-entity-lockup__entity-link",
                    "a[href*='/in/']",
                    ".msg-thread a[href*='/in/']"
                ]
                for sel in header_url_selectors:
                    try:
                        link = self.bot.driver.find_element("css selector", sel)
                        url = link.get_attribute('href')
                        if url and '/in/' in url:
                            profile_url = url
                            print(f"[MessageSync] Found profile URL from header: {profile_url}", flush=True)
                            break
                    except Exception:
                        continue

            # Find message elements - try multiple selectors
            msg_selectors = [
                ".msg-s-message-list__event",
                ".msg-s-event-listitem",
                ".msg-s-message-group__meta",
                "[class*='msg-s-message']"
            ]

            msg_elements = []
            for sel in msg_selectors:
                msg_elements = self.bot.driver.find_elements("css selector", sel)
                if msg_elements:
                    break

            for msg_elem in msg_elements:
                try:
                    msg = {}

                    # Get message text - try multiple selectors
                    text_selectors = [
                        ".msg-s-event-listitem__body",
                        ".msg-s-message-body",
                        ".msg-s-event-listitem__message-bubble",
                        "p"
                    ]
                    msg['text'] = ''
                    for sel in text_selectors:
                        try:
                            text_elem = msg_elem.find_element("css selector", sel)
                            text = text_elem.text.strip()
                            if text:
                                msg['text'] = text
                                break
                        except Exception:
                            continue

                    if not msg['text']:
                        continue  # Skip if no text

                    # Check if outgoing (sent by us)
                    try:
                        # Outgoing messages have different styling
                        classes = msg_elem.get_attribute('class') or ''
                        msg['is_outgoing'] = 'outbound' in classes.lower() or 'self' in classes.lower()
                    except Exception:
                        msg['is_outgoing'] = False

                    # Get timestamp
                    try:
                        time_elem = msg_elem.find_element("css selector", ".msg-s-message-list__time-heading, time, [class*='time']")
                        msg['timestamp'] = time_elem.text.strip()
                    except Exception:
                        msg['timestamp'] = datetime.now().isoformat()

                    messages.append(msg)

                except Exception as e:
                    print(f"[MessageSync] Error parsing message: {e}", flush=True)

        except Exception as e:
            print(f"[MessageSync] Error scraping conversation messages: {e}", flush=True)

        return messages, profile_url

    def _store_message(self, prospect_id: str, text: str, is_outgoing: bool,
                       timestamp: str = None):
        """Store a message in the queue.

        Args:
            prospect_id: Prospect ID
            text: Message text
            is_outgoing: True if we sent it
            timestamp: When it was sent
        """
        if not text:
            return

        timestamp = timestamp or datetime.now().isoformat()

        # Check if message already exists (check both text and response_text)
        existing = self.queue.get_messages(prospect_id=prospect_id)
        print(f"[MessageSync] Checking for duplicates: prospect={prospect_id}, found {len(existing)} existing messages", flush=True)
        for m in existing:
            # Check if this text already exists as outgoing text or as response
            if m.get('text') == text:
                print(f"[MessageSync] SKIP - duplicate found (text match)", flush=True)
                return  # Already have this message
            if m.get('response_text') == text:
                print(f"[MessageSync] SKIP - duplicate found (response_text match)", flush=True)
                return  # Already have this message

        # Store based on direction
        if is_outgoing:
            # Our message - store as sent
            self.queue.queue_message(prospect_id, text, self.site)
            # Mark as sent immediately
            messages = self.queue.get_messages(prospect_id=prospect_id)
            for m in messages:
                if m.get('text') == text and m.get('status') == 'queued':
                    self.queue.mark_message_sent(m['message_id'])
                    break
        else:
            # Their message - store as response
            # Find the most recent outgoing message to attach response to
            messages = self.queue.get_messages(prospect_id=prospect_id)
            for m in reversed(messages):
                if m.get('status') in ['sent', 'delivered', 'read']:
                    # Add as response
                    self.queue.add_message_response(
                        message_id=m['message_id'],
                        response_text=text
                    )
                    break
            else:
                # No outgoing message - create incoming message record
                # This is a new conversation they initiated
                self.queue.store_incoming_message(
                    prospect_id=prospect_id,
                    text=text,
                    site=self.site,
                    received_at=timestamp
                )

    def close(self):
        """Close the browser."""
        if self.bot and hasattr(self.bot, 'close'):
            self.bot.close()


def main():
    """CLI for message sync."""
    import argparse
    parser = argparse.ArgumentParser(description="Sync LinkedIn messages")
    parser.add_argument('--site', default='default', help="Site context")
    parser.add_argument('--limit', type=int, default=50, help="Max conversations to sync")
    parser.add_argument('--account', default=None, help="LinkedIn account name")

    args = parser.parse_args()

    print(f"[MessageSync] Starting message sync for site={args.site}, limit={args.limit}", flush=True)
    print(f"[MessageSync] LinkedInBot available: {LinkedInBot is not None}", flush=True)

    # Initialize bot with account if specified
    bot = None
    if LinkedInBot:
        try:
            print(f"[MessageSync] Initializing LinkedInBot (account={args.account})...")
            bot = LinkedInBot(account_name=args.account)
            print("[MessageSync] Logging in...")
            bot.login()
            print("[MessageSync] Login complete")
        except Exception as e:
            print(f"[MessageSync] Failed to initialize bot: {e}")
            return
    else:
        print("[MessageSync] ERROR: LinkedInBot not available (import failed)")
        return

    syncer = MessageSync(site=args.site, bot=bot)
    try:
        results = syncer.sync_inbox(limit=args.limit)
        print(f"[MessageSync] Sync results: {results}")
    finally:
        syncer.close()


if __name__ == "__main__":
    main()

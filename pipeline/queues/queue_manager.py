"""
Queue Manager - File-based queue system for LinkedIn Bot pipeline.
Uses JSON files with atomic writes for reliability.
"""

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, List
from dataclasses import dataclass, asdict
from enum import Enum


QUEUES_DIR = Path(__file__).parent


def infer_country_from_location(location: str) -> Optional[str]:
    """Infer country from a location string.

    Args:
        location: Location text like "San Francisco, CA", "Bangalore, India", etc.

    Returns:
        Country code/name or None if cannot determine
    """
    if not location:
        return None

    location_lower = location.lower().strip()

    # US states and common US locations
    us_states = [
        'alabama', 'alaska', 'arizona', 'arkansas', 'california', 'colorado',
        'connecticut', 'delaware', 'florida', 'georgia', 'hawaii', 'idaho',
        'illinois', 'indiana', 'iowa', 'kansas', 'kentucky', 'louisiana',
        'maine', 'maryland', 'massachusetts', 'michigan', 'minnesota',
        'mississippi', 'missouri', 'montana', 'nebraska', 'nevada',
        'new hampshire', 'new jersey', 'new mexico', 'new york', 'north carolina',
        'north dakota', 'ohio', 'oklahoma', 'oregon', 'pennsylvania',
        'rhode island', 'south carolina', 'south dakota', 'tennessee', 'texas',
        'utah', 'vermont', 'virginia', 'washington', 'west virginia',
        'wisconsin', 'wyoming', 'district of columbia', 'puerto rico'
    ]
    us_state_abbrevs = [
        'al', 'ak', 'az', 'ar', 'ca', 'co', 'ct', 'de', 'fl', 'ga', 'hi', 'id',
        'il', 'in', 'ia', 'ks', 'ky', 'la', 'me', 'md', 'ma', 'mi', 'mn', 'ms',
        'mo', 'mt', 'ne', 'nv', 'nh', 'nj', 'nm', 'ny', 'nc', 'nd', 'oh', 'ok',
        'or', 'pa', 'ri', 'sc', 'sd', 'tn', 'tx', 'ut', 'vt', 'va', 'wa', 'wv',
        'wi', 'wy', 'dc', 'pr'
    ]

    # Check for explicit US
    if 'united states' in location_lower or 'usa' in location_lower or ', us' in location_lower:
        return 'US'

    # Check for US state names
    for state in us_states:
        if state in location_lower:
            return 'US'

    # Check for state abbreviations at the end (like "San Francisco, CA")
    state_abbrev_pattern = r',\s*(' + '|'.join(us_state_abbrevs) + r')\s*$'
    if re.search(state_abbrev_pattern, location_lower, re.IGNORECASE):
        return 'US'

    # Check for major US cities
    us_cities = [
        'new york', 'los angeles', 'chicago', 'houston', 'phoenix', 'san antonio',
        'san diego', 'dallas', 'san jose', 'austin', 'seattle', 'denver',
        'boston', 'san francisco', 'atlanta', 'miami', 'portland', 'las vegas'
    ]
    for city in us_cities:
        if city in location_lower:
            return 'US'

    # Check for India
    if 'india' in location_lower:
        return 'India'
    indian_cities = [
        'bangalore', 'bengaluru', 'mumbai', 'delhi', 'hyderabad', 'chennai',
        'kolkata', 'pune', 'noida', 'gurgaon', 'gurugram', 'jaipur', 'ahmedabad'
    ]
    for city in indian_cities:
        if city in location_lower:
            return 'India'

    # Check for UK
    if 'united kingdom' in location_lower or ', uk' in location_lower or 'england' in location_lower:
        return 'UK'
    if 'london' in location_lower:
        return 'UK'

    # Check for Canada
    if 'canada' in location_lower:
        return 'Canada'
    canadian_cities = ['toronto', 'vancouver', 'montreal', 'calgary', 'ottawa']
    for city in canadian_cities:
        if city in location_lower:
            return 'Canada'

    # Check for other common countries
    country_keywords = {
        'Germany': ['germany', 'berlin', 'munich', 'frankfurt'],
        'France': ['france', 'paris'],
        'Australia': ['australia', 'sydney', 'melbourne', 'brisbane'],
        'Netherlands': ['netherlands', 'amsterdam'],
        'Singapore': ['singapore'],
        'Brazil': ['brazil', 'brasil', 'são paulo', 'sao paulo'],
        'Mexico': ['mexico', 'ciudad de méxico'],
        'Spain': ['spain', 'madrid', 'barcelona'],
        'Italy': ['italy', 'milan', 'rome'],
        'Japan': ['japan', 'tokyo', 'osaka'],
        'China': ['china', 'beijing', 'shanghai', 'shenzhen'],
        'South Korea': ['korea', 'seoul'],
        'Israel': ['israel', 'tel aviv'],
        'UAE': ['dubai', 'abu dhabi', 'uae', 'emirates'],
        'Poland': ['poland', 'warsaw', 'krakow'],
        'Ireland': ['ireland', 'dublin'],
        'Remote': ['remote', 'anywhere', 'worldwide'],
    }

    for country, keywords in country_keywords.items():
        for keyword in keywords:
            if keyword in location_lower:
                return country

    return None


class PostStatus(str, Enum):
    PENDING = "pending"
    ANALYZING = "analyzing"  # Currently being analyzed
    ANALYZED = "analyzed"
    CLUSTERED = "clustered"
    SELECTED = "selected"  # Selected for drafting
    DRAFTED = "drafted"
    SCHEDULED = "scheduled"
    POSTED = "posted"
    FAILED = "failed"


class DraftStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    SCHEDULED = "scheduled"
    POSTED = "posted"
    FAILED = "failed"


class ConnectionStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    SENT = "sent"
    ACCEPTED = "accepted"
    FAILED = "failed"


class ClusterStatus(str, Enum):
    CREATED = "created"
    SELECTED = "selected"
    DRAFTED = "drafted"


class ReplyStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    POSTED = "posted"
    FAILED = "failed"


class FollowStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    FOLLOWED = "followed"
    FAILED = "failed"


class ProspectStatus(str, Enum):
    """Status of a prospect through the outreach workflow."""
    DISCOVERED = "discovered"
    CONNECTION_SENT = "connection_sent"
    CONNECTED = "connected"
    MESSAGED = "messaged"
    REPLIED = "replied"
    REJECTED = "rejected"


class MessageStatus(str, Enum):
    """Status of an outreach message."""
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    REPLIED = "replied"
    FAILED = "failed"


@dataclass
class SavedSearch:
    """A saved LinkedIn search term for prospecting."""
    search_id: str
    keyword: str
    site: str  # REQUIRED
    created_at: str
    enabled: bool = True
    last_run: Optional[str] = None
    results_count: int = 0
    topic_id: Optional[str] = None  # Optional grouping

    def __post_init__(self):
        if not self.site:
            raise ValueError("SavedSearch requires site field")
        if not self.keyword:
            raise ValueError("SavedSearch requires keyword field")


@dataclass
class Prospect:
    """A LinkedIn prospect for outreach."""
    prospect_id: str
    profile_url: str
    site: str  # REQUIRED
    discovered_at: str
    status: str = ProspectStatus.DISCOVERED
    display_name: Optional[str] = None
    headline: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    country: Optional[str] = None  # Inferred country (US, India, UK, etc.)
    source_search_id: Optional[str] = None
    source_post_id: Optional[str] = None
    connection_note: Optional[str] = None
    connection_sent_at: Optional[str] = None
    connected_at: Optional[str] = None
    last_messaged_at: Optional[str] = None
    notes: Optional[str] = None

    def __post_init__(self):
        if not self.site:
            raise ValueError("Prospect requires site field")
        if not self.profile_url:
            raise ValueError("Prospect requires profile_url field")


@dataclass
class ProspectMessage:
    """A message to send to a prospect."""
    message_id: str
    prospect_id: str
    site: str  # REQUIRED
    text: str
    created_at: str
    status: str = MessageStatus.QUEUED
    sent_at: Optional[str] = None
    delivered_at: Optional[str] = None
    read_at: Optional[str] = None
    response_text: Optional[str] = None
    response_at: Optional[str] = None

    def __post_init__(self):
        if not self.site:
            raise ValueError("ProspectMessage requires site field")
        if not self.text:
            raise ValueError("ProspectMessage requires text field")


@dataclass
class LinkedInPost:
    """A collected post from LinkedIn feed."""
    post_id: str
    text: str
    author: str
    author_url: str
    likes: int
    comments: int
    reposts: int
    url: str
    collected_at: str
    site: str  # REQUIRED - identifies source/context
    status: str = PostStatus.PENDING
    topics: Optional[list] = None
    source_search_id: Optional[str] = None  # Which keyword search found this
    author_headline: Optional[str] = None  # Author's headline
    author_location: Optional[str] = None  # Author's location

    def __post_init__(self):
        if not self.site:
            raise ValueError("LinkedInPost requires site field")

    def engagement_score(self) -> int:
        return self.likes * 2 + self.comments * 3 + self.reposts * 1


@dataclass
class PostDraft:
    """A draft LinkedIn post ready for review/posting."""
    draft_id: str
    text: str
    created_at: str
    site: str  # REQUIRED
    account: str  # REQUIRED
    status: str = DraftStatus.PENDING
    scheduled_time: Optional[str] = None
    posted_at: Optional[str] = None
    post_url: Optional[str] = None
    inspiration_ids: Optional[list] = None

    def __post_init__(self):
        if not self.site:
            raise ValueError("PostDraft requires site field")
        if not self.account:
            raise ValueError("PostDraft requires account field")


@dataclass
class SuggestedConnection:
    """A suggested LinkedIn connection."""
    username: str
    display_name: str
    profile_url: str
    headline: str
    site: str  # REQUIRED
    status: str = ConnectionStatus.PENDING
    note: Optional[str] = None
    added_at: Optional[str] = None

    def __post_init__(self):
        if not self.site:
            raise ValueError("SuggestedConnection requires site field")


@dataclass
class ReplyDraft:
    """A draft reply to a LinkedIn post."""
    reply_id: str
    text: str
    cluster_id: Optional[str]
    cluster_theme: Optional[str]
    post_id: str
    post_url: str
    post_author: str
    post_text: str
    created_at: str
    site: str  # REQUIRED
    account: str  # REQUIRED
    status: str = ReplyStatus.PENDING
    posted_at: Optional[str] = None
    reply_url: Optional[str] = None
    error: Optional[str] = None

    def __post_init__(self):
        if not self.site:
            raise ValueError("ReplyDraft requires site field")
        if not self.account:
            raise ValueError("ReplyDraft requires account field")


@dataclass
class Cluster:
    """A group of related posts with full content."""
    cluster_id: str
    theme: str
    summary: str
    why_related: str
    post_ids: list
    posts: list  # Full post content embedded
    avg_engagement: float
    created_at: str
    site: str  # REQUIRED - site this cluster belongs to
    account: str  # REQUIRED - account this cluster is for
    selected: bool = False
    writing_guidance: Optional[str] = None
    source_topic: Optional[str] = None

    def __post_init__(self):
        """Validate required fields at creation time."""
        if not self.site:
            raise ValueError("Cluster requires site field")
        if not self.account:
            raise ValueError("Cluster requires account field")


class QueueManager:
    """Manages all queue files with atomic operations."""

    def __init__(self, queues_dir: Path = None):
        self.queues_dir = queues_dir or QUEUES_DIR
        self.posts_file = self.queues_dir / "collected_posts.json"
        self.drafts_file = self.queues_dir / "drafts_queue.json"
        self.scheduled_file = self.queues_dir / "scheduled_posts.json"
        self.connections_file = self.queues_dir / "suggested_connections.json"
        self.clusters_file = self.queues_dir / "clusters.json"
        self.topics_file = self.queues_dir / "topics_discovered.json"
        self._init_queues()

    def _init_queues(self):
        """Initialize queue files if they don't exist."""
        defaults = {
            self.posts_file: {
                "posts": [],
                "stats": {"total": 0, "analyzed": 0}
            },
            self.drafts_file: {
                "drafts": [],
                "stats": {"total": 0, "approved": 0, "posted": 0}
            },
            self.scheduled_file: {
                "scheduled": [],
                "last_post": None
            },
            self.connections_file: {
                "connections": [],
                "stats": {"total": 0, "sent": 0, "accepted": 0}
            },
            self.clusters_file: {
                "clusters": [],
                "last_updated": None
            },
            self.topics_file: {
                "topics": [],
                "sessions": []
            }
        }
        for file, default in defaults.items():
            if not file.exists():
                self._write_json(file, default)

    def _read_json(self, file: Path) -> dict:
        """Read JSON file with error handling."""
        try:
            with open(file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return {}

    def _write_json(self, file: Path, data: dict):
        """Write JSON file atomically (write to .tmp then rename)."""
        temp_file = file.with_suffix('.tmp')
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        temp_file.replace(file)

    # === Collected Posts ===

    def add_post(self, post: LinkedInPost) -> bool:
        """Add a post to the queue. Returns False if duplicate."""
        if not post.site:
            return False

        data = self._read_json(self.posts_file)
        existing_ids = {p['post_id'] for p in data.get('posts', [])}

        if post.post_id in existing_ids:
            return False

        data['posts'].append(asdict(post))
        data['stats']['total'] = len(data['posts'])
        self._write_json(self.posts_file, data)
        return True

    def add_posts_batch(self, posts: List[LinkedInPost]) -> int:
        """Add multiple posts. Returns count added."""
        data = self._read_json(self.posts_file)
        existing_ids = {p['post_id'] for p in data.get('posts', [])}

        added = 0
        for post in posts:
            if not post.site:
                continue
            if post.post_id not in existing_ids:
                data['posts'].append(asdict(post))
                existing_ids.add(post.post_id)
                added += 1

        data['stats']['total'] = len(data['posts'])
        self._write_json(self.posts_file, data)
        return added

    def get_posts(self, status: str = None, site: str = None,
                  source_search_id: str = None, limit: int = 50) -> List[dict]:
        """Get posts, optionally filtered by status, site, or source search.

        Args:
            status: Filter by post status
            site: Filter by site
            source_search_id: Filter by which keyword search found them
            limit: Maximum posts to return

        Returns:
            List of posts sorted by engagement
        """
        data = self._read_json(self.posts_file)
        posts = data.get('posts', [])

        if status:
            posts = [p for p in posts if p.get('status') == status]
        if site:
            posts = [p for p in posts if p.get('site') == site]
        if source_search_id:
            posts = [p for p in posts if p.get('source_search_id') == source_search_id]

        # Sort by engagement (most recent first for same engagement)
        posts = sorted(posts, key=lambda x: (x.get('likes', 0), x.get('collected_at', '')), reverse=True)
        return posts[:limit]

    def update_post_status(self, post_id: str, status: str, **extras):
        """Update a post's status."""
        data = self._read_json(self.posts_file)
        for post in data.get('posts', []):
            if post['post_id'] == post_id:
                post['status'] = status
                post.update(extras)
                break
        self._write_json(self.posts_file, data)

    def get_pending_posts(self, limit: int = 50, site: str = None) -> List[dict]:
        """Get posts with pending status.

        Args:
            limit: Max posts to return
            site: Optional site filter

        Returns:
            List of pending posts sorted by engagement
        """
        posts = self.get_posts(status=PostStatus.PENDING, limit=limit)
        if site:
            posts = [p for p in posts if p.get('site') == site]
        return posts

    def get_analyzed_posts(self, limit: int = 50, site: str = None) -> List[dict]:
        """Get posts with analyzed status.

        Args:
            limit: Max posts to return
            site: Optional site filter

        Returns:
            List of analyzed posts
        """
        posts = self.get_posts(status=PostStatus.ANALYZED, limit=limit)
        if site:
            posts = [p for p in posts if p.get('site') == site]
        return posts

    # === Drafts ===

    def add_draft(self, draft: PostDraft) -> str:
        """Add a draft. Returns draft_id."""
        data = self._read_json(self.drafts_file)

        if not draft.draft_id:
            draft.draft_id = str(uuid.uuid4())[:8]

        data['drafts'].append(asdict(draft))
        data['stats']['total'] = len(data['drafts'])
        self._write_json(self.drafts_file, data)
        return draft.draft_id

    def get_drafts(self, status: str = None) -> List[dict]:
        """Get drafts, optionally filtered by status."""
        data = self._read_json(self.drafts_file)
        drafts = data.get('drafts', [])

        if status:
            drafts = [d for d in drafts if d.get('status') == status]

        return drafts

    def approve_draft(self, draft_id: str):
        """Approve a draft for scheduling."""
        data = self._read_json(self.drafts_file)
        for draft in data.get('drafts', []):
            if draft['draft_id'] == draft_id:
                draft['status'] = DraftStatus.APPROVED
                break
        data['stats']['approved'] = len([
            d for d in data['drafts']
            if d['status'] != DraftStatus.PENDING
        ])
        self._write_json(self.drafts_file, data)

    def delete_draft(self, draft_id: str):
        """Delete a draft."""
        data = self._read_json(self.drafts_file)
        data['drafts'] = [d for d in data['drafts'] if d['draft_id'] != draft_id]
        data['stats']['total'] = len(data['drafts'])
        self._write_json(self.drafts_file, data)

    # === Scheduled Posts ===

    def schedule_draft(self, draft_id: str, scheduled_time: str):
        """Schedule an approved draft."""
        drafts_data = self._read_json(self.drafts_file)
        scheduled_data = self._read_json(self.scheduled_file)

        for draft in drafts_data.get('drafts', []):
            if draft['draft_id'] == draft_id:
                draft['status'] = DraftStatus.SCHEDULED
                draft['scheduled_time'] = scheduled_time

                scheduled_data['scheduled'].append({
                    'draft_id': draft_id,
                    'text': draft['text'],
                    'site': draft.get('site'),
                    'account': draft.get('account'),
                    'scheduled_time': scheduled_time,
                    'status': 'pending'
                })
                break

        self._write_json(self.drafts_file, drafts_data)
        self._write_json(self.scheduled_file, scheduled_data)

    def get_due_posts(self) -> List[dict]:
        """Get posts due for posting (scheduled_time <= now)."""
        data = self._read_json(self.scheduled_file)
        now = datetime.now().isoformat()

        return [
            p for p in data.get('scheduled', [])
            if p.get('status') == 'pending' and p.get('scheduled_time', '') <= now
        ]

    def mark_posted(self, draft_id: str, post_url: str = None):
        """Mark a scheduled post as posted."""
        scheduled_data = self._read_json(self.scheduled_file)
        drafts_data = self._read_json(self.drafts_file)
        now = datetime.now().isoformat()

        for post in scheduled_data.get('scheduled', []):
            if post['draft_id'] == draft_id:
                post['status'] = 'posted'
                post['posted_at'] = now
                if post_url:
                    post['post_url'] = post_url
                break

        for draft in drafts_data.get('drafts', []):
            if draft['draft_id'] == draft_id:
                draft['status'] = DraftStatus.POSTED
                draft['posted_at'] = now
                if post_url:
                    draft['post_url'] = post_url
                break

        scheduled_data['last_post'] = now
        drafts_data['stats']['posted'] = len([
            d for d in drafts_data['drafts']
            if d['status'] == DraftStatus.POSTED
        ])

        self._write_json(self.scheduled_file, scheduled_data)
        self._write_json(self.drafts_file, drafts_data)

    # === Connections ===

    def add_connection(self, conn: SuggestedConnection) -> bool:
        """Add a suggested connection. Returns False if duplicate."""
        if not conn.site:
            return False

        data = self._read_json(self.connections_file)
        existing = {c['profile_url'] for c in data.get('connections', [])}

        if conn.profile_url in existing:
            return False

        conn_dict = asdict(conn)
        conn_dict['added_at'] = datetime.now().isoformat()
        data['connections'].append(conn_dict)
        data['stats']['total'] = len(data['connections'])
        self._write_json(self.connections_file, data)
        return True

    def get_connections(self, status: str = None) -> List[dict]:
        """Get connections, optionally filtered by status."""
        data = self._read_json(self.connections_file)
        conns = data.get('connections', [])

        if status:
            conns = [c for c in conns if c.get('status') == status]

        return conns

    def approve_connection(self, profile_url: str):
        """Approve a connection for sending."""
        data = self._read_json(self.connections_file)
        for conn in data.get('connections', []):
            if conn['profile_url'] == profile_url:
                conn['status'] = ConnectionStatus.APPROVED
                break
        self._write_json(self.connections_file, data)

    def mark_connection_sent(self, profile_url: str):
        """Mark a connection request as sent."""
        data = self._read_json(self.connections_file)
        for conn in data.get('connections', []):
            if conn['profile_url'] == profile_url:
                conn['status'] = ConnectionStatus.SENT
                conn['sent_at'] = datetime.now().isoformat()
                break
        data['stats']['sent'] = len([
            c for c in data['connections']
            if c['status'] in [ConnectionStatus.SENT, ConnectionStatus.ACCEPTED]
        ])
        self._write_json(self.connections_file, data)

    # === Clusters ===

    def add_cluster(self, cluster: Cluster) -> bool:
        """Add a new cluster or merge with existing same-theme cluster.

        Returns False if cluster has no site (prevents cross-site contamination).
        """
        if not cluster.site:
            return False

        data = self._read_json(self.clusters_file)

        # Check for existing cluster with same theme
        existing_idx = None
        for i, c in enumerate(data.get('clusters', [])):
            if c.get('theme') == cluster.theme:
                existing_idx = i
                break

        if existing_idx is not None:
            # Merge posts into existing cluster
            existing = data['clusters'][existing_idx]
            existing_post_ids = set(existing.get('post_ids', []))
            new_post_ids = set(cluster.post_ids)
            merged_ids = list(existing_post_ids | new_post_ids)

            existing['post_ids'] = merged_ids
            existing['posts'] = existing.get('posts', []) + cluster.posts

            # Recalculate avg engagement
            all_posts = existing['posts']
            if all_posts:
                existing['avg_engagement'] = sum(
                    p.get('likes', 0) + p.get('comments', 0)
                    for p in all_posts
                ) / len(all_posts)
            existing['last_updated'] = datetime.now().isoformat()
        else:
            # Add new cluster
            data['clusters'].append(asdict(cluster))

        data['last_updated'] = datetime.now().isoformat()
        self._write_json(self.clusters_file, data)
        return True

    def get_clusters(self, selected_only: bool = False) -> List[dict]:
        """Get clusters, optionally only selected ones."""
        data = self._read_json(self.clusters_file)
        clusters = data.get('clusters', [])

        if selected_only:
            return [c for c in clusters if c.get('selected') is True]

        return clusters

    def select_cluster(self, cluster_id: str, direction: str = None):
        """Mark a cluster as selected with optional writing guidance."""
        data = self._read_json(self.clusters_file)

        for cluster in data.get('clusters', []):
            if cluster['cluster_id'] == cluster_id:
                cluster['selected'] = True
                if direction:
                    cluster['writing_guidance'] = direction
                break

        self._write_json(self.clusters_file, data)

    # === Replies ===

    def add_reply(self, reply_id: str, post_url: str, post_author: str,
                  text: str, site: str, account: str, cluster_id: str = None) -> bool:
        """Add a reply to the replies queue.

        Args:
            reply_id: Unique reply ID
            post_url: URL of post to reply to
            post_author: Author of original post
            text: Reply text
            site: REQUIRED - Site this reply belongs to
            account: REQUIRED - Account to post from
            cluster_id: Optional cluster this reply was generated from

        Returns:
            True if added

        Raises:
            ValueError: If site or account not provided
        """
        if not site:
            raise ValueError("add_reply requires site parameter")
        if not account:
            raise ValueError("add_reply requires account parameter")

        replies_file = self.queues_dir / "replies_queue.json"
        try:
            with open(replies_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"replies": [], "stats": {"total": 0, "posted": 0}}

        # Check for duplicate
        existing_ids = {r['reply_id'] for r in data.get('replies', [])}
        if reply_id in existing_ids:
            return False

        data['replies'].append({
            'reply_id': reply_id,
            'post_url': post_url,
            'post_author': post_author,
            'text': text,
            'site': site,
            'account': account,
            'cluster_id': cluster_id,
            'status': 'pending',
            'created_at': datetime.now().isoformat()
        })
        data['stats']['total'] = len(data['replies'])

        self._write_json(replies_file, data)
        return True

    def get_replies(self, status: str = None, site: str = None) -> List[dict]:
        """Get replies, optionally filtered by status/site."""
        replies_file = self.queues_dir / "replies_queue.json"
        try:
            with open(replies_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

        replies = data.get('replies', [])

        if status:
            replies = [r for r in replies if r.get('status') == status]
        if site:
            replies = [r for r in replies if r.get('site') == site]

        return replies

    def get_approved_replies(self, limit: int = 50) -> List[dict]:
        """Get approved replies ready for posting."""
        replies = self.get_replies(status='approved')
        return replies[:limit]

    def approve_reply(self, reply_id: str):
        """Approve a reply for posting."""
        replies_file = self.queues_dir / "replies_queue.json"
        try:
            with open(replies_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for reply in data.get('replies', []):
            if reply['reply_id'] == reply_id:
                reply['status'] = 'approved'
                break

        self._write_json(replies_file, data)

    def mark_reply_posted(self, reply_id: str, reply_url: str = None):
        """Mark a reply as posted."""
        replies_file = self.queues_dir / "replies_queue.json"
        try:
            with open(replies_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for reply in data.get('replies', []):
            if reply['reply_id'] == reply_id:
                reply['status'] = 'posted'
                reply['posted_at'] = datetime.now().isoformat()
                if reply_url:
                    reply['reply_url'] = reply_url
                break

        data['stats']['posted'] = len([r for r in data['replies'] if r['status'] == 'posted'])
        self._write_json(replies_file, data)

    def mark_reply_failed(self, reply_id: str, error: str):
        """Mark a reply as failed."""
        replies_file = self.queues_dir / "replies_queue.json"
        try:
            with open(replies_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for reply in data.get('replies', []):
            if reply['reply_id'] == reply_id:
                reply['status'] = 'failed'
                reply['error'] = error
                reply['failed_at'] = datetime.now().isoformat()
                break

        self._write_json(replies_file, data)

    def delete_reply(self, reply_id: str):
        """Delete a reply from the queue."""
        replies_file = self.queues_dir / "replies_queue.json"
        try:
            with open(replies_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        data['replies'] = [r for r in data['replies'] if r['reply_id'] != reply_id]
        data['stats']['total'] = len(data['replies'])
        self._write_json(replies_file, data)

    def reject_reply(self, reply_id: str):
        """Reject a reply (mark as rejected/remove from queue)."""
        self.delete_reply(reply_id)

    def get_replies_by_cluster(self, cluster_id: str) -> List[dict]:
        """Get replies for a specific cluster."""
        replies = self.get_replies()
        return [r for r in replies if r.get('cluster_id') == cluster_id]

    def get_pending_replies(self, cluster_id: str = None) -> List[dict]:
        """Get pending replies, optionally filtered by cluster."""
        replies = self.get_replies(status='pending')
        if cluster_id:
            replies = [r for r in replies if r.get('cluster_id') == cluster_id]
        return replies

    # === Topic Management ===

    def get_all_topics(self) -> List[dict]:
        """Get all topics."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []
        return data.get('topics', [])

    def get_active_topics(self) -> List[dict]:
        """Get active topics only."""
        topics = self.get_all_topics()
        return [t for t in topics if t.get('active', True)]

    def add_topic(self, name: str, keywords: List[str], site: str) -> str:
        """Add a new topic. Returns topic_id."""
        import hashlib
        if not site:
            raise ValueError("site is required for add_topic")

        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"topics": [], "sessions": []}

        topic_id = hashlib.md5(f"{name}{site}".encode()).hexdigest()[:8]
        data['topics'].append({
            'topic_id': topic_id,
            'name': name,
            'keywords': keywords,
            'site': site,
            'active': True,
            'created_at': datetime.now().isoformat()
        })
        self._write_json(self.topics_file, data)
        return topic_id

    def delete_topic(self, topic_id: str):
        """Delete a topic."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        data['topics'] = [t for t in data.get('topics', []) if t.get('topic_id') != topic_id]
        self._write_json(self.topics_file, data)

    def toggle_topic_active(self, topic_id: str) -> bool:
        """Toggle topic active status. Returns new status."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return False

        new_status = False
        for topic in data.get('topics', []):
            if topic.get('topic_id') == topic_id:
                topic['active'] = not topic.get('active', True)
                new_status = topic['active']
                break

        self._write_json(self.topics_file, data)
        return new_status

    def add_keyword(self, topic_id: str, keyword: str):
        """Add keyword to a topic."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for topic in data.get('topics', []):
            if topic.get('topic_id') == topic_id:
                if 'keywords' not in topic:
                    topic['keywords'] = []
                if keyword not in topic['keywords']:
                    topic['keywords'].append(keyword)
                break

        self._write_json(self.topics_file, data)

    def remove_keyword(self, topic_id: str, keyword: str):
        """Remove keyword from a topic."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for topic in data.get('topics', []):
            if topic.get('topic_id') == topic_id:
                if 'keywords' in topic and keyword in topic['keywords']:
                    topic['keywords'].remove(keyword)
                break

        self._write_json(self.topics_file, data)

    # === Follow Management ===

    def get_pending_follows(self) -> List[dict]:
        """Get pending suggested follows."""
        return self.get_suggested_follows(status='pending')

    def approve_follow(self, username: str):
        """Approve a suggested follow."""
        follows_file = self.queues_dir / "suggested_follows.json"
        try:
            with open(follows_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for follow in data.get('follows', []):
            if follow.get('username', '').lower() == username.lower():
                follow['status'] = 'approved'
                break

        self._write_json(follows_file, data)

    def mark_followed(self, username: str):
        """Mark a follow as completed."""
        follows_file = self.queues_dir / "suggested_follows.json"
        try:
            with open(follows_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for follow in data.get('follows', []):
            if follow.get('username', '').lower() == username.lower():
                follow['status'] = 'followed'
                follow['followed_at'] = datetime.now().isoformat()
                break

        self._write_json(follows_file, data)

    def reject_follow(self, username: str):
        """Reject/remove a suggested follow."""
        follows_file = self.queues_dir / "suggested_follows.json"
        try:
            with open(follows_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        data['follows'] = [f for f in data.get('follows', [])
                          if f.get('username', '').lower() != username.lower()]
        data['stats']['total'] = len(data['follows'])
        self._write_json(follows_file, data)

    # === Suggested Follows ===

    def add_suggested_follow(self, account: dict) -> bool:
        """Add a suggested follow to the queue.

        Args:
            account: Dict with username, display_name, bio, followers, category, site

        Returns:
            True if added, False if missing site or duplicate
        """
        if not account.get('site'):
            return False

        follows_file = self.queues_dir / "suggested_follows.json"
        try:
            with open(follows_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"follows": [], "stats": {"total": 0}}

        # Check for duplicate (case insensitive)
        username_lower = account.get('username', '').lower()
        existing = {f.get('username', '').lower() for f in data.get('follows', [])}
        if username_lower in existing:
            return False

        account['added_at'] = datetime.now().isoformat()
        account['status'] = 'pending'
        data['follows'].append(account)
        data['stats']['total'] = len(data['follows'])

        self._write_json(follows_file, data)
        return True

    def get_suggested_follows(self, site: str = None, status: str = None) -> List[dict]:
        """Get suggested follows.

        Args:
            site: Optional site filter
            status: Optional status filter

        Returns:
            List of suggested follow accounts
        """
        follows_file = self.queues_dir / "suggested_follows.json"
        try:
            with open(follows_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

        follows = data.get('follows', [])

        if site:
            follows = [f for f in follows if f.get('site') == site]
        if status:
            follows = [f for f in follows if f.get('status') == status]

        return follows

    # === Stats ===

    def get_stats(self) -> dict:
        """Get overall pipeline statistics."""
        posts = self._read_json(self.posts_file)
        drafts = self._read_json(self.drafts_file)
        scheduled = self._read_json(self.scheduled_file)
        connections = self._read_json(self.connections_file)

        return {
            'posts_collected': len(posts.get('posts', [])),
            'drafts_total': len(drafts.get('drafts', [])),
            'drafts_pending': len([
                d for d in drafts.get('drafts', [])
                if d['status'] == DraftStatus.PENDING
            ]),
            'scheduled_pending': len([
                s for s in scheduled.get('scheduled', [])
                if s['status'] == 'pending'
            ]),
            'posted': len([
                s for s in scheduled.get('scheduled', [])
                if s['status'] == 'posted'
            ]),
            'connections_total': len(connections.get('connections', [])),
            'connections_sent': connections.get('stats', {}).get('sent', 0)
        }

    def get_pipeline_stats(self) -> dict:
        """Alias for get_stats() - comprehensive pipeline statistics."""
        return self.get_stats()

    # === Discovery Sessions ===

    def create_discovery_session(self, source_topic: str, site: str) -> str:
        """Create a new topic discovery session.

        Args:
            source_topic: The topic being explored
            site: REQUIRED - Site context

        Returns:
            session_id
        """
        if not site:
            raise ValueError("site is required for create_discovery_session")

        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"topics": [], "sessions": []}

        session_id = str(uuid.uuid4())[:8]
        data['sessions'].append({
            'session_id': session_id,
            'source_topic': source_topic,
            'site': site,
            'status': 'active',
            'created_at': datetime.now().isoformat(),
            'posts_collected': 0,
            'topics_discovered': 0
        })

        self._write_json(self.topics_file, data)
        return session_id

    def update_discovery_session(self, session_id: str, **updates):
        """Update a discovery session with new data."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for session in data.get('sessions', []):
            if session['session_id'] == session_id:
                session.update(updates)
                session['last_updated'] = datetime.now().isoformat()
                break

        self._write_json(self.topics_file, data)

    def get_discovery_sessions(self, status: str = None) -> List[dict]:
        """Get discovery sessions, optionally filtered by status."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

        sessions = data.get('sessions', [])
        if status:
            sessions = [s for s in sessions if s.get('status') == status]
        return sessions

    def save_discovered_topic(self, session_id: str, topic: dict) -> str:
        """Save a topic discovered during a session.

        Args:
            session_id: Session that discovered this topic
            topic: Dict with name, keywords, relevance_score

        Returns:
            topic_id
        """
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"topics": [], "sessions": [], "discovered": []}

        if 'discovered' not in data:
            data['discovered'] = []

        topic_id = str(uuid.uuid4())[:8]
        topic['topic_id'] = topic_id
        topic['session_id'] = session_id
        topic['status'] = 'pending'
        topic['discovered_at'] = datetime.now().isoformat()
        data['discovered'].append(topic)

        # Update session stats
        for session in data.get('sessions', []):
            if session['session_id'] == session_id:
                session['topics_discovered'] = session.get('topics_discovered', 0) + 1
                break

        self._write_json(self.topics_file, data)
        return topic_id

    def get_discovered_topics(self, session_id: str = None, approved_only: bool = False) -> List[dict]:
        """Get discovered topics.

        Args:
            session_id: Optional filter by session
            approved_only: Only return approved topics

        Returns:
            List of discovered topics
        """
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

        topics = data.get('discovered', [])

        if session_id:
            topics = [t for t in topics if t.get('session_id') == session_id]
        if approved_only:
            topics = [t for t in topics if t.get('status') == 'approved']

        return topics

    def approve_topic(self, topic_id: str):
        """Approve a discovered topic."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for topic in data.get('discovered', []):
            if topic.get('topic_id') == topic_id:
                topic['status'] = 'approved'
                topic['approved_at'] = datetime.now().isoformat()
                break

        self._write_json(self.topics_file, data)

    def reject_topic(self, topic_id: str):
        """Reject a discovered topic."""
        try:
            with open(self.topics_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for topic in data.get('discovered', []):
            if topic.get('topic_id') == topic_id:
                topic['status'] = 'rejected'
                break

        self._write_json(self.topics_file, data)

    # === Prospecting: Saved Searches ===

    def _get_searches_file(self) -> Path:
        """Get path to saved searches file."""
        return self.queues_dir / "saved_searches.json"

    def _get_prospects_file(self) -> Path:
        """Get path to prospects file."""
        return self.queues_dir / "prospects.json"

    def _get_messages_file(self) -> Path:
        """Get path to prospect messages file."""
        return self.queues_dir / "prospect_messages.json"

    def add_saved_search(self, keyword: str, site: str, topic_id: str = None) -> str:
        """Add a saved search term.

        Args:
            keyword: Search keyword/phrase
            site: REQUIRED - Site context
            topic_id: Optional topic grouping

        Returns:
            search_id

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("site is required for add_saved_search")
        if not keyword:
            raise ValueError("keyword is required for add_saved_search")

        searches_file = self._get_searches_file()
        try:
            with open(searches_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"searches": [], "stats": {"total": 0}}

        search_id = str(uuid.uuid4())[:8]
        search = SavedSearch(
            search_id=search_id,
            keyword=keyword,
            site=site,
            created_at=datetime.now().isoformat(),
            topic_id=topic_id
        )
        data['searches'].append(asdict(search))
        data['stats']['total'] = len(data['searches'])

        self._write_json(searches_file, data)
        return search_id

    def get_saved_searches(self, site: str = None, enabled_only: bool = False) -> List[dict]:
        """Get saved searches.

        Args:
            site: Optional site filter
            enabled_only: Only return enabled searches

        Returns:
            List of saved searches
        """
        searches_file = self._get_searches_file()
        try:
            with open(searches_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

        searches = data.get('searches', [])

        if site:
            searches = [s for s in searches if s.get('site') == site]
        if enabled_only:
            searches = [s for s in searches if s.get('enabled', True)]

        return searches

    def toggle_search_enabled(self, search_id: str) -> bool:
        """Toggle search enabled status.

        Args:
            search_id: Search to toggle

        Returns:
            New enabled status
        """
        searches_file = self._get_searches_file()
        try:
            with open(searches_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return False

        new_status = False
        for search in data.get('searches', []):
            if search['search_id'] == search_id:
                search['enabled'] = not search.get('enabled', True)
                new_status = search['enabled']
                break

        self._write_json(searches_file, data)
        return new_status

    def update_search_last_run(self, search_id: str, results_count: int = 0):
        """Update search last run timestamp and results count.

        Args:
            search_id: Search to update
            results_count: Number of results found
        """
        searches_file = self._get_searches_file()
        try:
            with open(searches_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for search in data.get('searches', []):
            if search['search_id'] == search_id:
                search['last_run'] = datetime.now().isoformat()
                search['results_count'] = results_count
                break

        self._write_json(searches_file, data)

    def delete_saved_search(self, search_id: str):
        """Delete a saved search.

        Args:
            search_id: Search to delete
        """
        searches_file = self._get_searches_file()
        try:
            with open(searches_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        data['searches'] = [s for s in data.get('searches', []) if s['search_id'] != search_id]
        data['stats']['total'] = len(data['searches'])

        self._write_json(searches_file, data)

    # === Prospecting: Prospects ===

    def add_prospect(self, profile_url: str, site: str, display_name: str = None,
                     headline: str = None, company: str = None, location: str = None,
                     source_search_id: str = None, source_post_id: str = None) -> str:
        """Add a prospect to the queue.

        Args:
            profile_url: LinkedIn profile URL
            site: REQUIRED - Site context
            display_name: Person's name
            headline: LinkedIn headline
            company: Company name
            location: Location
            source_search_id: Search that found this prospect
            source_post_id: Post where prospect was discovered

        Returns:
            prospect_id (or existing ID if duplicate)

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("site is required for add_prospect")
        if not profile_url:
            raise ValueError("profile_url is required for add_prospect")

        prospects_file = self._get_prospects_file()
        try:
            with open(prospects_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"prospects": [], "stats": {"total": 0}}

        # Check for duplicate
        for p in data.get('prospects', []):
            if p.get('profile_url') == profile_url:
                return p['prospect_id']  # Return existing ID

        prospect_id = str(uuid.uuid4())[:8]

        # Infer country from location
        country = infer_country_from_location(location)

        prospect = Prospect(
            prospect_id=prospect_id,
            profile_url=profile_url,
            site=site,
            discovered_at=datetime.now().isoformat(),
            display_name=display_name,
            headline=headline,
            company=company,
            location=location,
            country=country,
            source_search_id=source_search_id,
            source_post_id=source_post_id
        )
        data['prospects'].append(asdict(prospect))
        data['stats']['total'] = len(data['prospects'])

        self._write_json(prospects_file, data)
        return prospect_id

    def get_prospects(self, site: str = None, status: str = None,
                      source_search_id: str = None) -> List[dict]:
        """Get prospects.

        Args:
            site: Optional site filter
            status: Optional status filter (ProspectStatus)
            source_search_id: Optional filter by which keyword search found them

        Returns:
            List of prospects
        """
        prospects_file = self._get_prospects_file()
        try:
            with open(prospects_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

        prospects = data.get('prospects', [])

        if site:
            prospects = [p for p in prospects if p.get('site') == site]
        if status:
            prospects = [p for p in prospects if p.get('status') == status]
        if source_search_id:
            prospects = [p for p in prospects if p.get('source_search_id') == source_search_id]

        return prospects

    def update_prospect_status(self, prospect_id: str, status: str):
        """Update prospect status.

        Args:
            prospect_id: Prospect to update
            status: New status (ProspectStatus)
        """
        prospects_file = self._get_prospects_file()
        try:
            with open(prospects_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for prospect in data.get('prospects', []):
            if prospect['prospect_id'] == prospect_id:
                prospect['status'] = status
                break

        self._write_json(prospects_file, data)

    def mark_connection_sent_to_prospect(self, prospect_id: str, note: str = None):
        """Mark that connection request was sent to prospect.

        Args:
            prospect_id: Prospect to update
            note: Optional connection note that was sent
        """
        prospects_file = self._get_prospects_file()
        try:
            with open(prospects_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for prospect in data.get('prospects', []):
            if prospect['prospect_id'] == prospect_id:
                prospect['status'] = ProspectStatus.CONNECTION_SENT
                prospect['connection_sent_at'] = datetime.now().isoformat()
                if note:
                    prospect['connection_note'] = note
                break

        self._write_json(prospects_file, data)

    def mark_prospect_connected(self, prospect_id: str):
        """Mark prospect as connected.

        Args:
            prospect_id: Prospect to update
        """
        prospects_file = self._get_prospects_file()
        try:
            with open(prospects_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for prospect in data.get('prospects', []):
            if prospect['prospect_id'] == prospect_id:
                prospect['status'] = ProspectStatus.CONNECTED
                prospect['connected_at'] = datetime.now().isoformat()
                break

        self._write_json(prospects_file, data)

    def update_prospect(self, prospect_id: str = None, profile_url: str = None, **updates):
        """Update prospect fields.

        Can lookup by prospect_id or profile_url.

        Args:
            prospect_id: Prospect ID to update
            profile_url: Or profile URL to find prospect
            **updates: Fields to update (display_name, headline, location, etc.)
        """
        if not prospect_id and not profile_url:
            return

        prospects_file = self._get_prospects_file()
        try:
            with open(prospects_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for prospect in data.get('prospects', []):
            # Match by ID or URL
            if prospect_id and prospect['prospect_id'] == prospect_id:
                matched = True
            elif profile_url and prospect['profile_url'] == profile_url:
                matched = True
            else:
                matched = False

            if matched:
                # Update fields
                for key, value in updates.items():
                    if value is not None:  # Only update non-None values
                        prospect[key] = value

                # Re-infer country if location was updated
                if 'location' in updates and updates['location']:
                    prospect['country'] = infer_country_from_location(updates['location'])

                prospect['enriched_at'] = datetime.now().isoformat()
                break

        self._write_json(prospects_file, data)

    def get_unenriched_prospects(self, site: str = None, limit: int = 50) -> List[dict]:
        """Get prospects that haven't been enriched yet.

        Args:
            site: Optional site filter
            limit: Max number to return

        Returns:
            List of prospects missing headline/location
        """
        prospects = self.get_prospects(site=site)

        # Filter to those without enrichment data
        unenriched = [
            p for p in prospects
            if not p.get('headline') and not p.get('location')
            and not p.get('enriched_at')
        ]

        return unenriched[:limit]

    # === Prospecting: Messages ===

    def queue_message(self, prospect_id: str, text: str, site: str) -> str:
        """Queue a message to send to a prospect.

        Args:
            prospect_id: Prospect to message
            text: Message text
            site: REQUIRED - Site context

        Returns:
            message_id

        Raises:
            ValueError: If site not provided
        """
        if not site:
            raise ValueError("site is required for queue_message")
        if not text:
            raise ValueError("text is required for queue_message")

        messages_file = self._get_messages_file()
        try:
            with open(messages_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"messages": [], "stats": {"total": 0, "sent": 0}}

        message_id = str(uuid.uuid4())[:8]
        message = ProspectMessage(
            message_id=message_id,
            prospect_id=prospect_id,
            site=site,
            text=text,
            created_at=datetime.now().isoformat()
        )
        data['messages'].append(asdict(message))
        data['stats']['total'] = len(data['messages'])

        self._write_json(messages_file, data)
        return message_id

    def get_messages(self, site: str = None, status: str = None,
                     prospect_id: str = None) -> List[dict]:
        """Get prospect messages.

        Args:
            site: Optional site filter
            status: Optional status filter (MessageStatus)
            prospect_id: Optional prospect filter

        Returns:
            List of messages
        """
        messages_file = self._get_messages_file()
        try:
            with open(messages_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return []

        messages = data.get('messages', [])

        if site:
            messages = [m for m in messages if m.get('site') == site]
        if status:
            messages = [m for m in messages if m.get('status') == status]
        if prospect_id:
            messages = [m for m in messages if m.get('prospect_id') == prospect_id]

        return messages

    def mark_message_sent(self, message_id: str):
        """Mark message as sent.

        Args:
            message_id: Message to update
        """
        messages_file = self._get_messages_file()
        try:
            with open(messages_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for message in data.get('messages', []):
            if message['message_id'] == message_id:
                message['status'] = MessageStatus.SENT
                message['sent_at'] = datetime.now().isoformat()
                break

        data['stats']['sent'] = len([m for m in data['messages'] if m['status'] == MessageStatus.SENT])
        self._write_json(messages_file, data)

    def add_message_response(self, message_id: str, response_text: str):
        """Add a response to an existing message (their reply).

        Args:
            message_id: Message ID to add response to
            response_text: The response text
        """
        messages_file = self._get_messages_file()
        try:
            with open(messages_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return

        for message in data.get('messages', []):
            if message['message_id'] == message_id:
                message['response_text'] = response_text
                message['response_at'] = datetime.now().isoformat()
                message['status'] = MessageStatus.REPLIED
                break

        self._write_json(messages_file, data)

    def store_incoming_message(self, prospect_id: str, text: str, site: str,
                                received_at: str = None):
        """Store an incoming message (they initiated contact).

        Args:
            prospect_id: Prospect who sent the message
            text: Message text
            site: Site context
            received_at: When received (defaults to now)

        Returns:
            message_id if stored, None if duplicate
        """
        if not text:
            return None

        messages_file = self._get_messages_file()
        try:
            with open(messages_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            data = {"messages": [], "stats": {"total": 0, "sent": 0}}

        # Check for duplicates - don't store if this text already exists for this prospect
        for m in data.get('messages', []):
            if m.get('prospect_id') == prospect_id:
                if m.get('text') == text or m.get('response_text') == text:
                    return None  # Already have this message

        message_id = str(uuid.uuid4())[:8]
        message = {
            'message_id': message_id,
            'prospect_id': prospect_id,
            'site': site,
            'text': '',  # Empty - we didn't send anything
            'created_at': received_at or datetime.now().isoformat(),
            'status': MessageStatus.REPLIED,  # Mark as replied since they sent to us
            'sent_at': None,
            'response_text': text,  # Their message is stored as response
            'response_at': received_at or datetime.now().isoformat()
        }
        data['messages'].append(message)
        data['stats']['total'] = len(data['messages'])

        self._write_json(messages_file, data)
        return message_id

    # === Prospecting: Stats ===

    def get_prospecting_stats(self, site: str = None) -> dict:
        """Get prospecting statistics.

        Args:
            site: Optional site filter

        Returns:
            Dict with prospecting stats
        """
        searches = self.get_saved_searches(site=site)
        prospects = self.get_prospects(site=site)
        messages = self.get_messages(site=site)

        # Count by status
        prospects_by_status = {}
        for status in ProspectStatus:
            count = len([p for p in prospects if p.get('status') == status])
            if count > 0:
                prospects_by_status[status.value] = count

        messages_by_status = {}
        for status in MessageStatus:
            count = len([m for m in messages if m.get('status') == status])
            if count > 0:
                messages_by_status[status.value] = count

        return {
            'searches_total': len(searches),
            'searches_enabled': len([s for s in searches if s.get('enabled', True)]),
            'prospects_total': len(prospects),
            'prospects_by_status': prospects_by_status,
            'messages_total': len(messages),
            'messages_by_status': messages_by_status
        }

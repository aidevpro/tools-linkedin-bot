"""
Database module - SQLite for LinkedIn Bot history and tracking.
"""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict
from contextlib import contextmanager

from .config import Config, get_data_dir


def get_db_path() -> Path:
    """Get the database path."""
    return get_data_dir() / "linkedin.db"


@contextmanager
def get_connection():
    """Context manager for database connections."""
    db_path = get_db_path()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize database tables."""
    with get_connection() as conn:
        cursor = conn.cursor()

        # Posts table - tracks all posts we've interacted with
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT UNIQUE NOT NULL,
                text TEXT,
                author TEXT,
                author_url TEXT,
                likes INTEGER DEFAULT 0,
                comments INTEGER DEFAULT 0,
                url TEXT,
                site TEXT NOT NULL,
                collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                liked_at TIMESTAMP,
                commented_at TIMESTAMP
            )
        ''')

        # Our posts - tracks posts we've created
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS our_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                draft_id TEXT,
                text TEXT NOT NULL,
                post_url TEXT,
                site TEXT NOT NULL,
                account TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                posted_at TIMESTAMP,
                status TEXT DEFAULT 'draft'
            )
        ''')

        # Connections - tracks connection requests
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_url TEXT UNIQUE NOT NULL,
                display_name TEXT,
                headline TEXT,
                site TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                sent_at TIMESTAMP,
                accepted_at TIMESTAMP
            )
        ''')

        # Activity log - tracks all bot actions
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                target_url TEXT,
                target_type TEXT,
                account TEXT,
                site TEXT,
                success INTEGER DEFAULT 1,
                error TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        conn.commit()


class Database:
    """Database operations for LinkedIn Bot."""

    def __init__(self):
        init_db()

    # === Posts ===

    def save_post(self, post: dict) -> bool:
        """Save a collected post. Returns False if duplicate."""
        with get_connection() as conn:
            try:
                conn.execute('''
                    INSERT INTO posts (post_id, text, author, author_url, likes, comments, url, site)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    post['post_id'],
                    post.get('text', ''),
                    post.get('author', ''),
                    post.get('author_url', ''),
                    post.get('likes', 0),
                    post.get('comments', 0),
                    post.get('url', ''),
                    post['site']
                ))
                return True
            except sqlite3.IntegrityError:
                return False

    def mark_post_liked(self, post_id: str):
        """Mark a post as liked."""
        with get_connection() as conn:
            conn.execute('''
                UPDATE posts SET liked_at = ? WHERE post_id = ?
            ''', (datetime.now().isoformat(), post_id))

    def mark_post_commented(self, post_id: str):
        """Mark a post as commented."""
        with get_connection() as conn:
            conn.execute('''
                UPDATE posts SET commented_at = ? WHERE post_id = ?
            ''', (datetime.now().isoformat(), post_id))

    def get_post(self, post_id: str) -> Optional[dict]:
        """Get a post by ID."""
        with get_connection() as conn:
            row = conn.execute(
                'SELECT * FROM posts WHERE post_id = ?', (post_id,)
            ).fetchone()
            return dict(row) if row else None

    def get_recent_posts(self, limit: int = 50, site: str = None) -> List[dict]:
        """Get recently collected posts."""
        with get_connection() as conn:
            if site:
                rows = conn.execute('''
                    SELECT * FROM posts WHERE site = ?
                    ORDER BY collected_at DESC LIMIT ?
                ''', (site, limit)).fetchall()
            else:
                rows = conn.execute('''
                    SELECT * FROM posts ORDER BY collected_at DESC LIMIT ?
                ''', (limit,)).fetchall()
            return [dict(row) for row in rows]

    # === Our Posts ===

    def save_our_post(self, text: str, site: str, account: str, draft_id: str = None) -> int:
        """Save a post we created. Returns the row ID."""
        with get_connection() as conn:
            cursor = conn.execute('''
                INSERT INTO our_posts (draft_id, text, site, account)
                VALUES (?, ?, ?, ?)
            ''', (draft_id, text, site, account))
            return cursor.lastrowid

    def mark_our_post_published(self, row_id: int, post_url: str):
        """Mark our post as published."""
        with get_connection() as conn:
            conn.execute('''
                UPDATE our_posts
                SET status = 'posted', posted_at = ?, post_url = ?
                WHERE id = ?
            ''', (datetime.now().isoformat(), post_url, row_id))

    def get_our_posts(self, limit: int = 50, site: str = None) -> List[dict]:
        """Get our posts."""
        with get_connection() as conn:
            if site:
                rows = conn.execute('''
                    SELECT * FROM our_posts WHERE site = ?
                    ORDER BY created_at DESC LIMIT ?
                ''', (site, limit)).fetchall()
            else:
                rows = conn.execute('''
                    SELECT * FROM our_posts ORDER BY created_at DESC LIMIT ?
                ''', (limit,)).fetchall()
            return [dict(row) for row in rows]

    # === Connections ===

    def save_connection(self, profile_url: str, display_name: str, headline: str, site: str) -> bool:
        """Save a connection. Returns False if duplicate."""
        with get_connection() as conn:
            try:
                conn.execute('''
                    INSERT INTO connections (profile_url, display_name, headline, site)
                    VALUES (?, ?, ?, ?)
                ''', (profile_url, display_name, headline, site))
                return True
            except sqlite3.IntegrityError:
                return False

    def mark_connection_sent(self, profile_url: str):
        """Mark connection request as sent."""
        with get_connection() as conn:
            conn.execute('''
                UPDATE connections SET status = 'sent', sent_at = ?
                WHERE profile_url = ?
            ''', (datetime.now().isoformat(), profile_url))

    def get_connections(self, status: str = None, limit: int = 50) -> List[dict]:
        """Get connections."""
        with get_connection() as conn:
            if status:
                rows = conn.execute('''
                    SELECT * FROM connections WHERE status = ?
                    ORDER BY added_at DESC LIMIT ?
                ''', (status, limit)).fetchall()
            else:
                rows = conn.execute('''
                    SELECT * FROM connections ORDER BY added_at DESC LIMIT ?
                ''', (limit,)).fetchall()
            return [dict(row) for row in rows]

    # === Activity Log ===

    def log_activity(
        self,
        action: str,
        target_url: str = None,
        target_type: str = None,
        account: str = None,
        site: str = None,
        success: bool = True,
        error: str = None
    ):
        """Log a bot activity."""
        with get_connection() as conn:
            conn.execute('''
                INSERT INTO activity_log
                (action, target_url, target_type, account, site, success, error)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (action, target_url, target_type, account, site, 1 if success else 0, error))

    def get_activity_log(self, limit: int = 100, action: str = None) -> List[dict]:
        """Get activity log."""
        with get_connection() as conn:
            if action:
                rows = conn.execute('''
                    SELECT * FROM activity_log WHERE action = ?
                    ORDER BY created_at DESC LIMIT ?
                ''', (action, limit)).fetchall()
            else:
                rows = conn.execute('''
                    SELECT * FROM activity_log ORDER BY created_at DESC LIMIT ?
                ''', (limit,)).fetchall()
            return [dict(row) for row in rows]

    def get_stats(self) -> dict:
        """Get database statistics."""
        with get_connection() as conn:
            posts_total = conn.execute('SELECT COUNT(*) FROM posts').fetchone()[0]
            posts_liked = conn.execute('SELECT COUNT(*) FROM posts WHERE liked_at IS NOT NULL').fetchone()[0]
            our_posts = conn.execute('SELECT COUNT(*) FROM our_posts WHERE status = "posted"').fetchone()[0]
            connections = conn.execute('SELECT COUNT(*) FROM connections WHERE status = "sent"').fetchone()[0]

            return {
                'posts_collected': posts_total,
                'posts_liked': posts_liked,
                'our_posts_published': our_posts,
                'connections_sent': connections
            }

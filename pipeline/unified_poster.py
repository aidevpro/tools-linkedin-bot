"""
LinkedIn Unified Poster - Single pipeline for ALL approved content

Posts from:
- Videos (from tools-web-ui database, status='approved', platform='linkedin')
- Post drafts (drafts_queue.json, status='approved')

Updates back to source after posting.
UI (tools-web-ui) reflects all changes.
"""

import sys
import os
import json
import sqlite3
import time
import random
import io
import logging
from pathlib import Path
from datetime import datetime

# Fix Windows console encoding for emojis
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Setup logging to file
LOG_FILE = Path(__file__).parent / "daemon.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
log = logging.getLogger(__name__)

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.config import Config
from core.linkedin_bot import LinkedInBot
from core.linkedin_base import kill_stale_drivers

# Paths
WEB_UI_PATH = Path(__file__).parent.parent.parent / "tools-web-ui"
DB_PATH = WEB_UI_PATH / "data" / "webui.db"
DRAFTS_QUEUE = Path(__file__).parent / "queues" / "drafts_queue.json"
DAEMON_STATE = WEB_UI_PATH / "daemon" / "linkedin_daemon_state.json"
VIDEO_WRITER_SITES = Path(__file__).parent.parent.parent / "ai-blog-generator" / "video-writer" / "sites"


def load_daemon_state() -> dict:
    """Load daemon state from JSON."""
    if DAEMON_STATE.exists():
        with open(DAEMON_STATE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"status": "stopped", "config": {"min_delay_minutes": 30, "max_delay_minutes": 120}}


def save_daemon_state(state: dict):
    """Save daemon state to JSON."""
    DAEMON_STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(DAEMON_STATE, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def get_enabled_sites_for_posting() -> list:
    """Get list of sites that have posting enabled."""
    state = load_daemon_state()
    sites = state.get('sites', {})

    if not sites:
        return None  # No filtering

    enabled_sites = [site_key for site_key, site_config in sites.items()
                     if site_config.get('enabled', False)]

    if enabled_sites:
        log.info(f"Site filter: posting only for {enabled_sites}")

    return enabled_sites if enabled_sites else None


class LinkedInUnifiedPoster:
    """Unified posting pipeline for LinkedIn videos + posts."""

    def __init__(self):
        self.bot = None
        self.posted_count = 0
        self.failed_count = 0

    def _is_browser_alive(self) -> bool:
        """Check if browser session is still alive."""
        try:
            if self.bot and hasattr(self.bot, 'driver') and self.bot.driver:
                _ = self.bot.driver.current_url
                return True
        except Exception:
            pass
        return False

    def _cleanup_bot(self):
        """Fully cleanup bot and any zombie chrome processes."""
        if self.bot:
            try:
                self.bot.cleanup()
            except Exception:
                pass
            self.bot = None

        # Kill stale chromedriver processes
        kill_stale_drivers()

    def _preflight_check(self) -> bool:
        """Pre-flight health check before posting."""
        if not self.bot:
            log.error("Pre-flight: No bot instance")
            return False

        try:
            if not self._is_browser_alive():
                log.error("Pre-flight: Browser not alive")
                return False

            if hasattr(self.bot, 'driver') and self.bot.driver:
                self.bot.driver.get("about:blank")
                time.sleep(1)
                result = self.bot.driver.execute_script("return document.readyState")
                if result != "complete":
                    log.error(f"Pre-flight: JS check failed, got {result}")
                    return False

            log.info("Pre-flight: All checks passed")
            return True

        except Exception as e:
            log.error(f"Pre-flight: Check failed with {type(e).__name__}: {e}")
            return False

    def _strip_non_bmp(self, text: str) -> str:
        """Strip non-BMP characters (emojis) that ChromeDriver can't type."""
        return ''.join(c for c in text if ord(c) <= 0xFFFF)

    def _get_site_config(self, site: str) -> dict:
        """Load site config from video-writer/sites/{site}/config.json."""
        if not site:
            return {}
        config_path = VIDEO_WRITER_SITES / site / "config.json"
        if config_path.exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _apply_char_limit(self, text: str, site: str) -> str:
        """Apply LinkedIn char limit from site config if configured."""
        site_config = self._get_site_config(site)
        # LinkedIn allows 3000 chars for posts, but site config may override
        char_limit = site_config.get('social', {}).get('linkedin', {}).get('char_limit', 3000)
        if char_limit and len(text) > char_limit:
            log.warning(f"Truncating post from {len(text)} to {char_limit} chars")
            return text[:char_limit - 3] + "..."
        return text

    def get_approved_videos(self) -> list:
        """Get approved videos from DB for LinkedIn."""
        if not DB_PATH.exists():
            log.warning(f"Database not found: {DB_PATH}")
            return []

        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute('''
            SELECT video_id, filename, path, post_text, comment_text, site, status
            FROM videos
            WHERE status IN ('approved', 'failed')
            AND linkedin_status = 'approved'
            ORDER BY discovered_at ASC
        ''')
        rows = c.fetchall()
        conn.close()
        videos = [dict(row) for row in rows]

        # Filter by enabled sites
        enabled_sites = get_enabled_sites_for_posting()
        if enabled_sites is not None:
            original_count = len(videos)
            videos = [v for v in videos if v.get('site') in enabled_sites]
            if original_count > len(videos):
                log.info(f"Filtered videos: {original_count} -> {len(videos)}")

        if videos:
            approved = sum(1 for v in videos if v.get('status') == 'approved')
            failed = sum(1 for v in videos if v.get('status') == 'failed')
            log.info(f"Queue: {approved} approved, {failed} failed (will retry)")
        return videos

    def get_approved_drafts(self) -> list:
        """Get approved post drafts from JSON."""
        if not DRAFTS_QUEUE.exists():
            return []
        with open(DRAFTS_QUEUE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        drafts = [d for d in data.get('drafts', []) if d.get('status') == 'approved']

        # Filter by enabled sites
        enabled_sites = get_enabled_sites_for_posting()
        if enabled_sites is not None:
            original_count = len(drafts)
            drafts = [d for d in drafts if d.get('site') in enabled_sites or d.get('site') is None]
            if original_count > len(drafts):
                log.info(f"Filtered drafts: {original_count} -> {len(drafts)}")

        return drafts

    def _safe_db_update(self, sql: str, params: tuple, description: str, max_retries: int = 3) -> bool:
        """Execute DB update with retry logic."""
        for attempt in range(max_retries):
            conn = None
            try:
                conn = sqlite3.connect(DB_PATH, timeout=10.0)
                conn.execute("PRAGMA journal_mode=WAL")
                c = conn.cursor()
                c.execute(sql, params)
                conn.commit()
                log.debug(f"DB update success: {description}")
                return True
            except sqlite3.OperationalError as e:
                log.warning(f"DB update attempt {attempt+1}/{max_retries} failed: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                else:
                    log.exception(f"DB update FAILED after {max_retries} retries: {description}")
                    return False
            except Exception as e:
                log.exception(f"DB update unexpected error: {description}")
                return False
            finally:
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass
        return False

    def _safe_json_update(self, file_path: Path, update_fn, description: str) -> bool:
        """Atomically update a JSON file."""
        import tempfile
        try:
            if file_path.exists():
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            else:
                data = {}

            update_fn(data)

            temp_fd, temp_path = tempfile.mkstemp(suffix='.json', dir=file_path.parent)
            try:
                with os.fdopen(temp_fd, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                if os.path.exists(file_path):
                    os.replace(temp_path, file_path)
                else:
                    os.rename(temp_path, file_path)
                log.debug(f"JSON update success: {description}")
                return True
            except Exception:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                raise
        except Exception as e:
            log.exception(f"JSON update failed: {description}")
            return False

    def update_video_posted(self, video_id: str, post_url: str, comment_url: str = None):
        """Mark video as posted in DB for LinkedIn."""
        if comment_url:
            sql = '''UPDATE videos SET linkedin_post_url = ?, linkedin_comment_url = ?,
                     linkedin_posted_at = ?, linkedin_status = 'complete' WHERE video_id = ?'''
            params = (post_url, comment_url, datetime.now().isoformat(), video_id)
        else:
            sql = '''UPDATE videos SET linkedin_post_url = ?, linkedin_posted_at = ?,
                     linkedin_status = 'posted' WHERE video_id = ?'''
            params = (post_url, datetime.now().isoformat(), video_id)

        if self._safe_db_update(sql, params, f"video {video_id[:8]} -> posted"):
            log.info(f"VERIFIED: video {video_id[:8]} posted at {post_url}")
        else:
            log.error(f"CRITICAL: Could not update video {video_id[:8]} status!")

    def update_video_failed(self, video_id: str, error: str):
        """Mark video as failed for LinkedIn."""
        sql = '''UPDATE videos SET linkedin_status = 'failed' WHERE video_id = ?'''
        self._safe_db_update(sql, (video_id,), f"video {video_id[:8]} -> failed")

    def update_draft_posted(self, draft_id: str, post_url: str):
        """Mark draft as posted in JSON."""
        def do_update(data):
            for draft in data.get('drafts', []):
                if draft.get('draft_id') == draft_id:
                    draft['status'] = 'posted'
                    draft['posted_at'] = datetime.now().isoformat()
                    draft['post_url'] = post_url
                    break
            data['stats'] = data.get('stats', {})
            data['stats']['posted'] = sum(1 for d in data.get('drafts', []) if d.get('status') == 'posted')

        if self._safe_json_update(DRAFTS_QUEUE, do_update, f"draft {draft_id[:8]} -> posted"):
            log.info(f"VERIFIED: draft {draft_id[:8]} posted at {post_url}")
        else:
            log.error(f"CRITICAL: Could not update draft {draft_id[:8]} status!")

    def update_draft_failed(self, draft_id: str, error: str):
        """Mark draft as failed in JSON."""
        def do_update(data):
            for draft in data.get('drafts', []):
                if draft.get('draft_id') == draft_id:
                    draft['status'] = 'failed'
                    draft['failed_at'] = datetime.now().isoformat()
                    draft['error'] = error
                    break

        self._safe_json_update(DRAFTS_QUEUE, do_update, f"draft {draft_id[:8]} -> failed")

    def post_video(self, video: dict) -> dict:
        """Post a single video. Returns info for batch verification."""
        video_id = video['video_id']
        site = video.get('site', '')
        post_text = self._strip_non_bmp(video['post_text'])
        post_text = self._apply_char_limit(post_text, site)
        log.info(f"Posting video: {video['filename']}")
        log.debug(f"Text: {post_text[:60]}...")

        try:
            result = self.bot.create_post(post_text, video['path'])

            if result:
                log.info("Post submitted (will verify in batch)")
                self.posted_count += 1
                return {
                    'success': True,
                    'id': video_id,
                    'text': post_text,
                    'type': 'video',
                    'data': video
                }
            else:
                log.error("Failed to submit post")
                self.update_video_failed(video_id, "Post submission failed")
                self.failed_count += 1
                return {'success': False, 'id': video_id}

        except Exception as e:
            log.exception(f"Error posting video: {e}")
            self.update_video_failed(video_id, str(e))
            self.failed_count += 1
            return {'success': False, 'id': video_id}

    def post_draft(self, draft: dict) -> dict:
        """Post a single text draft. Returns info for batch verification."""
        draft_id = draft['draft_id']
        text = self._strip_non_bmp(draft['text'])
        log.info(f"Posting draft {draft_id[:8]}")
        log.debug(f"Text: {text[:60]}...")

        try:
            result = self.bot.create_post(text)

            if result:
                log.info("Post submitted (will verify in batch)")
                self.posted_count += 1
                return {
                    'success': True,
                    'id': draft_id,
                    'text': text,
                    'type': 'draft',
                    'data': draft
                }
            else:
                log.error("Failed to submit post")
                self.update_draft_failed(draft_id, "Post submission failed")
                self.failed_count += 1
                return {'success': False, 'id': draft_id}

        except Exception as e:
            log.exception(f"Error posting draft: {e}")
            self.update_draft_failed(draft_id, str(e))
            self.failed_count += 1
            return {'success': False, 'id': draft_id}

    def get_queue(self) -> list:
        """Get unified queue: videos + drafts, shuffled."""
        queue = []

        for v in self.get_approved_videos():
            queue.append({'type': 'video', 'data': v, 'id': v['video_id']})

        for d in self.get_approved_drafts():
            queue.append({'type': 'draft', 'data': d, 'id': d['draft_id']})

        random.shuffle(queue)
        return queue

    def show_queue(self):
        """Display current queue."""
        videos = self.get_approved_videos()
        drafts = self.get_approved_drafts()

        log.info("=" * 60)
        log.info("LINKEDIN UNIFIED POSTING QUEUE")
        log.info("=" * 60)

        log.info(f"Approved Videos: {len(videos)}")
        for v in videos:
            log.info(f"  - {v['filename'][:40]}")

        log.info(f"Approved Drafts: {len(drafts)}")
        for d in drafts:
            log.info(f"  - [{d['draft_id'][:8]}] {d['text'][:50]}...")

        log.info(f"TOTAL: {len(videos) + len(drafts)} items ready to post")
        log.info("=" * 60)

    def run_once(self, max_posts: int = None):
        """Post all approved content once, then verify all in batch."""
        videos = self.get_approved_videos()
        drafts = self.get_approved_drafts()
        log.info(f"Queue check: {len(videos)} videos, {len(drafts)} drafts approved")

        queue = self.get_queue()

        if not queue:
            log.info("No approved content to post")
            return

        if max_posts:
            queue = queue[:max_posts]

        log.info(f"Starting LinkedIn unified poster (BATCH MODE)")
        log.info(f"{len(queue)} items in queue")

        self.bot = LinkedInBot()
        try:
            log.info("Logging in...")
            if not self.bot.login():
                log.error("Login failed!")
                return

            # PHASE 1: Post all items
            posted_items = []

            for i, item in enumerate(queue):
                log.info(f"[{i+1}/{len(queue)}] Processing {item['type']}...")

                if item['type'] == 'video':
                    result = self.post_video(item['data'])
                else:
                    result = self.post_draft(item['data'])

                if result.get('success'):
                    posted_items.append(result)

                # Short delay between posts
                if i < len(queue) - 1:
                    delay = random.uniform(30, 60)
                    log.info(f"Waiting {delay:.0f}s before next post")
                    time.sleep(delay)

            # PHASE 2: Batch verification
            if posted_items:
                log.info("All posts submitted. Starting batch verification")
                time.sleep(5)

                verified_urls = self.bot.batch_verify_posts(posted_items)

                for item in posted_items:
                    item_id = item['id']
                    url = verified_urls.get(item_id)

                    if url:
                        if item['type'] == 'video':
                            video_data = item['data']
                            comment_text = self._strip_non_bmp(video_data.get('comment_text', '') or '')
                            comment_posted = False
                            if comment_text:
                                log.info(f"Adding comment to video {item_id[:8]}")
                                time.sleep(random.uniform(3, 6))
                                comment_posted = self.bot.comment_on_post(url, comment_text)
                                if comment_posted:
                                    log.info("Comment posted successfully")
                                else:
                                    log.warning("Comment failed to post")
                            comment_url = "posted" if comment_posted else None
                            if not comment_text:
                                comment_url = "no_comment"
                            self.update_video_posted(item_id, url, comment_url)
                        else:
                            self.update_draft_posted(item_id, url)
                    else:
                        if item['type'] == 'video':
                            self.update_video_failed(item_id, "Could not verify on activity page")
                        else:
                            self.update_draft_failed(item_id, "Could not verify on activity page")

            log.info("=" * 60)
            log.info(f"DONE! Posted: {self.posted_count} | Failed: {self.failed_count}")
            log.info("=" * 60)

        finally:
            self.bot.cleanup()

    def _sleep_with_stop_check(self, seconds: float) -> bool:
        """Sleep in chunks, checking for stop requests."""
        sleep_end = time.time() + seconds
        while time.time() < sleep_end:
            current_state = load_daemon_state()
            if current_state.get('status') == 'stop_requested':
                return True
            time.sleep(min(10, max(0, sleep_end - time.time())))
        return False

    def run_daemon(self, check_interval: int = 300):
        """Batch-based daemon mode - fresh browser per batch."""
        state = load_daemon_state()
        config = state.get('config', {})

        batch_size = config.get('batch_size', 3)
        intra_min = config.get('intra_batch_delay_min', 30)
        intra_max = config.get('intra_batch_delay_max', 90)
        inter_min_min = config.get('min_delay_minutes', 30)
        inter_max_min = config.get('max_delay_minutes', 120)

        log.info("=" * 60)
        log.info("LINKEDIN UNIFIED POSTER - BATCH DAEMON MODE")
        log.info("=" * 60)
        log.info(f"Batch size: {batch_size} posts per browser session")
        log.info(f"Intra-batch delay: {intra_min}-{intra_max}s")
        log.info(f"Inter-batch delay: {inter_min_min}-{inter_max_min} min")
        log.info(f"Check interval: {check_interval}s")
        log.info("Press Ctrl+C to stop")
        log.info("=" * 60)

        state['status'] = 'running'
        state['pid'] = os.getpid()
        state['started_at'] = datetime.now().isoformat()
        state['posts_this_session'] = 0
        save_daemon_state(state)

        try:
            while True:
                try:
                    current_state = load_daemon_state()
                    if current_state.get('status') == 'stop_requested':
                        log.info("Stop requested via UI")
                        break

                    config = current_state.get('config', {})
                    batch_size = config.get('batch_size', 3)
                    intra_min = config.get('intra_batch_delay_min', 30)
                    intra_max = config.get('intra_batch_delay_max', 90)
                    inter_min_sec = config.get('min_delay_minutes', 30) * 60
                    inter_max_sec = config.get('max_delay_minutes', 120) * 60

                    queue = self.get_queue()

                    if not queue:
                        log.info(f"Queue empty. Checking again in {check_interval}s...")
                        state = load_daemon_state()
                        state['next_post_at'] = None
                        save_daemon_state(state)
                        if self._sleep_with_stop_check(check_interval):
                            break
                        continue

                    batch = queue[:batch_size]
                    log.info(f"Starting batch: {len(batch)} posts (queue has {len(queue)} total)")

                    self.bot = LinkedInBot()
                    try:
                        log.info("Logging in...")
                        if not self.bot.login():
                            log.error("Login failed, retrying in 60s...")
                            self._cleanup_bot()
                            if self._sleep_with_stop_check(60):
                                break
                            continue
                        log.info("Login successful!")

                        if not self._preflight_check():
                            log.error("Pre-flight check failed, restarting browser...")
                            self._cleanup_bot()
                            if self._sleep_with_stop_check(30):
                                break
                            continue

                        posted_items = []
                        stop_requested = False

                        for i, item in enumerate(batch):
                            if load_daemon_state().get('status') == 'stop_requested':
                                log.info("Stop requested mid-batch")
                                stop_requested = True
                                break

                            log.info(f"Posting {item['type']} [{i+1}/{len(batch)}]")

                            if item['type'] == 'video':
                                result = self.post_video(item['data'])
                            else:
                                result = self.post_draft(item['data'])

                            if result.get('success'):
                                posted_items.append(result)

                            if not self._is_browser_alive():
                                log.warning("Browser died mid-batch - will restart")
                                break

                            state = load_daemon_state()
                            state['last_post_at'] = datetime.now().isoformat()
                            state['last_post_type'] = item['type']
                            state['last_post_id'] = item['id']
                            state['posts_this_session'] = self.posted_count
                            save_daemon_state(state)

                            if i < len(batch) - 1:
                                delay = random.uniform(intra_min, intra_max)
                                log.info(f"Next in batch in {delay:.0f}s...")
                                if self._sleep_with_stop_check(delay):
                                    stop_requested = True
                                    break

                        # Batch verification
                        if posted_items and self._is_browser_alive():
                            log.info(f"Batch posts done. Verifying {len(posted_items)} items...")
                            time.sleep(5)

                            verified_urls = self.bot.batch_verify_posts(posted_items)

                            for item in posted_items:
                                item_id = item['id']
                                url = verified_urls.get(item_id)

                                if url:
                                    if item['type'] == 'video':
                                        video_data = item['data']
                                        comment_text = self._strip_non_bmp(video_data.get('comment_text', '') or '')
                                        comment_posted = False
                                        if comment_text:
                                            log.info(f"Adding comment to video {item_id[:8]}...")
                                            time.sleep(random.uniform(3, 6))
                                            comment_posted = self.bot.comment_on_post(url, comment_text)
                                        comment_url = "posted" if comment_posted else None
                                        if not comment_text:
                                            comment_url = "no_comment"
                                        self.update_video_posted(item_id, url, comment_url)
                                    else:
                                        self.update_draft_posted(item_id, url)
                                else:
                                    if item['type'] == 'video':
                                        self.update_video_failed(item_id, "Could not verify")
                                    else:
                                        self.update_draft_failed(item_id, "Could not verify")

                        log.info(f"Batch complete: {len(posted_items)} posted")

                    except Exception as batch_err:
                        log.exception(f"Batch error: {batch_err}")

                    finally:
                        log.info("Closing browser...")
                        self._cleanup_bot()
                        kill_stale_drivers()

                    if load_daemon_state().get('status') == 'stop_requested':
                        break

                    remaining = len(self.get_queue())
                    if remaining > 0:
                        delay = random.uniform(inter_min_sec, inter_max_sec)
                        next_post = datetime.now().timestamp() + delay
                        state = load_daemon_state()
                        state['next_post_at'] = datetime.fromtimestamp(next_post).isoformat()
                        save_daemon_state(state)
                        log.info(f"Next batch in {delay/60:.1f} min ({remaining} remaining)...")
                        if self._sleep_with_stop_check(delay):
                            break

                except Exception as e:
                    log.exception(f"Error in daemon loop: {e}")
                    self._cleanup_bot()
                    if self._sleep_with_stop_check(30):
                        break

        except KeyboardInterrupt:
            log.info("Daemon stopped by user")

        finally:
            state = load_daemon_state()
            state['status'] = 'stopped'
            state['pid'] = None
            state['next_post_at'] = None
            save_daemon_state(state)

            log.info(f"Session stats: Posted {self.posted_count} | Failed {self.failed_count}")
            self._cleanup_bot()


def main():
    import argparse

    parser = argparse.ArgumentParser(description="LinkedIn Unified Poster - Videos + Posts")
    parser.add_argument('action', choices=['queue', 'post', 'daemon'],
                        help="queue=show queue, post=post all once, daemon=long-running")
    parser.add_argument('--max', type=int, help="Max posts for 'post' action")
    parser.add_argument('--check', type=int, default=300, help="Daemon check interval (sec)")

    args = parser.parse_args()
    poster = LinkedInUnifiedPoster()

    if args.action == 'queue':
        poster.show_queue()
    elif args.action == 'post':
        poster.run_once(args.max)
    elif args.action == 'daemon':
        poster.run_daemon(args.check)


if __name__ == "__main__":
    main()

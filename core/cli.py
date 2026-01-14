"""
CLI - Command-line interface for LinkedIn Bot.

Usage:
    python -m core.cli login              # Test login
    python -m core.cli post "text"        # Quick post
    python -m core.cli collect            # Scrape feed
    python -m core.cli stats              # Show stats
"""

import argparse
import sys
from datetime import datetime

from .linkedin_bot import LinkedInBot
from .database import Database
from .config import Config


def cmd_login(args):
    """Test login to LinkedIn."""
    print(f"Logging in as account: {args.account}")
    print(f"Headless mode: {args.headless}")

    bot = LinkedInBot(headless=args.headless, account_name=args.account)

    try:
        bot.setup_driver()
        success = bot.login()

        # Handle verification if needed
        if not success and bot.needs_verification():
            print("\n[INFO] LinkedIn requires email verification")
            print("  Check your email for a verification code")
            screenshot = bot.take_screenshot("verification_required")
            print(f"  Screenshot: {screenshot}")

            try:
                code = input("\nEnter verification code (or 'q' to quit): ").strip()
                if code.lower() == 'q':
                    print("Cancelled by user")
                    bot.cleanup()
                    return 1

                print("Submitting verification code...")
                success = bot.submit_verification_code(code)

                if success:
                    print("[OK] Verification successful!")
                else:
                    print("[FAIL] Verification failed")
                    screenshot = bot.take_screenshot("verification_failed")
                    print(f"  Screenshot: {screenshot}")

            except EOFError:
                print("\n[INFO] No interactive input available")
                print("  Run with --keep-open and enter code manually in browser")

        if success:
            print("[OK] Login successful!")
            print(f"  Session saved to: {bot.session_dir}")

            # Take a screenshot to verify
            if not args.headless:
                screenshot = bot.take_screenshot("login_success")
                print(f"  Screenshot: {screenshot}")
        elif not bot.needs_verification():
            print("[FAIL] Login failed!")
            if bot.is_locked_out():
                print("  Account appears to be locked/restricted")
            screenshot = bot.take_screenshot("login_failed")
            print(f"  Screenshot: {screenshot}")

        if not args.keep_open:
            bot.cleanup()
        else:
            print("\nBrowser left open. Press Enter to close...")
            try:
                input()
            except EOFError:
                pass
            bot.cleanup()

        return 0 if success else 1

    except Exception as e:
        print(f"[ERROR] {e}")
        bot.take_screenshot("login_error")
        bot.cleanup()
        return 1


def cmd_post(args):
    """Create a LinkedIn post."""
    text = args.text
    print(f"Creating post ({len(text)} chars)...")
    print(f"Text: {text[:100]}{'...' if len(text) > 100 else ''}")

    bot = LinkedInBot(headless=args.headless, account_name=args.account)
    db = Database()

    try:
        bot.setup_driver()

        if not bot.login():
            print("[FAIL] Login failed!")
            return 1

        post_url = bot.create_post(text)

        if post_url:
            print(f"[OK] Posted successfully!")
            print(f"  URL: {post_url}")

            # Log to database
            db.save_our_post(text, site=args.site, account=args.account)
            db.log_activity("post", post_url, "post", args.account, args.site)
        else:
            print("[WARN] Post may have failed (couldn't get URL)")
            screenshot = bot.take_screenshot("post_result")
            print(f"  Screenshot: {screenshot}")

        bot.cleanup()
        return 0 if post_url else 1

    except Exception as e:
        print(f"[ERROR] {e}")
        bot.take_screenshot("post_error")
        bot.cleanup()
        return 1


def cmd_collect(args):
    """Collect posts from LinkedIn feed."""
    print(f"Collecting posts from feed...")
    print(f"Max posts: {args.limit}, Min engagement: {args.min_engagement}")

    bot = LinkedInBot(headless=args.headless, account_name=args.account)
    db = Database()

    try:
        bot.setup_driver()

        if not bot.login():
            print("[FAIL] Login failed!")
            return 1

        posts = bot.read_feed(max_posts=args.limit, min_engagement=args.min_engagement)

        print(f"\n[OK] Collected {len(posts)} posts:")
        for i, post in enumerate(posts, 1):
            print(f"\n{i}. @{post.author} ({post.likes} likes)")
            print(f"   {post.text[:80]}...")

            # Save to database
            db.save_post({
                'post_id': post.post_id,
                'text': post.text,
                'author': post.author,
                'author_url': post.author_url,
                'likes': post.likes,
                'comments': post.comments,
                'url': post.url,
                'site': args.site
            })

        db.log_activity("collect", None, "feed", args.account, args.site)
        bot.cleanup()
        return 0

    except Exception as e:
        print(f"[ERROR] {e}")
        bot.take_screenshot("collect_error")
        bot.cleanup()
        return 1


def cmd_like(args):
    """Like a LinkedIn post."""
    print(f"Liking post: {args.url}")

    bot = LinkedInBot(headless=args.headless, account_name=args.account)
    db = Database()

    try:
        bot.setup_driver()

        if not bot.login():
            print("[FAIL] Login failed!")
            return 1

        success = bot.like_post(args.url)

        if success:
            print("[OK] Liked successfully!")
            db.log_activity("like", args.url, "post", args.account, args.site)
        else:
            print("[FAIL] Like failed")

        bot.cleanup()
        return 0 if success else 1

    except Exception as e:
        print(f"[ERROR] {e}")
        bot.cleanup()
        return 1


def cmd_stats(args):
    """Show database statistics."""
    db = Database()
    stats = db.get_stats()

    print("\n=== LinkedIn Bot Stats ===")
    print(f"Posts collected:    {stats['posts_collected']}")
    print(f"Posts liked:        {stats['posts_liked']}")
    print(f"Our posts:          {stats['our_posts_published']}")
    print(f"Connections sent:   {stats['connections_sent']}")

    # Recent activity
    print("\n=== Recent Activity ===")
    activities = db.get_activity_log(limit=10)
    for act in activities:
        status = "[OK]" if act['success'] else "[FAIL]"
        print(f"{status} {act['action']:10} {act['created_at']}")

    return 0


def main():
    parser = argparse.ArgumentParser(
        description="LinkedIn Bot CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    # Global args
    parser.add_argument('--account', '-a', default='main', help='Account to use')
    parser.add_argument('--site', '-s', default='default', help='Site identifier')
    parser.add_argument('--headless', action='store_true', help='Run headless')

    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # Login command
    login_parser = subparsers.add_parser('login', help='Test login')
    login_parser.add_argument('--keep-open', '-k', action='store_true',
                              help='Keep browser open after login')

    # Post command
    post_parser = subparsers.add_parser('post', help='Create a post')
    post_parser.add_argument('text', help='Post text')

    # Collect command
    collect_parser = subparsers.add_parser('collect', help='Collect posts from feed')
    collect_parser.add_argument('--limit', '-l', type=int, default=10,
                                help='Max posts to collect')
    collect_parser.add_argument('--min-engagement', '-m', type=int, default=50,
                                help='Min likes to include')

    # Like command
    like_parser = subparsers.add_parser('like', help='Like a post')
    like_parser.add_argument('url', help='Post URL to like')

    # Stats command
    subparsers.add_parser('stats', help='Show statistics')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    commands = {
        'login': cmd_login,
        'post': cmd_post,
        'collect': cmd_collect,
        'like': cmd_like,
        'stats': cmd_stats,
    }

    return commands[args.command](args)


if __name__ == '__main__':
    sys.exit(main())

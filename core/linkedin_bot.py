"""
LinkedIn Bot - Main facade class.

This is the primary interface for interacting with LinkedIn.
Inherits all functionality from the class hierarchy:
    LinkedInBase → LinkedInAuth → LinkedInPublisher → LinkedInEngager → LinkedInReader → LinkedInBot

Matches X bot architecture:
- Uses undetected_chromedriver for stealth
- Cookie pickle file for session persistence
- Fresh browser instance each time
"""

from typing import List, Optional

import undetected_chromedriver as uc

from .linkedin_reader import LinkedInReader, LinkedInPost


class LinkedInBot(LinkedInReader):
    """
    Main LinkedIn Bot class - combines all functionality.

    Usage:
        # Basic usage
        bot = LinkedInBot(account_name="main")
        bot.login()
        bot.create_post("Hello LinkedIn!")
        bot.cleanup()

        # Context manager usage
        with LinkedInBot() as bot:
            bot.login()
            posts = bot.read_feed(max_posts=10)
            for post in posts:
                bot.like_post(post.url)

        # With shared driver
        bot = LinkedInBot(driver=existing_driver)
    """

    def __init__(
        self,
        headless: bool = False,
        account_name: str = None,
        driver: Optional[uc.Chrome] = None,
        debug_port: Optional[int] = None
    ):
        """
        Initialize the LinkedIn bot.

        Args:
            headless: Run browser in headless mode
            account_name: Account identifier for credentials and session
            driver: Optional existing driver to share
            debug_port: Optional debug port to attach to existing Chrome
        """
        super().__init__(headless, account_name, driver, debug_port)

    def run_engagement_workflow(
        self,
        like_posts: bool = True,
        follow_authors: bool = False,
        max_posts: int = 10,
        min_engagement: int = 100
    ) -> dict:
        """
        Run an automated engagement workflow.

        Args:
            like_posts: Whether to like collected posts
            follow_authors: Whether to follow post authors
            max_posts: Maximum posts to engage with
            min_engagement: Minimum engagement threshold

        Returns:
            Summary of actions taken
        """
        results = {
            "posts_collected": 0,
            "posts_liked": 0,
            "authors_followed": 0,
            "errors": []
        }

        if not self.logged_in:
            if not self.login():
                results["errors"].append("Failed to login")
                return results

        # Collect posts from feed
        posts = self.read_feed(max_posts=max_posts, min_engagement=min_engagement)
        results["posts_collected"] = len(posts)

        for post in posts:
            try:
                # Like post
                if like_posts and post.url:
                    if self.like_post(post.url):
                        results["posts_liked"] += 1

                # Follow author
                if follow_authors and post.author_url:
                    if self.follow_user(post.author_url):
                        results["authors_followed"] += 1

            except Exception as e:
                results["errors"].append(str(e))

        return results

    def quick_post(self, text: str) -> Optional[str]:
        """
        Quick helper to create a post with auto-login.

        Args:
            text: Post content

        Returns:
            Post URL if successful
        """
        if not self.logged_in:
            if not self.login():
                return None

        return self.create_post(text)

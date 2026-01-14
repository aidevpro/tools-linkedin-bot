"""
LinkedIn Bot Reader - Feed reading and post collection.

Handles:
- Reading posts from feed
- Collecting engagement metrics
- Extracting post data for analysis
"""

import re
from typing import List, Dict, Optional
from dataclasses import dataclass, asdict
from datetime import datetime

from .linkedin_engager import LinkedInEngager
from .config import Config
from .human_behavior import random_delay, smooth_scroll


@dataclass
class LinkedInPost:
    """Data structure for a LinkedIn post."""
    post_id: str
    text: str
    author: str
    author_url: str
    likes: int
    comments: int
    reposts: int
    url: str
    collected_at: str
    site: str = ""  # For multi-site support
    status: str = "pending"
    author_headline: str = ""  # Author's headline/title
    author_location: str = ""  # Author's location

    def to_dict(self) -> dict:
        return asdict(self)


class LinkedInReader(LinkedInEngager):
    """Feed reading and post collection for LinkedIn bot."""

    def read_feed(self, max_posts: int = 20, min_engagement: int = 50) -> List[LinkedInPost]:
        """
        Read posts from the LinkedIn feed.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            max_posts: Maximum number of posts to collect
            min_engagement: Minimum engagement (likes) to include

        Returns:
            List of collected posts
        """
        if not self.logged_in:
            return []

        posts = []

        try:
            self.driver.get(Config.BASE_URL + "/feed/")
            random_delay(2, 3)

            scroll_count = 0
            max_scrolls = 10

            while len(posts) < max_posts and scroll_count < max_scrolls:
                # Find post containers using page source parsing
                post_data_list = self._extract_posts_from_page()

                for post_data in post_data_list:
                    if len(posts) >= max_posts:
                        break

                    if post_data and post_data.likes >= min_engagement:
                        # Avoid duplicates
                        if not any(p.post_id == post_data.post_id for p in posts):
                            posts.append(post_data)

                # Scroll for more posts
                smooth_scroll(self.driver)
                random_delay(1, 2)
                scroll_count += 1

            return posts

        except Exception as e:
            print(f"[!] Feed read error: {e}")
            return posts

    def _extract_posts_from_page(self) -> List[LinkedInPost]:
        """
        Extract posts from the current page using HTML parsing.

        Works with both Selenium and nodriver by parsing page source.

        Returns:
            List of LinkedInPost objects
        """
        posts = []
        try:
            from bs4 import BeautifulSoup
            page_source = self.driver.page_source
            soup = BeautifulSoup(page_source, 'html.parser')

            # Find all post containers
            post_containers = soup.select('[data-urn*="activity"], .feed-shared-update-v2')

            for container in post_containers:
                try:
                    post = self._parse_post_container(container)
                    if post:
                        posts.append(post)
                except Exception:
                    continue

        except ImportError:
            # Fallback: try using regex on page source
            posts = self._extract_posts_regex()
        except Exception as e:
            print(f"[!] Error parsing posts: {e}")

        return posts

    def _parse_post_container(self, container) -> Optional[LinkedInPost]:
        """
        Parse a BeautifulSoup post container element.

        Args:
            container: BeautifulSoup element

        Returns:
            LinkedInPost or None
        """
        try:
            # Get post ID
            post_id = container.get('data-urn', '')
            if not post_id:
                # Try finding within container
                urn_elem = container.find(attrs={'data-urn': True})
                if urn_elem:
                    post_id = urn_elem.get('data-urn', '')
            if not post_id:
                return None

            # Extract text - try multiple selectors
            text_elem = container.select_one(
                '.feed-shared-text, .break-words, .update-components-text, '
                '.feed-shared-update-v2__description, .feed-shared-inline-show-more-text'
            )
            text = text_elem.get_text(strip=True) if text_elem else ""

            # Extract author URL first (we need it for name fallback)
            author_link = container.select_one(
                '.feed-shared-actor__container a, .update-components-actor__container a, '
                '.update-components-actor a, a[href*="/in/"]'
            )
            author_url = author_link.get('href', '') if author_link else ""
            if author_url and not author_url.startswith('http'):
                author_url = f"https://www.linkedin.com{author_url}"

            # Extract author name - try multiple selectors
            author_elem = container.select_one(
                '.feed-shared-actor__name, .update-components-actor__name, '
                '.update-components-actor__title, .feed-shared-actor__title, '
                '.app-aware-link span[aria-hidden="true"]'
            )
            author = author_elem.get_text(strip=True) if author_elem else ""

            # Fallback: extract name from profile URL
            if not author or author == "Unknown":
                author = self._extract_name_from_url(author_url)

            # Extract author headline
            headline_elem = container.select_one(
                '.feed-shared-actor__description, .update-components-actor__description, '
                '.update-components-actor__subtitle, .feed-shared-actor__sub-description'
            )
            author_headline = headline_elem.get_text(strip=True) if headline_elem else ""

            # Extract author location (often in a secondary subtitle)
            location_elem = container.select_one(
                '.feed-shared-actor__sub-description, .update-components-actor__meta, '
                '.update-components-actor__supplementary-actor-info'
            )
            author_location = ""
            if location_elem:
                location_text = location_elem.get_text(strip=True)
                # Location often comes after a separator or in specific format
                if location_text and location_text != author_headline:
                    author_location = location_text

            # Extract post URL
            post_link = container.select_one('a[href*="/feed/update/"]')
            url = post_link.get('href', '') if post_link else ""
            if url and not url.startswith('http'):
                url = f"https://www.linkedin.com{url}"

            # Extract engagement (simplified - parse from aria-labels or counts)
            likes = self._parse_metric_from_soup(container, 'reaction')
            comments = self._parse_metric_from_soup(container, 'comment')
            reposts = self._parse_metric_from_soup(container, 'repost')

            return LinkedInPost(
                post_id=post_id,
                text=text,
                author=author,
                author_url=author_url,
                likes=likes,
                comments=comments,
                reposts=reposts,
                url=url,
                collected_at=datetime.now().isoformat(),
                author_headline=author_headline,
                author_location=author_location
            )

        except Exception:
            return None

    def _extract_name_from_url(self, url: str) -> str:
        """
        Extract a human-readable name from a LinkedIn profile URL.

        Args:
            url: LinkedIn profile URL like '/in/john-smith-12345'

        Returns:
            Formatted name like 'John Smith'
        """
        if not url:
            return "Unknown"

        try:
            # Extract the username part from URL
            # URL patterns: /in/username or linkedin.com/in/username?params
            match = re.search(r'/in/([^?/]+)', url)
            if not match:
                return "Unknown"

            username = match.group(1)

            # Remove trailing alphanumeric IDs (like -71404149 or -a0a594104)
            # These can be numbers or hex-like strings
            name_part = re.sub(r'-[a-f0-9]{6,}$', '', username, flags=re.IGNORECASE)
            name_part = re.sub(r'-\d+$', '', name_part)

            # Convert hyphens to spaces and title case
            name = name_part.replace('-', ' ').title()

            return name if name else "Unknown"

        except Exception:
            return "Unknown"

    def _parse_metric_from_soup(self, container, metric_type: str) -> int:
        """
        Parse engagement metric from BeautifulSoup container.

        Args:
            container: BeautifulSoup element
            metric_type: 'reaction', 'comment', or 'repost'

        Returns:
            Metric count
        """
        try:
            # Try aria-label approach
            elem = container.find(attrs={'aria-label': re.compile(metric_type, re.I)})
            if elem:
                label = elem.get('aria-label', '')
                numbers = re.findall(r'[\d,]+', label)
                if numbers:
                    return int(numbers[0].replace(',', ''))

            # Try class-based approach
            class_map = {
                'reaction': '.social-details-social-counts__reactions-count',
                'comment': '.social-details-social-counts__comments',
                'repost': '.social-details-social-counts__shares'
            }
            elem = container.select_one(class_map.get(metric_type, ''))
            if elem:
                text = elem.get_text(strip=True).replace(',', '').lower()
                if 'k' in text:
                    return int(float(text.replace('k', '')) * 1000)
                elif 'm' in text:
                    return int(float(text.replace('m', '')) * 1000000)
                else:
                    numbers = re.findall(r'\d+', text)
                    return int(numbers[0]) if numbers else 0

        except Exception:
            pass
        return 0

    def _extract_posts_regex(self) -> List[LinkedInPost]:
        """
        Fallback: extract posts using regex on page source.

        Returns:
            List of LinkedInPost objects
        """
        posts = []
        try:
            page_source = self.driver.page_source

            # Find all activity URNs
            urns = re.findall(r'data-urn="(urn:li:activity:\d+)"', page_source)

            for urn in set(urns):  # Deduplicate
                posts.append(LinkedInPost(
                    post_id=urn,
                    text="",  # Can't easily extract without parsing
                    author="Unknown",
                    author_url="",
                    likes=0,
                    comments=0,
                    reposts=0,
                    url="",
                    collected_at=datetime.now().isoformat()
                ))

        except Exception:
            pass

        return posts

    def _extract_post_data(self, element) -> Optional[LinkedInPost]:
        """
        Legacy method - now uses page parsing.
        Kept for API compatibility.
        """
        # Use page-level extraction instead
        posts = self._extract_posts_from_page()
        return posts[0] if posts else None

    def search_posts(self, keyword: str, max_results: int = 50) -> List[dict]:
        """
        Search LinkedIn for posts containing keyword.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            keyword: Search term to find posts
            max_results: Maximum number of results to return

        Returns:
            List of post dicts with author info
        """
        if not self.logged_in:
            print("[!] Not logged in - cannot search")
            return []

        posts = []

        try:
            # URL encode the keyword and navigate to search
            from urllib.parse import quote
            search_url = f"{Config.BASE_URL}/search/results/content/?keywords={quote(keyword)}"
            print(f"[*] Searching: {search_url}")
            self.driver.get(search_url)
            random_delay(3, 5)  # Wait longer for search results

            scroll_count = 0
            max_scrolls = 10

            while len(posts) < max_results and scroll_count < max_scrolls:
                # Extract posts from page using HTML parsing
                post_data_list = self._extract_posts_from_page()
                print(f"[*] Found {len(post_data_list)} posts on page")

                for post_data in post_data_list:
                    if len(posts) >= max_results:
                        break

                    if post_data:
                        # Avoid duplicates
                        if not any(p.get('post_id') == post_data.post_id for p in posts):
                            posts.append(post_data.to_dict())

                # Scroll for more results
                smooth_scroll(self.driver)
                random_delay(1, 2)
                scroll_count += 1

            print(f"[+] Search found {len(posts)} total posts")
            return posts

        except Exception as e:
            print(f"[!] Search error: {e}")
            return posts

    def get_profile_posts(self, profile_url: str, max_posts: int = 10) -> List[LinkedInPost]:
        """
        Get posts from a specific profile.

        Works with both Selenium WebDriver and NodriverWrapper.

        Args:
            profile_url: URL of the profile
            max_posts: Maximum posts to collect

        Returns:
            List of posts
        """
        if not self.logged_in:
            return []

        posts = []

        try:
            # Navigate to profile's activity
            activity_url = profile_url.rstrip("/") + "/recent-activity/all/"
            self.driver.get(activity_url)
            random_delay(2, 3)

            scroll_count = 0
            max_scrolls = 5

            while len(posts) < max_posts and scroll_count < max_scrolls:
                # Extract posts from page using HTML parsing
                post_data_list = self._extract_posts_from_page()

                for post_data in post_data_list:
                    if len(posts) >= max_posts:
                        break

                    if post_data:
                        if not any(p.post_id == post_data.post_id for p in posts):
                            posts.append(post_data)

                smooth_scroll(self.driver)
                random_delay(1, 2)
                scroll_count += 1

            return posts

        except Exception as e:
            print(f"[!] Profile posts error: {e}")
            return posts

    def enrich_profile(self, profile_url: str) -> Dict:
        """
        Visit a profile page and extract detailed information.

        This is used to enrich prospect data after initial discovery from search.
        LinkedIn search results don't include headline/location in HTML,
        but individual profile pages do.

        Args:
            profile_url: Full LinkedIn profile URL

        Returns:
            Dict with profile data: display_name, headline, location, connections
        """
        if not self.logged_in:
            print("[!] Not logged in - cannot enrich profile")
            return {}

        result = {
            'profile_url': profile_url,
            'display_name': '',
            'headline': '',
            'location': '',
            'connections': '',
            'enriched': False
        }

        try:
            # Clean URL - remove query params for navigation
            clean_url = profile_url.split('?')[0]
            print(f"[*] Enriching profile: {clean_url}")

            self.driver.get(clean_url)
            random_delay(2, 4)

            # Parse page with BeautifulSoup
            from bs4 import BeautifulSoup
            page_source = self.driver.page_source
            soup = BeautifulSoup(page_source, 'html.parser')

            # Extract display name - multiple selectors
            name_elem = soup.select_one(
                'h1.text-heading-xlarge, '
                'h1.inline, '
                '.pv-text-details__left-panel h1, '
                '.ph5 h1'
            )
            if name_elem:
                result['display_name'] = name_elem.get_text(strip=True)

            # Extract headline - usually right below name
            headline_elem = soup.select_one(
                '.text-body-medium.break-words, '
                '.pv-text-details__left-panel .text-body-medium, '
                '.ph5 .text-body-medium, '
                '[data-generated-suggestion-target] + div'
            )
            if headline_elem:
                result['headline'] = headline_elem.get_text(strip=True)

            # Extract location - look for location-specific elements
            location_elem = soup.select_one(
                '.text-body-small.inline.t-black--light.break-words, '
                '.pv-text-details__left-panel .text-body-small, '
                '.ph5 .pb2 .text-body-small, '
                'span.text-body-small:has(+ span.pvs-profile-actions)'
            )
            if location_elem:
                loc_text = location_elem.get_text(strip=True)
                # Location often has format "City, State, Country" or just "Location"
                # Filter out things that look like timestamps or counts
                if loc_text and not any(x in loc_text.lower() for x in ['follower', 'connection', 'ago', 'view']):
                    result['location'] = loc_text

            # Try alternative location extraction from meta or spans
            if not result['location']:
                # Look for location in the profile header area
                header_spans = soup.select('.ph5 span.text-body-small')
                for span in header_spans:
                    text = span.get_text(strip=True)
                    # Location patterns - typically has comma or common location words
                    if text and (',' in text or any(loc in text.lower() for loc in ['area', 'city', 'state', 'usa', 'india', 'uk', 'remote'])):
                        if not any(x in text.lower() for x in ['follower', 'connection', 'ago', 'view', 'contact']):
                            result['location'] = text
                            break

            # Extract connections count if visible
            connections_elem = soup.select_one(
                'a[href*="connections"] span, '
                '.pv-top-card--list-bullet li span, '
                'span:contains("connections")'
            )
            if connections_elem:
                conn_text = connections_elem.get_text(strip=True)
                result['connections'] = conn_text

            result['enriched'] = bool(result['headline'] or result['location'])
            print(f"[+] Enriched: name={result['display_name']}, headline={result['headline'][:50] if result['headline'] else 'N/A'}..., location={result['location']}")

            return result

        except ImportError:
            print("[!] BeautifulSoup not available for profile enrichment")
            return result
        except Exception as e:
            print(f"[!] Profile enrichment error: {e}")
            return result

    def enrich_profiles_batch(self, profile_urls: List[str], delay_between: tuple = (3, 6)) -> List[Dict]:
        """
        Enrich multiple profiles with delays between to avoid rate limiting.

        Args:
            profile_urls: List of profile URLs to enrich
            delay_between: Min/max seconds to wait between profiles

        Returns:
            List of enrichment results
        """
        results = []

        for i, url in enumerate(profile_urls):
            print(f"[*] Enriching profile {i+1}/{len(profile_urls)}")
            result = self.enrich_profile(url)
            results.append(result)

            # Delay between profiles (except after last one)
            if i < len(profile_urls) - 1:
                random_delay(delay_between[0], delay_between[1])

        return results

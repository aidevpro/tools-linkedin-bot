"""Debug script to test LinkedIn HTML extraction."""
import re
from pathlib import Path
from bs4 import BeautifulSoup

# Read the saved HTML
html_path = Path("debug_search_output.html")
if not html_path.exists():
    print("No debug HTML found")
    exit(1)

html = html_path.read_text(encoding='utf-8', errors='ignore')
soup = BeautifulSoup(html, 'html.parser')

# Find all potential post containers
selectors = [
    '.occludable-update',
    '[data-urn*="activity"]',
    '.feed-shared-update-v2',
    '.search-result__wrapper',
    '.search-results-container li',
    '.artdeco-card',
    '.update-components-actor',
]

for selector in selectors:
    elements = soup.select(selector)
    print(f"\n{selector}: {len(elements)} elements found")
    if elements and len(elements) < 20:
        for i, elem in enumerate(elements[:3]):
            text = elem.get_text()[:200].strip()
            print(f"  [{i}] {text[:100]}...")

# Look for profile links
profile_links = soup.select('a[href*="linkedin.com/in/"]')
print(f"\nProfile links: {len(profile_links)}")
for link in profile_links[:5]:
    print(f"  - {link.get('href', '')[:80]}")

# Look for text content that might indicate author info
# Check for common patterns in search results
print("\n--- Looking for actor/author elements ---")
actor_selectors = [
    '.update-components-actor__name',
    '.update-components-actor__title',
    '.update-components-actor__subtitle',
    '.update-components-actor__description',
    '.entity-result__title-text',
    '.entity-result__primary-subtitle',
    '.entity-result__secondary-subtitle',
    '.app-aware-link',
]

for sel in actor_selectors:
    elems = soup.select(sel)
    print(f"\n{sel}: {len(elems)} found")
    for e in elems[:3]:
        print(f"  Text: {e.get_text()[:100].strip()}")

# Check what classes are used
all_classes = set()
for tag in soup.find_all(class_=True):
    for cls in tag.get('class', []):
        if 'actor' in cls.lower() or 'author' in cls.lower() or 'name' in cls.lower():
            all_classes.add(cls)

print(f"\n--- Classes containing 'actor', 'author', or 'name' ---")
for cls in sorted(all_classes)[:30]:
    print(f"  {cls}")

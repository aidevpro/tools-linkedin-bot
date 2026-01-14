"""Test Chrome with SeleniumBase UC mode."""
from seleniumbase import SB

print("[*] Starting SeleniumBase with UC mode...")
with SB(uc=True, headless=True) as sb:
    print("[+] Browser started")
    sb.open("https://google.com")
    print(f"[+] SUCCESS: {sb.get_current_url()}")
print("[+] Done")

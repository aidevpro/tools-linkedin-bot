"""Quick test for Chrome with undetected_chromedriver."""
import undetected_chromedriver as uc
import time

print("[*] Creating Chrome options...")
options = uc.ChromeOptions()
options.add_argument("--headless=new")
options.add_argument("--disable-blink-features=AutomationControlled")
options.add_argument("--disable-extensions")
options.add_argument("--disable-popup-blocking")
options.add_argument("--disable-infobars")
options.add_argument("--disable-dev-shm-usage")
options.add_argument("--no-sandbox")
options.add_argument("--disable-gpu")
options.add_argument("--no-first-run")
options.add_argument("--no-default-browser-check")

print("[*] Starting Chrome headless...")
driver = uc.Chrome(options=options, use_subprocess=True)
print(f"[+] Driver created")

print("[*] Waiting 10 seconds per workaround...")
time.sleep(10)

print("[*] Navigating to Google...")
driver.get('https://google.com')
print(f"[+] SUCCESS: {driver.current_url}")

driver.quit()
print("[+] Done")

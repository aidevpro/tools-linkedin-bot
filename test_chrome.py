"""Quick test for Chrome with nodriver."""
import asyncio
import nodriver as nd

async def main():
    print("[*] Starting Chrome with nodriver...")
    browser = await nd.start()
    print("[+] Browser started")
    page = await browser.get('https://google.com')
    print(f"[+] Page title: {await page.get_content()[:100]}")
    await browser.stop()
    print("[+] Done")

if __name__ == "__main__":
    asyncio.run(main())

"""
Quick diagnostic: test the Steam price history endpoint directly.
Run from the backend directory:  python test_history_fetch.py
"""
import asyncio
import os
from urllib.parse import quote, unquote

import httpx
from dotenv import load_dotenv

load_dotenv()

COOKIE = os.getenv("STEAM_SESSION_COOKIE", "")
TEST_ITEM = "AK-47 | Redline (Field-Tested)"  # common, should always have history


async def main():
    encoded = quote(TEST_ITEM, safe="")
    url = (
        f"https://steamcommunity.com/market/pricehistory/"
        f"?country=US&currency=1&appid=730&market_hash_name={encoded}"
    )

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": "https://steamcommunity.com/market/",
    }

    cookies = {}
    if COOKIE:
        cookies["steamLoginSecure"] = unquote(COOKIE)
        print(f"Cookie set: ...{unquote(COOKIE)[:40]}...")
    else:
        print("WARNING: STEAM_SESSION_COOKIE not set")

    print(f"URL: {url}\n")

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        resp = await client.get(url, headers=headers, cookies=cookies)

    print(f"Status: {resp.status_code}")
    print(f"Response (first 500 chars): {resp.text[:500]}")

    if resp.status_code == 200:
        data = resp.json()
        prices = data.get("prices", [])
        print(f"\nSuccess! Got {len(prices)} price points.")
        if prices:
            print(f"First entry: {prices[0]}")
            print(f"Last entry:  {prices[-1]}")
    else:
        print("\nFailed. Check cookie value and try again.")


asyncio.run(main())

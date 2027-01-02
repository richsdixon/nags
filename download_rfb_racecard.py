"""Download today's RacingFormBook racecard using a saved Chrome login.

Run with --login if the session expires; complete the site's robot check in Chrome.
"""

import argparse
import asyncio
from datetime import datetime
from getpass import getpass
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.async_api import async_playwright


USERNAME = "richsdixon"
PROFILE_DIR = Path.home() / "nags" / ".racingformbook-browser"
DOWNLOAD_DIR = Path(__file__).resolve().parent / "cards"
SUBSCRIBER_URL = "https://www.racingformbook.com/subscriber-downloads/"
LOGIN_URL = (
    "https://www.racingformbook.com/wp-login.php"
    "?redirect_to=https%3A%2F%2Fwww.racingformbook.com"
)


async def download_racecard(login: bool) -> Path:
    filename = datetime.now(ZoneInfo("Europe/London")).strftime("%y%m%d") + "racecard.csv"
    url = (
        "https://www.racingformbook.com/"
        f"?s2member_file_download=Cards-CSV/{filename}"
        "&s2member_skip_confirmation"
    )

    PROFILE_DIR.mkdir(mode=0o700, exist_ok=True)
    async with async_playwright() as playwright:
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=not login,
        )
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            if login:
                await page.goto(LOGIN_URL, wait_until="domcontentloaded")
                await page.locator("#user_login").fill(USERNAME)
                await page.locator("#user_pass").fill(getpass("RacingFormBook password: "))
                await page.locator("#rememberme").check()
                input("Complete the robot check and click Log In in Chrome, then press Enter here.")

            await page.goto(SUBSCRIBER_URL, wait_until="domcontentloaded")
            if "/subscriber-downloads/" not in page.url:
                raise RuntimeError(
                    "Saved login is unavailable or expired. Run this script with --login "
                    "in a terminal to sign in again."
                )

            response = await context.request.get(url, timeout=60000)
            content = await response.body()
            content_type = response.headers.get("content-type", "").lower()
            if not response.ok:
                raise RuntimeError(f"Download failed: HTTP {response.status}")
            if (
                not content
                or "html" in content_type
                or content[:200].lstrip().lower().startswith((b"<!doctype html", b"<html"))
            ):
                raise RuntimeError(
                    "The site returned a web page instead of a CSV. "
                    "Check the login and whether today's file is available."
                )

            DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            destination = DOWNLOAD_DIR / filename
            temporary = destination.with_suffix(".csv.tmp")
            temporary.write_bytes(content)
            temporary.replace(destination)
            print(f"Downloaded {destination} ({len(content)} bytes)")
            return destination
        finally:
            await context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--login", action="store_true", help="Refresh the saved login in Chrome")
    args = parser.parse_args()
    asyncio.run(download_racecard(args.login))

"""
PinUp Africa Bettor
Playwright automation to place bets on https://pinup.africa/

⚠️  NOTE: Run with DRY_RUN=true first to validate navigation before placing real bets.
"""

import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext, TimeoutError as PlaywrightTimeout

logger = logging.getLogger(__name__)

PINUP_URL = "https://pinup.africa/"
SCREENSHOT_DIR = Path("./screenshots")
COOKIES_FILE = Path("./pinup_session.json")


class BettorError(Exception):
    pass


class PinUpBettor:
    def __init__(self, config: dict, dry_run: bool = False):
        self.config = config
        self.dry_run = dry_run
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.logged_in = False
        SCREENSHOT_DIR.mkdir(exist_ok=True)

    # ── Driver lifecycle ──────────────────────────────────────────────────────

    def start(self):
        headless = os.getenv("HEADLESS", "false").lower() == "true"
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(
            headless=headless,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        self._context = self._browser.new_context(
            viewport={"width": 1440, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        # Hide webdriver flag
        self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        self.page = self._context.new_page()

        # Restore saved cookies to avoid re-triggering CAPTCHA
        if COOKIES_FILE.exists():
            import json
            cookies = json.loads(COOKIES_FILE.read_text())
            self._context.add_cookies(cookies)
            logger.debug(f"Loaded {len(cookies)} saved cookies")

        logger.info("Browser started ✓")

    def stop(self):
        if self.page:
            self.page.close()
            self.page = None
        if self._context:
            self._context.close()
            self._context = None
        if self._browser:
            self._browser.close()
            self._browser = None
        if self._playwright:
            self._playwright.stop()
            self._playwright = None
        self.logged_in = False
        logger.info("Browser closed")

    def _screenshot(self, label: str) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = SCREENSHOT_DIR / f"{ts}_{label}.png"
        self.page.screenshot(path=str(path), full_page=False)
        logger.debug(f"Screenshot: {path}")
        return str(path)

    def _dismiss_popup(self, timeout: int = 3000):
        """Dismiss promotional popup / welcome banner if visible."""
        try:
            close = self.page.locator(
                ".pu-welcome-banner__close, "
                "[class*='welcome'][class*='close'], "
                "[class*='popup'][class*='close'], "
                "[class*='banner'][class*='close']"
            ).first
            close.wait_for(state="visible", timeout=timeout)
            close.click()
            logger.debug("Dismissed promotional popup")
        except PlaywrightTimeout:
            pass  # No popup present

    # ── Login ─────────────────────────────────────────────────────────────────

    def login(self):
        if self.logged_in:
            return
        email    = os.getenv("PINUP_EMAIL",    self.config.get("pinup", {}).get("email",    ""))
        password = os.getenv("PINUP_PASSWORD", self.config.get("pinup", {}).get("password", ""))
        if not email or not password:
            raise BettorError("PINUP_EMAIL and PINUP_PASSWORD must be set")

        logger.info("Logging in to PinUp Africa...")

        # Navigate — use domcontentloaded to avoid hanging on 3rd-party resources
        self.page.goto(PINUP_URL, wait_until="domcontentloaded", timeout=30_000)

        # PinUp redirects through a CDN SSO page before landing on the real site.
        # Wait up to 20s for the URL to return to pinup.africa after the redirect.
        try:
            self.page.wait_for_url("**/pinup.africa/**", timeout=20_000)
        except PlaywrightTimeout:
            pass  # Already there or redirect resolved

        # Wait for the main site shell to appear
        try:
            self.page.wait_for_selector(".pu-header, [class*='pu-header']", timeout=20_000)
        except PlaywrightTimeout:
            self._screenshot("header_not_found")
            raise BettorError("PinUp Africa did not load in time")

        # Close promotional popup if present
        self._dismiss_popup(timeout=4_000)

        # Click the header Log in button
        try:
            self.page.locator(
                "button.pu-header__login, "
                "button:has-text('Log in'):not([class*='modal']):not([class*='form'])"
            ).first.click(timeout=10_000)
            logger.debug("Clicked header Log in button")
        except PlaywrightTimeout:
            self._screenshot("login_btn_not_found")
            raise BettorError("Could not find the header Log in button")

        # Wait for login modal / sidebar with input#login to appear
        try:
            self.page.wait_for_selector("input#login", state="visible", timeout=10_000)
        except PlaywrightTimeout:
            self._screenshot("login_modal_not_opened")
            raise BettorError("Login modal did not open — popup may have blocked the click")

        # Fill credentials
        self.page.locator("input#login").fill(email)
        self.page.locator("input#password").fill(password)

        # Click the modal submit button (Log in, not Restore password)
        self.page.locator(
            "button.pu-login__btn.ui-button_primary, "
            "button[class*='pu-login__btn'][class*='primary'], "
            ".pu-login__form button[type='button']:has-text('Log in')"
        ).first.click(timeout=8_000)

        # Allow the page to react after submitting (redirect, CAPTCHA, etc.)
        self.page.wait_for_timeout(3000)

        # Check for CAPTCHA / bot detection pages
        page_text = self.page.locator("body").inner_text()
        if any(x in page_text for x in [
            "Slide right to secure your access",
            "Access is temporarily restricted",
            "Verification Required",
            "unusual activity",
        ]):
            self._screenshot("captcha_detected")
            raise BettorError(
                "⚠️  PinUp Africa bot-detection triggered!\n"
                "  Your IP may be temporarily banned from login attempts.\n"
                "  Wait 10–30 minutes, then run with HEADLESS=false to solve the slider CAPTCHA manually.\n"
                "  Once solved, the session will be saved and future runs won't need it."
            )

        # Wait for the logged-in header element
        try:
            self.page.wait_for_selector(
                ".pu-header__balance, .pu-header__profile, .pu-header__wallet",
                timeout=15_000,
            )
            self.logged_in = True
            logger.info("Login successful ✓")
            self._screenshot("login_success")
            # Save session cookies so we don't need to login next time
            import json
            cookies = self._context.cookies()
            COOKIES_FILE.write_text(json.dumps(cookies))
            logger.debug(f"Saved {len(cookies)} session cookies")
        except PlaywrightTimeout:
            self._screenshot("login_failed")
            raise BettorError("Login failed — check credentials or captcha")

    # ── Place bet ─────────────────────────────────────────────────────────────

    def place_bet(self, bet: dict, stake: float) -> dict:
        """
        Navigate to the match on PinUp and place the bet.
        """
        home        = bet["home"]
        away        = bet["away"]
        league      = bet["league"]
        sport       = bet["sport"]
        sect        = bet["sect"]
        outcome     = bet["outcome"]
        from_price  = bet["from_price"]
        point       = bet.get("point")
        period_name = bet.get("period_name", "Game")
        ev          = bet.get("ev", 0)

        label = f"{home} vs {away} | {sect} {outcome} @ {from_price:.3f} (EV {ev:.1f}%)"
        logger.info(f"{'[DRY RUN] ' if self.dry_run else ''}Placing bet: {label}")

        if self.dry_run:
            logger.info(f"  DRY RUN — would stake {stake} on: {label}")
            return {"status": "dry_run", "bet": label, "stake": stake}

        try:
            self._navigate_to_match(sport, league, home, away)
            self._select_market(sect, outcome, from_price, point, period_name)
            result = self._confirm_bet(stake, from_price)
            result["bet"] = label
            logger.info(f"  ✅ Bet placed: {result}")
            return result
        except BettorError as e:
            self._screenshot(f"error_{home[:10]}_{away[:10]}")
            logger.error(f"  ❌ Bet failed: {e}")
            return {"status": "error", "bet": label, "error": str(e)}
        except Exception as e:
            self._screenshot("error_unexpected")
            logger.error(f"  ❌ Unexpected error: {e}", exc_info=True)
            return {"status": "error", "bet": label, "error": str(e)}

    def _navigate_to_match(self, sport: str, league: str, home: str, away: str):
        """Navigate to the specific match on PinUp."""
        self.page.goto(f"{PINUP_URL}sports", wait_until="domcontentloaded", timeout=20_000)
        self.page.wait_for_load_state("networkidle", timeout=10_000)

        # Try search bar
        try:
            search = self.page.locator(
                "input[type='search'], input[placeholder*='Search'], input[placeholder*='search']"
            ).first
            search.wait_for(state="visible", timeout=5_000)
            search.fill(f"{home} {away}")
            self.page.wait_for_timeout(2000)

            result = self.page.locator(
                f"text={home}, text={away}"
            ).first
            result.click(timeout=5_000)
            self.page.wait_for_timeout(2000)
            logger.debug(f"Navigated to match via search: {home} vs {away}")
            return
        except PlaywrightTimeout:
            logger.debug("Search not found, trying sport nav...")

        # Fallback: sport category
        sport_map = {"Soccer": "football", "Basketball": "basketball"}
        sport_path = sport_map.get(sport, sport.lower())
        self.page.goto(
            f"{PINUP_URL}sports/{sport_path}",
            wait_until="domcontentloaded",
            timeout=20_000,
        )
        self.page.wait_for_timeout(2000)

        try:
            match_el = self.page.locator(
                f"text={home}"
            ).first
            match_el.click(timeout=10_000)
            self.page.wait_for_timeout(2000)
        except PlaywrightTimeout:
            raise BettorError(f"Could not find match: {home} vs {away}")

    def _select_market(
        self,
        sect: str,
        outcome: str,
        expected_price: float,
        point,
        period_name: str,
    ):
        """Find and click the correct market/outcome on the match page."""
        market_labels = {
            "Moneyline": ["1X2", "Moneyline", "Match Result", "1 X 2"],
            "Total":     ["Total", "Over/Under", "Total Goals", "O/U"],
            "TeamTotal": ["Team Total", "Player Prop", "Individual Total"],
            "Spread":    ["Handicap", "Spread", "Asian Handicap"],
        }
        labels = market_labels.get(sect, [sect])

        market_clicked = False
        for label in labels:
            try:
                self.page.locator(f"text={label}").first.click(timeout=5_000)
                self.page.wait_for_timeout(1000)
                market_clicked = True
                break
            except PlaywrightTimeout:
                continue

        if not market_clicked:
            logger.warning(f"Could not find market tab for {sect} — proceeding anyway")

        outcome_map = {
            "Away":      ["2", "Away", "No"],
            "Home":      ["1", "Home", "Yes"],
            "Over":      ["Over", "O"],
            "Under":     ["Under", "U"],
            "HomeUnder": ["1U", "Home Under"],
            "AwayOver":  ["2O", "Away Over"],
            "HomeOver":  ["1O", "Home Over"],
            "AwayUnder": ["2U", "Away Under"],
        }
        outcome_labels = outcome_map.get(outcome, [outcome])
        point_str = f" {point}" if point is not None else ""

        clicked = False
        for ol in outcome_labels:
            buttons = self.page.locator(
                f"[class*='odd'], [class*='bet'], [class*='coeff']"
            ).all()
            for btn in buttons:
                try:
                    btn_text = btn.inner_text()
                    if ol not in btn_text:
                        continue
                    prices = re.findall(r"\d+\.\d+", btn_text)
                    for p in prices:
                        if abs(float(p) - expected_price) / expected_price < 0.05:
                            btn.click()
                            clicked = True
                            logger.debug(f"  Clicked odd: {btn_text}")
                            break
                    if clicked:
                        break
                except Exception:
                    continue
            if clicked:
                break

        if not clicked:
            raise BettorError(
                f"Could not find odds button for {sect} {outcome}{point_str} @ {expected_price}"
            )

        self.page.wait_for_timeout(1000)
        logger.debug(f"  Market selected: {sect} {outcome}{point_str}")

    def _confirm_bet(self, stake: float, expected_price: float) -> dict:
        """Fill betslip, verify odds, and confirm the bet."""
        try:
            self.page.wait_for_selector(
                "[class*='betslip'], [class*='bet-slip'], [id*='betslip']",
                timeout=8_000,
            )
        except PlaywrightTimeout:
            raise BettorError("Betslip did not open after clicking odds")

        # Enter stake
        try:
            stake_input = self.page.locator(
                "input[type='number'], input[class*='stake'], input[class*='amount'], "
                "input[placeholder*='Stake'], input[placeholder*='Amount']"
            ).first
            stake_input.wait_for(state="visible", timeout=8_000)
            stake_input.fill(str(stake))
            self.page.wait_for_timeout(500)
        except PlaywrightTimeout:
            raise BettorError("Could not find stake input in betslip")

        # Verify odds
        try:
            price_els = self.page.locator(
                "[class*='betslip'] [class*='odd'], [class*='betslip'] [class*='price'], "
                "[class*='betslip'] [class*='coeff']"
            ).all()
            for el in price_els:
                prices = re.findall(r"\d+\.\d+", el.inner_text())
                if prices:
                    current = float(prices[0])
                    if current < expected_price * 0.98:
                        raise BettorError(
                            f"Odds moved unfavourably: expected {expected_price:.3f}, got {current:.3f}"
                        )
        except BettorError:
            raise
        except Exception:
            logger.debug("Could not verify odds in betslip — proceeding")

        self._screenshot("pre_confirm")

        # Click Confirm / Place Bet
        confirm_selectors = [
            "text=Confirm",
            "text=Place Bet",
            "text=Place bet",
            "[class*='confirm']",
            "[class*='place-bet']",
            "button[type='submit']",
        ]
        confirmed = False
        for sel in confirm_selectors:
            try:
                self.page.locator(sel).first.click(timeout=5_000)
                confirmed = True
                break
            except PlaywrightTimeout:
                continue

        if not confirmed:
            raise BettorError("Could not find Confirm button")

        self.page.wait_for_timeout(2000)
        self._screenshot("post_confirm")

        # Check for success message
        try:
            success = self.page.locator(
                "text=Success, text=Accepted, text=placed"
            ).first
            success.wait_for(state="visible", timeout=5_000)
            return {"status": "success", "message": success.inner_text(), "stake": stake}
        except PlaywrightTimeout:
            try:
                err = self.page.locator(
                    "[class*='error'], text=Error, text=error"
                ).first
                err.wait_for(state="visible", timeout=3_000)
                raise BettorError(f"Bookie error: {err.inner_text()}")
            except PlaywrightTimeout:
                pass

        return {"status": "unknown", "stake": stake}

"""
PinUp Africa Bettor
Selenium automation to place bets on https://pinup.africa/

⚠️  NOTE: Selectors below are best-effort based on common bookie UI patterns.
    Run with DRY_RUN=true first to validate navigation before placing real bets.
    Update selectors in config/config.yaml if PinUp updates their UI.
"""

import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchElementException,
    TimeoutException,
    ElementClickInterceptedException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

logger = logging.getLogger(__name__)

PINUP_URL = "https://pinup.africa/"
SCREENSHOT_DIR = Path("./screenshots")


class BettorError(Exception):
    pass


class PinUpBettor:
    def __init__(self, config: dict, dry_run: bool = False):
        self.config = config
        self.dry_run = dry_run
        self.driver: Optional[webdriver.Chrome] = None
        self.logged_in = False
        SCREENSHOT_DIR.mkdir(exist_ok=True)

    # ── Driver lifecycle ──────────────────────────────────────────────────────

    def start(self):
        opts = Options()
        if os.getenv("HEADLESS", "false").lower() == "true":
            opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--disable-blink-features=AutomationControlled")
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        opts.add_experimental_option("useAutomationExtension", False)
        opts.add_argument("--window-size=1440,900")
        opts.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )

        chromedriver = os.getenv("CHROMEDRIVER_PATH", "chromedriver")
        service = Service(chromedriver)
        self.driver = webdriver.Chrome(service=service, options=opts)
        self.driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        logger.info("Browser started ✓")

    def stop(self):
        if self.driver:
            self.driver.quit()
            self.driver = None
            self.logged_in = False
            logger.info("Browser closed")

    def _wait(self, seconds: float = 1.5):
        time.sleep(seconds)

    def _find(self, by, value, timeout: int = 10):
        return WebDriverWait(self.driver, timeout).until(
            EC.presence_of_element_located((by, value))
        )

    def _click(self, by, value, timeout: int = 10):
        el = WebDriverWait(self.driver, timeout).until(
            EC.element_to_be_clickable((by, value))
        )
        self.driver.execute_script("arguments[0].scrollIntoView(true);", el)
        self._wait(0.3)
        try:
            el.click()
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].click();", el)
        return el

    def _screenshot(self, label: str):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = SCREENSHOT_DIR / f"{ts}_{label}.png"
        self.driver.save_screenshot(str(path))
        logger.debug(f"Screenshot: {path}")
        return str(path)

    # ── Login ─────────────────────────────────────────────────────────────────

    def login(self):
        if self.logged_in:
            return
        email    = os.getenv("PINUP_EMAIL", self.config.get("pinup", {}).get("email", ""))
        password = os.getenv("PINUP_PASSWORD", self.config.get("pinup", {}).get("password", ""))
        if not email or not password:
            raise BettorError("PINUP_EMAIL and PINUP_PASSWORD must be set")

        logger.info("Logging in to PinUp Africa...")
        self.driver.get(PINUP_URL)
        self._wait(2)

        try:
            # Click Login button to open modal
            self._click(By.XPATH, "//*[contains(text(),'Log in') or contains(text(),'Login') or contains(text(),'Sign in')]")
            self._wait(1)
        except TimeoutException:
            logger.debug("No login button found — may already be on login page")

        # Fill email/phone
        email_field = self._find(By.XPATH, "//input[@type='email' or @name='email' or @placeholder[contains(.,'Email') or contains(.,'email')]]")
        email_field.clear()
        email_field.send_keys(email)

        # Fill password
        pass_field = self._find(By.XPATH, "//input[@type='password']")
        pass_field.clear()
        pass_field.send_keys(password)

        # Submit
        pass_field.send_keys(Keys.RETURN)
        self._wait(3)

        # Verify login
        try:
            self._find(By.XPATH, "//*[contains(@class,'balance') or contains(@class,'user') or contains(@class,'account')]", timeout=10)
            self.logged_in = True
            logger.info("Login successful ✓")
            self._screenshot("login_success")
        except TimeoutException:
            self._screenshot("login_failed")
            raise BettorError("Login failed — check credentials or captcha")

    # ── Place bet ─────────────────────────────────────────────────────────────

    def place_bet(self, bet: dict, stake: float) -> dict:
        """
        Navigate to the match on PinUp and place the bet.

        Args:
            bet:   Filtered bet dict from the API
            stake: Amount to stake (in account currency)

        Returns:
            result dict with status, bet_id, message
        """
        home      = bet["home"]
        away      = bet["away"]
        league    = bet["league"]
        sport     = bet["sport"]
        sect      = bet["sect"]
        outcome   = bet["outcome"]
        from_price = bet["from_price"]
        point     = bet.get("point")
        period_name = bet.get("period_name", "Game")
        ev        = bet.get("ev", 0)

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
            self._screenshot(f"error_unexpected")
            logger.error(f"  ❌ Unexpected error: {e}", exc_info=True)
            return {"status": "error", "bet": label, "error": str(e)}

    def _navigate_to_match(self, sport: str, league: str, home: str, away: str):
        """Navigate to the specific match on PinUp."""
        # Go to sports section
        self.driver.get(f"{PINUP_URL}sports")
        self._wait(2)

        # Try using the search bar
        try:
            search = self._find(
                By.XPATH,
                "//input[@type='search' or @placeholder[contains(.,'Search') or contains(.,'search')]]",
                timeout=5,
            )
            search.clear()
            search.send_keys(f"{home} {away}")
            self._wait(2)

            # Click first match result
            result = self._find(
                By.XPATH,
                f"//*[contains(text(),'{home}') or contains(text(),'{away}')]",
                timeout=5,
            )
            result.click()
            self._wait(2)
            logger.debug(f"  Navigated to match via search: {home} vs {away}")
            return

        except TimeoutException:
            logger.debug("Search not found, trying sport nav...")

        # Fallback: navigate via sport category
        sport_map = {"Soccer": "football", "Basketball": "basketball"}
        sport_path = sport_map.get(sport, sport.lower())
        self.driver.get(f"{PINUP_URL}sports/{sport_path}")
        self._wait(2)

        # Find and click the match
        try:
            match_el = self._find(
                By.XPATH,
                f"//*[contains(text(),'{home}')]/ancestor::*[contains(@class,'event') or contains(@class,'match')]",
                timeout=10,
            )
            match_el.click()
            self._wait(2)
        except TimeoutException:
            raise BettorError(f"Could not find match: {home} vs {away}")

    def _select_market(
        self,
        sect: str,
        outcome: str,
        expected_price: float,
        point: Optional[float],
        period_name: str,
    ):
        """Find and click the correct market/outcome on the match page."""
        # Market label mapping
        market_labels = {
            "Moneyline": ["1X2", "Moneyline", "Match Result", "1 X 2"],
            "Total":     ["Total", "Over/Under", "Total Goals", "O/U"],
            "TeamTotal": ["Team Total", "Player Prop", "Individual Total"],
            "Spread":    ["Handicap", "Spread", "Asian Handicap"],
        }
        labels = market_labels.get(sect, [sect])

        # Click the market tab
        market_clicked = False
        for label in labels:
            try:
                self._click(
                    By.XPATH,
                    f"//*[contains(text(),'{label}')]",
                    timeout=5,
                )
                self._wait(1)
                market_clicked = True
                break
            except TimeoutException:
                continue

        if not market_clicked:
            logger.warning(f"Could not find market tab for {sect} — proceeding anyway")

        # Outcome label mapping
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

        # Build search criteria including handicap/total point
        point_str = f" {point}" if point is not None else ""

        # Find the specific odds button
        clicked = False
        for ol in outcome_labels:
            try:
                # Look for odds button matching outcome + price within 5%
                xpath = (
                    f"//*[contains(@class,'odd') or contains(@class,'bet') or contains(@class,'odd-btn')]"
                    f"[.//*[contains(text(),'{ol}')] or contains(text(),'{ol}')]"
                )
                buttons = self.driver.find_elements(By.XPATH, xpath)
                for btn in buttons:
                    try:
                        btn_text = btn.text
                        # Check if price is close to expected (within 5% tolerance)
                        import re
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
            except NoSuchElementException:
                continue

        if not clicked:
            raise BettorError(
                f"Could not find odds button for {sect} {outcome}{point_str} @ {expected_price}"
            )

        self._wait(1)
        logger.debug(f"  Market selected: {sect} {outcome}{point_str}")

    def _confirm_bet(self, stake: float, expected_price: float) -> dict:
        """Fill betslip, verify odds, and confirm the bet."""
        # Wait for betslip to open
        try:
            betslip = self._find(
                By.XPATH,
                "//*[contains(@class,'betslip') or contains(@class,'bet-slip') or contains(@id,'betslip')]",
                timeout=8,
            )
        except TimeoutException:
            raise BettorError("Betslip did not open after clicking odds")

        # Enter stake amount
        try:
            stake_input = self._find(
                By.XPATH,
                "//input[@type='number' or contains(@class,'stake') or contains(@class,'amount') or contains(@placeholder,'Stake') or contains(@placeholder,'Amount')]",
                timeout=8,
            )
            stake_input.clear()
            stake_input.send_keys(str(stake))
            self._wait(0.5)
        except TimeoutException:
            raise BettorError("Could not find stake input in betslip")

        # Verify odds haven't moved unfavourably (accept up to 2% drop)
        try:
            price_els = self.driver.find_elements(
                By.XPATH,
                "//*[contains(@class,'betslip') or contains(@class,'bet-slip')]"
                "//*[contains(@class,'odd') or contains(@class,'price') or contains(@class,'coeff')]",
            )
            for el in price_els:
                import re
                prices = re.findall(r"\d+\.\d+", el.text)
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

        # Screenshot before confirming
        self._screenshot("pre_confirm")

        # Click Confirm / Place Bet button
        confirm_xpaths = [
            "//*[contains(text(),'Confirm') or contains(text(),'Place Bet') or contains(text(),'Place bet')]",
            "//*[contains(@class,'confirm') or contains(@class,'place-bet')]",
            "//button[@type='submit']",
        ]
        confirmed = False
        for xpath in confirm_xpaths:
            try:
                self._click(By.XPATH, xpath, timeout=5)
                confirmed = True
                break
            except TimeoutException:
                continue

        if not confirmed:
            raise BettorError("Could not find Confirm button")

        self._wait(2)
        self._screenshot("post_confirm")

        # Check for success message
        try:
            success = self._find(
                By.XPATH,
                "//*[contains(text(),'Success') or contains(text(),'Accepted') or contains(text(),'placed')]",
                timeout=5,
            )
            return {"status": "success", "message": success.text, "stake": stake}
        except TimeoutException:
            # Check for error
            try:
                err = self._find(
                    By.XPATH,
                    "//*[contains(@class,'error') or contains(text(),'Error') or contains(text(),'error')]",
                    timeout=3,
                )
                raise BettorError(f"Bookie error: {err.text}")
            except (TimeoutException, BettorError):
                raise

        return {"status": "unknown", "stake": stake}

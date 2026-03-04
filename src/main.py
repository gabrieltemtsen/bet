"""
Value Bet Automator — Main Orchestrator
Flow: SSE stream → filter → deduplicate → place on PinUp Africa
"""

import logging
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("main")


def load_config(path: str = "config/config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def format_bet_summary(bet: dict) -> str:
    point = f" {bet['point']}" if bet.get("point") is not None else ""
    return (
        f"[{bet['sport']}] {bet['home']} vs {bet['away']} ({bet['league']})\n"
        f"  Market: {bet['sect']} {bet['outcome']}{point} | Period: {bet.get('period_name','Game')}\n"
        f"  Price: {bet['from_price']:.3f} | NVP: {bet.get('nvp',0):.3f} | EV: {bet.get('ev',0):.1f}%"
    )


def run(config: dict):
    from src.api_client import stream_bets
    from src.filters import apply_filters, deduplicate
    from src.bettor import PinUpBettor

    api_url  = os.getenv("ODDS_DROP_URL", config["api"]["url"])
    stake    = float(os.getenv("STAKE", config.get("betting", {}).get("stake", 10)))
    dry_run  = os.getenv("DRY_RUN", str(config.get("betting", {}).get("dry_run", True))).lower() == "true"

    logger.info(f"Starting Value Bet Bot")
    logger.info(f"  API:     {api_url}")
    logger.info(f"  Stake:   {stake}")
    logger.info(f"  DRY RUN: {dry_run}")

    bettor = PinUpBettor(config, dry_run=dry_run)
    bettor.start()

    try:
        bettor.login()
        placed_ids: set = set()  # Track already-placed bets this session

        for raw_bets in stream_bets(api_url):
            logger.debug(f"Received {len(raw_bets)} raw bets")

            # Deduplicate within batch
            bets = deduplicate(raw_bets)
            logger.debug(f"After dedup: {len(bets)} bets")

            # Apply filters
            bets = apply_filters(bets)
            if not bets:
                continue

            logger.info(f"✅ {len(bets)} bet(s) passed filters")

            for bet in bets:
                # Unique key per bet selection to avoid placing same bet twice
                bet_key = (
                    bet.get("id"),
                    bet.get("sect"),
                    bet.get("outcome"),
                    bet.get("point"),
                    bet.get("period"),
                )
                if bet_key in placed_ids:
                    logger.debug(f"Already placed, skipping: {bet_key}")
                    continue

                logger.info(f"\n{format_bet_summary(bet)}")
                result = bettor.place_bet(bet, stake=stake)

                if result.get("status") in ("success", "dry_run"):
                    placed_ids.add(bet_key)
                    # Limit memory growth
                    if len(placed_ids) > 1000:
                        placed_ids = set(list(placed_ids)[-500:])

    except KeyboardInterrupt:
        logger.info("Interrupted — shutting down")
    finally:
        bettor.stop()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Value Bet Automator")
    parser.add_argument("--config", default="config/config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Simulate bets without placing")
    args = parser.parse_args()

    if args.dry_run:
        os.environ["DRY_RUN"] = "true"

    config = load_config(args.config)
    run(config)

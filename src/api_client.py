"""
Odds Drop API Client
Connects to the SSE stream and yields parsed bet objects.
"""

import json
import logging
import time
from typing import Iterator

import requests

logger = logging.getLogger(__name__)

RECONNECT_DELAY = 5  # seconds before reconnecting on disconnect


def _compute_ev(from_price: float, to_price: float) -> float:
    """
    EV % = (from_price / to_price - 1) * 100
    from_price = soft book price (where we bet)
    to_price   = sharp book's new price (true reference)
    """
    if not to_price or to_price == 0:
        return 0.0
    return (from_price / to_price - 1) * 100


def stream_bets(api_url: str, timeout: int = 30) -> Iterator[list]:
    """
    Connect to the SSE odds-drop stream and yield lists of bet dicts.
    Reconnects automatically on disconnect.

    Each yielded item is a list of raw bet dicts (one SSE data event).
    """
    while True:
        try:
            logger.info(f"Connecting to SSE stream: {api_url}")
            with requests.get(api_url, stream=True, timeout=(10, timeout)) as r:
                r.raise_for_status()
                logger.info("Connected ✓")
                buffer = ""
                for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                    buffer += chunk
                    while "\n\n" in buffer:
                        event, buffer = buffer.split("\n\n", 1)
                        for line in event.splitlines():
                            if line.startswith("data:"):
                                raw = line[5:].strip()
                                if not raw or raw == "keepalive":
                                    continue
                                try:
                                    data = json.loads(raw)
                                    if isinstance(data, dict) and data.get("type") == "connected":
                                        logger.info(f"Stream connected (id={data.get('id')})")
                                        continue
                                    if isinstance(data, list) and data:
                                        # Enrich each bet with computed EV
                                        for bet in data:
                                            bet["ev"] = _compute_ev(
                                                bet.get("from_price", 0),
                                                bet.get("to_price", 0),
                                            )
                                        yield data
                                except json.JSONDecodeError as e:
                                    logger.debug(f"JSON parse skip: {e}")

        except requests.exceptions.ConnectionError as e:
            logger.warning(f"Stream disconnected: {e} — reconnecting in {RECONNECT_DELAY}s")
            time.sleep(RECONNECT_DELAY)
        except requests.exceptions.Timeout:
            logger.warning("Stream timeout — reconnecting...")
            time.sleep(RECONNECT_DELAY)
        except Exception as e:
            logger.error(f"Stream error: {e} — reconnecting in {RECONNECT_DELAY}s")
            time.sleep(RECONNECT_DELAY)

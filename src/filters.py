"""
Bet Filter Engine
Applies sport-specific filters per your spec:

Soccer:
  MAX NVP: 3.0 | Min EV: >= 3%
  Markets:
    - Moneyline Away (no women's, no cup)
    - Team Unders    (no women's)
    - Match Overs    (no women's)
    - Match Unders   (no women's)

Basketball:
  MAX NVP: 3.0 | EV > 7%
  Market:  Total
  Outcome: Unders
  Period:  Match (0), 1st Qtr (1), 3rd Qtr (3)
  League:  Cup excluded
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Women's league detection ──────────────────────────────────────────────────
WOMEN_KEYWORDS = [
    "women", "woman", "female", "féminine", "feminine",
    "w-league", "wnba", "wsl", "nwsl", "ladies", " w ", "women's",
]

# ── Cup/tournament detection ──────────────────────────────────────────────────
CUP_KEYWORDS = [
    "cup", "trophy", "shield", "fa cup", "league cup", "copa", "coupe",
    "pokal", "supercup", "super cup", "challenge cup",
]


def _is_womens(league: str) -> bool:
    league_lower = league.lower()
    return any(kw in league_lower for kw in WOMEN_KEYWORDS)


def _is_cup(league: str) -> bool:
    league_lower = league.lower()
    return any(kw in league_lower for kw in CUP_KEYWORDS)


def _is_under_outcome(outcome: str) -> bool:
    return "under" in outcome.lower()


def _is_over_outcome(outcome: str) -> bool:
    return "over" in outcome.lower()


def _period_label(period: int) -> str:
    return {0: "Game", 1: "1st Qtr", 2: "2nd Qtr", 3: "3rd Qtr"}.get(period, f"Period {period}")


# ── Soccer filter ─────────────────────────────────────────────────────────────

def passes_soccer_filter(bet: dict) -> tuple[bool, Optional[str]]:
    """
    Returns (passes: bool, reason: str|None).
    reason is set when the bet fails a filter.
    """
    league  = bet.get("league", "")
    sect    = bet.get("sect", "")
    outcome = bet.get("outcome", "")
    nvp     = bet.get("nvp", 0.0)
    ev      = bet.get("ev", 0.0)

    # NVP cap
    if nvp > 3.0:
        return False, f"NVP {nvp:.2f} > 3.0"

    # EV floor
    if ev < 3.0:
        return False, f"EV {ev:.2f}% < 3%"

    # Market routing
    if sect == "Moneyline":
        # Away only + no women's + no cup
        if outcome != "Away":
            return False, f"Soccer Moneyline: outcome must be Away (got {outcome})"
        if _is_womens(league):
            return False, f"Soccer: women's league excluded ({league})"
        if _is_cup(league):
            return False, f"Soccer: cup competition excluded ({league})"
        return True, None

    if sect == "TeamTotal":
        # Team Unders only + no women's
        if not _is_under_outcome(outcome):
            return False, f"Soccer TeamTotal: only Unders allowed (got {outcome})"
        if _is_womens(league):
            return False, f"Soccer: women's league excluded ({league})"
        return True, None

    if sect == "Total":
        # Match Overs and Match Unders + no women's
        if not (_is_under_outcome(outcome) or _is_over_outcome(outcome)):
            return False, f"Soccer Total: only Over/Under allowed (got {outcome})"
        if _is_womens(league):
            return False, f"Soccer: women's league excluded ({league})"
        return True, None

    return False, f"Soccer: sect '{sect}' not in allowed markets"


# ── Basketball filter ─────────────────────────────────────────────────────────

BASKETBALL_ALLOWED_PERIODS = {0, 1, 3}   # Game, 1st Qtr, 3rd Qtr


def passes_basketball_filter(bet: dict) -> tuple[bool, Optional[str]]:
    """
    Returns (passes: bool, reason: str|None).
    """
    league  = bet.get("league", "")
    sect    = bet.get("sect", "")
    outcome = bet.get("outcome", "")
    period  = bet.get("period", -1)
    nvp     = bet.get("nvp", 0.0)
    ev      = bet.get("ev", 0.0)

    # NVP cap
    if nvp > 3.0:
        return False, f"NVP {nvp:.2f} > 3.0"

    # EV floor (basketball is stricter: > 7%)
    if ev <= 7.0:
        return False, f"EV {ev:.2f}% not > 7%"

    # Market: Total only
    if sect != "Total":
        return False, f"Basketball: sect must be Total (got {sect})"

    # Outcome: Unders only
    if not _is_under_outcome(outcome):
        return False, f"Basketball Total: only Unders allowed (got {outcome})"

    # Period: Game, 1st Qtr, 3rd Qtr
    if period not in BASKETBALL_ALLOWED_PERIODS:
        return False, f"Basketball: period {_period_label(period)} not allowed"

    # League: Cup excluded
    if _is_cup(league):
        return False, f"Basketball: cup competition excluded ({league})"

    return True, None


# ── Main filter dispatcher ────────────────────────────────────────────────────

def apply_filters(bets: list) -> list:
    """
    Given a raw list of bet dicts, returns only those that pass
    sport-specific filters. Adds 'filter_reason' to rejected bets
    (only in debug logs).
    """
    passed = []
    for bet in bets:
        sport = bet.get("sport", "").lower()
        if sport == "soccer":
            ok, reason = passes_soccer_filter(bet)
        elif sport == "basketball":
            ok, reason = passes_basketball_filter(bet)
        else:
            # Tennis / other sports: skip for now (coming soon)
            logger.debug(f"Skipping unsupported sport: {sport}")
            continue

        if ok:
            passed.append(bet)
        else:
            logger.debug(
                f"FILTERED OUT [{sport}] {bet.get('home')} vs {bet.get('away')} "
                f"| {bet.get('sect')} {bet.get('outcome')} | {reason}"
            )
    return passed


def deduplicate(bets: list) -> list:
    """
    Remove duplicates within a batch.
    Same event can appear multiple times with different `interval` values.
    Keep the entry with the highest `from_price` (best odds for us).
    Key = (event_id, sect, outcome, point, period)
    """
    seen: dict = {}
    for bet in bets:
        key = (
            bet.get("id"),
            bet.get("sect"),
            bet.get("outcome"),
            bet.get("point"),
            bet.get("period"),
        )
        existing = seen.get(key)
        if existing is None or bet.get("from_price", 0) > existing.get("from_price", 0):
            seen[key] = bet
    return list(seen.values())

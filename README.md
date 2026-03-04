# bet — Value Betting Automation Bot

Polls a private odds-drop API, applies sport-specific value filters, and auto-places qualifying bets on [PinUp Africa](https://pinup.africa/) via Selenium.

---

## How It Works

```
/odds-drop API  →  filters.py  →  bettor.py (Selenium)  →  PinUp Africa
```

1. **`api_client.py`** — polls `ODDS_DROP_URL` on a configurable interval
2. **`filters.py`** — applies NVP + EV thresholds and market/league rules per sport
3. **`bettor.py`** — logs into PinUp Africa via Selenium, navigates to each bet, and places the stake
4. **`main.py`** — orchestrates the poll loop; respects `DRY_RUN` flag

---

## Quickstart

### 1. Prerequisites

- Python 3.10+
- Google Chrome + matching [ChromeDriver](https://chromedriver.chromium.org/downloads)
- Access to the private odds-drop API (on the same network as `187.77.73.213`)

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure

Copy `.env.example` to `.env` and fill in your details:

```bash
cp .env.example .env
```

| Variable | Description |
|---|---|
| `PINUP_EMAIL` | Your PinUp Africa login email |
| `PINUP_PASSWORD` | Your PinUp Africa password |
| `ODDS_DROP_URL` | API endpoint (default: `http://187.77.73.213:3000/odds-drop`) |
| `STAKE` | Amount per bet in your account currency |
| `DRY_RUN` | `true` = log only, no real bets placed |
| `HEADLESS` | `true` = run Chrome in headless mode |
| `CHROMEDRIVER_PATH` | Path to your `chromedriver` binary |

### 4. Review filter config

Edit `config/config.yaml` to adjust thresholds and allowed markets:

```yaml
filters:
  soccer:
    max_nvp: 3.0    # maximum No-Vig Price
    min_ev: 3.0     # minimum Expected Value (%)
  basketball:
    max_nvp: 3.0
    min_ev: 7.0     # stricter EV for basketball
```

### 5. Run (dry run first!)

```bash
python -m src.main
```

Always start with `DRY_RUN=true` in `.env` (the default). Check the logs — bets that *would* be placed are printed. Once you're happy, set `DRY_RUN=false`.

---

## Filter Rules

### Soccer
| Rule | Value |
|---|---|
| MAX NVP | 3.0 |
| Min EV | ≥ 3% |
| Markets | Moneyline Away, Team Unders, Match Overs, Match Unders |
| Excluded | Women's leagues, Cup competitions |

### Basketball
| Rule | Value |
|---|---|
| MAX NVP | 3.0 |
| Min EV | > 7% |
| Market | Total — Unders only |
| Periods | Full Match, 1st Quarter, 3rd Quarter |
| Excluded | Cup leagues |

> **Tennis**: filters defined but not yet active. Coming soon.

---

## Project Structure

```
bet/
├── config/
│   └── config.yaml        # filter thresholds + market rules
├── src/
│   ├── api_client.py      # polls /odds-drop, returns raw bet list
│   ├── filters.py         # applies sport-specific filter logic
│   ├── bettor.py          # Selenium navigator — places bets on PinUp
│   └── main.py            # poll loop + orchestrator
├── .env.example           # copy to .env and fill in your creds
├── requirements.txt
└── README.md
```

---

## Important Notes

- **The API is private** — it only works from within the same local network as `187.77.73.213`. The bot must run on a machine with that access.
- **Always test with `DRY_RUN=true` first.** Real money is involved.
- **ChromeDriver version must match your installed Chrome version.** Download from [chromedriver.chromium.org](https://chromedriver.chromium.org/downloads).
- This bot does not generate bets — it only filters and places bets pre-computed by the upstream API.

---

## Roadmap

- [x] Soccer value filter
- [x] Basketball value filter
- [ ] Tennis filter (coming soon)
- [ ] Telegram notifications on placed bets
- [ ] Multi-bookie support

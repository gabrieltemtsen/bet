# bet — Value Betting Automation Bot

Polls a private odds-drop API, applies sport-specific value filters, and auto-places qualifying bets on [PinUp Africa](https://pinup.africa/) via **Playwright** browser automation.

---

## How It Works

```
/odds-drop API  →  filters.py  →  bettor.py (Playwright)  →  PinUp Africa
```

| Module | Role |
|---|---|
| `api_client.py` | Polls `ODDS_DROP_URL` on a configurable interval and returns raw bet candidates |
| `filters.py` | Applies NVP + EV thresholds and market/league rules per sport |
| `bettor.py` | Logs into PinUp Africa via Playwright, navigates to each match, places the stake |
| `main.py` | Orchestrates the poll loop; respects `DRY_RUN` flag |

---

## Quickstart

### 1. Prerequisites

- Python **3.10+**
- Access to the private odds-drop API (must be on the same network as `187.77.73.213`)
- No ChromeDriver needed — Playwright manages its own browser binaries

### 2. Set up a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

> `playwright install chromium` only needs to be run once. It downloads a Playwright-managed Chromium binary (~150 MB).

### 4. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your details:

| Variable | Required | Description |
|---|---|---|
| `PINUP_EMAIL` | ✅ | Your PinUp Africa login email or phone |
| `PINUP_PASSWORD` | ✅ | Your PinUp Africa password |
| `ODDS_DROP_URL` | ✅ | API endpoint (default: `http://187.77.73.213:3000/odds-drop`) |
| `STAKE` | ✅ | Amount per bet in your account currency |
| `DRY_RUN` | — | `true` = log only, no real bets placed (default: `true`) |
| `HEADLESS` | — | `true` = invisible browser, `false` = visible (default: `false`) |

> `CHROMEDRIVER_PATH` is no longer used — remove it from `.env` if present.

### 5. Review filter config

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

### 6. First run — DRY RUN (required)

```bash
python -m src.main
```

> `DRY_RUN=true` is the default. The bot will print every bet it *would* place without spending any money. Check the output looks right before going live.

---

## First-Time Login & CAPTCHA

PinUp Africa uses bot-detection. On the **very first run**, you may encounter a slider CAPTCHA:

### What to do

1. Set `HEADLESS=false` in `.env` (already the default)
2. Run the bot:
   ```bash
   python -m src.main
   ```
3. A Chrome window will open. If a **"Slide right to secure your access"** slider appears, solve it manually
4. The bot will detect the successful login, **save your session to `pinup_session.json`**, and continue
5. All future runs load the saved session — **no CAPTCHA will appear again** unless the session expires

### If you see "Access is temporarily restricted"

Your IP has been temporarily rate-limited due to too many login attempts. Wait **10–30 minutes**, then try again with `HEADLESS=false`.

---

## Going Live

Once you've verified the dry-run output and solved any first-login CAPTCHA:

1. Set `DRY_RUN=false` in `.env`
2. Run:
   ```bash
   python -m src.main
   ```

> ⚠️ **Real money will be spent.** Only do this after thoroughly testing in dry-run mode.

---

## Filter Rules

### Soccer
| Rule | Value |
|---|---|
| Max NVP | 3.0 |
| Min EV | ≥ 3% |
| Markets | Moneyline Away, Team Unders, Match Overs/Unders |
| Excluded | Women's leagues, Cup competitions |

### Basketball
| Rule | Value |
|---|---|
| Max NVP | 3.0 |
| Min EV | > 7% |
| Market | Total — Unders only |
| Periods | Full Match, 1st Quarter, 3rd Quarter |
| Excluded | Cup leagues |

> **Tennis**: filters defined, not yet active.

---

## Project Structure

```
bet/
├── config/
│   └── config.yaml        # filter thresholds + market rules
├── src/
│   ├── api_client.py      # polls /odds-drop, returns raw bet list
│   ├── filters.py         # applies sport-specific filter logic
│   ├── bettor.py          # Playwright navigator — places bets on PinUp
│   └── main.py            # poll loop + orchestrator
├── screenshots/           # auto-saved debug screenshots
├── pinup_session.json     # saved login cookies (auto-created, do not commit)
├── .env.example           # copy to .env and fill in your creds
├── requirements.txt
└── README.md
```

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---|---|---|
| `BettorError: PinUp Africa did not load in time` | Slow network / redirect delay | Retry; check your internet connection |
| `⚠️ PinUp Africa bot-detection triggered` | Too many login attempts | Wait 10–30 min, run with `HEADLESS=false`, solve slider once |
| Login loops / wrong credentials | Wrong email format | PinUp accepts email *or* phone number in the login field |
| Bot keeps re-logging in every run | `pinup_session.json` missing or expired | Delete it and do a fresh `HEADLESS=false` login to recreate it |
| `playwright install chromium` not found | Package not installed | Run `pip install playwright` first |

---

## Important Notes

- **The API is private** — the bot must run on a machine with network access to `187.77.73.213`.
- **Always test with `DRY_RUN=true` first.** Real money is involved.
- **Do not commit `pinup_session.json` or `.env`** — they contain sensitive credentials. Both are already in `.gitignore`.
- This bot does not generate bets — it only filters and places bets pre-computed by the upstream API.

---

## Roadmap

- [x] Selenium → Playwright migration (reliable login, session persistence)
- [x] Soccer value filter
- [x] Basketball value filter
- [ ] Tennis filter
- [ ] Telegram notifications on placed bets
- [ ] Multi-bookie support

## Bot Test

This change exists to trigger the x-build-in-public GitHub watcher (test).

## X Bot Trigger 2

Triggering x-build-in-public watcher after token update.

## X Bot Trigger 3

Triggering x-build-in-public watcher (state persisted).

## X Bot Trigger 4

Triggering x-build-in-public watcher after X key rotation.

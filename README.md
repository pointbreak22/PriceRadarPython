# PriceRadar

**Track marketplace prices, forecast them with machine learning and know when to buy.**
PriceRadar collects prices on a schedule, cleans the noisy readings with pandas, forecasts the
next 14 days with gradient boosting and turns it all into a plain verdict: **buy now**, **wait** or
**neutral**. Alerts go to Telegram.

![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)
![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/data-pandas-150458?logo=pandas&logoColor=white)
![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Reflex](https://img.shields.io/badge/UI-Reflex_(pure_Python)-6E56CF)

![dashboard](docs/img/dashboard_light.png)

| "Wait" signal | Dark theme | Mobile |
|---|---|---|
| ![wait](docs/img/wait_signal.png) | ![dark](docs/img/dashboard_dark.png) | ![mobile](docs/img/mobile.png) |

## Features

- **End-to-end data pipeline:** collection → storage → cleaning → features → model → decision → notification.
- **Honest forecasting.** A gradient-boosting model is backtested against a seasonal-naive baseline on every
  request and is used only when it actually wins. Prediction intervals come from the backtest errors
  (split-conformal style), so the band on the chart is as wide as the model's real uncertainty.
- **Buy/wait advisor.** Combines where today's price sits in its 90-day distribution with the forecast minimum.
  A predicted drop is trusted only if it is larger than the model's own typical error.
- **Robust cleaning.** Zero prices, x10 parsing typos, duplicates and out-of-stock readings are filtered out;
  short gaps are interpolated, long outages are not invented.
- **Telegram alerts and bot.** Rules: target price, weekly drop %, buy signal (with a cooldown). The bot answers
  `/priceradar list` and `/priceradar advice <id>` with long polling, so no public URL is needed. Everything else is
  ignored, so an existing general-purpose bot can be reused (the prefix is configurable).
- **Works offline.** A deterministic marketplace simulator (weekly cycles, promo campaigns, Black Friday,
  data glitches) produces realistic history, so the whole project runs without scraping anything.
- **Polite scraper** for real sites: CSS-selector profiles, robots.txt, rate limiting, honest User-Agent.
- **Pure-Python dashboard** built with [Reflex](https://reflex.dev), light and dark themes, mobile layout.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        D[Demo simulator]
        H[HTML scraper]
    end
    D & H --> C[Collector<br/>priceradar collect]
    C --> DB[(SQLite / Postgres<br/>raw observations)]
    DB --> P[pandas cleaning<br/>daily series]
    P --> F[Forecaster<br/>GBM vs seasonal naive<br/>+ backtest intervals]
    F --> A[Advisor<br/>buy / wait / neutral]
    A --> R[Alert rules] --> T[Telegram]
    A & F & P --> API[FastAPI]
    API --> UI[Reflex dashboard]
    API --> B[Telegram bot]
```

```
src/priceradar/
  sources/        demo simulator, HTML scraper, PriceSource interface
  cleaning.py     raw readings -> clean daily series (pandas)
  forecasting/    features, models, rolling-origin backtest, intervals
  advisor.py      buy / wait verdict
  alerts/         rules, Telegram notifier, bot
  service.py      application service (the only place that wires everything)
  api/            FastAPI routes
  cli.py          `priceradar` command (typer)
ui/               Reflex dashboard (thin client of the API)
eval/backtest.py  forecast vs reality on unseen future data
```

## Quick start

### Docker

```bash
cp .env.example .env          # optional: add a Telegram bot token
docker compose up --build
```

Open http://localhost:3000 for the dashboard and http://localhost:8000/docs for the API.
The API container seeds demo data on first start; the `collector` service fetches fresh prices every hour.
Add the Telegram bot with `docker compose --profile bot up`.

### Locally

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

priceradar demo          # 6 demo products with 180 days of history
priceradar list          # verdicts in the terminal
priceradar serve         # API on :8000

# in a second terminal
cd ui && pip install -r requirements.txt && reflex run   # dashboard on :3000
```

Other commands: `priceradar collect --every 60`, `priceradar add <url> --target 4990`, `priceradar bot`.

**Windows: `WinError 10013` on start.** Windows (Hyper-V / WSL / Docker Desktop) reserves some port ranges, and
8000 is often among them (`netsh interface ipv4 show excludedportrange protocol=tcp` lists them). Pick another port
and point the dashboard at it:

```powershell
priceradar serve --port 8050
$env:PRICERADAR_API_URL = "http://localhost:8050"; reflex run   # in the ui/ terminal
```

## How the forecast works

1. **Cleaning.** Readings are filtered (zero/negative, out of stock, duplicates), outliers further than 2.5x
   from the rolling median are dropped, then the minimum price per day forms the daily series.
2. **Features.** The target is the price relative to its 28-day mean, which makes the model scale-free and
   immune to slow trends (tree models cannot extrapolate levels). Features: relative lags (1, 2, 7 days),
   7-day mean, 14-day min/max, day of week, and days since the last promo dip.
3. **Model.** `GradientBoostingRegressor`, recursive 14-day forecast.
4. **Backtest.** Rolling-origin evaluation at several past cut-offs for both the model and a seasonal-naive
   baseline ("next week = last week"). The winner is used; its 80% error quantile per horizon step gives the band.

Results on unseen future data (`python eval/backtest.py`, 6 products × 5 cut-offs):

| Model | MAPE, 14-day horizon |
|---|---|
| Seasonal naive | 8.5% |
| **PriceRadar (auto-selected)** | **7.6%** |

Promo campaigns are partly random, so no model predicts them perfectly; that is exactly why the advisor
only says "wait" when the predicted drop exceeds the model's own error.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/products` | Tracked products with last price and 7-day change |
| POST | `/products` | Track a product `{source, external_id, target_price?}` |
| GET | `/products/{id}/history?days=180` | Clean daily price series |
| GET | `/products/{id}/forecast` | 14-day forecast with 80% interval and backtest MAE |
| GET | `/products/{id}/advice` | Verdict, reason, 90-day range, expected minimum |
| POST | `/collect` | Fetch prices now, returns fired alerts |
| GET/POST/DELETE | `/alerts` | Alert rules: `target_price`, `drop_pct`, `buy_signal` |

## Telegram

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Send any message to the bot and get your chat id (for example from [@userinfobot](https://t.me/userinfobot)).
3. Put both into `.env` as `PRICERADAR_TELEGRAM_BOT_TOKEN` and `PRICERADAR_TELEGRAM_CHAT_ID`.

Without a token, alerts are printed to the log, so everything still works locally.

Run `priceradar bot` and send `/priceradar list` or `/priceradar advice 1`. Commands live under one prefix
(`PRICERADAR_TELEGRAM_COMMAND`, default `priceradar`), and other messages are ignored. Note that Telegram delivers
updates to only one consumer per bot: if the same bot already runs elsewhere with polling or a webhook, either stop
that or use a separate bot for `priceradar bot`. Alerts (`sendMessage`) work with a shared bot either way.

## Scraping responsibly

Only scrape sites whose terms allow it, or use an official API. The HTML source checks `robots.txt`, waits between
requests and identifies itself. Site support is a small `SiteProfile` with CSS selectors in
`sources/html.py`; the included preset targets [books.toscrape.com](https://books.toscrape.com), a sandbox made for
scraping practice. To add a marketplace with a public API, implement `PriceSource.fetch()` in a new module.

## Development

```bash
pytest -q                 # 35 tests, fully offline
ruff check src tests ui eval && mypy src
python eval/backtest.py   # forecast quality vs baseline
```

## License

MIT

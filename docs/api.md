# JSON API

`portfolio-models api` serves the model portfolio archive as a **read-only JSON API**, so a separate front end
(for example a React site) can show it. Public instance: `https://portfolio.orbitcashflow.com/api`.

```bash
portfolio-models api --port 8770 --data-dir ~/.portfolio-models      # http://127.0.0.1:8770/api
docker run -d -p 127.0.0.1:8770:8770 -v pm-data:/data ghcr.io/ozanbayhan/portfolio-models api
```

How the public instance is hosted (API and website behind nginx, automatic website deploys) is described in
[`deploy/archive/`](https://github.com/ozanbayhan/portfolio-models/tree/main/deploy/archive).

It reads the model portfolios of the archive user (`PM_ARCHIVE_USER`, default the local-mode user) from the same
database as the web app and the [MCP server](ai-assistants.md); add and update them there. With no portfolios saved
it returns three examples with made-up firm names and `"example": true`.

Prices are kept in memory and refreshed every day after the Borsa Istanbul and US closes (15:45 and 21:45 UTC), and
within five minutes of any change to the archive. Responses are cached until the next refresh and warmed up in the
background.

## Conventions

- Ratios are fractions (`0.123` = 12.3 %). Missing values are `null`. Dates are `YYYY-MM-DD`.
- Series are `[["YYYY-MM-DD", value], …]` and start at 100.
- Every endpoint accepts `lang=tr|en` (labels, notes, disclaimer). `currency` is `TRY`, `USD` or `EUR`;
  `benchmark` is one of `BIST100`, `S&P 500`, `DAX`, `Gram altın`, `USD`, `EUR` or `none`.
- Errors: `{"error": "…"}` with status 400 or 404. CORS is open for `GET` (`PM_API_CORS` to restrict).

## Endpoints

| Endpoint | Returns |
|---|---|
| `GET /api/health` | Status, version, latest price date |
| `GET /api/meta` | Currencies, benchmarks, rankings (label, help), windows, analysis models, countries, disclaimer |
| `GET /api/portfolios?currency=` | One card per model portfolio: returns 1D–1Y, YTD, since inception, volatility, drawdown, Sharpe, sparkline |
| `GET /api/leaderboard?by=&window=&currency=&benchmark=` | Ranking by `return`, `risk_adjusted`, `alpha`, `hit_rate`, `consistency`, `drawdown`, `volatility`; `window` = `since_inception`, `ytd`, `1y`, `3m` |
| `GET /api/portfolios/{slug}?currency=&benchmark=` | Holdings, revision history, index and benchmark series, full scorecard |
| `GET /api/portfolios/{slug}/analysis?currency=&benchmark=&revision=` | [Optimisation analysis](model-portfolios.md#optimisation-analysis) of one revision |
| `GET /api/analysis?currency=&benchmark=` | Optimisation analysis of **all** portfolios: per portfolio the firm's rank among the models by Sharpe, closest and best model, selection/weighting split; per model how often it beat the firm and was closest |
| `GET /api/compare?slugs=a,b&currency=&benchmark=` | Index series and returns of up to 8 portfolios plus the benchmark |
| `GET /api/fear-greed?days=30` | [BIST Fear & Greed Index](https://github.com/ozanbayhan/bist-fear-greed-index): latest 0–100 value, label (`label_tr`, `label_en`), values a day/week/month/year ago, seven component scores, band scale and the last `days` calendar days as `[["YYYY-MM-DD", value], …]` (`days=0` omits it). Values are 0–100, not fractions. `503` if the source is unreachable |

The analysis, rankings and performance are a statistical summary of past prices computed by this app and are not
investment advice.

## Optimiser (on demand)

The same calculations as the web app's **📊 Model analysis** page, for any symbols. `POST` with a JSON body:

```json
{"bist_symbols": ["THYAO", "ASELS"], "symbols": ["VOO", "GLD"], "start": "2023-01-01", "end": null,
 "models": ["hrp", "min_variance"], "max_weight_pct": 40}
```

| Endpoint | Returns |
|---|---|
| `GET /api/lab/models` | All 24 models with description, guide (Markdown) and whether they support a weight cap; default selection; metrics guide |
| `POST /api/lab/optimize` | Weights of each model, efficient frontier, model and asset risk/return points, risk contributions, weight metrics, comments; normalised prices and correlation |
| `POST /api/lab/backtest` | Walk-forward backtest (`train` 63–756, `test` 5–126 trading days): summary, cumulative return and drawdown series, comment |
| `POST /api/lab/black-litterman` | Max-Sharpe weights without and with your `views` (`absolute` / `relative`, annual %) and `tau` |

At most 25 symbols. Heavy jobs run two at a time (`PM_LAB_CONCURRENCY`); others wait up to 30 s, then get `503`.
Results are cached per input for the day. A backtest of all 24 models can take one to two minutes.

## Categories, sources and selection

Every model portfolio has `source` (`institution` or `community`) and up to four `categories` (`/api/meta` lists them
with labels and counts). `/api/portfolios`, `/api/leaderboard` and `/api/analysis` accept `source=` and `category=`;
`/api/analysis` also accepts `slugs=a,b,c` to analyse a chosen set.

## Accounts and community portfolios

Signed-in users can publish their own model portfolios. Sign-in uses Google: the site obtains a Google ID token
(Google Identity Services) and posts it to the API, which verifies the signature, audience, issuer, expiry and the
verified e-mail, then sets an HttpOnly, Secure, SameSite=Lax session cookie signed with HMAC. No password or Google
access token is stored. Requests that change data must come from an allowed `Origin`.

| Endpoint | Purpose |
|---|---|
| `POST /api/auth/google` `{credential}` · `POST /api/auth/logout` | Sign in / out |
| `GET /api/me` | Current user (`display_name`, `is_admin`, limits) or `null` |
| `PUT /api/me/profile` `{display_name}` · `DELETE /api/me/account` | Change the public name · delete the account and all portfolios |
| `GET`/`POST /api/me/portfolios` · `PUT`/`DELETE /api/me/portfolios/{name}` | List, create, edit, delete own portfolios |
| `POST /api/admin/hide` `{slug, hidden}` | Admins (`PM_ADMIN_EMAILS`) hide a community portfolio |

Rules: at most 20 portfolios per user (`PM_COMMUNITY_MAX_PORTFOLIOS`) and 30 holdings each (BIST stocks, Yahoo
symbols, gram gold, cash); symbols must have prices; 30 changes per hour. **Performance starts on the day a portfolio
(or a new allocation) is saved — no back-dating.** Public portfolios appear in the archive within minutes; the owner's
e-mail is never returned by the API, only the chosen display name.

Settings: `PM_GOOGLE_CLIENT_ID` (OAuth web client; add the site as an authorised JavaScript origin),
`PM_SESSION_SECRET` (≥ 32 random characters), `PM_SITE_ORIGINS`, `PM_ADMIN_EMAILS`. Without the first two, sign-in
is off and the archive is read-only.

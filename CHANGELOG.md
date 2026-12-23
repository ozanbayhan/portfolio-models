# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.7.4] — 2026-12-23

### Added
- **TEFAS funds in the optimiser.** Upload a fund price file downloaded from TEFAS (Excel/CSV, several funds per
  file) and optimise, backtest or run Black-Litterman with funds next to BIST, US/global symbols, gold and crypto —
  on the website's Optimizer and in the Streamlit Model analysis page. New `POST /api/lab/fund-file`; the lab
  endpoints accept a `funds` field (up to 15 funds). Files are not stored.
- **One currency in the optimiser.** Lab requests take `currency` (`TRY`/`USD`/`EUR`; automatic when omitted: no
  conversion if all assets share a currency, otherwise TRY). Prices are converted with daily Yahoo FX rates before
  any statistics are computed, so TL and USD assets are no longer mixed.
- Lab responses include `meta`: the currency used, each asset's native currency, and the effective data window with
  the assets that set its start (e.g. a young fund).

### Fixed
- TEFAS Excel/CSV exports start with a "Rapor Bilgileri" block; the fund file reader now finds the real
  Tarih/Fiyat header and skips pre-launch zero prices.
- Lab error messages ("at most … funds/symbols", invalid fund history, start date) are translated (TR/EN/DE).

## [0.7.3] — 2026-11-29

### Fixed
- `uv.lock` updated to the package version; the 0.7.2 Docker image and CI could not build (`uv sync --locked`).
  0.7.3 ships the same code as 0.7.2.

## [0.7.2] — 2026-11-29

### Added
- `/api/sitemap.xml` (also served as `/sitemap.xml`): every public page and model portfolio in TR/EN/DE with
  hreflang alternates, for search engines.

### Fixed
- `/api/analysis` → `firms.beat_all_models_sharpe` now counts only portfolios that have models to compare against.
  Single-holding portfolios (e.g. one-ETF portfolios) were counted as "rank 1 of 1", which inflated the share
  (live archive: 34% → 17%). New field `firms.compared` gives the denominator.

## [0.7.1] — 2026-11-29

### Fixed
- **Benchmark default is now automatic per portfolio:** BIST100 for Turkish equity portfolios, **MSCI ACWI** (new
  benchmark, iShares ACWI) for all others. Comparing US/European portfolios with BIST100 overstated their selection
  skill (e.g. "selection beats the benchmark" fell from 100 % to 34 % with the right benchmark). `benchmark=auto` is
  the default for detail, analysis, leaderboard and the all-portfolio analysis; items report the benchmark used.

## [0.7.0] — 2026-11-29

### Added
- **Community portfolios:** sign in with Google (ID token verified server-side, HMAC-signed HttpOnly session cookie,
  Origin check) and publish your own model portfolios — public or private, up to 20 per user. Performance starts on
  the day of saving; no back-dating. Admins can hide entries; users can delete their account and data.
- **Thematic categories** (12, e.g. global equity, balanced, factor, dividend, ESG, gold & commodities, all-in-one)
  and `source`/`category`/`slugs` filters for the portfolio list, ranking and the all-portfolio analysis.

## [0.6.1] — 2026-11-26

### Fixed
- Currencies without a direct TRY rate on Yahoo Finance (e.g. CAD: `CADTRY=X` returns only the latest day) are now
  converted through USD (`CADUSD=X × USDTRY=X`); sparse direct series are filled from the cross rate.

### Changed
- The model portfolio archive has its own limit per user (`PM_MAX_MODEL_PORTFOLIOS`, default 500); other saved items
  keep the limit of 50.

## [0.6.0] — 2026-11-26

### Added
- **Black-Litterman in the optimisation analysis** (8th model): the firm's weights are reverse-optimised into implied
  returns (prior), blended with each asset's past return (views), then a max-Sharpe portfolio is built.
- **Optimiser endpoints** `/api/lab/*`: the web app's model analysis for any symbols — weights of all 24 models,
  efficient frontier, risk contributions, comments and guides, walk-forward backtest, Black-Litterman with your own
  views, prices and correlation (`portfolio_models.lab`).
- Chart data in `/api/portfolios/{slug}/analysis` (`charts`): efficient frontier, risk/return points of the firm and
  models, past/implied/Black-Litterman returns per asset, risk contributions of every portfolio, correlation matrix.

## [0.5.0] — 2026-11-26

### Added
- **JSON API** (`portfolio-models api`, Docker command `api`): read-only endpoints for the model portfolio archive —
  cards, rankings, detail, optimisation analysis of one portfolio and of **all portfolios together** (`/api/analysis`:
  the firm's rank among the models, closest and best model, and per model how often it beat the firms), and
  comparison. Prices refresh after the BIST and US closes and whenever the archive changes; responses are cached
  and warmed up. See `docs/api.md`.

## [0.4.0] — 2026-11-26

### Added
- **🏆 Ranking** of model portfolios by return, risk-adjusted return (Sharpe/Sortino), alpha vs. benchmark, hit rate,
  monthly consistency, drawdown or volatility, since inception or over a common window.
- **📐 Optimisation analysis:** the same assets are given to seven optimisation models with only the data before
  each revision date; compares weights, risk profile and performance ("same assets, different weights") and splits
  the excess return into selection and weighting.
- MCP tools `rank_model_portfolios` and `analyze_model_portfolio`.

### Changed
- Model portfolios are framed as an archive of openly published portfolios: `source_url` is required when saving
  through MCP and must be an http(s) link, notes are limited to 280 characters, and the assistant is told to skip
  portfolios behind a login or whose terms forbid reuse and never to copy report text. Clearer disclaimer on the page.

## [0.3.0] — 2026-11-26

### Added
- **🏛️ Model portfolios page:** track model portfolios published by brokers, banks and asset managers in any country
  side by side with end-of-day prices — chart and table in TRY/USD/EUR, 1D–1Y, YTD and since-inception returns,
  volatility, max drawdown, optional benchmarks. Every update is stored as a dated revision and applied on its date.
  Add them by hand or let your AI assistant keep them current through the new MCP tools (`save_model_portfolio`,
  `compare_model_portfolios`, …). See `docs/model-portfolios.md`.
- **MCP server for AI assistants:** `portfolio-models mcp` lets Claude, ChatGPT, Cursor, VS Code and other MCP clients
  read your portfolio and live valuation, add or remove positions and transactions, run optimisations and backtests,
  and fetch prices and CPI (TR/US/DE). stdio by default, `--http` for Streamable HTTP, `--read-only` to hide write
  tools; also available as the `mcp` command of the Docker image. See `docs/ai-assistants.md`.

### Changed
- The symbol fields and position help now say explicitly that US/global ETFs (VOO, QQQ, IWDA.AS) are supported as
  Yahoo symbols.

## [0.2.2] — 2026-11-25

### Added
- **US and German inflation:** the comparison can now run in USD against US CPI (FRED, BLS fallback) with S&P 500,
  or in EUR against German CPI (Deutsche Bundesbank / Destatis VPI) with DAX — alongside TRY and Turkish CPI.
  No API keys needed; OECD is the fallback for all three countries.

## [0.2.1] — 2026-11-25

### Fixed
- Docker image build (README and LICENSE are now copied into the build stage); `ghcr.io/ozanbayhan/portfolio-models:0.2.1`
  is the first published versioned image.
- Benchmark table showed "None" for missing values; now shows "—".
- Default portfolio name is translated (was always Turkish).

### Added
- Demo GIF in the README and docs.

## [0.2.0] — 2026-11-25

### Added
- **Self-hosting:** `portfolio-models serve` command (local mode without sign-in), Docker image on GHCR
  (multi-arch), Docker Compose with optional Postgres and weekly-email profiles, `.env` configuration.
- **Documentation site** with self-hosting, user guide, model guide, metrics glossary, library & CLI, FAQ.
- Efficient frontier and risk contribution charts; maximum weight per asset across all models that support it.
- "Try a sample portfolio" demo data; new visual theme.
- Model guide (history, idea, how to read, strengths, cautions) and metrics glossary in three languages.
- Rule-based commentary for weights, backtests, Black-Litterman and rebalancing.
- Türkçe / English / Deutsch interface, emails and statement import.
- Benchmark comparison against BIST100, USD/TRY, gold and CPI (TCMB EVDS or OECD), nominal and real.
- Weekly email summary (opt-in).
- Dividends, deposits, withdrawals and multi-currency cash tracking.
- Transaction history, CSV/Excel statement import/export, TEFAS fund price history.
- Portfolio tracker with positions, valuation, XIRR, TWR and rebalancing suggestions.
- Google sign-in with per-user storage (SQLite or Postgres).

### Changed
- The web UI moved into the package (`portfolio_models.web`); the root `app.py` is now a thin shim.

## [0.1.0] — 2026-11-24

### Added
- 24 portfolio models on skfolio, Riskfolio-Lib and PyPortfolioOpt behind one interface.
- Walk-forward backtests, CLI (`list`, `weights`, `backtest`), Streamlit UI, CI.

[Unreleased]: https://github.com/ozanbayhan/portfolio-models/compare/v0.7.4...HEAD
[0.7.4]: https://github.com/ozanbayhan/portfolio-models/compare/v0.7.3...v0.7.4
[0.7.3]: https://github.com/ozanbayhan/portfolio-models/compare/v0.7.2...v0.7.3
[0.7.2]: https://github.com/ozanbayhan/portfolio-models/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/ozanbayhan/portfolio-models/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/ozanbayhan/portfolio-models/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/ozanbayhan/portfolio-models/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/ozanbayhan/portfolio-models/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/ozanbayhan/portfolio-models/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/ozanbayhan/portfolio-models/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/ozanbayhan/portfolio-models/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/ozanbayhan/portfolio-models/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/ozanbayhan/portfolio-models/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ozanbayhan/portfolio-models/releases/tag/v0.2.0

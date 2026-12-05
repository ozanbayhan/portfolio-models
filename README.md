<div align="center">

# 📊 Portfolio Models

**Self-hostable portfolio optimisation & tracking — 24 models, one interface.**

Compare Markowitz, risk parity, HRP, CVaR, Black-Litterman and more on the same data, backtest them walk-forward,
track your real portfolio with transactions and dividends, and read plain-language commentary on every result.

[![Research site](https://img.shields.io/badge/research%20site-live-1c224f)](https://portfolio.orbitcashflow.com)
[![Live demo](https://img.shields.io/badge/demo-live-4F46E5?logo=streamlit&logoColor=white)](https://portfolio-models.streamlit.app)
[![GitHub stars](https://img.shields.io/github/stars/ozanbayhan/portfolio-models?style=social)](https://github.com/ozanbayhan/portfolio-models/stargazers)
[![CI](https://github.com/ozanbayhan/portfolio-models/actions/workflows/ci.yml/badge.svg)](https://github.com/ozanbayhan/portfolio-models/actions/workflows/ci.yml)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ED?logo=docker&logoColor=white)](https://github.com/ozanbayhan/portfolio-models/pkgs/container/portfolio-models)
[![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22C55E)](LICENSE)
[![Docs](https://img.shields.io/badge/docs-online-0EA5E9)](https://ozanbayhan.github.io/portfolio-models)

**English** · [Türkçe](README.tr.md) · [Deutsch](README.de.md)

[**Open the research site →**](https://portfolio.orbitcashflow.com) &nbsp;·&nbsp; [Streamlit demo](https://portfolio-models.streamlit.app) &nbsp;·&nbsp; [Documentation](https://ozanbayhan.github.io/portfolio-models) &nbsp;·&nbsp; [Self-hosting](#-self-hosting)

<img src="docs/assets/demo.gif" alt="Demo: sample portfolio, benchmarks vs inflation, 24 models, efficient frontier, commentary and backtest" width="900">

</div>

---

## Why Portfolio Models?

Most portfolio tools give you **one** optimiser and a number. Portfolio Models puts **24 established models side by
side** — built on the excellent [skfolio](https://github.com/skfolio/skfolio),
[Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib) and [PyPortfolioOpt](https://github.com/PyPortfolio/PyPortfolioOpt) —
tests them on data they have never seen, and **explains in plain language** what each result means and where it can
mislead you.

It is also a **private portfolio tracker** you can run on your own machine or server: positions, dated transactions,
dividends, deposits and withdrawals, multi-currency cash, money-weighted (XIRR) and time-weighted (TWR) returns,
and inflation-adjusted comparisons against BIST100, USD and gold.

## 🔬 A research platform, not just a tool

**[portfolio.orbitcashflow.com](https://portfolio.orbitcashflow.com)** runs this project as a free, open research site:
an archive of model portfolios that brokers, robo-advisors and asset managers publish openly (US, Germany, Spain,
Canada, Turkey…) plus portfolios shared by the community — each one measured daily and **tested against 8 optimisation
models on the same assets**: did the firm pick well, did it weight well, would a min-variance or HRP portfolio have done
better? Simple and professional modes, TRY/USD/EUR, rankings, side-by-side comparison and an interactive optimiser.

<p align="center">
  <img src="docs/assets/research-analysis.jpg" alt="Model analysis: which optimisation method beats the institutions" width="49%">
  <img src="docs/assets/research-portfolio.jpg" alt="A model portfolio tracked against MSCI ACWI with plain-language summary" width="49%">
</p>

Use the same engine for your own research — in the browser, from Python, over HTTP or through an AI assistant:

```bash
# All model portfolios vs. 8 optimisation models, in EUR, against the S&P 500
curl "https://portfolio.orbitcashflow.com/api/analysis?currency=EUR&benchmark=S%26P%20500"

# Weights of 24 models for any symbols
curl -X POST https://portfolio.orbitcashflow.com/api/lab/optimize \
  -H "Content-Type: application/json" \
  -d '{"bist_symbols": ["THYAO", "ASELS"], "symbols": ["VOO", "GLD"], "start": "2023-01-01"}'
```

```python
from portfolio_models import load_prices, to_returns, fit_weights
from portfolio_models.model_analysis import analyze   # firm vs. models, no look-ahead

returns = to_returns(load_prices(["VOO", "QQQ", "GLD", "TLT"], start="2021-01-01"))
print(fit_weights(returns, ["hrp", "risk_parity", "min_variance"]))
```

Everything is MIT-licensed and self-hostable ([`deploy/archive/`](deploy/archive/)). If it helps your work,
**a ⭐ on GitHub helps others find it** — and [citing it](CITATION.cff) helps even more.

## ✨ Features

| | |
|---|---|
| 🧮 **24 optimisation models** | Equal weight, inverse volatility, min variance, max Sharpe (classic & shrunk), max Sortino, min CVaR / CDaR / max drawdown, max diversification, distributionally robust CVaR, risk parity (variance & CVaR), HRP, HERC, NCO, Schur, stacking, plus Riskfolio-Lib & PyPortfolioOpt variants |
| 🔁 **Walk-forward backtests** | Train on a rolling window, hold, roll forward — results only from data the model could not see |
| 📈 **Efficient frontier & risk contribution** | See where every model sits relative to the Markowitz frontier and which asset really drives risk |
| 🧠 **Automatic commentary** | Rule-based, data-driven explanations: concentration, effective number of assets, risk sources, consensus between models, overfitting warnings |
| 📚 **Model guide** | History (who, when, paper), core idea, how to read the results, strengths and cautions for every model, plus a metrics glossary |
| 🎯 **Black-Litterman with your views** | Enter absolute or relative views and see exactly how they move the weights |
| 🔒 **Weight limits** | Cap any single asset (e.g. max 25%) across all models that support constraints |
| 💼 **Portfolio tracker** | BIST stocks & ETFs, US/global stocks & ETFs, TEFAS funds, gold, crypto, cash — positions, dated buy/sell, dividends, deposits/withdrawals, average cost, realised & open P/L |
| 📥 **Broker statement import** | CSV/Excel import that recognises Turkish, English and German column names and values; duplicate-safe |
| 🏦 **TEFAS funds** | Upload price history from TEFAS exports or type it in; funds join charts and rebalancing |
| ⚖️ **Rebalancing suggestions** | Exact buy/sell quantities to reach any model's target, whole shares for BIST, never overdrawing cash |
| 📊 **Benchmarks & inflation** | Compare in TRY, USD or EUR against BIST100, S&P 500, DAX, gold and Turkish, US or German CPI (TCMB EVDS, FRED/BLS, Bundesbank — OECD as fallback) — nominal and real returns |
| 🌡️ **BIST Fear & Greed Index** | Daily 0–100 sentiment gauge for Borsa Istanbul from seven market indicators ([bist-fear-greed-index](https://github.com/ozanbayhan/bist-fear-greed-index)) — CLI, JSON API and MCP tool |
| 📧 **Weekly email summary** | Opt-in Monday digest of value, weekly change and stale fund prices |
| 🌐 **Three languages** | Türkçe, English, Deutsch — UI, commentary, model guide and emails |
| 👥 **Multi-user or single-user** | Google sign-in with per-user isolation, or zero-config local mode |
| 🏛️ **Model portfolios** | Track brokers' and banks' published model portfolios from any country side by side, with dated revisions, daily performance, rankings (Sharpe, alpha, hit rate, consistency) and an optimisation analysis against 8 models incl. Black-Litterman — public archive at [portfolio.orbitcashflow.com](https://portfolio.orbitcashflow.com) |
| 🤖 **AI assistant (MCP)** | Connect Claude, ChatGPT or Cursor: ask about your portfolio, add trades, run optimisations in plain language |
| 🐳 **Self-hosting** | One-line `uvx`, Docker image, Docker Compose with Postgres and email scheduler |

## 🚀 Quick start

### 1. Try it online
Open the **[live demo](https://portfolio-models.streamlit.app)** — no sign-up needed. Click **🎯 Try a sample portfolio** on
the *My portfolio* page to see every feature with example data.

### 2. Run it on your computer (one line)
Requires [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uvx --from git+https://github.com/ozanbayhan/portfolio-models portfolio-models serve
```

Opens on <http://localhost:8501>. Runs in **local mode**: no sign-in, a single user, data stored in `~/.portfolio-models`.

### 3. Run it with Docker

```bash
docker run -d --name portfolio-models -p 8501:8501 -v pm-data:/data ghcr.io/ozanbayhan/portfolio-models:latest
```

## 🐳 Self-hosting

```bash
git clone https://github.com/ozanbayhan/portfolio-models && cd portfolio-models
cp .env.example .env            # optional: every setting has a sensible default
docker compose up -d            # single user, SQLite in a volume
```

| Goal | Command / setting |
|---|---|
| Single user, zero config | `docker compose up -d` |
| Many users with Google sign-in | set `PM_PUBLIC_URL`, `PM_OAUTH_CLIENT_ID`, `PM_OAUTH_CLIENT_SECRET`, `PM_COOKIE_SECRET` |
| Postgres instead of SQLite | `docker compose --profile postgres up -d` and set `PM_DATABASE_URL` |
| Weekly email summaries | `docker compose --profile email up -d` and set `SMTP_*` |
| Up-to-date Turkish CPI | `PM_EVDS_API_KEY` (free key from TCMB EVDS) |

👉 Full guide — reverse proxy (Caddy/Nginx), Google OAuth step by step, Supabase, backups, upgrades:
**[docs/self-hosting.md](docs/self-hosting.md)**

## 📸 Screenshots

| Model analysis | Portfolio tracker |
|---|---|
| <img src="docs/assets/analysis.jpg" alt="Model analysis"> | <img src="docs/assets/portfolio.jpg" alt="Portfolio tracker"> |
| **Holdings, allocation & value over time** | **Benchmarks & inflation** |
| <img src="docs/assets/holdings.jpg" alt="Holdings"> | <img src="docs/assets/comparison.jpg" alt="Comparison"> |
| **Efficient frontier, risk contribution & commentary** | |
| <img src="docs/assets/frontier.jpg" alt="Efficient frontier"> | |

## 🧮 Models

| Model | Idea | Origin |
|---|---|---|
| `equal_weighted` | 1/N — the benchmark every model must beat | DeMiguel, Garlappi & Uppal (2009) |
| `inverse_volatility` | Weight ∝ 1/volatility | Practitioner rule |
| `min_variance` | Lowest total volatility | Markowitz (1952) |
| `max_sharpe` · `max_sharpe_shrunk` | Highest return per unit of risk | Tobin (1958), Sharpe (1966), Ledoit & Wolf (2004) |
| `max_sortino` | Highest return per unit of downside risk | Sortino & van der Meer (1991) |
| `min_cvar` | Smallest average loss on the worst 5% of days | Rockafellar & Uryasev (2000) |
| `min_cdar` · `min_max_drawdown` | Smallest drawdowns | Chekhlov, Uryasev & Zabarankin (2003) |
| `max_diversification` | Highest diversification ratio | Choueifaty & Coignard (2008) |
| `dro_cvar` | CVaR robust to distribution shifts (Wasserstein) | Esfahani & Kuhn (2018) |
| `risk_parity` · `risk_parity_cvar` | Equal risk contribution | Qian (2005), Maillard, Roncalli & Teïletche (2010) |
| `hrp` · `hrp_cdar` | Hierarchical risk parity | López de Prado (2016) |
| `herc` | Hierarchical equal risk contribution | Raffinot (2017) |
| `nco` | Nested clustered optimisation | López de Prado (2019) |
| `schur` | Schur complementary allocation | Cotton (2024) |
| `stacking` | Ensemble of several models | Wolpert (1992) |
| `riskfolio_*` · `pypfopt_*` | The same ideas from Riskfolio-Lib and PyPortfolioOpt, for cross-checking | — |

Every model has a full entry in the in-app **📚 Models & guide** tab and in the [model guide](docs/models.md).

## 🤖 Connect your AI assistant (MCP)

Ask Claude, ChatGPT, Cursor or any MCP client about your portfolio in plain language — *"what's my portfolio worth
today?"*, *"add 20 VOO at $610"*, *"compare HRP and min-variance for THYAO, ASELS, VOO since 2021"*. The built-in MCP
server uses the same database as the web app and runs on your machine.

```bash
claude mcp add portfolio-models -- uvx --from git+https://github.com/ozanbayhan/portfolio-models portfolio-models mcp
```

Tools: portfolio valuation, add/remove positions and transactions, optimisation, backtests, prices and CPI for
TR/US/DE. Setup for Claude Desktop, Cursor, VS Code, Docker and HTTP: **[AI assistants guide](https://ozanbayhan.github.io/portfolio-models/ai-assistants/)**.

## 🧑‍💻 Use it as a Python library or CLI

```bash
uv add git+https://github.com/ozanbayhan/portfolio-models
portfolio-models list                                    # all models
portfolio-models weights  --bist THYAO ASELS --tickers GC=F AAPL
portfolio-models backtest --bist THYAO ASELS --tickers GC=F --start 2020-01-01
```

```python
from portfolio_models import bist, load_prices, to_returns, fit_weights, backtest, summarize

returns = to_returns(load_prices(bist("THYAO", "ASELS") + ["GC=F", "AAPL"], start="2020-01-01"))
print(fit_weights(returns, ["hrp", "risk_parity", "max_sharpe"], max_weight=0.4))
print(summarize(backtest(returns, ["equal_weighted", "hrp", "risk_parity"])))
```

## 🏗️ Architecture

```
src/portfolio_models/
├── models.py, adapters.py        24 models behind one scikit-learn-style interface
├── backtest.py, charts.py        walk-forward backtests, efficient frontier, risk contribution
├── holdings.py                   positions, transactions, cash, valuation, rebalancing, XIRR
├── benchmarks.py                 TWR, benchmarks in TRY/USD/EUR, CPI for TR/US/DE
├── insights.py, model_guide.py   commentary and model guide
├── i18n.py, locales.py           Türkçe / English / Deutsch
├── store.py, report.py           per-user storage (SQLite/Postgres), weekly email
└── web/                          Streamlit UI (app.py, holdings_page.py, ui.py)
```

Data stays where you run it. Prices come from Yahoo Finance; inflation from TCMB EVDS, FRED/BLS, Deutsche Bundesbank or OECD.

## 🗺️ Roadmap

See [ROADMAP.md](ROADMAP.md). Highlights: per-asset min/max and sector constraints, transaction costs in backtests,
PDF reports, price alerts, broker-specific import presets, more languages. Ideas welcome in
[Discussions](https://github.com/ozanbayhan/portfolio-models/discussions).

## 🤝 Contributing

Contributions of all sizes are welcome — models, translations, broker import formats, docs. Start with
[CONTRIBUTING.md](CONTRIBUTING.md) and look for issues labelled
[`good first issue`](https://github.com/ozanbayhan/portfolio-models/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

If this project is useful to you, **please give it a ⭐** — it helps others find it.

## ⚠️ Disclaimer

For education and research only. **Not investment advice.** Past performance does not guarantee future results.

## License

[MIT](LICENSE) © Ozan Bayhan. Built on [skfolio](https://github.com/skfolio/skfolio),
[Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib), [PyPortfolioOpt](https://github.com/PyPortfolio/PyPortfolioOpt)
and [Streamlit](https://streamlit.io).

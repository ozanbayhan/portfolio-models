"""Model analizi laboratuvarı: web arayüzündeki "📊 Model analizi" sayfasının hesapları, arayüzden bağımsız.

Streamlit sayfası ve JSON API (``/api/lab/*``) aynı fonksiyonları kullanır:

- :func:`optimize` — seçilen modellerin ağırlıkları, etkin sınır, risk katkıları, ağırlık ölçütleri ve yorumlar
- :func:`run_backtest` — walk-forward backtest özeti, kümülatif getiri ve düşüş serileri
- :func:`black_litterman` — kullanıcının görüşleriyle Black-Litterman ve görüşsüz maks. Sharpe karşılaştırması
- :func:`data_view` — normalize fiyatlar ve korelasyon

Tüm oranlar 0–1 kesir; seriler ``[["YYYY-MM-DD", değer], …]``.
"""

from __future__ import annotations

import math
import re
import warnings

import numpy as np
import pandas as pd

from . import charts, insights, model_guide
from .backtest import backtest, fit_weights, summarize
from .data import bist, load_prices, to_returns
from .holdings import _fx_series, fx_ticker, native_currency
from .i18n import t as T
from .models import MODELS, supports_max_weight

TRADING_DAYS = 252
DEFAULT_MODELS = ["equal_weighted", "inverse_volatility", "min_variance", "max_sharpe", "risk_parity", "hrp", "min_cvar"]
MAX_SYMBOLS = 25
MAX_FUNDS = 15
MAX_FUND_POINTS = 6000
FUND_SUFFIX = ".TEFAS"
SUMMARY_KEYS = {"Yıllık getiri": "annual_return", "Yıllık volatilite": "annual_volatility", "Sharpe": "sharpe",
                "Sortino": "sortino", "Maks. düşüş": "max_drawdown", "CVaR %95": "cvar95"}


def _f(v):
    v = float(v)
    return v if math.isfinite(v) else None


def _points(s: pd.Series, every: int = 1) -> list[list]:
    s = s.dropna()
    if every > 1 and len(s) > every:
        s = pd.concat([s.iloc[::every], s.iloc[-1:]])
        s = s[~s.index.duplicated(keep="last")]
    return [[pd.Timestamp(d).strftime("%Y-%m-%d"), round(float(v), 4)] for d, v in s.items()]


def label(ticker: str) -> str:
    """Ekranda: BIST hisselerinde .IS eki olmadan; TEFAS fonlarında "TTE (TEFAS)"."""
    if ticker.endswith(FUND_SUFFIX):
        return f"{ticker[:-len(FUND_SUFFIX)]} (TEFAS)"
    return ticker[:-3] if ticker.endswith(".IS") else ticker


# --- Veri ------------------------------------------------------------------------------------------------


def tickers_from(symbols: list[str] | None, bist_symbols: list[str] | None, extra: int = 0) -> list[str]:
    """Yahoo sembolleri; `extra` aynı hesaba katılacak TEFAS fonu sayısı (en az 2, en çok MAX_SYMBOLS varlık)."""
    out = list(dict.fromkeys(bist(*[s.strip() for s in bist_symbols or [] if s.strip()])
                             + [s.strip() for s in symbols or [] if s.strip()]))
    if len(out) + extra < 2:
        raise ValueError(T("En az 2 sembol girin."))
    if len(out) + extra > MAX_SYMBOLS:
        raise ValueError(T("En fazla {n} sembol girin.", n=MAX_SYMBOLS))
    return out


def funds_frame(funds: dict | None) -> pd.DataFrame:
    """Kullanıcının yüklediği TEFAS fiyatları {"TTE": {"2025-01-02": 1.23, …}} → fiyat tablosu.

    Sütun adları "TTE.TEFAS": aynı kodlu bir Yahoo sembolüyle (ör. TotalEnergies TTE) karışmasın.
    """
    if not funds:
        return pd.DataFrame()
    if not isinstance(funds, dict) or len(funds) > MAX_FUNDS:
        raise ValueError(T("En fazla {n} fon girin.", n=MAX_FUNDS))
    cols = {}
    for code, hist in funds.items():
        code = str(code).strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{2,8}", code) or not isinstance(hist, dict) or len(hist) > MAX_FUND_POINTS:
            raise ValueError(T("Geçersiz fon fiyat geçmişi: {code}", code=repr(code)))
        try:
            s = pd.Series({pd.Timestamp(str(d)[:10]): float(v) for d, v in hist.items()}).sort_index()
        except (TypeError, ValueError):
            raise ValueError(T("Geçersiz fon fiyat geçmişi: {code}", code=repr(code))) from None
        s = s[~s.index.duplicated(keep="last")]
        s = s[np.isfinite(s) & (s > 0)]
        if len(s) < 30:
            raise ValueError(T("{code}: en az 30 günlük fiyat gerekli.", code=code))
        cols[code + FUND_SUFFIX] = s
    return pd.DataFrame(cols).sort_index()


def merge_funds(prices: pd.DataFrame, fund_prices: pd.DataFrame) -> pd.DataFrame:
    """İndirilen fiyatlarla fon fiyatlarını birleştirir; tatil farklarını bir önceki fiyatla doldurur."""
    if fund_prices.empty:
        return prices
    if prices.empty:
        return fund_prices.ffill().dropna()
    idx = prices.index.tz_localize(None) if getattr(prices.index, "tz", None) is not None else prices.index
    prices = prices.set_axis(pd.DatetimeIndex(idx).normalize())
    return prices.join(fund_prices, how="outer").sort_index().ffill().dropna()


def load(symbols, bist_symbols, start: str, end: str | None = None,
         funds: dict | None = None, *, currency: str | None = None
         ) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """(fiyatlar, günlük getiriler, bulunamayan semboller); eski çağrılarla uyumlu."""
    prices, returns, missing, _ = load_with_meta(symbols, bist_symbols, start, end, funds, currency=currency)
    return prices, returns, missing


def load_with_meta(symbols, bist_symbols, start: str, end: str | None = None,
                   funds: dict | None = None, *, currency: str | None = None
                   ) -> tuple[pd.DataFrame, pd.DataFrame, list[str], dict]:
    """Tek para biriminde fiyatlar ve ortak veri penceresinin kaynağı."""
    if currency is not None and currency not in ("TRY", "USD", "EUR"):
        raise ValueError(T("Para birimi TRY, USD veya EUR olmalıdır."))
    fund_px = funds_frame(funds)
    tickers = tickers_from(symbols, bist_symbols, extra=fund_px.shape[1])
    if pd.Timestamp(start) < pd.Timestamp("2000-01-01"):
        raise ValueError(T("Başlangıç tarihi 2000-01-01 veya sonrası olmalıdır."))

    def dated(frame):
        frame = frame.copy()
        frame.index = pd.DatetimeIndex(frame.index).tz_localize(None).normalize()
        frame = frame.sort_index().loc[pd.Timestamp(start):end]
        return frame

    raw = dated(load_prices(tickers, start=start, end=end, clean=False)) if tickers else pd.DataFrame()
    raw = raw.dropna(axis=1, how="all")
    missing = sorted(set(tickers) - set(raw.columns))
    # Ortak pencereye kırpmadan önce her varlığın ilk geçerli gününü sakla.
    series = {a: raw[a].dropna() for a in raw}
    series.update({a: s.dropna() for a, s in dated(fund_px).items()})
    currencies = {a: native_currency(a) for a in series}
    native = set(currencies.values())
    target = currency or (next(iter(native)) if len(native) == 1 else "TRY")
    if any(c != target for c in native):
        needed = {fx_ticker("GBP" if c == "GBp" else c) for c in native | {target} if c != "TRY"}
        # Kur serisi birkaç gün önceden başlar: başlangıç günü kur piyasasında tatilse önceki kur kullanılır.
        fx_start = f"{pd.Timestamp(start) - pd.Timedelta(days=10):%Y-%m-%d}"
        fx = load_prices(sorted(needed), start=fx_start, end=end, clean=False) if needed else pd.DataFrame()
        if not fx.empty:
            fx.index = pd.DatetimeIndex(fx.index).tz_localize(None).normalize()
            fx = fx.sort_index()

        def rate(cur, index):
            col = fx_ticker("GBP" if cur == "GBp" else cur)
            if cur == "TRY":
                return pd.Series(1.0, index=index)
            if col not in fx or fx[col].dropna().empty:
                raise ValueError(T("{currency}/TRY kuru bulunamadı.", currency=cur))
            s = _fx_series(fx, cur).where(lambda x: np.isfinite(x) & (x > 0))
            aligned = s.reindex(s.index.union(index)).sort_index().ffill().reindex(index)
            if aligned.isna().any():
                raise ValueError(T("{currency}/TRY kuru bulunamadı.", currency=cur))
            return aligned

        series = {a: s * rate(currencies[a], s.index) / rate(target, s.index) for a, s in series.items()}
    first = {a: s.first_valid_index() for a, s in series.items()}
    prices = pd.DataFrame(series).sort_index().ffill().dropna()
    if prices.shape[1] < 2 or len(prices) < 30:
        raise ValueError(T("Bu ayarlar için veri kısa; başlangıç tarihini geriye alın veya eğitim penceresini küçültün."))
    effective = prices.index[0]
    limited = ([label(a) for a, d in first.items() if d == effective]
               if (effective - pd.Timestamp(start)).days > 7 else [])
    meta = {"currency": target, "asset_currencies": {label(a): c for a, c in currencies.items()},
            "window": {"start": effective.strftime("%Y-%m-%d"), "end": prices.index[-1].strftime("%Y-%m-%d"),
                       "requested_start": pd.Timestamp(start).strftime("%Y-%m-%d"), "limited_by": limited}}
    return prices, to_returns(prices), missing, meta


def read_fund_file(data: bytes, filename: str, code: str | None = None) -> dict:
    """TEFAS'tan indirilen Excel/CSV → {"funds": {kod: {tarih: fiyat}}, "summary": […], "warnings": […]}."""
    import io
    import zipfile

    from .fund_prices import merge_history, parse_fund_file

    if filename.lower().endswith((".xlsx", ".xlsm")):
        try:  # sıkıştırma bombasına karşı: açılmış boyut sınırı
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > 40_000_000:
                    raise ValueError("File too large.")
        except zipfile.BadZipFile:
            raise ValueError(T("Dosya okunamadı.")) from None
    if code is not None and not re.fullmatch(r"[A-Z0-9]{2,8}", code.strip().upper()):
        raise ValueError(f"Invalid fund code: {code!r}")
    df, warns = parse_fund_file(data, filename, default_code=code.strip().upper() if code else None)
    funds = merge_history({}, df)
    if not funds:
        raise ValueError(T("Dosyada fiyat bulunamadı."))
    if len(funds) > MAX_FUNDS:
        raise ValueError(T("Bir dosyada en fazla {n} fon olabilir.", n=MAX_FUNDS))
    funds = {code: dict(sorted(h.items())[-MAX_FUND_POINTS:]) for code, h in funds.items()}
    summary = [{"code": code, "first": min(h), "last": max(h), "points": len(h)} for code, h in sorted(funds.items())]
    return {"funds": funds, "summary": summary, "warnings": warns}


def check_models(models: list[str] | None) -> list[str]:
    models = list(dict.fromkeys(models or DEFAULT_MODELS))
    unknown = [m for m in models if m not in MODELS]
    if unknown:
        raise ValueError(f"Unknown models: {', '.join(unknown)}")
    return models


def model_list() -> list[dict]:
    return [{"key": k, "label": T(desc), "supports_max_weight": supports_max_weight(k),
             "default": k in DEFAULT_MODELS, "guide": model_guide.markdown(k)} for k, (_, desc) in MODELS.items()]


# --- Ağırlıklar ---------------------------------------------------------------------------------------------


def optimize(returns: pd.DataFrame, models: list[str], max_weight: float | None = None) -> dict:
    errors: dict[str, str] = {}
    weights = fit_weights(returns, models, on_error=lambda n, e: errors.__setitem__(n, str(e)), max_weight=max_weight)
    out: dict = {"errors": errors, "models": [], "weights": [], "frontier": [], "points": [], "assets": [],
                 "risk_contributions": [], "comments": {"overview": [], "models": {}}}
    if weights.empty:
        return out
    mu, cov = returns.mean() * TRADING_DAYS, returns.cov() * TRADING_DAYS
    baseline = insights.weight_metrics(pd.Series(1 / returns.shape[1], index=returns.columns), returns)
    for m in weights.columns:
        wm = insights.weight_metrics(weights[m], returns)
        out["models"].append({"key": m, "label": T(MODELS[m][1]), "annual_return": _f(wm.ann_ret),
                              "annual_volatility": _f(wm.ann_vol), "sharpe": _f(wm.sharpe),
                              "effective_assets": _f(wm.eff_n), "diversification_ratio": _f(wm.div_ratio),
                              "top_asset": label(wm.top), "top_weight": _f(wm.top_w),
                              "top_risk_asset": label(wm.top_risk), "top_risk_share": _f(wm.top_risk_share),
                              "max_weight_applied": max_weight is not None and supports_max_weight(m)})
        out["comments"]["models"][m] = insights.model_comment(m, weights[m], returns, baseline)
    out["weights"] = [{"asset": a, "label": label(a), **{m: _f(weights.loc[a, m]) for m in weights.columns}}
                      for a in weights.index]
    try:
        ef = charts.efficient_frontier(returns, max_weight=max_weight)
        out["frontier"] = [[_f(v), _f(r)] for v, r in zip(ef["vol"], ef["ret"])]
    except Exception as exc:  # noqa: BLE001
        errors["efficient_frontier"] = str(exc)
    for m in weights.columns:
        vol, ret = charts.portfolio_point(weights[m], returns)
        out["points"].append({"key": m, "label": T(MODELS[m][1]), "vol": _f(vol), "ret": _f(ret)})
    out["assets"] = [{"asset": a, "label": label(a), "vol": _f(math.sqrt(cov.loc[a, a])), "ret": _f(mu[a])}
                     for a in returns.columns]
    rc = charts.risk_contributions(weights, returns)
    out["risk_contributions"] = [{"asset": a, "label": label(a), **{m: _f(rc.loc[a, m]) for m in rc.columns}}
                                 for a in rc.index]
    out["comments"]["overview"] = insights.consensus(weights) + insights.asset_facts(returns)
    return out


# --- Backtest -------------------------------------------------------------------------------------------------


def run_backtest(returns: pd.DataFrame, models: list[str], train: int = 252, test: int = 21,
                 max_weight: float | None = None) -> dict:
    if not 63 <= train <= 756 or not 5 <= test <= 126:
        raise ValueError("train must be 63–756 and test 5–126 trading days.")
    if len(returns) <= train + test:
        raise ValueError(T("Bu ayarlar için veri kısa; başlangıç tarihini geriye alın veya eğitim penceresini küçültün."))
    errors: dict[str, str] = {}
    pop = backtest(returns, models, train_size=train, test_size=test,
                   on_error=lambda n, e: errors.__setitem__(n, str(e)), max_weight=max_weight)
    out: dict = {"errors": errors, "train": train, "test": test, "summary": [], "cumulative": [], "drawdowns": [],
                 "comments": []}
    if not len(pop):
        return out
    table = summarize(pop)
    for name, r in table.iterrows():
        out["summary"].append({"key": name, "label": T(MODELS[name][1]) if name in MODELS else name}
                              | {v: _f(r[k]) if k in r and pd.notna(r[k]) else None for k, v in SUMMARY_KEYS.items()})
    every = max(1, len(returns) // 400)
    for p in pop:
        rets = p.returns_df
        idx = (1 + rets).cumprod() * 100
        dd = idx / idx.cummax() - 1
        out["cumulative"].append({"key": p.name, "points": _points(idx, every)})
        out["drawdowns"].append({"key": p.name, "points": _points(dd, every)})
    out["comments"] = insights.backtest_comment(table.rename(columns=T))
    out["period"] = [pd.Timestamp(pop[0].observations[0]).strftime("%Y-%m-%d"),
                     pd.Timestamp(pop[0].observations[-1]).strftime("%Y-%m-%d")]
    return out


# --- Black-Litterman (kullanıcı görüşleriyle) ---------------------------------------------------------------------


def views_to_skfolio(views: list[dict], assets: list[str]) -> list[str]:
    """[{type: absolute|relative, asset, asset2?, annual_return_pct}] → skfolio görüş ifadeleri (günlük getiri)."""
    out = []
    by_label = {label(a): a for a in assets} | {a: a for a in assets}
    for v in views or []:
        a1 = by_label.get(str(v.get("asset", "")).strip().upper()) or by_label.get(str(v.get("asset", "")).strip())
        if a1 is None:
            raise ValueError(f"Unknown asset in view: {v.get('asset')!r}")
        daily = float(v["annual_return_pct"]) / 100 / TRADING_DAYS
        if v.get("type", "absolute") == "relative":
            a2 = by_label.get(str(v.get("asset2", "")).strip().upper()) or by_label.get(str(v.get("asset2", "")).strip())
            if a2 is None or a2 == a1:
                raise ValueError("A relative view needs a second, different asset.")
            out.append(f"{a1} - {a2} == {daily:.8f}")
        else:
            out.append(f"{a1} == {daily:.8f}")
    if not out:
        raise ValueError("Give at least one view.")
    return out


def black_litterman(returns: pd.DataFrame, views: list[dict], tau: float = 0.05) -> dict:
    from skfolio import RiskMeasure
    from skfolio.optimization import MeanRisk, ObjectiveFunction
    from skfolio.prior import BlackLitterman

    if not 0.001 <= tau <= 1:
        raise ValueError("tau must be between 0.001 and 1.")
    sk_views = views_to_skfolio(views, list(returns.columns))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        base = MeanRisk(objective_function=ObjectiveFunction.MAXIMIZE_RATIO, risk_measure=RiskMeasure.VARIANCE)
        bl = MeanRisk(objective_function=ObjectiveFunction.MAXIMIZE_RATIO, risk_measure=RiskMeasure.VARIANCE,
                      prior_estimator=BlackLitterman(views=sk_views, tau=tau))
        base.fit(returns)
        bl.fit(returns)
    assets = list(returns.columns)
    b, w = pd.Series(base.weights_, index=assets), pd.Series(bl.weights_, index=assets)
    return {"views": sk_views, "tau": tau,
            "weights": [{"asset": a, "label": label(a), "base": _f(b[a]), "black_litterman": _f(w[a])} for a in assets],
            "comments": insights.black_litterman_comment(b, w, sk_views),
            "guide": model_guide.markdown("black_litterman")}


# --- Veri görünümü ---------------------------------------------------------------------------------------------------


def data_view(prices: pd.DataFrame, returns: pd.DataFrame) -> dict:
    every = max(1, len(prices) // 400)
    norm = prices / prices.bfill().iloc[0] * 100
    corr = returns.corr()
    return {"prices": [{"asset": a, "label": label(a), "points": _points(norm[a], every)} for a in prices.columns],
            "correlation": {"assets": [label(a) for a in corr.index],
                            "matrix": [[round(float(v), 4) for v in row] for row in corr.values]},
            "period": [prices.index[0].strftime("%Y-%m-%d"), prices.index[-1].strftime("%Y-%m-%d")],
            "days": int(len(prices)), "asset_count": int(prices.shape[1])}

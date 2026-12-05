"""BIST Korku & Açgözlülük Endeksi (BIST Fear & Greed Index) veri kaynağı.

Endeks ayrı bir projede hesaplanır ve her iş günü GitHub'da yayımlanır:
https://github.com/ozanbayhan/bist-fear-greed-index

Burada yalnızca yayımlanan `latest.json` ve `history.csv` okunur; hesaplama yapılmaz, API anahtarı gerekmez.
Kaynak adresi `PM_FGI_URL` ile değiştirilebilir (kendi kopyanızı barındırıyorsanız). Yanıtlar bellekte
`CACHE_SECONDS` boyunca tutulur.

Değerler 0–100 arasıdır: 0 aşırı korku, 100 aşırı açgözlülük.
"""

from __future__ import annotations

import io
import json
import os
import threading
import time
import urllib.request
from typing import Any

import pandas as pd

DEFAULT_URL = "https://raw.githubusercontent.com/ozanbayhan/bist-fear-greed-index/main/data"
PROJECT_URL = "https://github.com/ozanbayhan/bist-fear-greed-index"
CACHE_SECONDS = 3600
TIMEOUT = 15
MAX_DAYS = 3650

COMPONENTS = ("momentum", "strength", "breadth", "volatility", "safe_haven", "currency", "bank_appetite")
COMPONENT_TEXT = {  # anahtar -> (Türkçe, İngilizce)
    "momentum": ("Piyasa momentumu", "Market momentum"),
    "strength": ("Hisse gücü (52 hafta zirve/dip)", "Stock strength (52-week highs/lows)"),
    "breadth": ("Piyasa genişliği", "Market breadth"),
    "volatility": ("Volatilite", "Volatility"),
    "safe_haven": ("Güvenli liman (altın)", "Safe haven (gold)"),
    "currency": ("Kur baskısı (USD/TRY)", "Currency stress (USD/TRY)"),
    "bank_appetite": ("Banka iştahı", "Bank appetite"),
}
BANDS = (  # (üst sınır dahil, anahtar, Türkçe, İngilizce) — kaynak projeyle aynı
    (24, "extreme_fear", "Aşırı Korku", "Extreme Fear"),
    (44, "fear", "Korku", "Fear"),
    (55, "neutral", "Nötr", "Neutral"),
    (75, "greed", "Açgözlülük", "Greed"),
    (100, "extreme_greed", "Aşırı Açgözlülük", "Extreme Greed"),
)


class FearGreedUnavailable(RuntimeError):
    """Endeks verisine ulaşılamadı."""


_cache: dict[str, tuple[float, Any]] = {}
_lock = threading.Lock()


def base_url() -> str:
    return os.environ.get("PM_FGI_URL", DEFAULT_URL).rstrip("/")


def _fetch(name: str) -> bytes:
    url = f"{base_url()}/{name}"
    req = urllib.request.Request(url, headers={"User-Agent": "portfolio-models"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 (sabit https adresi)
            return r.read()
    except Exception as e:  # noqa: BLE001
        raise FearGreedUnavailable(f"BIST Fear & Greed data could not be loaded from {url}: {e}") from e


def _cached(name: str, parse):
    now = time.monotonic()
    with _lock:
        hit = _cache.get(name)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    value = parse(_fetch(name))
    with _lock:
        _cache[name] = (now, value)
    return value


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def band(value: float) -> tuple[str, str, str]:
    """Değerin bandı: (anahtar, Türkçe etiket, İngilizce etiket)."""
    for upper, key, tr, en in BANDS:
        if value <= upper:
            return key, tr, en
    return BANDS[-1][1:]


def _parse_history(raw: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw), index_col="date", parse_dates=True)
    if "index" not in df.columns:
        raise FearGreedUnavailable("history.csv has no 'index' column")
    return df.sort_index()


def load_history() -> pd.DataFrame:
    """Tüm geçmiş: tarih indeksli; `index` (0–100), bileşen puanları ve `label` sütunları."""
    return _cached("history.csv", _parse_history)


def load_latest() -> dict:
    """Yayımlanan son değer (latest.json) olduğu gibi."""
    return _cached("latest.json", lambda raw: json.loads(raw.decode("utf-8")))


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else round(float(v), 1)


def summary(days: int = 30) -> dict:
    """Son değer, etiket, bileşenler ve son `days` takvim gününün günlük serisi.

    API ve MCP aynı yanıtı kullanır. `days=0` seriyi atlar.
    """
    days = max(0, min(int(days), MAX_DAYS))
    latest = load_latest()
    value = float(latest["value"])
    key, tr, en = band(value)
    comps = latest.get("components") or {}
    out = {
        "date": latest["date"],
        "value": round(value, 1),
        "label": key,
        "label_tr": tr,
        "label_en": en,
        "previous_close": _num(latest.get("previous_close")),
        "one_week_ago": _num(latest.get("one_week_ago")),
        "one_month_ago": _num(latest.get("one_month_ago")),
        "one_year_ago": _num(latest.get("one_year_ago")),
        "components": [
            {"key": k, "label_tr": COMPONENT_TEXT[k][0], "label_en": COMPONENT_TEXT[k][1], "value": _num(comps.get(k))}
            for k in COMPONENTS if k in comps
        ],
        "scale": [{"max": upper, "label": k, "label_tr": t, "label_en": e} for upper, k, t, e in BANDS],
        "source": PROJECT_URL,
        "generated_at": latest.get("generated_at"),
    }
    if days:
        hist = load_history()
        start = hist.index[-1] - pd.Timedelta(days=days)
        s = hist.loc[start:, "index"].dropna()
        out["history"] = [[f"{d:%Y-%m-%d}", round(float(v), 1)] for d, v in s.items()]
    return out

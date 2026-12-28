"""İşlem geçmişini CSV/Excel'den içe aktarma ve dışa aktarma.

Aracı kurum ekstreleri farklı sütun adları kullanır; okuyucu yaygın adları tanır:
    Tarih   : tarih, işlem tarihi, date
    İşlem   : işlem, işlem tipi, tip, yön, al/sat, side, type  (Alış/Al/A/Buy/B — Satış/Sat/S/Sell)
    Sembol  : sembol, hisse, menkul, kod, fon kodu, symbol, ticker
    Adet    : adet, miktar, lot, nominal, quantity
    Fiyat   : fiyat, birim fiyat, ortalama fiyat, price
    Tür     : tür, varlık türü (isteğe bağlı; yoksa kullanıcının seçtiği varsayılan tür)

Interactive Brokers etkinlik ekstresi (Activity Statement, CSV) ayrıca tanınır: Trades (hisse/ETF),
Dividends ve Deposits & Withdrawals bölümleri aktarılır.
"""

from __future__ import annotations

from .i18n import t as T

import csv
import io
import re

import pandas as pd

from .fund_prices import _find, _norm, _parse_dates, _read_table, parse_number
from .holdings import (
    CASH_SIDES,
    KIND_BIST,
    KIND_CASH,
    KIND_FUND,
    KIND_GOLD,
    KIND_YAHOO,
    SIDE_BUY,
    SIDE_DEP,
    SIDE_DIV,
    SIDE_SELL,
    SIDE_WD,
    TXN_COLUMNS,
    TXN_KINDS,
)

_DATE_KEYS = ("tarih", "islemtarihi", "date", "tradedate", "valor", "datum", "handelstag", "buchungstag")
_SIDE_KEYS = ("islem", "islemtipi", "islemturu", "tip", "yon", "alsat", "side", "action", "type", "buysell",
              "aktion", "transaktion", "richtung", "geschaftsart", "vorgang")
_SYMBOL_KEYS = ("sembol", "hisse", "menkul", "menkulkiymet", "kod", "fonkodu", "symbol", "ticker", "varlik",
                "asset", "wertpapier", "titel")
_QTY_KEYS = ("adet", "miktar", "lot", "nominal", "quantity", "qty", "units", "pay", "stuck", "stueck", "anzahl",
             "menge")
_PRICE_KEYS = ("fiyat", "birimfiyat", "ortalamafiyat", "islemfiyati", "price", "unitprice", "preis", "kurs")
_KIND_KEYS = ("tur", "varlikturu", "kind", "assettype", "art", "anlageklasse", "wertpapierart")
_AMOUNT_KEYS = ("tutar", "nettutar", "toplamtutar", "amount", "netamount", "total", "betrag", "nettobetrag")

_BUY = {"al", "alis", "alim", "a", "buy", "b", "long"}
_SELL = {"sat", "satis", "satim", "s", "sell", "short"}
_DIV = {"temettu", "temettugeliri", "karpayi", "dividend", "div", "kupon"}
_DEP = {"parayatir", "parayatirma", "yatirma", "yatir", "deposit", "virmangiris", "nakitgiris"}
_WD = {"paracek", "paracekme", "cekme", "cek", "withdraw", "withdrawal", "virmancikis", "nakitcikis"}
_KIND_ALIASES = {
    "bist": KIND_BIST, "bisthissesi": KIND_BIST, "hisse": KIND_BIST, "hissesenedi": KIND_BIST,
    "tefas": KIND_FUND, "tefasfonu": KIND_FUND, "fon": KIND_FUND, "yatirimfonu": KIND_FUND,
    "yahoo": KIND_YAHOO, "yahoosembolu": KIND_YAHOO, "yurtdisi": KIND_YAHOO, "abd": KIND_YAHOO,
    "kripto": KIND_YAHOO, "etf": KIND_YAHOO,
    "altin": KIND_GOLD, "gramaltin": KIND_GOLD,
    "nakit": KIND_CASH, "cash": KIND_CASH, "doviz": KIND_CASH,
}

TEMPLATE_ROWS = [
    {"Tarih": "15.01.2025", "İşlem": "Al", "Tür": KIND_BIST, "Sembol": "THYAO", "Adet": 100, "Fiyat": "290,50"},
    {"Tarih": "03.02.2025", "İşlem": "Al", "Tür": KIND_YAHOO, "Sembol": "AAPL", "Adet": 5, "Fiyat": "230"},
    {"Tarih": "01.03.2025", "İşlem": "Al", "Tür": KIND_FUND, "Sembol": "TTE", "Adet": 5000, "Fiyat": "1,80"},
    {"Tarih": "10.04.2025", "İşlem": "Al", "Tür": KIND_GOLD, "Sembol": "", "Adet": 10, "Fiyat": "3650"},
    {"Tarih": "02.03.2026", "İşlem": "Sat", "Tür": KIND_BIST, "Sembol": "THYAO", "Adet": 30, "Fiyat": "330"},
    {"Tarih": "05.06.2025", "İşlem": "Temettü", "Tür": KIND_BIST, "Sembol": "THYAO", "Adet": "", "Fiyat": "",
     "Tutar": "850,00"},
    {"Tarih": "10.01.2025", "İşlem": "Para yatır", "Tür": KIND_CASH, "Sembol": "TRY", "Adet": "", "Fiyat": "",
     "Tutar": "100.000"},
]


def template_csv() -> bytes:
    """Excel'de Türkçe açılan, noktalı virgül ayraçlı şablon."""
    return pd.DataFrame(TEMPLATE_ROWS, columns=TXN_COLUMNS).to_csv(sep=";", index=False).encode("utf-8-sig")


def export_csv(rows: list[dict]) -> bytes:
    df = pd.DataFrame(rows, columns=TXN_COLUMNS)
    df["Tarih"] = pd.to_datetime(df["Tarih"], errors="coerce").dt.strftime("%d.%m.%Y")
    for col in ("Adet", "Fiyat", "Tutar"):
        df[col] = df[col].map(lambda v: "" if v is None or pd.isna(v) else f"{float(v):g}".replace(".", ","))
    return df.to_csv(sep=";", index=False).encode("utf-8-sig")


def _catalog_alias(v, internal: list[str]) -> str | None:
    """Değer, bir iç değerin İngilizce/Almanca çevirisiyle eşleşiyorsa o iç değeri döner."""
    from .locales import CATALOG

    n = _norm(v)
    for key in internal:
        if n == _norm(key) or any(n == _norm(tr) for tr in CATALOG.get(key, {}).values()):
            return key
    return None


def _side(v) -> str | None:
    alias = _catalog_alias(v, [SIDE_BUY, SIDE_SELL, SIDE_DIV, SIDE_DEP, SIDE_WD])
    if alias:
        return alias
    n = _norm(v)
    if n in {"kauf", "zukauf"}:
        return SIDE_BUY
    if n in {"verkauf"}:
        return SIDE_SELL
    if n.startswith("dividende") or n.startswith("ausschuttung"):
        return SIDE_DIV
    if n.startswith("einzahlung"):
        return SIDE_DEP
    if n.startswith("auszahlung"):
        return SIDE_WD
    if n in _DIV or n.startswith("temettu") or n.startswith("dividend"):
        return SIDE_DIV
    if n in _DEP or "yatir" in n or n.startswith("deposit"):
        return SIDE_DEP
    if n in _WD or n.startswith("paracek") or n.startswith("withdraw"):
        return SIDE_WD
    if n in _BUY or n.startswith("alis") or n.startswith("buy"):
        return SIDE_BUY
    if n in _SELL or n.startswith("satis") or n.startswith("sell"):
        return SIDE_SELL
    return None


def _kind(v, default: str) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or not str(v).strip():
        return default
    if v in TXN_KINDS:
        return v
    alias = _catalog_alias(v, TXN_KINDS + [KIND_CASH])
    if alias:
        return alias
    return _KIND_ALIASES.get(_norm(v), default)


# --- Interactive Brokers etkinlik ekstresi (Activity Statement, CSV) ------------------------
# Ekstre bölümlere ayrılır; her satır "Bölüm,Header|Data|SubTotal|Total,alanlar..." biçimindedir ve
# bölümlerin sütun sayısı farklıdır. Alış/satış yönü ayrı bir sütunda değil, Quantity'nin işaretindedir.

_IBKR_STOCKS = "Stocks"
_IBKR_SYMBOL = re.compile(r"^\s*([A-Za-z0-9.\-]+)\s*\(")  # "AAPL(US0378331005) Cash Dividend ..."


def _ibkr_text(data: bytes, filename: str) -> str | None:
    if filename.lower().endswith((".xlsx", ".xlsm", ".xls")):
        return None
    for enc in ("utf-8-sig", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    head = text[:200_000]
    if re.search(r"^Trades,Header,|^Dividends,Header,|^Deposits & Withdrawals,Header,", head, re.M) and \
            re.match(r"^[^,\n]+,Header,", head.lstrip("﻿")):
        return text
    return None


def _ibkr_num(v) -> float:
    """IBKR sayıları her zaman İngilizce biçimdedir ('1,000' = bin)."""
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return float("nan")


def _ibkr_table(text: str) -> tuple[pd.DataFrame, list[str]]:
    """IBKR ekstresini standart İşlemler sütunlarına çevirir; desteklenmeyen satırları sayıp uyarır."""
    header: dict[str, list[str]] = {}
    rows: list[dict] = []
    skipped: dict[str, int] = {}
    for rec in csv.reader(io.StringIO(text.lstrip("﻿"))):
        if len(rec) < 3:
            continue
        section, kind, values = rec[0].strip(), rec[1].strip(), rec[2:]
        if kind == "Header":
            header[section] = [h.strip() for h in values]
            continue
        if kind != "Data" or section not in header:
            continue  # SubTotal / Total / Notes
        r = dict(zip(header[section], (v.strip() for v in values)))
        if section == "Trades":
            if r.get("DataDiscriminator", "Order") not in ("Order", "Trade"):
                continue  # ClosedLot vb. ayrıntı satırları
            category = r.get("Asset Category", "")
            if category != _IBKR_STOCKS:
                skipped[category or "?"] = skipped.get(category or "?", 0) + 1
                continue
            qty = _ibkr_num(r.get("Quantity"))
            rows.append({"Tarih": r.get("Date/Time", "")[:10], "İşlem": SIDE_BUY if qty > 0 else SIDE_SELL,
                         "Tür": KIND_YAHOO, "Sembol": r.get("Symbol", ""), "Adet": abs(qty),
                         "Fiyat": _ibkr_num(r.get("T. Price")), "Tutar": None})
        elif section == "Dividends":
            if r.get("Currency", "").startswith("Total"):
                continue
            m = _IBKR_SYMBOL.match(r.get("Description", ""))
            amount = _ibkr_num(r.get("Amount"))
            if not m or not amount > 0:  # iptal/düzeltme satırları eksi tutarlıdır
                skipped["Dividends"] = skipped.get("Dividends", 0) + 1
                continue
            rows.append({"Tarih": r.get("Date", ""), "İşlem": SIDE_DIV, "Tür": KIND_YAHOO, "Sembol": m.group(1),
                         "Adet": None, "Fiyat": None, "Tutar": amount})
        elif section == "Deposits & Withdrawals":
            currency = r.get("Currency", "")
            amount = _ibkr_num(r.get("Amount"))
            if currency.startswith("Total") or not amount:
                continue
            rows.append({"Tarih": r.get("Settle Date", ""), "İşlem": SIDE_DEP if amount > 0 else SIDE_WD,
                         "Tür": KIND_CASH, "Sembol": currency, "Adet": None, "Fiyat": None, "Tutar": abs(amount)})
    warnings = [T("Interactive Brokers: {n} '{what}' satırı aktarılmadı (yalnızca hisse/ETF işlemleri, temettüler "
                  "ve para giriş/çıkışları aktarılır).", n=n, what=what) for what, n in skipped.items()]
    return pd.DataFrame(rows, columns=["Tarih", "İşlem", "Tür", "Sembol", "Adet", "Fiyat", "Tutar"]), warnings


def parse_trades_file(data: bytes, filename: str, default_kind: str = KIND_BIST) -> tuple[list[dict], list[str]]:
    """Dosyayı İşlemler tablosu satırlarına (TXN_COLUMNS) çevirir. Okunamayan satırlar uyarı olarak döner."""
    ibkr = _ibkr_text(data, filename)
    if ibkr is not None:
        raw, pre_warnings = _ibkr_table(ibkr)
        if raw.empty:
            raise ValueError(T("Interactive Brokers ekstresinde aktarılacak işlem bulunamadı."))
    else:
        raw, pre_warnings = _read_table(data, filename), []
    raw.columns = [str(c).strip() for c in raw.columns]
    cols = list(raw.columns)
    date_c, side_c = _find(cols, _DATE_KEYS), _find(cols, _SIDE_KEYS)
    sym_c, qty_c, price_c = _find(cols, _SYMBOL_KEYS), _find(cols, _QTY_KEYS), _find(cols, _PRICE_KEYS)
    amount_c = _find([c for c in cols if c not in (price_c, qty_c)], _AMOUNT_KEYS)
    kind_c = _find([c for c in cols if c not in (side_c,)], _KIND_KEYS)
    missing = [T(n) for n, c in (("Tarih", date_c), ("İşlem (Al/Sat)", side_c)) if c is None]
    if qty_c is None and amount_c is None:
        missing.append(T("Adet"))
    if price_c is None and amount_c is None:
        missing.append(T("Fiyat"))
    if missing:
        raise ValueError(T("Şu sütunlar bulunamadı: {missing}. Bulunan sütunlar: {found}",
                            missing=", ".join(missing), found=", ".join(cols)))

    dates = _parse_dates(raw[date_c])
    rows: list[dict] = []
    warnings: list[str] = list(pre_warnings)
    def cell(col, i):
        return None if col is None else raw[col].iloc[i]

    for i in range(len(raw)):
        side = _side(raw[side_c].iloc[i])
        kind = _kind(cell(kind_c, i), default_kind)
        sym = "" if sym_c is None or pd.isna(raw[sym_c].iloc[i]) else str(raw[sym_c].iloc[i]).strip().upper()
        qty, price = parse_number(cell(qty_c, i)), parse_number(cell(price_c, i))
        amount = abs(parse_number(cell(amount_c, i)))  # ekstrelerde çıkışlar eksi yazılabilir
        d = dates.iloc[i]
        problems = []
        if pd.isna(d):
            problems.append(T("tarih"))
        if side is None:
            problems.append(T("işlem yönü"))
        elif side in CASH_SIDES:
            kind, sym = KIND_CASH, (sym if len(sym) == 3 and sym.isalpha() else "TRY")
            if not (amount > 0):
                amount = qty if qty > 0 else float("nan")
            if not (amount > 0):
                problems.append(T("tutar"))
        elif side == SIDE_DIV:
            if not (amount > 0) and not (qty > 0 and price > 0):
                problems.append(T("temettü tutarı"))
        else:
            if not (qty > 0):
                problems.append(T("adet"))
            if not (price > 0) and amount > 0 and qty > 0:
                price = amount / qty
            if not (price > 0):
                problems.append(T("fiyat"))
        if side not in CASH_SIDES and kind != KIND_GOLD and not sym:
            problems.append(T("sembol"))
        if problems:
            warnings.append(T("Dosya satırı {n}: {fields} okunamadı, atlandı.", n=i + 2, fields=", ".join(problems)))
            continue
        row = {"Tarih": d.strftime("%Y-%m-%d"), "İşlem": side, "Tür": kind, "Sembol": sym,
               "Adet": float(qty) if qty > 0 else None, "Fiyat": float(price) if price > 0 else None}
        if side in (SIDE_DIV, SIDE_DEP, SIDE_WD) and amount > 0:
            row["Tutar"] = float(amount)
        if side in (SIDE_BUY, SIDE_SELL):
            row.pop("Tutar", None)
        rows.append(row)
    return rows, warnings


def merge_trades(existing: list[dict], new: list[dict]) -> tuple[list[dict], int]:
    """Yeni işlemleri ekler; birebir aynı işlemleri (aynı gün, yön, sembol, adet, fiyat) tekrar eklemez."""
    def key(r):
        d = pd.to_datetime(r.get("Tarih"), errors="coerce")
        def num(v):
            try:
                return round(float(v or 0), 8)
            except (TypeError, ValueError):
                return 0.0
        return (None if pd.isna(d) else d.date(), r.get("İşlem"), r.get("Tür"),
                str(r.get("Sembol") or "").upper(), num(r.get("Adet")), num(r.get("Fiyat")), num(r.get("Tutar")))

    seen = {key(r) for r in existing}
    out, skipped = list(existing), 0
    for r in new:
        k = key(r)
        if k in seen:
            skipped += 1
            continue
        seen.add(k)
        out.append(r)
    return out, skipped

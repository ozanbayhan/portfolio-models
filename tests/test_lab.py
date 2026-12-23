import numpy as np
import pandas as pd
import pytest
from starlette.testclient import TestClient

from portfolio_models import api, lab, store


def fake_prices(tickers, start=None, end=None, **kw):
    rng = np.random.default_rng(len(tickers))
    idx = pd.bdate_range("2023-01-02", "2026-11-20")
    vols = {"THYAO.IS": 0.02, "ASELS.IS": 0.025, "VOO": 0.01, "GLD": 0.008, "QQQ": 0.015}
    return pd.DataFrame({t: 30.0 if t.endswith("TRY=X") else
                         100 * np.cumprod(1 + rng.normal(0.0004, vols.get(t, 0.012), len(idx)))
                         for t in tickers if t != "NOPE"}, index=idx)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "load_prices", fake_prices)
    monkeypatch.setattr(lab, "native_currency", lambda t: "TRY" if t.endswith((".IS", ".TEFAS")) else "USD")
    api._lab_cache.clear()
    arc = api.Archive(engine=store.make_engine(f"sqlite:///{tmp_path / 'p.db'}"))
    return TestClient(api.create_app(arc, background=False))


BODY = {"bist_symbols": ["THYAO", "ASELS"], "symbols": ["VOO", "GLD", "NOPE"], "start": "2023-01-01",
        "models": ["equal_weighted", "min_variance", "hrp", "max_sharpe"]}


def test_models_list(client):
    r = client.get("/api/lab/models?lang=en").json()
    assert len(r["models"]) == len(lab.MODELS) and set(r["defaults"]) <= {m["key"] for m in r["models"]}
    hrp = next(m for m in r["models"] if m["key"] == "hrp")
    assert hrp["guide"] and "Hierarchical" in hrp["label"]


def test_optimize(client):
    r = client.post("/api/lab/optimize", json=BODY | {"max_weight_pct": 40})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["missing_symbols"] == ["NOPE"]
    assert d["meta"]["currency"] == "TRY"
    assert d["meta"]["window"]["limited_by"] == []
    res = d["result"]
    assert [m["key"] for m in res["models"]] == BODY["models"] and not res["errors"]
    for m in BODY["models"]:
        assert sum(w[m] for w in res["weights"]) == pytest.approx(1, abs=1e-6)
    assert max(w["min_variance"] for w in res["weights"]) <= 0.4 + 1e-6  # üst sınır
    assert {w["label"] for w in res["weights"]} == {"THYAO", "ASELS", "VOO", "GLD"}
    assert len(res["frontier"]) > 5 and len(res["points"]) == 4 and len(res["assets"]) == 4
    assert res["comments"]["overview"] and set(res["comments"]["models"]) == set(BODY["models"])
    assert d["data"]["correlation"]["assets"] == ["THYAO", "ASELS", "VOO", "GLD"]
    assert d["data"]["prices"][0]["points"][0][1] == 100.0


def test_backtest(client):
    r = client.post("/api/lab/backtest", json=BODY | {"train": 252, "test": 21})
    assert r.status_code == 200, r.text
    assert r.json()["meta"]["currency"] == "TRY"
    res = r.json()["result"]
    assert {s["key"] for s in res["summary"]} == set(BODY["models"])
    sh = [s["sharpe"] for s in res["summary"]]
    assert sh == sorted(sh, reverse=True)
    assert res["cumulative"][0]["points"][0][1] > 0 and res["comments"]
    assert all(p[1] <= 0 for p in res["drawdowns"][0]["points"])
    assert client.post("/api/lab/backtest", json=BODY | {"train": 10}).status_code == 400


def test_black_litterman(client):
    views = [{"type": "absolute", "asset": "THYAO", "annual_return_pct": 60},
             {"type": "relative", "asset": "VOO", "asset2": "GLD", "annual_return_pct": 5}]
    r = client.post("/api/lab/black-litterman", json=BODY | {"views": views, "tau": 0.1})
    assert r.status_code == 200, r.text
    assert r.json()["meta"]["currency"] == "TRY"
    res = r.json()["result"]
    thy = next(w for w in res["weights"] if w["label"] == "THYAO")
    assert thy["black_litterman"] >= thy["base"] - 1e-6  # olumlu görüş ağırlığı azaltmaz
    assert len(res["views"]) == 2 and res["comments"]
    bad = client.post("/api/lab/black-litterman", json=BODY | {"views": [{"asset": "XYZ", "annual_return_pct": 5}]})
    assert bad.status_code == 400


def test_validation(client):
    assert client.post("/api/lab/optimize", json={"symbols": ["VOO"]}).status_code == 400
    assert client.post("/api/lab/optimize", json=BODY | {"models": ["nope"]}).status_code == 400
    assert client.post("/api/lab/optimize", content=b"[1,2]").status_code == 400
    many = {"symbols": [f"S{i}" for i in range(30)]}
    assert client.post("/api/lab/optimize", json=many).status_code == 400
    assert client.get("/api/lab/optimize").status_code == 405


def tefas_csv(codes=("TTE", "AFT"), days=400) -> bytes:
    """TEFAS dışa aktarımına benzer dosya: noktalı virgül, gün.ay.yıl, ondalık virgül."""
    rows = ["Tarih;Fon Kodu;Fon Adı;Fiyat"]
    for i, code in enumerate(codes):
        rng = np.random.default_rng(i + 7)
        px = 1.5 * np.cumprod(1 + rng.normal(0.001, 0.01, days))
        for d, p in zip(pd.bdate_range("2025-01-02", periods=days), px):
            rows.append(f"{d:%d.%m.%Y};{code};Örnek Fon;" + f"{p:.6f}".replace(".", ","))
    return "\n".join(rows).encode("cp1254")


def test_fund_file_and_optimize_with_funds(client):
    import base64

    r = client.post("/api/lab/fund-file", json={"filename": "tefas.csv",
                                                 "data": base64.b64encode(tefas_csv()).decode()})
    assert r.status_code == 200, r.text
    d = r.json()
    assert [s["code"] for s in d["summary"]] == ["AFT", "TTE"] and d["summary"][0]["points"] == 400
    funds = d["funds"]
    assert d["summary"][0]["first"] == "2025-01-02"
    # Fon + hisse birlikte; fon kodu "TTE", aynı adlı Yahoo sembolüyle karışmaz.
    r = client.post("/api/lab/optimize", json={"bist_symbols": ["THYAO"], "symbols": ["TTE"], "funds": funds,
                                                "start": "2025-01-01", "models": ["equal_weighted", "hrp"]})
    assert r.status_code == 200, r.text
    labels = {w["label"] for w in r.json()["result"]["weights"]}
    assert labels == {"THYAO", "TTE", "TTE (TEFAS)", "AFT (TEFAS)"}
    # Yalnızca fonlar: indirme gerekmez.
    r = client.post("/api/lab/backtest", json={"funds": funds, "start": "2025-01-01", "train": 126, "test": 21,
                                                "models": ["equal_weighted", "min_variance"]})
    assert r.status_code == 200, r.text
    bl = client.post("/api/lab/black-litterman", json={"funds": funds, "start": "2025-01-01",
                                                        "views": [{"type": "absolute", "asset": "TTE (TEFAS)",
                                                                   "annual_return_pct": 20}]})
    assert bl.status_code == 200, bl.text


def test_fund_validation(client):
    import base64

    bad = [{"filename": "x.pdf", "data": "AAAA"}, {"filename": "x.csv", "data": "%%%"},
           {"filename": "x.csv", "data": base64.b64encode(b"a;b\n1;2").decode()},
           {"filename": "x.xlsx", "data": base64.b64encode(b"not a zip").decode()}]
    for b in bad:
        assert client.post("/api/lab/fund-file", json=b).status_code == 400, b
    short = {"TTE": {f"2025-01-{d:02d}": 1.0 + d / 100 for d in range(2, 20)}}
    r = client.post("/api/lab/optimize", json={"funds": short, "symbols": ["VOO"], "start": "2025-01-01"})
    assert r.status_code == 400 and "30" in r.text
    many = {f"F{i:02d}": {"2025-01-02": 1.0} for i in range(16)}
    assert client.post("/api/lab/optimize", json={"funds": many, "start": "2025-01-01"}).status_code == 400
    assert lab.label("TTE.TEFAS") == "TTE (TEFAS)" and lab.label("THYAO.IS") == "THYAO"
    nocode = base64.b64encode("Tarih;Fiyat\n02.01.2025;1,5\n03.01.2025;1,6".encode()).decode()
    assert client.post("/api/lab/fund-file", json={"filename": "f.csv", "data": nocode}).status_code == 400
    r = client.post("/api/lab/fund-file", json={"filename": "f.csv", "data": nocode, "code": "ipb"})
    assert r.status_code == 200 and r.json()["summary"][0]["code"] == "IPB"


def test_fund_file_xlsx(tmp_path):
    import io

    raw = pd.read_csv(io.StringIO(tefas_csv(("IPB",), 60).decode("cp1254")), sep=";")
    buf = io.BytesIO()
    raw.to_excel(buf, index=False)
    d = lab.read_fund_file(buf.getvalue(), "TEFAS.xlsx")
    assert d["summary"] == [{"code": "IPB", "first": "2025-01-02", "last": max(d["funds"]["IPB"]), "points": 60}]


def test_tefas_export_with_report_header():
    """TEFAS'ın gerçek dışa aktarımı: başta 'Rapor Bilgileri' bloğu, sonra Tarih/Fiyat tablosu.
    Açılıştan önceki 0 fiyatlı günler atlanır."""
    import io

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["Rapor Bilgileri", None])
    ws.append(["Dışa Aktarım Tarihi:", "23.12.2026 14:51:29"])
    ws.append(["Toplam Kayıt Sayısı:", 42])
    ws.append([None, None])
    ws.append(["Tarih", "Fiyat"])
    days = pd.bdate_range("2025-01-02", periods=42)
    for i, d in enumerate(days):
        ws.append([d.to_pydatetime(), 0.0 if i < 2 else 1.0 + i / 100])
    buf = io.BytesIO()
    wb.save(buf)
    d = lab.read_fund_file(buf.getvalue(), "export.xlsx", code="aft")
    assert d["summary"][0]["code"] == "AFT" and d["summary"][0]["points"] == 40
    assert d["summary"][0]["first"] == days[2].strftime("%Y-%m-%d")

    csv = ("Rapor Bilgileri\nDışa Aktarım Tarihi:;23.12.2026\nToplam Kayıt Sayısı:;40\n\nTarih;Fiyat\n"
           + "\n".join(f"{x:%d.%m.%Y};" + f"{1 + i / 100:.6f}".replace(".", ",") + " TL"
                       for i, x in enumerate(days[:40])))
    d = lab.read_fund_file(csv.encode("utf-8"), "export.csv", code="AFT")
    assert d["summary"][0]["points"] == 40 and d["funds"]["AFT"][days[0].strftime("%Y-%m-%d")] == 1.0


@pytest.fixture
def currency_prices(monkeypatch):
    idx = pd.bdate_range("2025-01-02", periods=80)
    frame = pd.DataFrame({"VOO": 100.0, "GLD": 200.0, "THYAO.IS": 60.0, "4GLD.DE": 50.0,
                          "LONDON": 10000.0, "USDTRY=X": 30.0, "EURTRY=X": 40.0, "GBPTRY=X": 45.0}, index=idx)
    monkeypatch.setattr(lab, "load_prices", lambda tickers, **kw: frame.reindex(columns=tickers).copy())
    monkeypatch.setattr(lab, "native_currency", lambda t: "TRY" if t.endswith((".IS", ".TEFAS")) else
                        {"4GLD.DE": "EUR", "LONDON": "GBp"}.get(t, "USD"))
    return frame


@pytest.mark.parametrize("target,voo,thy", [(None, 3000, 60), ("TRY", 3000, 60),
                                            ("USD", 100, 2), ("EUR", 75, 1.5)])
def test_currency_conversion(currency_prices, target, voo, thy):
    px, rets, missing, meta = lab.load_with_meta(["VOO"], ["THYAO"], "2025-01-01", currency=target)
    assert px.iloc[0].to_dict() == {"THYAO.IS": thy, "VOO": voo}
    assert list(px) == ["THYAO.IS", "VOO"] and not missing
    assert meta["currency"] == (target or "TRY")
    assert meta["asset_currencies"] == {"THYAO": "TRY", "VOO": "USD"}
    pd.testing.assert_frame_equal(rets, lab.to_returns(px))


@pytest.mark.parametrize("assets", [["VOO", "GLD"], ["THYAO.IS", "THYAO.IS"]])
def test_auto_single_currency(currency_prices, assets):
    if assets[0].endswith(".IS"):
        currency_prices["ASELS.IS"] = 90.0
        assets = ["THYAO.IS", "ASELS.IS"]
    px, _, _, meta = lab.load_with_meta(assets, [], "2025-01-01")
    pd.testing.assert_frame_equal(px, currency_prices[assets], check_freq=False)
    assert meta["currency"] == ("TRY" if assets[0].endswith(".IS") else "USD")
    assert len(lab.load(assets, [], "2025-01-01")) == 3


def test_eur_and_pence(currency_prices):
    px, _, _, meta = lab.load_with_meta(["VOO", "4GLD.DE", "LONDON"], [], "2025-01-01")
    assert px.iloc[0].to_dict() == {"VOO": 3000, "4GLD.DE": 2000, "LONDON": 4500}
    assert meta["asset_currencies"]["LONDON"] == "GBp"


def test_effective_window(currency_prices):
    young = currency_prices.index[20:]
    funds = {"URA": {d.strftime("%Y-%m-%d"): 1.0 for d in young}}
    px, _, _, meta = lab.load_with_meta(["VOO"], [], "2025-01-01", funds=funds)
    assert meta["window"] == {"start": young[0].strftime("%Y-%m-%d"),
                              "end": young[-1].strftime("%Y-%m-%d"), "requested_start": "2025-01-01",
                              "limited_by": ["URA (TEFAS)"]}
    assert px.iloc[0]["VOO"] == 3000
    _, _, _, meta = lab.load_with_meta(["VOO"], [], str(young[0].date()), funds=funds)
    assert meta["window"]["limited_by"] == []


@pytest.mark.parametrize("bad_fx", ["absent", "empty", "late"])
def test_missing_fx_400(client, currency_prices, bad_fx):
    if bad_fx == "absent":
        del currency_prices["USDTRY=X"]
    elif bad_fx == "empty":
        currency_prices["USDTRY=X"] = np.nan
    else:
        currency_prices.loc[currency_prices.index[0], "USDTRY=X"] = np.nan
    r = client.post("/api/lab/optimize?lang=en", json={"symbols": ["VOO"], "bist_symbols": ["THYAO"],
                                                                "start": "2025-01-01"})
    assert r.status_code == 400 and "USD/TRY" in r.text


def test_currency_cache(client, currency_prices):
    body = {"symbols": ["VOO"], "bist_symbols": ["THYAO"], "start": "2025-01-01"}
    a = api._lab_inputs(body | {"currency": "TRY"})
    b = api._lab_inputs(body | {"currency": "USD"})
    assert len(api._lab_cache) == 2
    assert a[0].iloc[0]["VOO"] == 3000 and b[0].iloc[0]["VOO"] == 100
    assert a[-1]["currency"] == "TRY" and b[-1]["currency"] == "USD"
    r = client.post("/api/lab/optimize?lang=en", json=body | {"currency": "GBP"})
    assert r.status_code == 400 and "Currency must" in r.text


def test_fx_forward_fill(currency_prices):
    currency_prices.loc[currency_prices.index[1], "USDTRY=X"] = np.nan
    currency_prices.loc[currency_prices.index[2]:, "USDTRY=X"] = 32.0
    px, _, _, _ = lab.load_with_meta(["VOO"], ["THYAO"], "2025-01-01")
    assert px["VOO"].iloc[:3].tolist() == [3000, 3000, 3200]


def test_native_currency_lookup(monkeypatch):
    from types import SimpleNamespace
    import yfinance as yf
    from portfolio_models.holdings import native_currency

    calls = []

    def ticker(t):
        calls.append(t)
        if t == "UNKNOWN":
            raise RuntimeError("offline")
        return SimpleNamespace(fast_info={"currency": {"4GLD.DE": "EUR", "LONDON": "GBp"}.get(t)})

    native_currency.cache_clear()
    monkeypatch.setattr(yf, "Ticker", ticker)
    try:
        assert native_currency("THYAO.IS") == native_currency("AFT.TEFAS") == "TRY"
        assert native_currency("4GLD.DE") == native_currency("4GLD.DE") == "EUR"
        assert calls == ["4GLD.DE"]
        assert native_currency("LONDON") == "GBp"
        assert native_currency("UNKNOWN") == native_currency("EMPTY") == "USD"
    finally:
        native_currency.cache_clear()


def test_raw_download_preserves_window_and_single_fx(monkeypatch):
    import yfinance as yf
    from portfolio_models.data import load_prices

    idx = pd.bdate_range("2025-01-02", periods=40)
    raw = pd.DataFrame({("Close", "VOO"): 100.0, ("Close", "GLD"): 200.0}, index=idx)
    raw.loc[idx[:10], ("Close", "GLD")] = np.nan
    monkeypatch.setattr(yf, "download", lambda *a, **kw: raw)
    px = load_prices(["VOO", "GLD"], clean=False)
    assert px["GLD"].first_valid_index() == idx[10] and px.index[0] == idx[0]
    assert load_prices(["VOO", "GLD"]).index[0] == idx[10]
    monkeypatch.setattr(yf, "download", lambda *a, **kw: pd.DataFrame({"Close": 30.0}, index=idx))
    fx = load_prices(["USDTRY=X"], clean=False)
    assert list(fx) == ["USDTRY=X"] and fx.iloc[0, 0] == 30

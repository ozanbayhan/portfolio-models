import asyncio
import json

import pandas as pd
import pytest
from starlette.testclient import TestClient

from portfolio_models import api, cli, fear_greed
from portfolio_models import mcp_server as m

DAYS = pd.bdate_range("2025-11-03", "2026-12-04")
LATEST = {
    "date": "2026-12-04", "value": 23.5, "label": "extreme_fear", "label_tr": "Aşırı Korku",
    "label_en": "Extreme Fear", "previous_close": 26.3, "one_week_ago": 32.9, "one_month_ago": 20.5,
    "one_year_ago": 56.8,
    "components": {"momentum": 3.1, "strength": 3.4, "breadth": 6.1, "volatility": 48.3, "safe_haven": 58.8,
                   "currency": 29.5, "bank_appetite": None},
    "generated_at": "2026-12-05T22:36:24+00:00", "version": "0.1.0",
}


def _history_csv() -> bytes:
    df = pd.DataFrame({c: 50.0 for c in fear_greed.COMPONENTS}, index=DAYS)
    df["index"] = [float(i % 100) for i in range(len(DAYS))]
    df["label"] = "neutral"
    df.index.name = "date"
    return df.to_csv().encode()


@pytest.fixture
def calls(monkeypatch):
    seen = []
    files = {"latest.json": json.dumps(LATEST).encode(), "history.csv": _history_csv()}

    def fake_fetch(name):
        seen.append(name)
        return files[name]

    fear_greed.clear_cache()
    monkeypatch.setattr(fear_greed, "_fetch", fake_fetch)
    yield seen
    fear_greed.clear_cache()


@pytest.fixture
def offline(monkeypatch):
    def fail(name):
        raise fear_greed.FearGreedUnavailable("offline")

    fear_greed.clear_cache()
    monkeypatch.setattr(fear_greed, "_fetch", fail)
    yield
    fear_greed.clear_cache()


@pytest.mark.parametrize("value,key", [(0, "extreme_fear"), (24, "extreme_fear"), (30, "fear"), (50, "neutral"),
                                       (60, "greed"), (90, "extreme_greed"), (100, "extreme_greed")])
def test_band(value, key):
    assert fear_greed.band(value)[0] == key


def test_summary(calls):
    s = fear_greed.summary(30)
    assert s["value"] == 23.5 and s["label"] == "extreme_fear" and s["label_en"] == "Extreme Fear"
    assert s["one_year_ago"] == 56.8
    comps = {c["key"]: c["value"] for c in s["components"]}
    assert comps["momentum"] == 3.1 and comps["bank_appetite"] is None
    assert all(c["label_tr"] and c["label_en"] for c in s["components"])
    assert s["history"][-1][0] == "2026-12-04"
    assert pd.Timestamp(s["history"][0][0]) >= pd.Timestamp("2026-11-04")
    assert [b["max"] for b in s["scale"]] == [24, 44, 55, 75, 100]


def test_summary_without_series_and_clamped(calls):
    assert "history" not in fear_greed.summary(0)
    assert "history.csv" not in calls  # seri istenmezse geçmiş indirilmez
    assert len(fear_greed.summary(10_000)["history"]) == len(DAYS)


def test_cache(calls):
    fear_greed.summary(30)
    fear_greed.summary(7)
    assert calls == ["latest.json", "history.csv"]


def test_custom_url(monkeypatch):
    monkeypatch.setenv("PM_FGI_URL", "https://example.com/fgi/")
    assert fear_greed.base_url() == "https://example.com/fgi"


@pytest.fixture
def client(tmp_path):
    from portfolio_models import store

    engine = store.make_engine(f"sqlite:///{tmp_path / 'p.db'}")
    return TestClient(api.create_app(api.Archive(engine=engine, market=lambda *a, **k: None), background=False))


def test_api_endpoint(client, calls):
    r = client.get("/api/fear-greed?days=7")
    assert r.status_code == 200
    body = r.json()
    assert body["value"] == 23.5 and len(body["history"]) <= 6
    assert "/api/fear-greed?days=30" in client.get("/api").json()["endpoints"]
    assert client.get("/api/fear-greed?days=abc").status_code == 400


def test_api_endpoint_unavailable(client, offline):
    r = client.get("/api/fear-greed")
    assert r.status_code == 503 and "unavailable" in r.json()["error"]


def test_mcp_tool(calls):
    assert m.get_bist_fear_greed(days=0)["label"] == "extreme_fear"

    async def names(ro):
        return {t.name for t in await m.build_server(read_only=ro).list_tools()}

    assert "get_bist_fear_greed" in asyncio.run(names(True))


def test_cli(calls, capsys):
    cli.main(["fear-greed", "--days", "3"])
    out = capsys.readouterr().out
    assert "23.5  Aşırı Korku" in out and "2026-12-04" in out and "Piyasa momentumu" in out
    cli.main(["fear-greed", "--json"])
    assert json.loads(capsys.readouterr().out)["value"] == 23.5


def test_cli_offline(offline):
    with pytest.raises(SystemExit):
        cli.main(["fear-greed"])

import pandas as pd
import pytest

from portfolio_models.holdings import KIND_BIST, KIND_FUND, KIND_GOLD, KIND_YAHOO, aggregate_trades, parse_trades
from portfolio_models.trades_io import export_csv, merge_trades, parse_trades_file, template_csv


def test_template_roundtrip():
    rows, warns = parse_trades_file(template_csv(), "sablon.csv")
    assert warns == [] and len(rows) == 7
    assert rows[0] == {"Tarih": "2025-01-15", "İşlem": "Al", "Tür": KIND_BIST, "Sembol": "THYAO",
                       "Adet": 100.0, "Fiyat": 290.5}
    assert rows[3]["Tür"] == KIND_GOLD and rows[3]["Sembol"] == ""
    trades, tw = parse_trades(rows)
    assert tw == [] and len(trades) == 7
    # dışa aktar -> tekrar içe aktar aynı sonucu verir
    again, _ = parse_trades_file(export_csv(rows), "export.csv")
    assert again == rows


def test_broker_style_statement():
    csv = (
        "İşlem Tarihi;Menkul;İşlem Tipi;Miktar;Ortalama Fiyat;Tutar;Komisyon\n"
        "05.01.2026;THYAO;Alış;100;298,40;29.840,00;5,97\n"
        "06.01.2026;ASELS;ALIŞ;50;121,10;6.055,00;1,21\n"
        "20.02.2026;THYAO;Satış;40;331,00;13.240,00;2,65\n"
        "toplam;;;;;49.135,00;\n"
    ).encode("cp1254")
    rows, warns = parse_trades_file(csv, "ekstre.csv")
    assert [(r["Sembol"], r["İşlem"], r["Adet"], r["Fiyat"]) for r in rows] == [
        ("THYAO", "Al", 100, 298.4), ("ASELS", "Al", 50, 121.1), ("THYAO", "Sat", 40, 331.0)]
    assert all(r["Tür"] == KIND_BIST for r in rows)
    assert len(warns) == 1  # toplam satırı
    summ, _ = aggregate_trades(parse_trades(rows)[0])
    assert summ["THYAO"].qty == 60


def test_english_excel_with_kind_column(tmp_path):
    pd.DataFrame({
        "Date": ["2026-01-05", "2026-01-06"], "Side": ["BUY", "SELL"], "Ticker": ["aapl", "AAPL"],
        "Quantity": [3, 1], "Price": [210.5, 220], "Asset type": ["ETF", "Yahoo"],
    }).to_excel(tmp_path / "t.xlsx", index=False)
    rows, warns = parse_trades_file((tmp_path / "t.xlsx").read_bytes(), "t.xlsx", default_kind=KIND_FUND)
    assert warns == []
    assert [(r["Tür"], r["Sembol"], r["İşlem"]) for r in rows] == [(KIND_YAHOO, "AAPL", "Al"), (KIND_YAHOO, "AAPL", "Sat")]


def test_missing_columns_message():
    with pytest.raises(ValueError, match="İşlem"):
        parse_trades_file(b"Tarih;Sembol;Adet;Fiyat\n01.01.2026;X;1;1\n", "x.csv")


def test_merge_skips_duplicates():
    rows, _ = parse_trades_file(template_csv(), "s.csv")
    merged, skipped = merge_trades(rows[:3], rows)
    assert len(merged) == 7 and skipped == 3


def test_statement_with_dividend_and_cash():
    csv = (
        "Tarih;İşlem;Sembol;Adet;Fiyat;Tutar\n"
        "02.01.2026;Para Yatırma;;;;50.000,00\n"
        "05.01.2026;Alış;THYAO;100;300;30.000,00\n"
        "15.05.2026;Temettü;THYAO;;;1.250,50\n"
        "01.06.2026;Para Çekme;;;;-5.000,00\n"
    ).encode("utf-8")
    rows, warns = parse_trades_file(csv, "x.csv")
    assert warns == []
    assert [(r["İşlem"], r["Tür"], r["Sembol"], r.get("Tutar")) for r in rows] == [
        ("Para yatır", "Nakit", "TRY", 50000.0), ("Al", KIND_BIST, "THYAO", None),
        ("Temettü", KIND_BIST, "THYAO", 1250.5), ("Para çek", "Nakit", "TRY", 5000.0)]


def test_german_and_english_statements():
    csv = (
        "Datum;Aktion;Art;Symbol;Stück;Preis;Betrag\n"
        "05.01.2026;Kauf;BIST-Aktie;THYAO;10;300;\n"
        "06.01.2026;Verkauf;BIST stock;THYAO;5;310;\n"
        "07.01.2026;Dividende;BIST-Aktie;THYAO;;;12,50\n"
        "08.01.2026;Einzahlung;Cash;EUR;;;1.000,00\n"
        "09.01.2026;Withdrawal;Cash;TRY;;;500\n"
    ).encode("utf-8")
    rows, warns = parse_trades_file(csv, "de.csv")
    assert warns == []
    assert [(r["İşlem"], r["Tür"], r["Sembol"]) for r in rows] == [
        ("Al", KIND_BIST, "THYAO"), ("Sat", KIND_BIST, "THYAO"), ("Temettü", KIND_BIST, "THYAO"),
        ("Para yatır", "Nakit", "EUR"), ("Para çek", "Nakit", "TRY")]


# Anonimleştirilmiş, elle yazılmış örnek: gerçek hesap verisi değildir.
IBKR_STATEMENT = """\
Statement,Header,Field Name,Field Value
Statement,Data,BrokerName,Interactive Brokers LLC
Statement,Data,Title,Activity Statement
Account Information,Header,Field Name,Field Value
Account Information,Data,Account,U0000000
Deposits & Withdrawals,Header,Currency,Settle Date,Description,Amount
Deposits & Withdrawals,Data,USD,2026-01-02,Electronic Fund Transfer,"5,000"
Deposits & Withdrawals,Data,USD,2026-03-10,Disbursement Initiated by Example User,-250
Deposits & Withdrawals,Data,Total,,,"4,750"
Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,C. Price,Proceeds,Comm/Fee,Basis,Realized P/L,MTM P/L,Code
Trades,Data,Order,Stocks,USD,VOO,"2026-01-05, 10:30:01","1,000",612.25,613,-612250,-1,612251,0,750,O
Trades,Data,Order,Stocks,USD,AAPL,"2026-01-06, 15:59:59",10,230.5,231,-2305,-1,2306,0,5,O
Trades,Data,ClosedLot,Stocks,USD,AAPL,2026-01-06,4,230.5,,,,922,,,
Trades,Data,Order,Stocks,USD,AAPL,"2026-02-20, 09:45:12",-4,241,240,964,-1,-922.2,40.8,4,C
Trades,SubTotal,,Stocks,USD,AAPL,,6,,,-1341,-2,1383.8,40.8,9,
Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,,Proceeds,Comm in USD,,,MTM in USD,Code
Trades,Data,Order,Forex,USD,EUR.USD,"2026-01-03, 08:00:00",-100,1.04,,104,-2,,,0,
Trades,Total,,Stocks,USD,,,,,,-613591,-3,613634,40.8,759,
Dividends,Header,Currency,Date,Description,Amount
Dividends,Data,USD,2026-02-12,AAPL(US0378331005) Cash Dividend USD 0.26 per Share (Ordinary Dividend),1.56
Dividends,Data,USD,2026-03-28,VOO(US9229083632) Cash Dividend USD 1.74 per Share (Ordinary Dividend),"1,740"
Dividends,Data,USD,2026-03-29,VOO(US9229083632) Cash Dividend USD 1.74 per Share (Ordinary Dividend - Reversal),-17.4
Dividends,Data,Total,,,1724.16
Withholding Tax,Header,Currency,Date,Description,Amount,Code
Withholding Tax,Data,USD,2026-02-12,AAPL(US0378331005) Cash Dividend USD 0.26 per Share - US Tax,-0.23,
"""


def test_interactive_brokers_statement():
    rows, warns = parse_trades_file(IBKR_STATEMENT.encode("utf-8"), "U0000000_2026.csv")
    assert [(r["Tarih"], r["İşlem"], r["Tür"], r["Sembol"], r["Adet"], r["Fiyat"], r.get("Tutar")) for r in rows] == [
        ("2026-01-02", "Para yatır", "Nakit", "USD", None, None, 5000.0),
        ("2026-03-10", "Para çek", "Nakit", "USD", None, None, 250.0),
        ("2026-01-05", "Al", KIND_YAHOO, "VOO", 1000.0, 612.25, None),
        ("2026-01-06", "Al", KIND_YAHOO, "AAPL", 10.0, 230.5, None),
        ("2026-02-20", "Sat", KIND_YAHOO, "AAPL", 4.0, 241.0, None),
        ("2026-02-12", "Temettü", KIND_YAHOO, "AAPL", None, None, 1.56),
        ("2026-03-28", "Temettü", KIND_YAHOO, "VOO", None, None, 1740.0),
    ]
    # Forex işlemi ve eksi (iptal) temettü atlanır ve bildirilir
    assert len(warns) == 2 and any("Forex" in w for w in warns) and any("Dividends" in w for w in warns)
    summ, _ = aggregate_trades(parse_trades(rows)[0])
    assert summ["AAPL"].qty == 6 and summ["VOO"].qty == 1000


def test_interactive_brokers_statement_without_trades():
    csv = "Statement,Header,Field Name,Field Value\nTrades,Header,DataDiscriminator,Asset Category,Symbol\n"
    with pytest.raises(ValueError, match="Interactive Brokers"):
        parse_trades_file(csv.encode(), "ibkr.csv")

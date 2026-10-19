"""Tester för pcn-report. Ingen score, ingen licensierad data."""
import sqlite3
from datetime import date

from krets.pcn_report import fetch_notices, group_sheets, render_html

TODAY = date(2026, 10, 3)


def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("""
        CREATE TABLE public_signal (
            sig_date TEXT, source TEXT, kind TEXT, mpn_hint TEXT,
            category_hint TEXT, title TEXT, url TEXT,
            PRIMARY KEY (sig_date, source, url)
        )
    """)
    c.executemany(
        "INSERT INTO public_signal VALUES (?,?,?,?,?,?,?)",
        [
            ("2026-10-01", "nxp", "pcn", "LPC1768", "MCU", "Die shrink <LPC>", "https://nxp.example/1"),
            ("2026-09-20", "nxp", "eol", "LPC2148", "MCU", "Last time buy", "https://nxp.example/2"),
            ("2026-09-15", "nxp", "pcn", None, "Power", "Fab move", "https://nxp.example/3"),
            ("2026-09-10", "vishay", "eol", "CRCW0603", None, "Resistor EOL", "https://vishay.example/1"),
            ("2026-08-01", "nxp", "pcn", "OLD1", "MCU", "För gammal", "https://nxp.example/old"),
            ("2026-10-02", "j2sourcing", "market_letter", None, "MCU", "Marknadsbrev", "https://j2.example/1"),
            ("2026-10-02", "j2sourcing", "eol", None, "MCU", "Microchip EOL i marknadsbrev", "https://j2.example/2"),
            ("2026-10-02", "trendforce", "eol", None, None, "EOL i pressmeddelande", "https://tf.example/1"),
            ("2026-10-02", "mouser", "eol", "X1", "MCU", "Licensierad", "https://mouser.example/1"),
        ],
    )
    return c


def test_fonster_typ_och_licensfilter():
    titles = {n.title for n in fetch_notices(_conn(), TODAY)}
    assert titles == {"Die shrink <LPC>", "Last time buy", "Fab move", "Resistor EOL"}


def test_ett_blad_per_tillverkare_och_kategori():
    sheets = group_sheets(fetch_notices(_conn(), TODAY))
    assert list(sheets) == [("nxp", "MCU"), ("nxp", "Power"), ("vishay", "Okategoriserad")]
    assert len(sheets[("nxp", "MCU")]) == 2


def test_html_utskrivbart_escapat_utan_poang():
    out = render_html(group_sheets(fetch_notices(_conn(), TODAY)), TODAY)
    assert out.count('<section class="sheet">') == 3
    assert "break-before: page" in out
    assert "Die shrink &lt;LPC&gt;" in out
    assert "Utgång (EOL)" in out
    assert "2026-09-04 till 2026-10-03" in out
    for forbidden in ("score", "poäng", "sannolikhet", "risk", "mouser", "fonts.googleapis"):
        assert forbidden not in out.lower()


def test_tom_period_ger_ett_blad():
    out = render_html({}, TODAY)
    assert out.count('<section class="sheet">') == 1
    assert "Inga PCN- eller utgångsmeddelanden" in out


def test_exakt_antal_kalenderdagar_och_inga_framtida_notiser():
    conn = _conn()
    conn.execute("DELETE FROM public_signal")
    for day in ("2026-09-03", "2026-09-04", "2026-10-02", "2026-10-03", "2026-10-04"):
        conn.execute("INSERT INTO public_signal VALUES (?,?,?,NULL,NULL,?,?)", (day, "nxp", "pcn", day, day))
    assert [n.title for n in fetch_notices(conn, TODAY, 30)] == ["2026-10-03", "2026-10-02", "2026-09-04"]
    assert [n.title for n in fetch_notices(conn, TODAY, 1)] == ["2026-10-03"]
    assert "2026-10-03 till 2026-10-03" in render_html({}, TODAY, 1)


def test_licensfilter_normaliserar_blanksteg_och_skiftlage():
    from krets.pcn_report import LICENSED_SOURCES

    conn = _conn()
    conn.execute("DELETE FROM public_signal")
    for source in LICENSED_SOURCES:
        conn.execute(
            "INSERT INTO public_signal VALUES (?,?,?,NULL,NULL,?,?)",
            (TODAY.isoformat(), f" {source.upper()} ", "eol", "Licensierad", source),
        )
    assert fetch_notices(conn, TODAY) == []


def test_endast_webblankar_ar_klickbara():
    from bs4 import BeautifulSoup

    from krets.pcn_report import Notice

    urls = ["javascript:alert(1)", "data:text/html,test", "msgid:test@example.invalid", "https://[",
            'https://nxp.example/?a=1&b="test"', "http://nxp.example/pcn"]
    notices = [Notice(TODAY, "<nxp>", "<MCU>", "pcn", "<MPN>", None, url) for url in urls]
    out = render_html(group_sheets(notices), TODAY)
    doc = BeautifulSoup(out, "html.parser")
    assert [a["href"] for a in doc.find_all("a")] == urls[-2:]
    assert doc.h1.get_text() == "<nxp>"
    assert doc.h2.get_text() == "<MCU>"
    assert "<MPN>" in doc.get_text()
    assert "msgid:test@example.invalid" in doc.get_text()


def test_ogiltigt_dagantal_stoppas_fore_databas(monkeypatch, tmp_path):
    import pytest

    from krets import pcn_report

    def forbidden():
        pytest.fail("Databasen får inte öppnas för ett ogiltigt dagantal")

    monkeypatch.setattr(pcn_report, "get_conn", forbidden)
    for days in (0, -1, 10**20):
        with pytest.raises(ValueError, match="dagar"):
            pcn_report.generate_report(tmp_path, days, TODAY)
        with pytest.raises(ValueError, match="dagar"):
            fetch_notices(None, TODAY, days)
        with pytest.raises(ValueError, match="dagar"):
            render_html({}, TODAY, days)
    assert not list(tmp_path.iterdir())


def test_kallreferens_syns_i_utskrift_aven_med_rubrik():
    from bs4 import BeautifulSoup

    from krets.pcn_report import Notice

    urls = ['https://nxp.example/pcn?a=1&b="x"', 'msgid:pcn@example.invalid', '<saknad länk>']
    notices = [Notice(TODAY, "nxp", "MCU", "pcn", None, "Ändrad kapsling", url) for url in urls]
    doc = BeautifulSoup(render_html(group_sheets(notices), TODAY), "html.parser")
    rows = doc.select("tbody tr")
    for row, url in zip(rows, urls, strict=True):
        assert "Ändrad kapsling" in row.get_text()
        assert url in row.get_text()
        assert row.select_one(".reference").get_text() == url
    assert len(doc.find_all("a")) == 1


def test_rapport_skrivs_och_anslutningen_stangs(monkeypatch, tmp_path):
    import pytest

    from krets import pcn_report

    conn = _conn()
    monkeypatch.setattr(pcn_report, "get_conn", lambda: conn)
    path = pcn_report.generate_report(tmp_path / "rapport", today=TODAY)
    assert path.name == "pcn-report-2026-10-03.html"
    assert "Die shrink &lt;LPC&gt;" in path.read_text(encoding="utf-8")
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        conn.execute("SELECT 1")


def test_anslutningen_stangs_vid_lasfel(monkeypatch, tmp_path):
    import pytest

    from krets import pcn_report

    conn = sqlite3.connect(":memory:")
    monkeypatch.setattr(pcn_report, "get_conn", lambda: conn)
    with pytest.raises(sqlite3.OperationalError):
        pcn_report.generate_report(tmp_path, today=TODAY)
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        conn.execute("SELECT 1")
    assert not list(tmp_path.iterdir())


def test_cli_skriver_rapport_och_avvisar_ogiltiga_dagar(monkeypatch, tmp_path, capsys):
    import pytest

    from krets import cli, pcn_report

    monkeypatch.setattr(cli, "_setup_logging", lambda: None)
    monkeypatch.setattr(pcn_report, "get_conn", _conn)
    assert cli.main(["pcn-report", "--out-dir", str(tmp_path), "--days", "30"]) == 0
    assert "HTML:" in capsys.readouterr().out
    assert len(list(tmp_path.glob("*.html"))) == 1
    with pytest.raises(SystemExit) as exc:
        cli.main(["pcn-report", "--days", "0"])
    assert exc.value.code == 2
    assert "Antalet dagar måste vara minst 1" in capsys.readouterr().err

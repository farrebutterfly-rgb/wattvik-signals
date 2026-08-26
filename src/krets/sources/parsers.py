"""Parsers per källa. Varje parser tar råtext (HTML/XML) och returnerar
Signal-objekt. Endast rubrik+länk+datum extraheras — aldrig artikeltext.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from ..signals import Signal, classify_kind, extract_category_hint, extract_mpn_hint

_TF_LINK_RE = re.compile(r"/presscenter/news/(\d{4})(\d{2})(\d{2})-(\d+)\.html")
_VISHAY_ROW_RE = re.compile(r"pcn-doc/(PCN-[A-Z0-9-]+)")
_VISHAY_DATE_RE = re.compile(r"([A-Z][a-z]{2}-\d{2}-\d{4})")


def _mk(source: str, kind_default: str, sig_date: date, title: str, url: str) -> Signal:
    title = " ".join(title.split())[:500]
    return Signal(
        sig_date=sig_date,
        source=source,
        kind=classify_kind(title, kind_default),
        title=title or None,
        url=url,
        mpn_hint=extract_mpn_hint(title),
        category_hint=extract_category_hint(title),
    )


def parse_rss(text: str, source: str, kind_default: str, today: date) -> list[Signal]:
    """Generisk RSS/Atom-parser: title + link + pubDate per item (regex-baserad
    för att undvika ET-namnrymdsbuggar)."""
    text = text.lstrip("\ufeff")
    out: list[Signal] = []
    blocks = re.split(r"</(?:item|entry)>", text, flags=re.IGNORECASE)
    for block in blocks:
        m = re.search(r"<(item|entry)(?:\s[^>]*)?>", block, re.IGNORECASE)
        if not m:
            continue
        block = block[m.start():]

        def _tag(name: str) -> str | None:
            m2 = re.search(rf"<{name}(?:\s[^>]*)?>(.*?)</{name}>", block, re.DOTALL | re.IGNORECASE)
            return m2.group(1).strip() if m2 else None

        title = _tag("title")
        link = _tag("link")
        if link is None:
            m_link = re.search(r'<link[^>]+href="([^"]+)"', block, re.IGNORECASE)
            link = m_link.group(1).strip() if m_link else None
        pub = _tag("pubDate") or _tag("published") or _tag("updated")
        sig_date = today
        if pub:
            try:
                sig_date = parsedate_to_datetime(pub).date()
            except (TypeError, ValueError):
                try:
                    sig_date = datetime.fromisoformat(pub.replace("Z", "+00:00")).date()
                except ValueError:
                    sig_date = today
        if title and link:
            out.append(_mk(source, kind_default, sig_date, title, link))
    return out


def parse_vishay_pcn(text: str, source: str, kind_default: str, today: date) -> list[Signal]:
    """Vishay PCN-söklista: <tr>-rader med pcn-doc-länk, kategori, datum."""
    soup = BeautifulSoup(text, "html.parser")
    out: list[Signal] = []
    for row in soup.find_all("tr"):
        a = row.find("a", href=_VISHAY_ROW_RE)
        if not a:
            continue
        pcn_id = _VISHAY_ROW_RE.search(a["href"]).group(1)
        cells = [c.get_text(" ", strip=True) for c in row.find_all("td")]
        sig_date = today
        for cell in cells:
            m = _VISHAY_DATE_RE.search(cell)
            if m:
                try:
                    sig_date = datetime.strptime(m.group(1), "%b-%d-%Y").date()
                    break
                except ValueError:
                    continue
        title = " — ".join(c for c in cells if c and not _VISHAY_DATE_RE.search(c))[:500]
        url = "https://vishay.com" + a["href"] if a["href"].startswith("/") else a["href"]
        sig = _mk(source, kind_default, sig_date, title or pcn_id, url)
        out.append(Signal(**{**sig.__dict__, "mpn_hint": pcn_id}))
    return out


def parse_trendforce(text: str, source: str, kind_default: str, today: date) -> list[Signal]:
    """TrendForce presslista: /presscenter/news/YYYYMMDD-<id>.html (datum i URL)."""
    soup = BeautifulSoup(text, "html.parser")
    out: list[Signal] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        m = _TF_LINK_RE.search(a["href"])
        if not m:
            continue
        url = a["href"]
        if url in seen:
            continue
        seen.add(url)
        y, mo, d, _id = m.groups()
        try:
            sig_date = date(int(y), int(mo), int(d))
        except ValueError:
            sig_date = today
        title = a.get_text(" ", strip=True)
        if not title:
            continue
        full = url if url.startswith("http") else "https://www.trendforce.com" + url
        out.append(_mk(source, kind_default, sig_date, title, full))
    return out


def parse_globx(text: str, source: str, kind_default: str, today: date) -> list[Signal]:
    """GlobX-blogg: artikellänkar under /blog/ (utom kategorisidor)."""
    soup = BeautifulSoup(text, "html.parser")
    skip = {"buyers-guides", "compliance-quality", "component-lifecycle",
            "components-guide", "supply-chain-insight", ""}
    out: list[Signal] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        m = re.search(r"(?:https://globx\.eu)?/blog/([a-z0-9][a-z0-9-]+)/?$", href)
        if not m or m.group(1) in skip:
            continue
        full = href if href.startswith("http") else "https://globx.eu" + href
        if full in seen:
            continue
        seen.add(full)
        title = a.get_text(" ", strip=True)
        if len(title) < 10:
            continue
        out.append(_mk(source, kind_default, today, title, full))
    return out


PARSERS = {
    "rss": parse_rss,
    "vishay": parse_vishay_pcn,
    "trendforce": parse_trendforce,
    "globx": parse_globx,
}

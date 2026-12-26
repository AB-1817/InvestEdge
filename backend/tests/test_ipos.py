"""IPOs: SEBI's lists, the facts read from abridged prospectuses, and the pages built on them. No live calls."""
import asyncio
from datetime import date

import pytest
from fastapi.testclient import TestClient

from db.ipo_repo import IpoRepository
from ipos import prospectus, sebi, service
from main import app

COVER = """
SAMPLE CABLES LIMITED
DETAILS OF THE OFFER TO THE PUBLIC
TYPE FRESH ISSUE SIZE OFFER FOR SALE SIZE TOTAL OFFER SIZE ELIGIBILITY AND RESERVATION
Fresh Issue and
Offer for Sale
Up to [●] Equity Shares
of face value of ₹ 5 each
aggregating up to ₹ {fresh} million
Up to [●] Equity Shares of face value of ₹ 5 each aggregating up to ₹ 500.00 million
Up to [●] Equity Shares of face value of ₹ 5 each aggregating up to ₹ {total} million
The Offer is being made pursuant to Regulation 6(1)
RISKS IN RELATION TO THE FIRST OFFER
The Equity Shares are proposed to be listed on BSE Limited (“BSE”) and National Stock Exchange of India Limited (“NSE”).
REGISTRAR TO THE OFFER
KFin Technologies Limited
BID/OFFER PROGRAMME
ANCHOR INVESTOR BIDDING DATE OPENS AND CLOSES ON* Thursday, December 24, 2026
BID/OFFER OPENS ON {opens} BID/ OFFER CLOSES ON {closes}^
"""
BODY = """
1. Summary of the primary business
a. Business Overview
We make conductors and cables for transmission lines, railways and industry, and sell them in twenty countries across five continents.
b. Industries served
Power.
2. Summary of the Industry
3. Promoters
4. Objects of the Offer
(₹ in million)
Sr. No. Particulars Estimated amount
1. Repayment, in full or in part, of certain
borrowings availed by our Company 700.00
2. General corporate purposes(1) [●]
Total [●]
5. Pre-Offer and post-Offer shareholding
6. Summary of Restated Financial Information
as at and for the six months ended September 30, 2026 and for the Fiscals 2026, 2025 and 2024:
(₹ in million)
Net Worth(1) 1,817.73 1,374.49 1,085.80 (89.52)
Revenue from
operations 6,468.44 6,147.69 6,304.24 4,877.51
Profit after tax 442.30 289.29 297.72 {pat}
7. Summary of Key Performance Indicators
8. Risk Factors
1. We depend on a few customers for
most of our revenue.
2. Our plants are all in one state, so a local disruption could stop production.
3. We have borrowed heavily and may not be able to repay on time.
10. Board of Directors and Key Managerial Personnel
11. Auditor Qualifications
There are no qualifications in the audit reports for the periods covered.
12. Summary table of outstanding litigations
"""


def doc(fresh="1,000.00", total="1,500.00", opens="Monday, December 28, 2026", closes="Wednesday, December 30,2026", pat="267.40"):
    return COVER.format(fresh=fresh, total=total, opens=opens, closes=closes) + BODY.format(pat=pat)


def row(day, title, n, pdf=True):
    short = f" <br><a href= 'https://www.sebi.gov.in/sebi_data/commondocs/x%20{n}_p.pdf' style=color:#000000> Abridged Prospectus</a>" if pdf else ""
    return f'<tr role="row"> <td>{day}</td> <td><a href="https://www.sebi.gov.in/filings/public-issues/dec-2026/x_{n}.html"  target="_blank" title="{title}{short}" class="points"> {title}{short}</a></td></tr>'


LISTS = {
    "draft": row("Dec 02, 2026", "Later Foods Limited – DRHP", 1) + row("Jun 01, 2026", "Sample Cables Limited - UDRHP - 1", 2),
    "rhp": row("Dec 21, 2026", "Sample Cables Limited- RHP", 3) + row("Dec 22, 2026", "Sample Cables Limited - Corrigendum to RHP", 4, pdf=False),
    "prospectus": row("Dec 14, 2026", "Older &amp; Sons Limited - Prospectus", 5, pdf=False),
}


@pytest.fixture(autouse=True)
def feed(monkeypatch):
    monkeypatch.setattr(service, "_locks", {})
    monkeypatch.setattr(service, "_failed", {})
    monkeypatch.setattr(service, "today", lambda: date(2026, 12, 26))
    monkeypatch.setattr(sebi, "fetch_list", lambda stage: sebi.parse_list(LISTS[stage], stage))
    monkeypatch.setattr(sebi, "fetch_pdf", lambda url: b"%PDF")
    monkeypatch.setattr(prospectus, "read_text", lambda data: doc())


@pytest.fixture
def client():
    return TestClient(app)


def read_all():
    async def go():
        await service.refresh()
        for r in await IpoRepository.unread(prospectus.VERSION, 60):
            await service.read_document(r)
    asyncio.run(go())


# ── Reading the document ──────────────────────────────────────────────────────

def test_facts_from_the_prescribed_format():
    f = prospectus.parse(doc())
    assert f["dates"] == {"opens": "2026-12-28", "closes": "2026-12-30", "anchor": "2026-12-24"}
    assert f["size"] == {"mode": "both", "fresh_crore": 100.0, "sale_crore": 50.0, "total_crore": 150.0}
    assert f["objects"] == [{"name": "Repayment, in full or in part, of certain borrowings availed by our Company", "crore": 70.0},
                            {"name": "General corporate purposes", "crore": None}]
    assert f["financials"] == {"years": [2026, 2025, 2024], "unit": "crore", "rows": {
        "revenue": [614.77, 630.42, 487.75], "profit": [28.93, 29.77, 26.74], "net_worth": [137.45, 108.58, -8.95]}}
    assert f["risks"] == ["We depend on a few customers for most of our revenue.", "Our plants are all in one state, so a local disruption could stop production.", "We have borrowed heavily and may not be able to repay on time."]
    assert f["exchanges"] == ["NSE", "BSE"] and f["registrar"] == "KFin Technologies" and f["face_value"] == 5
    assert f["business"].startswith("We make conductors") and f["auditor"].startswith("There are no qualifications")


def test_what_does_not_add_up_is_left_out():
    assert prospectus.parse(doc(total="9,000.00"))["size"] == {"mode": "both"}
    # A number split across lines leaves a stray digit: the profit row goes, the rest stays.
    assert "profit" not in prospectus.parse(doc(pat="267.40 3"))["financials"]["rows"]
    assert prospectus.parse(doc(opens="[●]", closes="[●]"))["dates"] == {}
    assert prospectus.parse(doc(closes="Wednesday, March 30, 2027"))["dates"] == {}


def test_headings_without_numbers_are_still_found():
    import re
    text = re.sub(r"(?m)^\d{1,2}\. (?=Summary|Objects|Risk|Auditor)", "", doc())
    f = prospectus.parse(text)
    assert f["financials"]["rows"]["revenue"][0] == 614.77 and len(f["risks"]) == 3


def test_names_are_never_shown_as_risks():
    """In a file without section numbers, the board of directors once followed straight on from the risks."""
    names = "Risk Factors\nFor details see page 30.\n1. A B Kumar Independent Director of the Company\n2. C D Rao Managing Director and Chief Executive\n3. E F Shah Non-Executive Nominee Director\n"
    assert prospectus.risks(names) == []


# ── SEBI's lists ──────────────────────────────────────────────────────────────

def test_list_rows_become_filings():
    rhp, fix = sebi.parse_list(LISTS["rhp"], "rhp")
    assert (rhp.company, rhp.slug, rhp.kind, rhp.sebi_id) == ("Sample Cables Limited", "sample-cables", "document", 3)
    assert fix.kind == "update" and fix.pdf_url is None
    assert sebi.parse_list(LISTS["prospectus"], "prospectus")[0].slug == "older-and-sons"
    assert sebi.parse_list(row("Dec 15, 2026", "Moved Limited - Prospectus", 9), "rhp")[0].stage == "prospectus"


def test_only_sebi_documents_are_downloaded(monkeypatch):
    monkeypatch.undo()
    for url in ("https://example.com/a.pdf", "http://www.sebi.gov.in/a.pdf", "https://www.sebi.gov.in.evil.test/a.pdf"):
        with pytest.raises(sebi.IposUnavailable):
            sebi.fetch_pdf(url)


# ── Pages ─────────────────────────────────────────────────────────────────────

def test_one_entry_per_company_with_its_stage(client):
    read_all()
    d = client.get("/api/ipos").json()
    got = {i["slug"]: i for i in d["ipos"]}
    assert set(got) == {"sample-cables", "later-foods", "older-and-sons"}
    cables = got["sample-cables"]
    assert (cables["phase"], cables["opens"], cables["updates"], cables["reading"]) == ("upcoming", "2026-12-28", 1, "read")
    assert got["later-foods"]["phase"] == "draft" and got["older-and-sons"]["phase"] == "closed"
    assert d["source"] == "SEBI" and d["as_of"]


@pytest.mark.parametrize("day,phase", [(27, "upcoming"), (28, "open"), (30, "open"), (31, "closed")])
def test_phase_follows_the_bid_dates(client, monkeypatch, day, phase):
    read_all()
    monkeypatch.setattr(service, "today", lambda: date(2026, 12, day))
    assert client.get("/api/ipos/sample-cables").json()["phase"] == phase


def test_detail_lists_every_filing_and_names_the_document_read(client):
    read_all()
    d = client.get("/api/ipos/sample-cables").json()
    assert [f["kind"] for f in d["filings"]] == ["update", "document", "document"]
    assert d["read_from"]["filed_on"] == "2026-12-21" and d["facts"]["size"]["total_crore"] == 150
    assert client.get("/api/ipos/nobody").status_code == 404
    assert client.get("/api/ipos", headers={"Authorization": ""}).status_code == 401


def test_a_damaged_document_is_reported_not_guessed(client, monkeypatch):
    def broken(_data):
        raise ValueError("bad pdf")
    monkeypatch.setattr(prospectus, "read_text", broken)
    read_all()
    d = client.get("/api/ipos/sample-cables").json()
    assert d["reading"] == "unreadable" and d["facts"] is None and d["phase"] == "dates_unknown"
    assert d["filings"]


def test_a_failed_download_is_tried_again_later(client, monkeypatch):
    def down(_url):
        raise sebi.IposUnavailable("down")
    monkeypatch.setattr(sebi, "fetch_pdf", down)
    read_all()
    assert client.get("/api/ipos/sample-cables").json()["reading"] == "failed"
    monkeypatch.setattr(sebi, "fetch_pdf", lambda url: b"%PDF")
    monkeypatch.setattr(service, "_failed", {})
    read_all()
    assert client.get("/api/ipos/sample-cables").json()["reading"] == "read"


def test_sebi_down(client, monkeypatch):
    def down(_stage):
        raise sebi.IposUnavailable("down")
    good = sebi.fetch_list
    monkeypatch.setattr(sebi, "fetch_list", down)
    r = client.get("/api/ipos")
    assert r.status_code == 503 and r.json()["detail"]["status"] == "unavailable"
    # One list failing keeps the other two; with everything down later, what was stored is still served.
    monkeypatch.setattr(sebi, "fetch_list", lambda s: down(s) if s == "draft" else good(s))
    assert client.get("/api/ipos").json()["ipos"]
    monkeypatch.setattr(sebi, "fetch_list", down)
    assert client.get("/api/ipos").json()["ipos"]

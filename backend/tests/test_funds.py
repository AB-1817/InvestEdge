"""Mutual funds: AMFI's files, category merging, rankings, NAV arithmetic and saved funds. No live calls."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import routes_funds
from funds import amfi, history, metrics
from funds.amfi import FundDirectory, FundsUnavailable
from funds.categories import classify
from main import app
from testing_auth import make_token

TODAY = date(2026, 12, 24)


def _line(code, name, plan, option, nav, d):
    return f"{code};INF{code};-;{name};{plan};{option};{nav};{d:%d-%b-%Y}"


OLD, NEW = "Open Ended Schemes(Equity Scheme - Flexi Cap Fund)", "Open Ended Schemes(Equity Schemes - Flexi Cap Fund)"
LIQUID, INDEX = "Open Ended Schemes(Debt Scheme - Liquid Fund)", "Open Ended Schemes(Other Scheme - Index Funds)"


def _latest():
    out = ["Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date", "", OLD, "", "Alpha Mutual Fund", ""]
    for i in range(6):
        out.append(_line(100 + i, f"Alpha{i} Flexi Cap Fund", "Direct Plan", "Growth", 110 + i, TODAY))
    out += [_line(200, "Alpha0 Flexi Cap Fund", "Regular Plan", "Growth Option", 105, TODAY),
            _line(201, "Alpha0 Flexi Cap Fund", "Direct Plan", "IDCW", 50, TODAY),
            _line(202, "Gone Flexi Cap Fund", "Direct Plan", "Growth", 10, TODAY - timedelta(days=400)),
            _line(203, "Blank Flexi Cap Fund", "Direct Plan", "Growth", "N.A.", TODAY)]
    out += [NEW, "Beta Mutual Fund", _line(300, "Beta Flexi Cap Fund", "Direct Plan", "GROWTH", 150, TODAY),
            _line(301, "Beta New Flexi Cap Fund", "Direct Plan", "GROWTH", 12, TODAY)]
    out += [LIQUID, "Beta Mutual Fund", _line(400, "Beta Liquid Fund", "Direct Plan", "Growth", 11, TODAY)]
    out += [INDEX, "Beta Mutual Fund", _line(500, "Beta Nifty 50 Index Fund", "Direct Plan", "Growth", 20, TODAY)]
    return out


def _ranged(start, end):
    # The range file orders its columns differently but keeps code first and NAV, date last.
    rows = [OLD.replace("(", " ( "), "Alpha Mutual Fund"]
    navs = {**{100 + i: 100 for i in range(6)}, 200: 100, 201: 55, 300: 100, 400: 100, 500: 10}
    for code, nav in navs.items():
        rows.append(f"{code};x;p;o;i;;{nav};{end - timedelta(days=1):%d-%b-%Y}")
    return rows


@pytest.fixture(autouse=True)
def funds(monkeypatch):
    monkeypatch.setattr(amfi, "MIN_SCHEMES", 5)
    # The fixture industry is tiny, so the "too few to trust" floor is lowered with it.
    d = FundDirectory(_latest, _ranged)
    monkeypatch.setattr(amfi, "MIN_HISTORY", 5)
    monkeypatch.setattr(routes_funds, "directory", d)
    return d


@pytest.fixture
def client():
    return TestClient(app)


def test_old_and_new_sebi_names_are_one_category():
    assert classify(OLD) == classify(NEW)
    assert classify("Open Ended Schemes(Debt Scheme - Low Duration Fund)") == classify("Open Ended Schemes(Income/Debt Oriented Schemes - Ultra Short to Short Term Fund)")
    assert classify("Open Ended Schemes ( Hybrid Schemes - Balanced Advantage Fund/ Dynamic Asset Allocation )").name == "Balanced advantage"
    assert not classify(INDEX).rankable
    assert not classify("Close Ended Schemes(Income)").rankable
    assert not classify("Open Ended Schemes(Something SEBI adds next year)").rankable


def test_ranking_counts_each_fund_once_and_orders_by_return(client):
    d = client.get("/api/funds/rankings", params={"category": "Flexi cap", "period": "1y"}).json()
    assert [f["name"] for f in d["funds"]][:2] == ["Beta Flexi Cap Fund", "Alpha5 Flexi Cap Fund"]
    assert [f["rank"] for f in d["funds"]] == [1, 2, 3, 4, 5, 6, 7]
    assert {f["plan"] for f in d["funds"]} == {"direct"}
    assert d["without_history"] == 1                                   # Beta New has no NAV a year ago
    assert d["source"] == "AMFI" and d["as_of"] == "2026-12-24"


def test_unlike_funds_are_not_ranked(client):
    d = client.get("/api/funds/rankings", params={"category": "Index funds"}).json()
    assert d["status"] == "not_ranked" and d["funds"] == [] and d["reason"]
    assert client.get("/api/funds/rankings", params={"category": "Nope"}).status_code == 404


def test_a_change_of_unit_value_is_never_reported_as_a_loss(client):
    """The liquid fund's NAV went from 100 to 11 because its units were split, not because it lost 89%."""
    assert client.get("/api/funds/400").json()["returns"] == {}


def test_payout_options_and_dead_schemes_get_no_return(client):
    assert client.get("/api/funds/201").json()["returns"] == {}
    assert client.get("/api/funds/202").status_code == 404
    assert client.get("/api/funds/203").status_code == 404


def test_detail_has_standing_and_the_cost_of_the_regular_plan(client):
    d = client.get("/api/funds/200").json()
    gap = d["plan_gap"]
    assert gap["direct_code"] == 100 and gap["gap"] == pytest.approx(gap["direct_pct"] - gap["regular_pct"], abs=0.01) and gap["gap"] > 0
    assert client.get("/api/funds/300").json()["standing"]["1y"]["rank"] == 1
    assert {v["code"] for v in d["variants"]} == {100, 200, 201}


def test_search_lists_a_fund_once(client):
    r = client.get("/api/funds/search", params={"q": "alpha0 flex"}).json()["results"]
    assert [x["code"] for x in r] == [100]


def test_a_failed_refresh_keeps_the_last_list_and_a_failed_first_load_says_so(funds, client, monkeypatch):
    before = len(funds.schemes())
    funds._latest = lambda: ["<html>busy</html>"]
    funds._loaded = funds._tried = -1e9
    assert len(funds.schemes()) == before
    monkeypatch.setattr(routes_funds, "directory", FundDirectory(lambda: ["<html>busy</html>"], _ranged))
    r = client.get("/api/funds/categories")
    assert r.status_code == 503 and r.json()["detail"]["status"] == "unavailable"


# ── Arithmetic ────────────────────────────────────────────────────────────────

def _navs(days, f):
    return [(TODAY - timedelta(days=days - i), f(i)) for i in range(days + 1)]


def test_sip_and_xirr_on_a_steady_fund():
    navs = _navs(5 * 366, lambda i: 100 * 1.12 ** (i / 365.25))
    s = metrics.sip(navs, 5)
    assert s["invested"] == 600_000
    assert s["yearly_pct"] == pytest.approx(12, abs=0.1)
    assert metrics.sip(navs[-400:], 5) is None                         # not enough history: no figure
    r = metrics.rolling(navs, 3)
    assert r["worst"] == pytest.approx(12, abs=0.1) and r["loss_share"] == 0


def test_worst_fall_reports_recovery():
    v = [100, 120, 90, 100, 121]
    f = metrics.worst_fall([(TODAY + timedelta(days=i), x) for i, x in enumerate(v)])
    assert f["pct"] == -25 and f["recovered"] == (TODAY + timedelta(days=4)).isoformat()


def test_history_starts_after_a_unit_change_and_must_match_amfi(funds):
    navs = [(TODAY - timedelta(days=3), 1000.0), (TODAY - timedelta(days=2), 100.0), (TODAY, 101.0)]
    assert history.after_unit_change(navs) == navs[1:]
    s = funds.schemes()[100]
    assert history.agrees([(TODAY, s.nav)], s)
    assert not history.agrees([(TODAY, s.nav * 1.05)], s)
    assert not history.agrees([], s)


def test_history_endpoint(client, monkeypatch):
    monkeypatch.setattr(history, "fetch", lambda s: _navs(1500, lambda i: 100 + i / 100))
    d = client.get("/api/funds/100/history?range=1y").json()
    assert d["worst_fall"] is None and len(d["series"]) <= 400 and [x["years"] for x in d["sip"]] == [1, 3]
    assert client.get("/api/funds/201/history").json()["payouts_excluded"] is True

    def _down(_s):
        raise FundsUnavailable("down")
    monkeypatch.setattr(history, "fetch", _down)
    assert client.get("/api/funds/100/history").status_code == 503
    assert client.get("/api/funds/100").status_code == 200             # the rest of the page still works


# ── Saved funds ───────────────────────────────────────────────────────────────

def test_saved_funds_are_valued_private_and_validated(client):
    assert client.get("/api/me/funds").json()["status"] == "empty"
    body = {"funds": [{"code": 200, "units": 10.5, "avg_nav": 100}, {"code": 400, "units": 100, "avg_nav": 10}]}
    assert client.put("/api/me/funds", json=body).status_code == 200
    d = client.get("/api/me/funds").json()
    assert d["summary"]["value"] == pytest.approx(10.5 * 105 + 1100)
    assert d["funds"][0]["gain"] == 52.5 and d["funds"][0]["plan_gap"]["gap"] > 0
    assert sum(m["pct"] for m in d["mix"]["group"]) == pytest.approx(100, abs=0.2)
    other = {"Authorization": f"Bearer {make_token(sub='22222222-2222-2222-2222-222222222222')}"}
    assert client.get("/api/me/funds", headers=other).json()["funds"] == []
    assert client.get("/api/me/funds", headers={"Authorization": ""}).status_code == 401
    for bad in ([{"code": 999, "units": 1, "avg_nav": 1}], [{"code": 100, "units": 0, "avg_nav": 1}],
                [{"code": 100, "units": 1, "avg_nav": 1}] * 2):
        assert client.put("/api/me/funds", json={"funds": bad}).status_code == 422
    assert len(client.get("/api/me/funds").json()["funds"]) == 2       # refused saves change nothing


def test_a_scheme_that_closed_is_listed_not_valued_at_zero(client, funds):
    client.put("/api/me/funds", json={"funds": [{"code": 100, "units": 1, "avg_nav": 100}, {"code": 400, "units": 1, "avg_nav": 10}]})
    del funds._schemes[400]
    d = client.get("/api/me/funds").json()
    assert [x["code"] for x in d["no_nav"]] == [400] and d["summary"]["value"] == 110
    assert client.put("/api/me/funds", json={"funds": [{"code": 400, "units": 2, "avg_nav": 10}]}).status_code == 200

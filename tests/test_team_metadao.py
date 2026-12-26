"""Session d1 (12/12/2026): the teams' own metadao.fi company pages, read by hand, beside their Blockworks filings.

registry/team.json keeps the two sources apart; collector/facts.py gives the model what the team says only as "the team says";
collector/summaries.py refuses a sentence that cites it without saying so. No network."""
import json
import os
import re
import sys
from collections import Counter

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "collector"))
import facts as fx  # noqa: E402
import summaries as sm  # noqa: E402

PATH = os.path.join(HERE, "..", "registry", "team.json")
PAGE = "https://metadao.fi/companies/"
BLOCKWORKS = "https://app.blockworks.com/"
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _teams():
    return json.loads(open(PATH, encoding="utf-8").read())["teams"]


def _site_mints():
    return {r["base_mint"]: r["metadata_symbol"] for r in fx.site_companies(fx.load_inputs())}


# --- registry/team.json -------------------------------------------------------------------------------------------------

# live_counts: a new raise lands before anyone has read its team page by hand. The site says "Not checked yet" for it, so this is a
# reminder to add it to registry/team.json, not a reason to stop the daily snapshot (it did, 19-26 Dec 2026: FOLIO, then SLIK).
@pytest.mark.live_counts
def test_every_company_on_the_site_has_an_entry_with_a_metadao_reading():
    teams, site = _teams(), _site_mints()
    missing = sorted(sym for mint, sym in site.items() if mint not in teams or "metadao" not in teams[mint])
    assert missing == [], missing
    for mint, sym in site.items():
        assert teams[mint]["ticker"] == sym, mint


def test_the_reading_of_12_december_counts_as_in_the_notes():
    # erevna/31-omades.md: 35 companies -> 13 named / 14 none_named / 8 page_not_found (COPE DFD FINAL NECTAR ORENDAL POKER TSET ZKFG)
    t = _teams()
    assert Counter(v["metadao"]["status"] for v in t.values()) == {"named": 13, "none_named": 14, "page_not_found": 8}
    assert sorted(v["ticker"] for v in t.values() if v["metadao"]["status"] == "page_not_found") == \
        ["COPE", "DFD", "FINAL", "NECTAR", "ORENDAL", "POKER", "TSET", "ZKFG"]


def test_each_metadao_block_names_its_page_date_and_source():
    for mint, t in _teams().items():
        m, who = t["metadao"], f"{t['ticker']} ({mint})"
        assert DAY.match(m["read"]), who
        assert m["source"] == f"metadao.fi company page (About), read by hand {m['read']}", who
        if m["status"] == "page_not_found":
            assert m["page"] is None and m["tried"] and all(u.startswith(PAGE) for u in m["tried"]), who
            assert not m["people"] and not m["says"], who
        else:
            assert m["page"].startswith(PAGE) and len(m["page"]) > len(PAGE), who
        assert bool(m["people"]) == (m["status"] == "named"), who
        names = {p["name"] for p in m["people"]}
        for p in m["people"]:
            assert p["name"].strip(), who
            assert p["role"] is None or p["role"].strip(), who   # null = the page gives no role; never an empty string
            assert all(u.startswith("https://") for u in p["links"]), who
        for s in m["says"]:
            assert s["text"].strip() and (s["who"] is None or s["who"] in names), who
        for link in m["links"]:
            assert link["label"].strip() and link["url"].startswith("https://"), who


def test_the_filing_and_the_page_are_both_kept_where_they_differ():
    # Nobody chooses: CRED's filing spells 'Bhalereao' and 'Bhalerao'; the page writes 'Shrikant (Shri) Bhalerao'. GANG's filing
    # names 'Tim Williams' and 'Jason Heron'; the page names 'Timothy Williams' and not Jason Heron. RAWR: filing CEO Aleksandar
    # Pavlovic, page CEO Sora.
    t = {v["ticker"]: v for v in _teams().values()}
    def filing(s): return {p["name"] for p in t[s]["people"]}
    def page(s): return {p["name"] for p in t[s]["metadao"]["people"]}
    assert {"Shrikant Bhalereao", "Shrikant Bhalerao"} <= filing("CRED") and "Shrikant (Shri) Bhalerao" in page("CRED")
    assert {"Tim Williams", "Jason Heron"} <= filing("GANG") and "Timothy Williams" in page("GANG") and "Jason Heron" not in page("GANG")
    assert "Aleksandar Pavlovic" in filing("RAWR") and "Sora" in page("RAWR")
    assert t["CRED"]["filing"].startswith(BLOCKWORKS) and t["CRED"]["metadao"]["page"].startswith(PAGE)


def test_a_company_never_looked_up_on_blockworks_is_not_checked_not_no_filing():
    for t in _teams().values():
        if t["status"] == "not_checked":
            assert t["filing"] is None and t["people"] == [], t["ticker"]
    assert sum(t["status"] == "not_checked" for t in _teams().values()) == 19


# --- collector/facts.py -------------------------------------------------------------------------------------------------

NAMED = {"company": "X", "ticker": "XX", "status": "named", "filing": BLOCKWORKS + "projects/x/disclosures",
         "people": [{"name": "Ann Lee", "title": "CEO", "table": "Labs / DevCo"}],
         "metadao": {"source": "s", "read": "2026-12-12", "status": "named", "page": PAGE + "x", "tried": [],
                     "people": [{"name": "Ann (@ann2)", "role": None, "links": []}, {"name": "Bo", "role": "CTO", "links": []}],
                     "says": [{"who": "Bo", "text": "10+ years at Foo."}, {"who": None, "text": "$5M revenue in 2026."}],
                     "links": [], "note": None}}


def _by_id(facts):
    return {f["id"]: f for f in facts}


def test_both_sources_reach_the_model_as_facts_of_their_own():
    f = _by_id(fx.team_facts("XX", NAMED, "site:company/M/"))
    assert f["XX.team"]["text"] == "The team's own Blockworks filing names: Ann Lee (CEO)."
    assert f["XX.team_page"]["text"] == "The team's own company page on metadao.fi, read on 12 December 2026, names: Ann (@ann2); Bo (CTO)."
    assert f["XX.team_page"]["url"] == PAGE + "x"
    assert {"Ann (@ann2)", "Bo", "CTO", "12 December 2026"} <= set(f["XX.team_page"]["display_values"])


def test_what_the_team_says_is_given_as_the_team_says_with_no_value_to_copy():
    s = _by_id(fx.team_facts("XX", NAMED, "site:company/M/"))["XX.team_says"]
    assert s["kind"] == fx.TEAM_SAYS_KIND == "team_says"
    assert s["text"].startswith("The team says on its metadao.fi company page, and this site has not checked it: ")
    assert "Bo: 10+ years at Foo" in s["text"] and "$5M revenue in 2026" in s["text"]
    assert s["display_values"] == []   # no figure of it may be copied: "$5M", "10+", "2026" are refused by code
    assert s["for_model"] is True and s["url"] == PAGE + "x"


def test_a_page_not_found_and_a_filing_not_checked():
    t = {"ticker": "YY", "status": "not_checked", "filing": None, "people": [],
         "metadao": {"read": "2026-12-12", "status": "page_not_found", "page": None, "tried": [PAGE + "yy"], "people": [],
                     "says": [], "links": [], "note": "x"}}
    f = fx.team_facts("YY", t, "site:company/M/")
    assert [x["id"] for x in f] == ["YY.team_page"]   # nothing said about a filing nobody looked for
    assert f[0]["text"] == "No company page for this project was found on metadao.fi on 12 December 2026."
    assert f[0]["url"] == "site:company/M/"
    nf = fx.team_facts("ZZ", {**t, "status": "no_filing_found"}, "site:company/M/")
    assert _by_id(nf)["ZZ.team"]["text"] == "No Blockworks filing by the issuer was found."
    assert fx.team_facts("QQ", None, "p")[0]["text"].startswith("The site has not recorded this project's team yet")


@pytest.mark.live_counts
def test_the_real_data_gives_every_company_a_page_fact_and_the_claims_as_the_team_says():
    items = fx.company_items(fx.load_inputs())
    teams = _teams()
    for it in items:
        ids = {f["id"]: f for f in it["facts"]}
        assert f"{it['symbol']}.team_page" in ids, it["symbol"]
        says = teams[it["id"]]["metadao"]["says"]
        assert (f"{it['symbol']}.team_says" in ids) == bool(says), it["symbol"]
        if says:
            f = ids[f"{it['symbol']}.team_says"]
            assert f["text"].startswith("The team says") and f["display_values"] == [it["symbol"]]
    assert sum(any(f["kind"] == "team_says" for f in it["facts"]) for it in items) == 17


# --- collector/summaries.py: one rule ------------------------------------------------------------------------------------

def _check(text):
    facts = _by_id(fx.team_facts("XX", NAMED, "site:company/M/"))
    return sm.check_text(text, ["XX.team_says"], facts, 270)


def test_a_sentence_that_cites_what_the_team_says_must_say_the_team_says_it():
    assert _check("Bo worked at Foo.") is not None
    assert "without saying that the team says it" in _check("Bo worked at Foo.")
    assert _check("The team says Bo worked at Foo.") is None
    assert _check("According to the team, Bo worked at Foo.") is None
    assert _check("Bo stated that he worked at Foo.") is None


def test_no_figure_of_what_the_team_says_can_be_copied():
    assert "not in the cited facts" in _check("The team says it made $5M in revenue.")

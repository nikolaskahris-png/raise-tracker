"""Step 1: the proposal-text collector. Everything here is offline: pages are a hand-written sample, 'fetch' is a stub,
and any real network call fails the test."""
import datetime as dt
import gzip
import json
import os
import struct
import sys
import urllib.error
import urllib.request

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "collector"))
import proposal_text as pt  # noqa: E402
from decode import PROPOSAL_DISC, b58encode, decode_proposal_prefix  # noqa: E402

ACCT = "71nYHjLpgY7evn9G4UaGCBd6cYHpGWzrzd3ESs2KUduG"
ACCT2 = "3seyB3i5bLQcUReaQoLkgwkNbVH7U7nnfiAFVaNawU6F"
DAO = "BLkBSE96kQys7SrMioKxeMiVbeo4Ckk2Y4n1JphKxYnv"
PAGE = open(os.path.join(HERE, "fixtures", "proposal_page_synthetic.html"), encoding="utf-8").read()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a real network request was attempted")
    monkeypatch.setattr(urllib.request, "urlopen", boom)


def key32(n):
    return bytes([n]) * 32


def make_proposal(number=1, state_tag=2, enqueued=1_700_000_000, duration=259200, dao=None, squads=None):
    """A synthetic Proposal account (layout of state/proposal.rs up to squads_proposal), padded to 757 bytes like the real ones."""
    b = PROPOSAL_DISC + struct.pack("<I", number) + key32(1) + struct.pack("<q", enqueued) + bytes([state_tag])
    if state_tag == 0:
        b += struct.pack("<Q", 12345)
    b += key32(2) + key32(3) + (dao or key32(4)) + b"\x07" + key32(5) + struct.pack("<I", duration) + (squads or key32(6))
    return b + b"\0" * (757 - len(b))


def test_html_to_text_keeps_visible_text_only():
    t = pt.html_to_text(PAGE)
    assert "Fund the example team" in t                      # whitespace collapsed
    assert "We ask for $105,000 USDC to pay the engineers." in t   # a line break inside a paragraph is one space
    assert "8XYwAvd4xvZKXcFA8WUtDEtpfNYqGgEfkpkVA8XBBe9e" in t
    assert "Milestone one" in t and "Milestone two" in t
    for gone in ("do not keep this", "color:red", "template text"):
        assert gone not in t


def test_hash_ignores_whitespace_but_not_words():
    assert pt.text_sha256("a  b\n c") == pt.text_sha256("a b c")
    assert pt.text_sha256("a b c") != pt.text_sha256("a b d")


def test_decode_proposal_prefix_synthetic_and_draft():
    p = decode_proposal_prefix(make_proposal(number=7, state_tag=2, dao=key32(9), squads=key32(8)))
    assert (p["number"], p["state"], p["duration_seconds"]) == (7, "Passed", 259200)
    assert p["dao"] == b58encode(key32(9)) and p["squads_proposal"] == b58encode(key32(8))
    d = decode_proposal_prefix(make_proposal(number=2, state_tag=0, dao=key32(9), squads=key32(8)))   # Draft carries a u64
    assert d["state"] == "Draft" and d["dao"] == b58encode(key32(9)) and d["squads_proposal"] == b58encode(key32(8))
    with pytest.raises(ValueError):
        decode_proposal_prefix(make_proposal(state_tag=9))
    with pytest.raises(ValueError):
        decode_proposal_prefix(b"\0" * 757)


def test_real_proposals_decode_and_match_the_numbers_in_treasury_flows():
    """Real data in this repo: every stored Proposal account decodes, and the number our classifier recorded in decision_ref
    (written by scripts/classify.mjs) is the number the Python decoder reads from the same account."""
    import csv
    path = pt.latest_proposals_file()
    props = {p["address"]: p for p in pt.load_proposals(path)}
    assert len(props) > 100
    n = 0
    for f in csv.DictReader(open(os.path.join(HERE, "..", "data", "treasury-flows.csv"), encoding="utf-8")):
        if f["decision_ref"]:
            num, addr = f["decision_ref"].lstrip("#").split()
            assert props[addr]["number"] == int(num)
            n += 1
    assert n >= 20


def test_plan_skips_drafts_and_untracked_daos_and_builds_urls():
    props = [
        {"address": ACCT, "number": 1, "state": "Passed", "dao": DAO},
        {"address": ACCT2, "number": 2, "state": "Draft", "dao": DAO},
        {"address": "x" * 44, "number": 3, "state": "Failed", "dao": "OtherDao"},
    ]
    rows, skipped = pt.plan(props, {DAO: "UMBRA"})
    assert [r["address"] for r in rows] == [ACCT]
    assert rows[0]["url"] == f"https://metadao.fi/projects/umbra/proposal/{ACCT}"
    assert skipped == {"draft": 1, "other_state": 0, "dao_not_tracked": 1}
    rows, _ = pt.plan(props, {DAO: "UMBRA"}, {"UMBRA": "umbra-labs"})
    assert "/projects/umbra-labs/" in rows[0]["url"]


def test_nothing_is_fetched_without_the_saved_permission(monkeypatch, tmp_path):
    monkeypatch.setenv("METADAO_PERMISSION_FILE", str(tmp_path / "missing.txt"))
    with pytest.raises(pt.PermissionMissing):
        pt.fetch_page("https://metadao.fi/anything")          # the autouse fixture would fail the test on any real request
    row = {"address": ACCT, "ticker": "UMBRA", "number": 1, "url": "u"}
    with pytest.raises(pt.PermissionMissing):
        pt.run([row], cache_dir=str(tmp_path / "c"), fetch=pt.fetch_page, sleep=lambda s: None)
    assert not os.path.exists(tmp_path / "c")
    (tmp_path / "empty.txt").write_text("")
    monkeypatch.setenv("METADAO_PERMISSION_FILE", str(tmp_path / "empty.txt"))
    with pytest.raises(pt.PermissionMissing):                  # an empty file is not a saved permission
        pt.fetch_page("https://metadao.fi/anything")


def test_dry_run_makes_no_request_and_needs_no_permission(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("METADAO_PERMISSION_FILE", str(tmp_path / "missing.txt"))
    assert pt.main(["--dry-run", "--limit", "3"]) == 0
    assert "proposals to read" in capsys.readouterr().out


def test_main_without_permission_exits_2_and_fetches_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("METADAO_PERMISSION_FILE", str(tmp_path / "missing.txt"))
    assert pt.main([]) == 2
    assert "nothing is fetched" in capsys.readouterr().out


def _rows():
    return [{"address": ACCT, "ticker": "UMBRA", "number": 1, "url": "u1"},
            {"address": ACCT2, "ticker": "UMBRA", "number": 2, "url": "u2"}]


def test_run_reads_each_page_once_one_at_a_time_and_only_the_unread(tmp_path):
    calls, sleeps = [], []

    def fetch(url):
        calls.append(url)
        return 200, "https://metadao.fi/decisions/umbra-001", PAGE
    cache = str(tmp_path / "cache")
    r = pt.run(_rows(), cache, fetch, sleeps.append, log=lambda *_: None)
    assert (r["requested"], r["ok"]) == (2, 2) and calls == ["u1", "u2"]
    assert sleeps == [pt.DELAY_SECONDS]                       # a pause between the two requests, none before the first
    e = pt.read_cache(ACCT, cache)
    assert e["status"] == "ok" and "$105,000 USDC" in e["text"] and e["text_sha256"] == pt.text_sha256(e["text"])
    assert e["final_url"].endswith("/decisions/umbra-001")
    r2 = pt.run(_rows(), cache, fetch, sleeps.append, log=lambda *_: None)
    assert r2["requested"] == 0 and len(calls) == 2           # already read: no request at all


def test_not_found_is_asked_again_only_after_a_week_and_errors_at_once(tmp_path):
    cache = str(tmp_path)
    t0 = dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)
    row = _rows()[0]
    pt.read_one(row, cache, lambda u: (404, u, ""), t0)
    assert pt.read_cache(ACCT, cache)["status"] == "not_found"
    assert not pt.is_unread(pt.read_cache(ACCT, cache), t0 + dt.timedelta(days=6))
    assert pt.is_unread(pt.read_cache(ACCT, cache), t0 + dt.timedelta(days=7))
    pt.read_one(row, cache, lambda u: (503, u, ""), t0)
    assert pt.read_cache(ACCT, cache)["status"] == "error" and pt.is_unread(pt.read_cache(ACCT, cache), t0)
    pt.read_one(row, cache, lambda u: (200, "https://metadao.fi/decisions/umbra-001", "<html><script>x</script></html>"), t0)
    assert pt.read_cache(ACCT, cache)["status"] == "empty"


def test_limit(tmp_path):
    seen = []
    pt.run(_rows(), str(tmp_path), lambda u: (seen.append(u) or (200, u, PAGE)), lambda s: None, limit=1, log=lambda *_: None)
    assert seen == ["u1"]


def test_cache_is_never_published():
    """The text lives in .cache/ (git-ignored), not under data/ or site/, which the site publishes."""
    assert os.path.abspath(pt.CACHE_DIR).startswith(os.path.join(pt.ROOT, ".cache"))
    ignored = open(os.path.join(HERE, "..", ".gitignore")).read().split()
    assert ".cache/" in ignored
    with pytest.raises(ValueError):
        pt.cache_path("../../etc/passwd")                    # an account is validated before it becomes a file name


# --- the Gemini review of PR #45 (9/12, checked by Opus): each test below FAILED before its fix ---------------------------

def test_table_cells_do_not_run_together():                                                    # item 11
    t = pt.html_to_text("<table><tr><td>2026</td><td>50,000</td></tr><tr><th>Total</th><th>USDC</th></tr></table>")
    assert t.split("\n") == ["2026", "50,000", "Total", "USDC"]
    assert "202650,000" not in t


def test_navigation_and_footer_are_not_part_of_the_proposal_text():
    t = pt.html_to_text("<nav><a>Home</a><a>Projects</a></nav><main><p>We ask for $5,000 USDC.</p></main>"
                        "<footer>Copyright MetaDAO. All rights reserved.</footer>")
    assert t == "We ask for $5,000 USDC."
    assert "Menu" not in pt.html_to_text(PAGE)                  # the synthetic page has a <nav>Menu</nav>


@pytest.fixture
def permission(monkeypatch, tmp_path):
    f = tmp_path / "permission.txt"
    f.write_text("MetaDAO permission, saved for tests")
    monkeypatch.setenv("METADAO_PERMISSION_FILE", str(f))


def _http_error(code, retry_after=None):
    from email.message import Message
    h = Message()
    if retry_after is not None:
        h["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://metadao.fi/x", code, "msg", h, None)


def test_fetch_page_turns_network_failures_into_an_error_status_not_a_crash(permission):   # item 12
    import socket

    import http.client

    def boom(exc):
        def opener(req, timeout=None):
            raise exc
        return opener
    for exc in (urllib.error.URLError("name resolution failed"), socket.timeout("timed out"), TimeoutError("read timed out"),
                ConnectionResetError("reset"), http.client.IncompleteRead(b"abc")):
        status, final_url, html, info = pt.fetch_page("https://metadao.fi/x", opener=boom(exc))
        assert (status, html) == (0, "") and final_url == "https://metadao.fi/x" and info["error"], exc


def test_a_network_failure_is_recorded_as_error_and_the_run_goes_on(tmp_path):
    seen = []

    def fetch(url):
        seen.append(url)
        return (0, url, "", {"error": "URLError: name resolution failed"}) if url == "u1" else (200, "https://metadao.fi/decisions/umbra-002", PAGE)
    r = pt.run(_rows(), str(tmp_path), fetch, lambda s: None, log=lambda *_: None)
    assert seen == ["u1", "u2"] and (r["error"], r["ok"]) == (1, 1) and "stopped" not in r
    e = pt.read_cache(ACCT, str(tmp_path))
    assert e["status"] == "error" and e["http_status"] == 0 and "name resolution" in e["error"]
    assert pt.is_unread(e)                                        # a transient failure is asked again by a later run


def test_fetch_page_reports_retry_after(permission):
    for code, ra in ((429, "120"), (503, None)):
        def opener(req, timeout=None, code=code, ra=ra):
            raise _http_error(code, ra)
        status, _, html, info = pt.fetch_page("https://metadao.fi/x", opener=opener)
        assert status == code and html == "" and info.get("retry_after") == ra


@pytest.mark.parametrize("code,retry_after", [(429, "120"), (429, None), (500, None), (502, None), (503, "30"), (599, None)])
def test_a_429_or_5xx_stops_the_run_with_no_further_request_and_no_retry(tmp_path, code, retry_after):   # item 12
    rows = _rows() + [{"address": "9g7ypc1eN1BDek7YcJu8owMhZo65QEUYeSqQjPxXJ1WA", "ticker": "UMBRA", "number": 3, "url": "u3"}]
    seen, said = [], []

    def fetch(url):
        seen.append(url)
        if url == "u2":
            return code, url, "", {"retry_after": retry_after}
        return 200, "https://metadao.fi/decisions/umbra-001", PAGE
    r = pt.run(rows, str(tmp_path), fetch, lambda s: None, log=said.append)
    assert seen == ["u1", "u2"]                                   # u3 was never asked, and u2 was not asked a second time
    assert r["requested"] == 2 and r["stopped"] == {"http_status": code, "retry_after": retry_after, "account": rows[1]["address"]}
    e = pt.read_cache(rows[1]["address"], str(tmp_path))
    assert e["status"] == "error" and e["http_status"] == code and e.get("retry_after") == retry_after
    assert pt.read_cache(rows[2]["address"], str(tmp_path)) is None
    out = " ".join(said)
    assert f"HTTP {code}" in out and ("Retry-After" in out) is (retry_after is not None) and "stopping" in out


def test_404_and_other_4xx_do_not_stop_the_run(tmp_path):
    seen = []

    def fetch(url):
        seen.append(url)
        return (404 if url == "u1" else 403), url, "", {}
    r = pt.run(_rows(), str(tmp_path), fetch, lambda s: None, log=lambda *_: None)
    assert seen == ["u1", "u2"] and "stopped" not in r


def test_main_exits_3_when_the_site_asks_us_to_stop(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(pt, "run", lambda rows, **kw: {"requested": 1, "stopped": {"http_status": 429, "retry_after": "60", "account": ACCT}})
    f = tmp_path / "p.txt"
    f.write_text("permission")
    monkeypatch.setenv("METADAO_PERMISSION_FILE", str(f))
    assert pt.main(["--limit", "1"]) == 3


def test_a_page_that_is_not_a_decision_page_is_not_ok(tmp_path):                              # item 13
    cache = str(tmp_path)
    row = _rows()[0]
    t0 = dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)
    for final in ("https://metadao.fi/", "https://metadao.fi/projects/umbra", "https://metadao.fi/login?next=/decisions/umbra-001",
                  "https://example.com/other"):
        e = pt.read_one(row, cache, lambda u, final=final: (200, final, PAGE), t0)
        assert e["status"] == "wrong_page" and "text" not in e and "text_sha256" not in e, final
    assert pt.read_one(row, cache, lambda u: (200, "https://metadao.fi/decisions/umbra-001", PAGE), t0)["status"] == "ok"


def test_a_wrong_page_is_asked_again_only_after_a_week_and_never_fed_to_the_model(tmp_path):
    cache = str(tmp_path)
    t0 = dt.datetime(2026, 12, 10, tzinfo=dt.timezone.utc)
    pt.read_one(_rows()[0], cache, lambda u: (200, "https://metadao.fi/", PAGE), t0)
    e = pt.read_cache(ACCT, cache)
    assert not pt.is_unread(e, t0 + dt.timedelta(days=6)) and pt.is_unread(e, t0 + dt.timedelta(days=7))
    r = pt.run(_rows()[:1], cache, lambda u: (200, "https://metadao.fi/", PAGE), lambda s: None, now=t0, log=lambda *_: None)
    assert r["requested"] == 0

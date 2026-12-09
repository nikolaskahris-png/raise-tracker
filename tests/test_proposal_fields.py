"""Step 4b: registry/proposal-fields.json is strictly incremental. Offline: a fake Batch API client, hand-made cache entries."""
import json
import os
import sys
import urllib.request

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "collector"))
import extract as ex  # noqa: E402
import proposal_fields as pf  # noqa: E402
import proposal_text as pt  # noqa: E402

A1 = "71nYHjLpgY7evn9G4UaGCBd6cYHpGWzrzd3ESs2KUduG"
A2 = "3seyB3i5bLQcUReaQoLkgwkNbVH7U7nnfiAFVaNawU6F"
TEXT1 = "We ask for $105,000 USDC to pay the engineers."
TEXT2 = "We ask for $120,000 USDC to pay the engineers."


@pytest.fixture(autouse=True)
def no_network(monkeypatch, tmp_path):
    monkeypatch.setattr(ex, "BATCH_DIR", str(tmp_path / "batches"), raising=False)   # never write open-batch files into the real .cache
    def boom(*a, **k):
        raise AssertionError("a real network request was attempted")
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "placeholder")
    monkeypatch.delenv("ANTHROPIC_API_KEY")                   # absent now, and put back as absent when the test ends (main() may set it)
    monkeypatch.setattr(pf, "ENV_PATH", str(tmp_path / "no-such.env"), raising=False)   # never read a real .env


def cache_page(cache, account, text, status="ok", number=1):
    pt.write_cache({"account": account, "ticker": "UMBRA", "number": number, "url": "u", "final_url": "https://metadao.fi/decisions/umbra-00%d" % number,
                    "fetched_utc": "2026-12-10T00:00:00+00:00", "http_status": 200, "status": status, "text": text,
                    "text_sha256": pt.text_sha256(text)}, cache)


class FakeClient:
    """Answers every request with fields quoted from the text it was given; counts the requests it received."""

    def __init__(self):
        self.sent, self.batches = [], 0

    def create(self, requests):
        self.batches += 1
        self.sent += [r["custom_id"] for r in requests]
        self.texts = {r["custom_id"]: r["params"]["messages"][0]["content"] for r in requests}
        return "b1"

    def wait(self, bid):
        return {}

    def results(self, bid):
        out = {}
        for acct, content in self.texts.items():
            quote = "We ask for $%s USDC" % ("105,000" if "105,000" in content else "120,000")
            payload = {"amount": {"value": quote.split()[3], "quote": quote}}
            out[acct] = {"text": json.dumps(payload), "usage": {"input_tokens": 500, "output_tokens": 50}, "stop_reason": "end_turn"}
        return out


def test_record_same_hash_is_a_no_op_and_changed_hash_keeps_the_old_one():
    s = pf.empty_store()
    assert pf.needs_extraction(s, A1, "h1")
    assert pf.record(s, A1, "h1", {"fields": {"amount": 1}}) is True
    assert not pf.needs_extraction(s, A1, "h1") and pf.needs_extraction(s, A1, "h2")
    assert pf.record(s, A1, "h1", {"fields": {"amount": "DIFFERENT"}}) is False          # never rewritten
    assert s["proposals"][A1]["current"]["fields"] == {"amount": 1}
    assert pf.record(s, A1, "h2", {"fields": {"amount": 2}}) is True                       # text changed
    slot = s["proposals"][A1]
    assert slot["current"]["text_sha256"] == "h2" and slot["current"]["fields"] == {"amount": 2}
    assert [p["text_sha256"] for p in slot["previous"]] == ["h1"] and slot["previous"][0]["fields"] == {"amount": 1}
    pf.record(s, A1, "h3", {"fields": {}})
    assert [p["text_sha256"] for p in s["proposals"][A1]["previous"]] == ["h1", "h2"]     # oldest first


def test_save_and_load_round_trip(tmp_path):
    p = str(tmp_path / "registry" / "proposal-fields.json")
    assert pf.load(p) == pf.empty_store()
    s = pf.empty_store()
    pf.record(s, A1, "h1", {"fields": {"amount": {"value": "ö", "quote": "ö"}}})
    pf.save(s, p)
    assert pf.load(p) == s and open(p, encoding="utf-8").read().endswith("\n")


def test_second_run_makes_no_request_and_does_not_change_the_store(tmp_path):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)
    cache_page(cache, A2, TEXT2, number=2)
    store, client = pf.empty_store(), FakeClient()
    res, changed = pf.run(store, cache, client=client)
    assert changed and client.batches == 1 and sorted(client.sent) == sorted([A1, A2])
    assert store["proposals"][A1]["current"]["fields"]["amount"]["value"] == "$105,000"
    assert store["proposals"][A1]["current"]["model"] == "claude-haiku-5-5" and store["proposals"][A1]["current"]["source"].startswith("https://metadao.fi/decisions/")
    assert res["usage"] == {"input_tokens": 1000, "output_tokens": 100}
    before = json.dumps(store, sort_keys=True)
    res2, changed2 = pf.run(store, cache, client=client)
    assert not changed2 and client.batches == 1 and res2["pending"] == 0 and json.dumps(store, sort_keys=True) == before


def test_only_the_new_proposal_is_sent_and_a_changed_text_is_extracted_again(tmp_path):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)
    store = pf.empty_store()
    pf.run(store, cache, client=FakeClient())
    cache_page(cache, A2, TEXT2, number=2)
    c = FakeClient()
    pf.run(store, cache, client=c)
    assert c.sent == [A2]
    cache_page(cache, A1, TEXT2)                              # A1's text changed
    c = FakeClient()
    _, changed = pf.run(store, cache, client=c)
    assert changed and c.sent == [A1]
    slot = store["proposals"][A1]
    assert slot["current"]["fields"]["amount"]["value"] == "$120,000"
    assert slot["previous"][0]["fields"]["amount"]["value"] == "$105,000"


def test_pages_that_were_not_read_ok_are_not_sent(tmp_path):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, "", status="not_found")
    cache_page(cache, A2, "", status="empty", number=2)
    pending, _ = pf.pending_from_cache(pf.empty_store(), cache)
    assert pending == {}
    assert pf.pending_from_cache(pf.empty_store(), str(tmp_path / "does-not-exist")) == ({}, {})


def test_without_the_key_nothing_runs_nothing_is_written_and_main_exits_0(tmp_path, monkeypatch, capsys):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)
    store = pf.empty_store()
    res, changed = pf.run(store, cache)
    assert res["status"] == "skipped" and res["pending"] == 1 and not changed and store == pf.empty_store()
    monkeypatch.setattr(pt, "CACHE_DIR", cache)
    monkeypatch.setattr(pf, "STORE_PATH", str(tmp_path / "proposal-fields.json"))
    assert pf.main([]) == 0
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().out
    assert not os.path.exists(tmp_path / "proposal-fields.json")


def test_failed_extractions_are_not_recorded_so_they_are_tried_again(tmp_path):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)

    class Bad(FakeClient):
        def results(self, bid):
            return {A1: {"text": "not json", "usage": {}, "stop_reason": "end_turn"}}
    store = pf.empty_store()
    res, changed = pf.run(store, cache, client=Bad())
    assert not changed and A1 in res["failed"] and store == pf.empty_store()
    _, changed = pf.run(store, cache, client=FakeClient())
    assert changed


def test_the_registry_file_holds_fields_and_quotes_only_never_page_text(tmp_path):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1 + " " + "secret-page-text " * 20)
    store = pf.empty_store()
    pf.run(store, cache, client=FakeClient())
    assert "secret-page-text" not in json.dumps(store)


def test_limit_sends_only_that_many_proposals_and_leaves_the_rest_for_later(tmp_path):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)
    cache_page(cache, A2, TEXT2, number=2)
    store, c = pf.empty_store(), FakeClient()
    res, changed = pf.run(store, cache, client=c, limit=1)
    assert changed and len(c.sent) == 1 and len(store["proposals"]) == 1 and res["pending"] == 1 and res["left_over"] == 1
    c2 = FakeClient()
    pf.run(store, cache, client=c2)                                            # without --limit the other one follows
    assert len(c2.sent) == 1 and c2.sent != c.sent and len(store["proposals"]) == 2


def test_main_passes_limit_through_and_rejects_nonsense(monkeypatch, capsys):
    seen = {}

    def fake_run(store, **kw):
        seen.update(kw)
        return {"status": "skipped", "pending": 0}, False
    monkeypatch.setattr(pf, "run", fake_run)
    monkeypatch.setattr(pf, "load", lambda *a: pf.empty_store())
    assert pf.main(["--limit", "3"]) == 0 and seen["limit"] == 3
    assert pf.main([]) == 0 and seen["limit"] is None
    for bad in ("0", "-2", "x"):
        with pytest.raises(SystemExit):
            pf.main(["--limit", bad])


def test_a_batch_that_is_still_running_does_not_fail_the_scan_and_is_continued_next_time(tmp_path, monkeypatch, capsys):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)

    class Slow(FakeClient):
        def wait(self, bid):
            raise ex.BatchError("batch b1 not ended after 3600s")
    store = pf.empty_store()
    res, changed = pf.run(store, cache, client=Slow())
    assert res["status"] == "waiting" and not changed and store == pf.empty_store()
    assert len([n for n in os.listdir(ex.BATCH_DIR) if n.endswith(".json")]) == 1
    monkeypatch.setattr(pt, "CACHE_DIR", cache)
    monkeypatch.setattr(pf, "STORE_PATH", str(tmp_path / "proposal-fields.json"))
    monkeypatch.setattr(ex, "BatchClient", lambda key: Slow())
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert pf.main([]) == 0                                                    # still waiting: exit 0, nothing written
    assert not os.path.exists(tmp_path / "proposal-fields.json")
    c = FakeClient()
    c.texts = {A1: f"<proposal>\n{TEXT1}\n</proposal>"}          # what the batch "b1" holds; create() must not be called
    c.create = lambda requests: (_ for _ in ()).throw(AssertionError("new batch although one is open"))
    res, changed = pf.run(store, cache, client=c)
    assert changed and res["batch_id"] == "b1" and store["proposals"][A1]["current"]["fields"]["amount"]["value"] == "$105,000"


def test_limit_is_not_applied_to_a_batch_that_is_already_open(tmp_path):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)
    cache_page(cache, A2, TEXT2, number=2)

    class Slow(FakeClient):
        def wait(self, bid):
            raise ex.BatchError("not ended")
    store = pf.empty_store()
    pf.run(store, cache, client=Slow())                                         # both sent, wait gave up
    c = FakeClient()
    c.texts = {A1: f"<proposal>\n{TEXT1}\n</proposal>", A2: f"<proposal>\n{TEXT2}\n</proposal>"}
    res, changed = pf.run(store, cache, client=c, limit=1)
    assert changed and set(store["proposals"]) == {A1, A2}                      # the open batch is collected whole, not cut to 1


# --- item 16 (Gemini review of PR #45): the repo's .env is read with the standard library, only when the key is not already set ----

KEY = "sk-ant-api03-SECRET-KEY-VALUE-123456"


class KeyCapture(FakeClient):
    """Stands in for ex.BatchClient(key): remembers the key it was built with and answers like FakeClient."""
    made = []

    def __init__(self, key):
        super().__init__()
        KeyCapture.made.append(key)


def _main_env(tmp_path, monkeypatch, env_text=None, client_cls=KeyCapture):
    cache = str(tmp_path / "cache")
    cache_page(cache, A1, TEXT1)
    monkeypatch.setattr(pt, "CACHE_DIR", cache)
    monkeypatch.setattr(pf, "STORE_PATH", str(tmp_path / "proposal-fields.json"))
    KeyCapture.made = []
    monkeypatch.setattr(ex, "BatchClient", client_cls)
    if env_text is not None:
        (tmp_path / ".env").write_text(env_text, encoding="utf-8")
        monkeypatch.setattr(pf, "ENV_PATH", str(tmp_path / ".env"))


@pytest.mark.parametrize("line", [f"ANTHROPIC_API_KEY={KEY}", f'ANTHROPIC_API_KEY="{KEY}"', f"ANTHROPIC_API_KEY='{KEY}'",
                                  f"export ANTHROPIC_API_KEY={KEY}", f"ANTHROPIC_API_KEY = {KEY}  "])
def test_the_key_is_read_from_the_repo_env_file_when_the_environment_has_none(tmp_path, monkeypatch, line):
    _main_env(tmp_path, monkeypatch, "# my keys\nOTHER_SECRET_VAR=1\n" + line + "\n")
    assert pf.main([]) == 0
    assert KeyCapture.made == [KEY]
    assert os.environ.get("OTHER_SECRET_VAR") is None       # only the one variable we need is taken


def test_the_key_never_appears_in_any_output_or_file(tmp_path, monkeypatch, capsys):
    _main_env(tmp_path, monkeypatch, f"ANTHROPIC_API_KEY={KEY}\n")
    assert pf.main([]) == 0
    out = capsys.readouterr()
    assert KEY not in out.out and KEY not in out.err
    written = 0
    for root, _, names in os.walk(tmp_path):
        for n in names:
            if n != ".env":
                written += 1
                assert KEY.encode() not in open(os.path.join(root, n), "rb").read(), n
    assert written >= 2                                      # the store and the batch record were really written and checked


def test_the_key_is_removed_even_from_an_error_message(tmp_path, monkeypatch, capsys):
    class Rejects(KeyCapture):
        def create(self, requests):
            raise ex.BatchError(f"HTTP 401 POST /v1/messages/batches: invalid key {KEY}")
    _main_env(tmp_path, monkeypatch, f"ANTHROPIC_API_KEY={KEY}\n", Rejects)
    assert pf.main([]) == 0                                  # an API failure does not fail the scan
    out = capsys.readouterr()
    assert KEY not in out.out + out.err and "HTTP 401" in out.out


def test_a_key_already_in_the_environment_wins_and_the_env_file_is_not_even_opened(tmp_path, monkeypatch):
    _main_env(tmp_path, monkeypatch, "ANTHROPIC_API_KEY=from-the-file\n")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-the-environment")
    env_file = os.path.abspath(pf.ENV_PATH)
    real_open = open

    def guarded(path, *a, **k):
        assert os.path.abspath(str(path)) != env_file, "the .env was opened although the key was already set"
        return real_open(path, *a, **k)
    monkeypatch.setattr("builtins.open", guarded)
    assert pf.main([]) == 0
    assert KeyCapture.made == ["from-the-environment"]


@pytest.mark.parametrize("text", [None, "", "# only a comment\n", "OTHER=1\n", "ANTHROPIC_API_KEY=\n", "ANTHROPIC_API_KEY=   \n"])
def test_no_env_file_or_no_key_in_it_means_skipped_with_exit_0(tmp_path, monkeypatch, capsys, text):
    _main_env(tmp_path, monkeypatch, text)
    assert pf.main([]) == 0
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().out and KeyCapture.made == []


def test_an_env_path_that_cannot_be_read_does_not_crash_main(tmp_path, monkeypatch, capsys):
    _main_env(tmp_path, monkeypatch, None)
    (tmp_path / "dir.env").mkdir()
    monkeypatch.setattr(pf, "ENV_PATH", str(tmp_path / "dir.env"))            # a directory, not a file
    assert pf.main([]) == 0 and "ANTHROPIC_API_KEY is not set" in capsys.readouterr().out

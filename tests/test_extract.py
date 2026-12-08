"""Step 2: extraction code and the quote check, on hand-made samples. No API call is made; any real network call fails the test."""
import json
import os
import sys
import urllib.request

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "collector"))
import extract as ex  # noqa: E402

TEXT = ("EXAMPLE-001: Fund the example team\n"
        "We ask for $105,000 USDC to pay the engineers.\n"
        "The sum goes to wallet 8XYwAvd4xvZKXcFA8WUtDEtpfNYqGgEfkpkVA8XBBe9e and must be paid by 31 January 2026.")
GOOD = {
    "amount": {"value": "$105,000", "quote": "We ask for $105,000 USDC"},
    "token": {"value": "USDC", "quote": "$105,000 USDC"},
    "recipient": {"value": "8XYwAvd4xvZKXcFA8WUtDEtpfNYqGgEfkpkVA8XBBe9e", "quote": "wallet 8XYwAvd4xvZKXcFA8WUtDEtpfNYqGgEfkpkVA8XBBe9e"},
    "purpose": {"value": "pay the engineers", "quote": "to pay the engineers"},
    "deadline": {"value": "31 January 2026", "quote": "must be paid by 31 January 2026"},
}


@pytest.fixture(autouse=True)
def no_network(monkeypatch, tmp_path):
    monkeypatch.setattr(ex, "BATCH_DIR", str(tmp_path / "default-batches"), raising=False)   # never write into the real .cache
    def boom(*a, **k):
        raise AssertionError("a real network request was attempted")
    monkeypatch.setattr(urllib.request, "urlopen", boom)


def test_all_fields_with_exact_quotes_survive():
    fields, dropped = ex.verify_fields(GOOD, TEXT)
    assert dropped == [] and all(fields[k]["quote"] == GOOD[k]["quote"] for k in ex.FIELDS)


def test_a_quote_that_is_not_in_the_text_makes_the_field_null():
    bad = dict(GOOD, amount={"value": "$150,000", "quote": "We ask for $150,000 USDC"})
    fields, dropped = ex.verify_fields(bad, TEXT)
    assert fields["amount"] is None and ("amount", "quote not found in the text") in dropped
    assert fields["token"] is not None                       # the other fields are judged on their own


@pytest.mark.parametrize("quote", [
    "we ask for $105,000 usdc",          # case changed
    "We ask for $105 000 USDC",          # number rewritten
    "We ask for $105,000 USDC.",         # punctuation added
    "We ask for $105,000 ... engineers",  # two passages joined
])
def test_a_quote_must_match_word_for_word(quote):
    fields, dropped = ex.verify_fields({"amount": {"value": "$105,000", "quote": quote}}, TEXT)
    assert fields["amount"] is None and dropped


def test_line_breaks_in_the_page_do_not_matter_but_words_do():
    fields, _ = ex.verify_fields({"purpose": {"value": "x", "quote": "Fund the example team We ask for $105,000"}}, TEXT)
    assert fields["purpose"] is not None                      # newline in the text = one space in the quote
    fields, _ = ex.verify_fields({"purpose": {"value": "x", "quote": "Fund the team"}}, TEXT)
    assert fields["purpose"] is None


def test_quote_length_limits():
    fields, dropped = ex.verify_fields({"token": {"value": "U", "quote": "$"}}, "price $5")
    assert fields["token"] is None and dropped == [("token", "quote too short")]
    long_text = "word " * 100
    fields, dropped = ex.verify_fields({"purpose": {"value": "x", "quote": long_text.strip()}}, long_text)
    assert fields["purpose"] is None and dropped == [("purpose", "quote too long")]


def test_nulls_missing_keys_and_wrong_shapes():
    parsed = {"amount": {"value": None, "quote": None}, "token": None, "recipient": "somebody",
              "purpose": {"value": "pay", "quote": None}, "deadline": {"value": "", "quote": "by 31 January"}}
    fields, dropped = ex.verify_fields(parsed, TEXT)
    assert all(v is None for v in fields.values()) and set(fields) == set(ex.FIELDS)
    assert dict(dropped) == {"recipient": "not an object", "purpose": "quote missing", "deadline": "value missing"}
    assert "amount" not in dict(dropped) and "token" not in dict(dropped)     # the model said "not stated": not a failure


def test_a_numeric_value_is_kept_as_text_when_it_is_inside_its_quote():
    page = "We ask for 105000 USDC to pay the engineers."
    fields, _ = ex.verify_fields({"amount": {"value": 105000, "quote": "We ask for 105000 USDC"}}, page)
    assert fields["amount"]["value"] == "105000"
    fields, dropped = ex.verify_fields({"amount": {"value": 105000, "quote": "We ask for $105,000 USDC"}}, TEXT)
    assert fields["amount"] is None and dropped == [("amount", "value not in quote")]     # "105000" is not written in that quote


WALLET = "8XYwAvd4xvZKXcFA8WUtDEtpfNYqGgEfkpkVA8XBBe9e"


def test_a_value_that_is_not_inside_its_quote_makes_the_field_null():
    """Found by the Opus review of PR #45: only the quote was checked, so a wrong value rode in on a true quote."""
    bad = dict(GOOD, amount={"value": "$500,000", "quote": "We ask for $105,000 USDC"},
               recipient={"value": WALLET, "quote": "to pay the engineers"})
    fields, dropped = ex.verify_fields(bad, TEXT)
    assert fields["amount"] is None and fields["recipient"] is None
    assert dict(dropped) == {"amount": "value not in quote", "recipient": "value not in quote"}
    assert fields["token"] is not None and fields["deadline"] is not None      # the others are judged on their own


@pytest.mark.parametrize("name,value,quote", [
    ("amount", "$500,000", "We ask for $105,000 USDC"),
    ("token", "SOL", "$105,000 USDC"),
    ("recipient", WALLET, "to pay the engineers"),
    ("deadline", "28 February 2026", "must be paid by 31 January 2026"),
    ("amount", "$105,000 USDC to pay", "We ask for $105,000 USDC"),      # longer than the quote
    ("token", "usdc", "$105,000 USDC"),                                    # case differs: not word for word
])
def test_value_must_occur_word_for_word_inside_the_quote(name, value, quote):
    fields, dropped = ex.verify_fields({name: {"value": value, "quote": quote}}, TEXT)
    assert fields[name] is None and dropped == [(name, "value not in quote")]


def test_whitespace_is_the_only_difference_allowed_between_value_and_quote():
    fields, _ = ex.verify_fields({"deadline": {"value": "31  January\n2026", "quote": "must be paid by 31 January 2026"}}, TEXT)
    assert fields["deadline"] == {"value": "31 January 2026", "quote": "must be paid by 31 January 2026"}


def test_purpose_keeps_its_quote_the_value_of_purpose_is_not_shown_anywhere():
    fields, dropped = ex.verify_fields({"purpose": {"value": "engineering salaries", "quote": "to pay the engineers"}}, TEXT)
    assert dropped == [] and fields["purpose"]["quote"] == "to pay the engineers"


def test_the_prompt_tells_the_model_to_copy_the_value_from_inside_the_quote():
    assert "INSIDE the quote" in ex.SYSTEM


def test_parse_response_variants():
    assert ex.parse_response('{"a": 1}') == {"a": 1}
    assert ex.parse_response('```json\n{"a": 1}\n```') == {"a": 1}
    for bad in ("Sure! Here you go", "[1, 2]", "{broken"):
        with pytest.raises(ex.ParseError):
            ex.parse_response(bad)


def test_request_shape():
    r = ex.build_request("ACCT", "some text")
    p = r["params"]
    assert r["custom_id"] == "ACCT" and p["model"] == "claude-haiku-5-5"
    assert "<proposal>\nsome text\n</proposal>" == p["messages"][0]["content"]
    assert not {"temperature", "top_p", "top_k"} & set(p)     # Haiku 5.5 rejects non-default sampling
    assert "thinking" not in p                                # disabled is not documented for Haiku 5.5 and is a 400 on Sonnet/Opus 5.5
    assert p["output_config"] == {"effort": "low"}
    assert p["max_tokens"] == 16000 == ex.MAX_TOKENS          # thinking counts toward max_tokens; only used tokens are billed
    assert "CHARACTER FOR CHARACTER" in p["system"] and "several" in p["system"]


def test_without_the_key_the_step_is_skipped_cleanly(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    said = []
    res = ex.run_batch({"A": TEXT}, log=said.append)
    assert res["status"] == "skipped" and "ANTHROPIC_API_KEY is not set" in said[0]


class FakeHttp:
    """Plays the Message Batches API: create -> processing twice -> ended -> results (in a different order than sent)."""

    def __init__(self, results):
        self.results, self.calls, self.polls = results, [], 0

    def __call__(self, method, url, key, body=None, timeout=60):
        self.calls.append((method, url.replace(ex.API, ""), key))
        if method == "POST":
            self.sent = body["requests"]
            return json.dumps({"id": "msgbatch_1", "processing_status": "in_progress"})
        if url.endswith("/results"):
            return "\n".join(json.dumps(r) for r in self.results) + "\n"
        self.polls += 1
        return json.dumps({"id": "msgbatch_1", "processing_status": "ended" if self.polls >= 2 else "in_progress"})


def _ok(cid, payload, usage=None, stop="end_turn"):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return {"custom_id": cid, "result": {"type": "succeeded", "message": {
        "content": [{"type": "text", "text": text}], "stop_reason": stop, "usage": usage or {"input_tokens": 1000, "output_tokens": 100}}}}


def test_batch_round_trip_with_a_fake_api():
    http = FakeHttp([
        {"custom_id": "B", "result": {"type": "errored", "error": {}}},
        _ok("C", "I cannot do that"),
        _ok("D", GOOD, stop="max_tokens"),
        _ok("A", dict(GOOD, amount={"value": "$1", "quote": "We ask for $1 USDC"})),
        _ok("Z", GOOD),                                       # not asked for: ignored
    ])
    client = ex.BatchClient("sk-test", http=http, sleep=lambda s: None)
    res = ex.run_batch({"A": TEXT, "B": TEXT, "C": TEXT, "D": TEXT}, client=client)
    assert res["status"] == "done" and res["batch_id"] == "msgbatch_1"
    assert [r["custom_id"] for r in http.sent] == ["A", "B", "C", "D"]
    assert set(res["extracted"]) == {"A"}
    assert res["extracted"]["A"]["fields"]["amount"] is None and res["extracted"]["A"]["fields"]["token"]["value"] == "USDC"
    assert res["failed"] == {"B": "errored", "C": "parse: not JSON: Expecting value: line 1 column 1 (char 0)", "D": "stop_reason max_tokens"}
    assert res["usage"] == {"input_tokens": 3000, "output_tokens": 300}     # A, C and D succeeded at the API level
    assert all(c[2] == "sk-test" for c in http.calls) and http.polls == 2


def test_batch_that_never_ends_raises():
    class Stuck(FakeHttp):
        def __call__(self, method, url, key, body=None, timeout=60):
            if method == "GET" and not url.endswith("/results"):
                return json.dumps({"processing_status": "in_progress"})
            return super().__call__(method, url, key, body, timeout)
    c = ex.BatchClient("k", http=Stuck([]), sleep=lambda s: None, poll_seconds=30, max_wait_seconds=60)
    with pytest.raises(ex.BatchError):
        c.wait(c.create([]))


# --- the batch_id survives a wait that gives up (the batch itself runs up to 24 hours; results stay 29 days) ---------------

def _saved(batch_dir):
    names = sorted(n for n in os.listdir(batch_dir) if n.endswith(".json")) if os.path.isdir(batch_dir) else []
    return [json.load(open(os.path.join(batch_dir, n), encoding="utf-8")) for n in names]


class Recorder:
    """A client that can be told what to do; remembers every call."""

    def __init__(self, batch_id="msgbatch_1", wait_error=None, results=None, create_error=None):
        self.batch_id, self.wait_error, self._results, self.create_error = batch_id, wait_error, results or {}, create_error
        self.calls, self.seen_on_wait = [], None
        self.batch_dir = None

    def create(self, requests):
        self.calls.append(("create", [r["custom_id"] for r in requests]))
        if self.create_error:
            raise AssertionError(self.create_error)
        return self.batch_id

    def wait(self, bid):
        self.calls.append(("wait", bid))
        self.seen_on_wait = _saved(self.batch_dir)          # what is on disk at the moment we start waiting
        if self.wait_error:
            raise self.wait_error
        return {}

    def results(self, bid):
        self.calls.append(("results", bid))
        return self._results


def _answer(text=TEXT):
    return {"text": json.dumps(GOOD), "usage": {"input_tokens": 10, "output_tokens": 5}, "stop_reason": "end_turn"}


def test_the_batch_id_and_accounts_are_written_before_waiting(tmp_path):
    bd = str(tmp_path / "batches")
    c = Recorder(results={"A": _answer(), "B": _answer()})
    c.batch_dir = bd
    res = ex.run_batch({"A": TEXT, "B": TEXT}, client=c, batch_dir=bd)
    assert res["status"] == "done" and set(res["extracted"]) == {"A", "B"}
    assert [(e["batch_id"], e["accounts"], e["status"]) for e in c.seen_on_wait] == [("msgbatch_1", ["A", "B"], "open")]
    assert [e["status"] for e in _saved(bd)] == ["collected"]            # kept as a record, no longer open


def test_a_wait_that_gives_up_leaves_the_batch_open_and_the_next_run_continues_it(tmp_path):
    bd = str(tmp_path / "batches")
    first = Recorder(wait_error=ex.BatchError("batch msgbatch_1 not ended after 3600s"))
    first.batch_dir = bd
    res = ex.run_batch({"A": TEXT, "B": TEXT}, client=first, batch_dir=bd)
    assert res["status"] == "waiting" and res["batch_id"] == "msgbatch_1" and "msgbatch_1" in res["message"]
    assert [(e["batch_id"], e["status"]) for e in _saved(bd)] == [("msgbatch_1", "open")]
    second = Recorder(create_error="a new batch was created although one is still open", results={"A": _answer(), "B": _answer()})
    second.batch_dir = bd
    res = ex.run_batch({"A": TEXT, "B": TEXT}, client=second, batch_dir=bd)
    assert res["status"] == "done" and res["batch_id"] == "msgbatch_1" and set(res["extracted"]) == {"A", "B"}
    assert [c[0] for c in second.calls] == ["wait", "results"] and second.calls[0][1] == "msgbatch_1"
    assert [e["status"] for e in _saved(bd)] == ["collected"]
    third = Recorder(batch_id="msgbatch_2", results={"A": _answer()})                  # nothing open any more: a new batch is fine
    third.batch_dir = bd
    res = ex.run_batch({"A": TEXT}, client=third, batch_dir=bd)
    assert res["batch_id"] == "msgbatch_2" and third.calls[0] == ("create", ["A"])


def test_a_resumed_batch_only_gives_back_accounts_that_are_still_pending(tmp_path):
    bd = str(tmp_path / "batches")
    first = Recorder(wait_error=ex.BatchError("not ended"))
    first.batch_dir = bd
    ex.run_batch({"A": TEXT, "B": TEXT}, client=first, batch_dir=bd)
    second = Recorder(results={"A": _answer(), "B": _answer()})
    second.batch_dir = bd
    res = ex.run_batch({"B": TEXT, "C": TEXT}, client=second, batch_dir=bd)       # A was extracted elsewhere meanwhile; C is new
    assert set(res["extracted"]) == {"B"} and ("create", ["C"]) not in second.calls


def test_a_batch_the_api_no_longer_knows_is_dropped_and_a_new_one_is_sent(tmp_path):
    bd = str(tmp_path / "batches")
    first = Recorder(wait_error=ex.BatchError("not ended"))
    first.batch_dir = bd
    ex.run_batch({"A": TEXT}, client=first, batch_dir=bd)
    second = Recorder(batch_id="msgbatch_2", wait_error=ex.BatchError("HTTP 404 GET https://api.anthropic.com/v1/messages/batches/msgbatch_1: not found"))
    second.batch_dir = bd
    res = ex.run_batch({"A": TEXT}, client=second, batch_dir=bd)
    # msgbatch_1 was lost -> a new batch (msgbatch_2) was created; its own wait then fails the same way in this fake, so it waits
    assert ("create", ["A"]) in second.calls and res["status"] in ("waiting", "done")
    assert sorted(e["status"] for e in _saved(bd) if e["batch_id"] == "msgbatch_1") == ["lost"]


def test_a_request_that_could_not_be_created_leaves_no_open_batch(tmp_path):
    bd = str(tmp_path / "batches")
    c = Recorder(create_error="boom")
    with pytest.raises(AssertionError):
        ex.run_batch({"A": TEXT}, client=c, batch_dir=bd)
    assert _saved(bd) == []

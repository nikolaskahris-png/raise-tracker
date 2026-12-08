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
def no_network(monkeypatch):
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


def test_a_numeric_value_is_kept_as_text():
    fields, _ = ex.verify_fields({"amount": {"value": 105000, "quote": "We ask for $105,000 USDC"}}, TEXT)
    assert fields["amount"]["value"] == "105000"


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

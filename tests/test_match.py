"""Step 3: "asked -> done" matching, on hand-made fields and treasury flows. No judgement: one of five plain statements."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collector"))
import match as m  # noqa: E402

WALLET = "8XYwAvd4xvZKXcFA8WUtDEtpfNYqGgEfkpkVA8XBBe9e"
OTHER = "9g7ypc1eN1BDek7YcJu8owMhZo65QEUYeSqQjPxXJ1WA"
PROP = "71nYHjLpgY7evn9G4UaGCBd6cYHpGWzrzd3ESs2KUduG"
# voting ended 2025-11-14T00:00:00Z
PROPOSAL = {"address": PROP, "ticker": "UMBRA", "state": "Passed", "enqueued": 1763078400 - 259200, "duration_seconds": 259200}
ASOF = "2026-12-08"


def f(value, quote="q"):
    return {"value": value, "quote": quote}


def fields(amount="$105,000", token="USDC", recipient=WALLET):
    return {"amount": f(amount) if amount else None, "token": f(token) if token else None,
            "recipient": f(recipient) if recipient else None, "purpose": None, "deadline": None}


def flow(usdc, when="2025-11-15T18:36:59.000Z", to=WALLET, cls="market_approved", ticker="UMBRA", sig="SIG1", ref="", prior="", decision=""):
    """decision = the market_decision column of treasury-flows.csv: "Passed" when the transaction's OWN proposal passed (a chain link),
    "none" when it has no proposal and prior_vote_address is only the most recent proposal in a time window (not a link)."""
    return {"ticker": ticker, "class": cls, "time_utc": when, "usdc": f"{-usdc:.6f}", "counterparty": to, "signature": sig,
            "decision_ref": ref, "prior_vote_address": prior, "market_decision": decision}


def test_end_of_voting():
    assert m.proposal_end_utc(PROPOSAL) == "2025-11-14T00:00:00.000Z"


def test_matched_gives_the_transaction_link():
    r = m.match_proposal(PROPOSAL, fields(), [flow(105000)], ASOF)
    assert r["status"] == "matched" and r["text"] == "matches: https://explorer.solana.com/tx/SIG1"
    assert r["recipient_checked"] is True and r["linked_by_proposal"] is False


@pytest.mark.parametrize("paid,ok", [(105000, True), (106049, True), (103951, True), (106051, False), (103949, False), (150000, False)])
def test_amount_within_one_percent(paid, ok):
    assert (m.match_proposal(PROPOSAL, fields(), [flow(paid)], ASOF)["status"] == "matched") is ok


def test_not_found_says_as_of_when():
    r = m.match_proposal(PROPOSAL, fields(), [], ASOF)
    assert r == {"status": "not_found", "text": "no transfer found as of 2026-12-08"}


def test_the_transfer_must_come_after_the_vote_and_be_an_outflow_of_that_company():
    flows = [flow(105000, when="2025-11-13T23:59:59.000Z"),            # before voting ended
             flow(105000, when="2025-11-14T00:00:00.000Z"),            # at the moment it ended: not after
             flow(105000, ticker="LOYAL"),                              # other company
             flow(105000, cls="team_budget"),                           # the monthly allowance is not a proposal payment
             {**flow(105000), "usdc": "105000.000000"},                 # an inflow
             flow(105000, to=OTHER)]                                    # the text names another wallet
    assert m.match_proposal(PROPOSAL, fields(), flows, ASOF)["status"] == "not_found"


def test_equal_amount_alone_is_not_a_match():
    """Found on real data: a made-up "$5,000" 'matched' another proposal's $5,000 payment. Without a wallet address in the text
    or a chain link to this proposal, the result is 'unconfirmed' and shows the link, never 'matches'."""
    for rec in ("the core team", None):
        r = m.match_proposal(PROPOSAL, fields(recipient=rec), [flow(105000, to=OTHER)], ASOF)
        assert r["status"] == "unconfirmed" and r["url"].endswith("SIG1") and not r["text"].startswith("matches")
    linked = flow(105000, to=OTHER, ref=f"#1 {PROP}")
    r = m.match_proposal(PROPOSAL, fields(recipient="the core team"), [linked], ASOF)   # no address in the text, but the chain links it
    assert r["status"] == "matched" and r["recipient_checked"] is False and r["linked_by_proposal"] is True
    r = m.match_proposal(PROPOSAL, fields(recipient="the core team"), [flow(105000, to=OTHER), linked], ASOF)
    assert r["status"] == "matched" and r["linked_by_proposal"] is True                 # the linked one wins over the look-alike
    two = f"{WALLET} and {OTHER}"
    assert m.recipient_address(f(two)) is None                         # two addresses: nothing is compared


def test_a_flow_the_chain_links_to_this_proposal_is_preferred_over_an_earlier_one():
    flows = [flow(105000, when="2025-11-15T00:00:00.000Z", sig="EARLY"),
             flow(105000, when="2025-11-20T00:00:00.000Z", sig="LINKED", ref=f"#1 {PROP}")]
    r = m.match_proposal(PROPOSAL, fields(), flows, ASOF)
    assert r["signature"] == "LINKED" and r["linked_by_proposal"] is True and r["other_candidates"] == 1
    flows[1] = flow(105000, when="2025-11-20T00:00:00.000Z", sig="ADMIN", cls="admin_after_vote", prior=PROP, decision="Passed")
    assert m.match_proposal(PROPOSAL, fields(), flows, ASOF)["signature"] == "ADMIN"


def test_paid_in_installments_adds_up_only_flows_the_chain_links_to_this_proposal():
    a = flow(1000, sig="S1", ref=f"#1 {PROP}", when="2025-11-20T00:00:00.000Z")
    b = flow(1000, sig="S2", prior=PROP, decision="Passed", when="2025-11-21T00:00:00.000Z", cls="admin_after_vote")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000"), [b, a], ASOF)
    assert r["status"] == "matched" and r["signatures"] == ["S1", "S2"] and r["usdc"] == "-2000.000000"
    assert r["text"].startswith("matches (2 transfers, total 2000.000000 USDC): https://explorer.solana.com/tx/S1 ")
    unlinked = flow(1000, sig="S2", when="2025-11-21T00:00:00.000Z")           # looks similar but the chain does not link it
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000"), [a, unlinked], ASOF)   # the chain links only 1,000: reported, not "not found"
    assert r["status"] == "linked_other_amount" and "total 1000 USDC (asked 2000)" in r["text"]
    two_wallets = flow(1000, sig="S2", prior=PROP, decision="Passed", to=OTHER, when="2025-11-21T00:00:00.000Z")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000", recipient=None), [a, two_wallets], ASOF)   # linked, adds up, but two recipients
    assert r["status"] == "unconfirmed" and "several recipients" in r["text"]


@pytest.mark.parametrize("amount", [None, "", "a lot", "$50k-$100k", "1.200.000", "1,5M", "$100 and $200", "0"])
def test_no_usable_amount_is_not_checkable(amount):
    r = m.match_proposal(PROPOSAL, fields(amount=amount), [flow(105000)], ASOF)
    assert r["status"] == "not_checkable" and "amount" in r["text"]


@pytest.mark.parametrize("token", [None, "META", "SOL", "ETH"])
def test_token_other_than_usdc_is_not_checkable(token):
    r = m.match_proposal(PROPOSAL, fields(token=token), [flow(105000)], ASOF)
    assert r["status"] == "not_checkable" and "USDC" in r["text"]


def test_a_proposal_that_did_not_pass_expects_no_transfer():
    for state in ("Failed", "Removed", "Pending", "Draft"):
        r = m.match_proposal({**PROPOSAL, "state": state}, fields(), [flow(105000)], ASOF)
        assert r["status"] == "not_applicable" and state in r["text"]


@pytest.mark.parametrize("text,value", [("$105,000", 105000), ("105,000 USDC", 105000), ("250k", 250000), ("$1.2M", 1200000), ("US$ 99.50", 99.5),
                                         ("  42 ", 42), ("1000000", 1000000)])
def test_parse_amount(text, value):
    assert m.parse_amount(text) == m.Decimal(str(value))


def test_parse_amount_rejects_non_strings():
    assert m.parse_amount(None) is None and m.parse_amount(105000) is None


def test_all_statements_are_english_because_the_site_is():
    texts = [m.match_proposal({**PROPOSAL, "state": "Failed"}, fields(), [], ASOF)["text"],
             m.match_proposal(PROPOSAL, fields(amount=None), [], ASOF)["text"],
             m.match_proposal(PROPOSAL, fields(token="SOL"), [], ASOF)["text"],
             m.match_proposal(PROPOSAL, fields(), [], ASOF)["text"],
             m.match_proposal(PROPOSAL, fields(), [flow(105000)], ASOF)["text"],
             m.match_proposal(PROPOSAL, fields(recipient=None), [flow(105000)], ASOF)["text"]]
    assert texts[0] == "did not pass (Failed): no transfer expected"
    assert texts[1] == "not checked: the text does not state a single clear amount"
    assert texts[2].startswith("not checked: the token is not USDC")
    assert texts[3] == "no transfer found as of 2026-12-08"
    assert texts[4] == "matches: https://explorer.solana.com/tx/SIG1"
    assert texts[5].startswith("not confirmed: a transfer of the same amount exists (https://explorer.solana.com/tx/SIG1)")
    for t in texts:
        assert t.isascii(), t                                     # no Greek (or any non-English) letters left


def test_a_counterparty_with_several_addresses_is_compared_as_a_set():
    """treasury-flows.csv joins all receiving accounts of one transaction with a space (28 such rows in the real data).
    The set decides whether the text's wallet is among them; it does not make the transaction a match (see the next tests)."""
    linked = f"#1 {PROP}"
    for cp in (f"{OTHER} {WALLET}", f"{WALLET} {OTHER}", f"{OTHER}  {WALLET} "):
        r = m.match_proposal(PROPOSAL, fields(), [flow(105000, to=cp, ref=linked)], ASOF)
        assert r["status"] == "matched" and r["recipient_checked"] is True, cp
    assert m.match_proposal(PROPOSAL, fields(), [flow(105000, to=f"{OTHER} {OTHER[::-1]}", ref=linked)], ASOF)["status"] == "not_found"
    assert m.match_proposal(PROPOSAL, fields(), [flow(105000, to=WALLET[:-1])], ASOF)["status"] == "not_found"   # a prefix is not the address
    assert m.match_proposal(PROPOSAL, fields(), [flow(105000, to="")], ASOF)["status"] == "not_found"


def test_installments_to_a_counterparty_with_several_addresses():
    cp = f"{OTHER} {WALLET}"
    a = flow(1000, sig="S1", to=cp, ref=f"#1 {PROP}", when="2025-11-20T00:00:00.000Z")
    b = flow(1000, sig="S2", to=cp, prior=PROP, decision="Passed", when="2025-11-21T00:00:00.000Z", cls="admin_after_vote")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000"), [a, b], ASOF)
    assert r["status"] == "matched" and r["signatures"] == ["S1", "S2"] and r["recipient_checked"] is True
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000", recipient=OTHER[::-1][:44]), [a, b], ASOF)   # text names a different wallet
    assert r["status"] == "not_found"


# --- the Gemini review of PR #45 (9/12, checked by Opus): each test below FAILED before its fix ---------------------------

def _ref(n=1, account=PROP):
    return f"#{n} {account}"


@pytest.mark.parametrize("token", ["$", "USD", "US$", "usd"])
def test_only_usdc_means_usdc_a_dollar_sign_does_not(token):                                   # item 5
    r = m.match_proposal(PROPOSAL, fields(token=token), [flow(105000)], ASOF)
    assert r["status"] == "not_checkable" and "USDC" in r["text"]


@pytest.mark.parametrize("token", ["USDC", "usdc", "USD Coin", " USDC "])
def test_usdc_and_usd_coin_are_usdc(token):
    assert m.match_proposal(PROPOSAL, fields(token=token), [flow(105000)], ASOF)["status"] == "matched"


@pytest.mark.parametrize("quote", [
    "We ask for $5,000 per month", "$5,000 monthly", "$5,000/month", "$5,000 a month", "$5,000 PER YEAR", "$5,000 annually",
    "a spending limit of $5,000", "Spending Limit: $5,000", "up to $5,000", "Up To $5,000 USDC",
])
def test_a_recurring_or_capped_amount_is_not_checkable(quote):                                 # item 4
    r = m.match_proposal(PROPOSAL, {**fields(amount="$5,000"), "amount": f("$5,000", quote)}, [flow(5000)], ASOF)
    assert r["status"] == "not_checkable" and "one-time" in r["text"] and r["text"].startswith("not checked:")


@pytest.mark.parametrize("quote", ["We ask for $5,000 USDC", "We ask for $5,000 USDC to set up tooling", "the group supports this"])
def test_an_ordinary_one_time_quote_is_still_checked(quote):
    r = m.match_proposal(PROPOSAL, {**fields(amount="$5,000"), "amount": f("$5,000", quote)}, [flow(5000)], ASOF)
    assert r["status"] == "matched"


def test_a_flow_the_chain_links_to_another_proposal_is_never_this_proposals_payment():       # item 6
    OTHER_PROP = "3seyB3i5bLQcUReaQoLkgwkNbVH7U7nnfiAFVaNawU6F"
    theirs = flow(105000, ref=_ref(2, OTHER_PROP))                       # same amount, same wallet, but another proposal's payment
    assert m.match_proposal(PROPOSAL, fields(), [theirs], ASOF)["status"] == "not_found"
    assert m.match_proposal(PROPOSAL, fields(recipient="the core team"), [theirs], ASOF)["status"] == "not_found"
    mine = flow(105000, sig="MINE", ref=_ref(1))
    r = m.match_proposal(PROPOSAL, fields(), [theirs, mine], ASOF)
    assert r["status"] == "matched" and r["signature"] == "MINE" and r["other_candidates"] == 0


def test_prior_vote_that_is_only_a_time_window_guess_is_not_a_chain_link():                  # item 7
    window = flow(105000, to=OTHER, cls="admin_after_vote", prior=PROP, decision="none")
    r = m.match_proposal(PROPOSAL, fields(recipient="the core team"), [window], ASOF)
    assert r["status"] == "unconfirmed" and r["url"].endswith("SIG1") and not r["text"].startswith("matches")
    r = m.match_proposal(PROPOSAL, fields(), [{**window, "counterparty": WALLET}], ASOF)     # the text names the wallet that got it
    assert r["status"] == "matched" and r["linked_by_proposal"] is False and r["recipient_checked"] is True
    own = flow(105000, to=OTHER, cls="admin_after_vote", prior=PROP, decision="Passed")      # its own proposal passed: a real link
    r = m.match_proposal(PROPOSAL, fields(recipient="the core team"), [own], ASOF)
    assert r["status"] == "matched" and r["linked_by_proposal"] is True and r["recipient_checked"] is False


def test_a_time_window_prior_vote_does_not_beat_a_real_link_and_is_not_added_up_as_installments():
    a = flow(1000, sig="S1", ref=_ref(), when="2025-11-20T00:00:00.000Z")
    window = flow(1000, sig="S2", prior=PROP, decision="none", cls="admin_after_vote", when="2025-11-21T00:00:00.000Z")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000", recipient=None), [a, window], ASOF)
    assert r["status"] == "linked_other_amount" and "total 1000 USDC (asked 2000)" in r["text"] and "S2" not in r["text"]


def test_several_recipients_in_one_transaction_is_never_matched_without_a_chain_link():      # item 8
    cp = f"{WALLET} {OTHER}"
    r = m.match_proposal(PROPOSAL, fields(), [flow(105000, to=cp)], ASOF)                   # the text's wallet is one of two
    assert r["status"] == "unconfirmed" and "several recipients in one transaction" in r["text"] and r["url"].endswith("SIG1")
    r = m.match_proposal(PROPOSAL, fields(recipient=None), [flow(105000, to=cp)], ASOF)
    assert r["status"] == "unconfirmed" and "several recipients in one transaction" in r["text"]
    r = m.match_proposal(PROPOSAL, fields(), [flow(105000, to=cp, ref=_ref())], ASOF)       # the chain links it: fine
    assert r["status"] == "matched" and r["linked_by_proposal"] is True
    one = flow(105000, to=WALLET, sig="ONE")                                                 # a single recipient that the text names: fine
    assert m.match_proposal(PROPOSAL, fields(), [one], ASOF)["status"] == "matched"


def test_linked_transfers_with_another_total_are_reported_not_called_missing():              # item 9
    a = flow(60000, sig="S1", ref=_ref(), when="2025-11-20T00:00:00.000Z")
    b = flow(30000, sig="S2", ref=_ref(), when="2025-11-21T00:00:00.000Z")
    r = m.match_proposal(PROPOSAL, fields(recipient=None), [b, a], ASOF)
    assert r["status"] == "linked_other_amount"
    assert r["text"] == ("transfers linked to this proposal total 90000 USDC (asked 105000): "
                         "https://explorer.solana.com/tx/S1 https://explorer.solana.com/tx/S2")
    assert r["signatures"] == ["S1", "S2"] and r["usdc"] == "-90000.000000" and "no transfer found" not in r["text"]
    one = flow(104000 - 5000, sig="S3", ref=_ref())                                          # a single linked transfer with another amount
    r = m.match_proposal(PROPOSAL, fields(), [one], ASOF)
    assert r["status"] == "linked_other_amount" and "total 99000 USDC (asked 105000)" in r["text"]
    after_vote = flow(60000, ref=_ref(), when="2025-11-13T00:00:00.000Z")                    # before voting ended: not counted
    assert m.match_proposal(PROPOSAL, fields(), [after_vote], ASOF)["status"] == "not_found"
    for other in (flow(60000, ref=_ref(), ticker="LOYAL"), flow(60000, ref=_ref(), cls="team_budget")):
        assert m.match_proposal(PROPOSAL, fields(), [other], ASOF)["status"] == "not_found"


def test_chain_linked_transfers_beat_a_look_alike_that_the_chain_does_not_link():
    linked_part = flow(1000, sig="S1", ref=_ref(), when="2025-11-20T00:00:00.000Z")
    linked_part2 = flow(1000, sig="S2", ref=_ref(), when="2025-11-21T00:00:00.000Z")
    lookalike = flow(2000, sig="LOOK", to=OTHER, when="2025-11-22T00:00:00.000Z")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000", recipient=None), [lookalike, linked_part, linked_part2], ASOF)
    assert r["status"] == "matched" and r["signatures"] == ["S1", "S2"]
    r = m.match_proposal(PROPOSAL, fields(amount="$5,000", recipient=None), [flow(5000, to=OTHER), linked_part], ASOF)
    assert r["status"] == "linked_other_amount"                  # what the chain links is a fact; the look-alike is only a guess


def test_installments_are_grouped_by_the_set_of_addresses_not_by_the_string():              # item 10
    a = flow(1000, sig="S1", to=f"{WALLET} {OTHER}", ref=_ref(), when="2025-11-20T00:00:00.000Z")
    b = flow(1000, sig="S2", to=f"{OTHER} {WALLET}", ref=_ref(), when="2025-11-21T00:00:00.000Z")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000", recipient=None), [a, b], ASOF)
    assert r["status"] == "matched" and r["signatures"] == ["S1", "S2"]
    # with an address in the text: every linked flow whose set contains it counts, even if the sets differ
    c = flow(1000, sig="S1", to=WALLET, ref=_ref(), when="2025-11-20T00:00:00.000Z")
    d = flow(1000, sig="S2", to=f"{WALLET} {OTHER}", ref=_ref(), when="2025-11-21T00:00:00.000Z")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000"), [c, d], ASOF)
    assert r["status"] == "matched" and r["signatures"] == ["S1", "S2"] and r["recipient_checked"] is True
    e = flow(1000, sig="S3", to=OTHER, ref=_ref(), when="2025-11-22T00:00:00.000Z")           # a flow without the wallet is not added
    r = m.match_proposal(PROPOSAL, fields(amount="$3,000"), [c, d, e], ASOF)
    assert r["status"] == "linked_other_amount"
    # two different recipients with no address in the text: they are NOT one group
    f1 = flow(1000, sig="S1", to=WALLET, ref=_ref(), when="2025-11-20T00:00:00.000Z")
    f2 = flow(1000, sig="S2", to=OTHER, ref=_ref(), when="2025-11-21T00:00:00.000Z")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000", recipient=None), [f1, f2], ASOF)
    assert r["status"] == "unconfirmed" and "several recipients" in r["text"] and "S1" in r["text"] and "S2" in r["text"]

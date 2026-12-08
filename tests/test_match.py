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


def flow(usdc, when="2025-11-15T18:36:59.000Z", to=WALLET, cls="market_approved", ticker="UMBRA", sig="SIG1", ref="", prior=""):
    return {"ticker": ticker, "class": cls, "time_utc": when, "usdc": f"{-usdc:.6f}", "counterparty": to, "signature": sig,
            "decision_ref": ref, "prior_vote_address": prior}


def test_end_of_voting():
    assert m.proposal_end_utc(PROPOSAL) == "2025-11-14T00:00:00.000Z"


def test_matched_gives_the_transaction_link():
    r = m.match_proposal(PROPOSAL, fields(), [flow(105000)], ASOF)
    assert r["status"] == "matched" and r["text"] == "ταιριάζει: https://explorer.solana.com/tx/SIG1"
    assert r["recipient_checked"] is True and r["linked_by_proposal"] is False


@pytest.mark.parametrize("paid,ok", [(105000, True), (106049, True), (103951, True), (106051, False), (103949, False), (150000, False)])
def test_amount_within_one_percent(paid, ok):
    assert (m.match_proposal(PROPOSAL, fields(), [flow(paid)], ASOF)["status"] == "matched") is ok


def test_not_found_says_as_of_when():
    r = m.match_proposal(PROPOSAL, fields(), [], ASOF)
    assert r == {"status": "not_found", "text": "δεν βρέθηκε μεταφορά ως 2026-12-08"}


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
    or a chain link to this proposal, the result is 'unconfirmed' and shows the link, never 'ταιριάζει'."""
    for rec in ("the core team", None):
        r = m.match_proposal(PROPOSAL, fields(recipient=rec), [flow(105000, to=OTHER)], ASOF)
        assert r["status"] == "unconfirmed" and r["url"].endswith("SIG1") and not r["text"].startswith("ταιριάζει")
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
    flows[1] = flow(105000, when="2025-11-20T00:00:00.000Z", sig="ADMIN", cls="admin_after_vote", prior=PROP)
    assert m.match_proposal(PROPOSAL, fields(), flows, ASOF)["signature"] == "ADMIN"


def test_paid_in_installments_adds_up_only_flows_the_chain_links_to_this_proposal():
    a = flow(1000, sig="S1", ref=f"#1 {PROP}", when="2025-11-20T00:00:00.000Z")
    b = flow(1000, sig="S2", prior=PROP, when="2025-11-21T00:00:00.000Z", cls="admin_after_vote")
    r = m.match_proposal(PROPOSAL, fields(amount="$2,000"), [b, a], ASOF)
    assert r["status"] == "matched" and r["signatures"] == ["S1", "S2"] and r["usdc"] == "-2000.000000"
    assert r["text"].startswith("ταιριάζει (2 μεταφορές, σύνολο 2000.000000 USDC): https://explorer.solana.com/tx/S1 ")
    unlinked = flow(1000, sig="S2", when="2025-11-21T00:00:00.000Z")           # looks similar but the chain does not link it
    assert m.match_proposal(PROPOSAL, fields(amount="$2,000"), [a, unlinked], ASOF)["status"] == "not_found"
    two_wallets = flow(1000, sig="S2", prior=PROP, to=OTHER, when="2025-11-21T00:00:00.000Z")
    assert m.match_proposal(PROPOSAL, fields(amount="$2,000", recipient=None), [a, two_wallets], ASOF)["status"] == "not_found"


@pytest.mark.parametrize("amount", [None, "", "a lot", "$50k-$100k", "1.200.000", "1,5M", "$100 and $200", "0"])
def test_no_usable_amount_is_not_checkable(amount):
    r = m.match_proposal(PROPOSAL, fields(amount=amount), [flow(105000)], ASOF)
    assert r["status"] == "not_checkable" and "ποσό" in r["text"]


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

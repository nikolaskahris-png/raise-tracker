"""Step 3 of "Asked -> Done": set what a proposal's text asked for next to what the treasury did afterwards.
Input: the verified fields of a proposal (collector/extract.py) and the treasury movements we already classify
(data/treasury-flows.csv). Output, per proposal, one plain statement and nothing else: no judgement, no score.

  matched       an outflow of the same company, after the proposal's voting ended, whose USDC amount is within 1% of the amount asked
                AND either the transfer pays ONE address and the text names that address, or the chain links the transfer to this
                proposal -> "matches: <transaction link>". Chain-linked transfers to the same recipient(s) are added up (installments).
  unconfirmed   a transfer of the same amount exists, but it cannot be tied to the proposal: the text gives no wallet address and the
                chain does not link it, or it pays several addresses in one transaction (the amount is the total) and the chain does
                not link it, or the linked transfers add up to the amount but go to different recipients: shown with links, never as
                a match
  linked_other_amount  the chain links transfers to this proposal but their total is not within 1% of the amount asked
                -> "transfers linked to this proposal total X USDC (asked Y)" with the links (not "no transfer found")
  not_found     the proposal is checkable and no such outflow exists in the data as of <date> -> "no transfer found as of <date>"
  not_checkable the text gives no usable amount, the amount is a recurring or capped one (per month, spending limit, up to ...), or
                the token is not USDC (the treasury data is USDC only) -> says why
  not_applicable the proposal did not pass, so no transfer is expected

The match looks only at USDC outflows that are not the team's monthly allowance (class team_budget) and not inflows.
What counts as "the chain links it" (see scripts/classify.mjs, flowColumns): decision_ref names this proposal, or prior_vote_address
names it AND market_decision is "Passed" (the transaction's own proposal passed). prior_vote_address with market_decision "none" is
only the most recent proposal inside a time window for an admin transaction that has no proposal of its own: that is a time guess,
not a link, and is not used. A flow whose decision_ref names ANOTHER proposal is never this proposal's payment.
A flow that the chain links to this very proposal is preferred over one that only fits by amount.
"""
import datetime as dt
import re
from decimal import Decimal, InvalidOperation

EXPLORER_TX = "https://explorer.solana.com/tx/"
TOLERANCE = Decimal("0.01")
OUTFLOW_CLASSES = ("market_approved", "admin_after_vote", "other_out")
USDC_NAMES = {"USDC", "USD COIN"}      # "$", "USD" and "US$" name a currency, not the token: they are not read as USDC
# An amount that is not a one-time payment: a monthly / yearly sum, a spending limit, a ceiling.
_RECURRING = re.compile(r"\b(?:per\s+(?:month|year)|monthly|annually|a\s+month|spending\s+limit|up\s+to)\b|/\s*month\b", re.IGNORECASE)
_ADDR = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
_AMOUNT = re.compile(r"^(?:US)?\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*([kKmM])?\s*(?:USDC|USD|\$)?$")
_SUFFIX = {"k": Decimal(1000), "m": Decimal(1000000)}


def parse_amount(value):
    """'$105,000' / '250k USDC' / '1.2M' -> Decimal; None for anything not exactly one plain number
    (ranges, European 1.200.000, '1,5M', words, several numbers)."""
    if not isinstance(value, str):
        return None
    m = _AMOUNT.match(value.strip())
    if not m:
        return None
    try:
        n = Decimal(m.group(1).replace(",", "") + (m.group(2) or ""))
    except InvalidOperation:
        return None
    n *= _SUFFIX.get((m.group(3) or "").lower(), Decimal(1))
    return n if n > 0 else None


def is_usdc(token_field):
    v = (token_field or {}).get("value") if isinstance(token_field, dict) else None
    return isinstance(v, str) and v.strip().upper() in USDC_NAMES


def recipient_address(recipient_field):
    """The one wallet address named in the recipient field, or None (no address, or several)."""
    v = (recipient_field or {}).get("value") if isinstance(recipient_field, dict) else None
    found = set(_ADDR.findall(v)) if isinstance(v, str) else set()
    return found.pop() if len(found) == 1 else None


def proposal_end_utc(p):
    """When voting ended: enqueued timestamp + duration, as 'YYYY-MM-DDTHH:MM:SS.000Z' (the format of treasury-flows.csv)."""
    t = dt.datetime.fromtimestamp(p["enqueued"] + p["duration_seconds"], dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _addresses(counterparty):
    """treasury-flows.csv joins every receiving account of one transaction with a space: compare as a set, not as one string."""
    return set((counterparty or "").split())


def _decision_ref_account(flow):
    """decision_ref is '#<number> <account>' (empty when the transaction has no proposal of its own)."""
    parts = (flow.get("decision_ref") or "").split()
    return parts[-1] if parts else ""


def _linked(flow, address):
    """The chain itself links this flow to proposal `address`: decision_ref names it, or prior_vote_address names it while the
    transaction's own proposal passed (market_decision "Passed"). A prior_vote_address with market_decision "none" is a time guess."""
    if _decision_ref_account(flow) == address:
        return True
    return flow.get("prior_vote_address") == address and flow.get("market_decision") == "Passed"


def _linked_outflows(proposal, after, flows, address):
    """Outflows the chain links to this proposal, after voting ended. When the text names a wallet, only those that paid it
    (a linked transfer to somebody else is not what the text describes)."""
    return sorted((f for f in flows if f["ticker"] == proposal["ticker"] and f["class"] in OUTFLOW_CLASSES and f["time_utc"] > after
                   and _linked(f, proposal["address"]) and -Decimal(f["usdc"]) > 0
                   and (address is None or address in _addresses(f["counterparty"]))), key=lambda f: f["time_utc"])


def _installments(linked, amount, address):
    """Paid in several transfers: the outflows the chain itself links to THIS proposal, to the same recipient(s), whose sum is within
    1% of the amount. `linked` already holds only the flows whose address set contains the text's wallet when the text names one,
    so they are all added; without an address, flows are grouped by their SET of addresses (not by the raw string).
    Only chain-linked flows are added up, never look-alikes."""
    if address is not None:
        groups = [linked]
    else:
        by_set = {}
        for f in linked:
            by_set.setdefault(frozenset(_addresses(f["counterparty"])), []).append(f)
        groups = [by_set[k] for k in sorted(by_set, key=lambda k: sorted(k))]
    for parts in groups:
        if len(parts) > 1 and abs(sum(-Decimal(f["usdc"]) for f in parts) - amount) <= amount * TOLERANCE:
            return parts
    return None


def _plain(d):
    return format(d.normalize(), "f")


def match_proposal(proposal, fields, flows, as_of):
    """proposal: {address, ticker, state, enqueued, duration_seconds}; fields: verify_fields() output (name -> {value, quote} | None);
    flows: dict rows of treasury-flows.csv; as_of: 'YYYY-MM-DD', the date of the data (shown in the not_found text)."""
    if proposal["state"] != "Passed":
        return {"status": "not_applicable", "text": f"did not pass ({proposal['state']}): no transfer expected"}
    amount_field = fields.get("amount") or {}
    amount = parse_amount(amount_field.get("value"))
    if amount is None:
        return {"status": "not_checkable", "text": "not checked: the text does not state a single clear amount"}
    if _RECURRING.search(f"{amount_field.get('quote') or ''} {amount_field.get('value') or ''}"):
        return {"status": "not_checkable", "text": "not checked: the amount is a recurring or capped amount (per month or year, "
                                                   "spending limit, up to), not a one-time payment"}
    if not is_usdc(fields.get("token")):
        return {"status": "not_checkable", "text": "not checked: the token is not USDC or is not stated (the treasury data is USDC only)"}
    address = recipient_address(fields.get("recipient"))
    after = proposal_end_utc(proposal)
    acct = proposal["address"]
    hits = []
    for f in flows:
        if f["ticker"] != proposal["ticker"] or f["class"] not in OUTFLOW_CLASSES or f["time_utc"] <= after:
            continue
        ref = _decision_ref_account(f)
        if ref and ref != acct:                 # the chain says this transfer belongs to ANOTHER proposal
            continue
        paid = -Decimal(f["usdc"])
        if paid <= 0 or abs(paid - amount) > amount * TOLERANCE:
            continue
        if address is not None and address not in _addresses(f["counterparty"]):
            continue
        hits.append(f)
    hits.sort(key=lambda f: (not _linked(f, acct), f["time_utc"]))
    # "matched" needs more than an equal amount: the chain itself links the transfer to this proposal, or the transfer pays ONE
    # address and the text names it. An equal amount alone can be another proposal's payment, and a transaction that pays several
    # addresses reports their total, so the text's wallet being one of them proves nothing about the amount.
    confirmed = [f for f in hits if _linked(f, acct) or (address is not None and len(_addresses(f["counterparty"])) == 1)]
    if confirmed:
        f = confirmed[0]
        return {"status": "matched", "text": f"matches: {EXPLORER_TX}{f['signature']}", "signature": f["signature"],
                "url": EXPLORER_TX + f["signature"], "time_utc": f["time_utc"], "usdc": f["usdc"], "counterparty": f["counterparty"],
                "linked_by_proposal": _linked(f, acct), "recipient_checked": address is not None,
                "other_candidates": len(confirmed) - 1}
    linked = _linked_outflows(proposal, after, flows, address)
    if linked:
        parts = _installments(linked, amount, address)
        if parts:
            total = sum(-Decimal(f["usdc"]) for f in parts)
            urls = [EXPLORER_TX + f["signature"] for f in parts]
            return {"status": "matched", "text": f"matches ({len(parts)} transfers, total {total:f} USDC): " + " ".join(urls),
                    "signatures": [f["signature"] for f in parts], "urls": urls, "usdc": f"{-total:.6f}",
                    "counterparty": parts[0]["counterparty"], "linked_by_proposal": True, "recipient_checked": address is not None,
                    "other_candidates": 0}
        # What the chain links to this proposal is a fact; a look-alike elsewhere is only a guess, so the linked transfers are reported.
        total = sum(-Decimal(f["usdc"]) for f in linked)
        urls = [EXPLORER_TX + f["signature"] for f in linked]
        base = {"signatures": [f["signature"] for f in linked], "urls": urls, "usdc": f"{-total:.6f}"}
        if abs(total - amount) <= amount * TOLERANCE:      # they add up, but to different recipients: not one payment we can confirm
            return {"status": "unconfirmed", **base, "text": f"not confirmed: transfers linked to this proposal total {_plain(total)} USDC "
                    f"(asked {_plain(amount)}) but go to several recipients: " + " ".join(urls)}
        return {"status": "linked_other_amount", **base,
                "text": f"transfers linked to this proposal total {_plain(total)} USDC (asked {_plain(amount)}): " + " ".join(urls)}
    if hits:
        f = hits[0]
        reason = ("it pays several recipients in one transaction (the amount is their total)" if len(_addresses(f["counterparty"])) > 1
                  else "the text gives no recipient address")
        return {"status": "unconfirmed", "signature": f["signature"], "url": EXPLORER_TX + f["signature"], "time_utc": f["time_utc"],
                "usdc": f["usdc"], "counterparty": f["counterparty"], "other_candidates": len(hits) - 1,
                "text": f"not confirmed: a transfer of the same amount exists ({EXPLORER_TX}{f['signature']}), but {reason} "
                        "and the chain does not link it to this proposal"}
    return {"status": "not_found", "text": f"no transfer found as of {as_of}"}

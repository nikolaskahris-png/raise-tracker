"""Step 3 of "Asked -> Done": set what a proposal's text asked for next to what the treasury did afterwards.
Input: the verified fields of a proposal (collector/extract.py) and the treasury movements we already classify
(data/treasury-flows.csv). Output, per proposal, one plain statement and nothing else: no judgement, no score.

  matched       an outflow of the same company, after the proposal's voting ended, whose USDC amount is within 1% of the amount asked
                AND either the text names a wallet address and that address is among the transfer's counterparty addresses (a
                counterparty can hold several, space-separated), or the chain links the transfer to this proposal (decision_ref /
                prior_vote_address) -> "matches: <transaction link>". Several chain-linked transfers to one counterparty are added
                up (installments).
  unconfirmed   a transfer of the same amount exists, but the text gives no wallet address and the chain does not link it to this
                proposal: shown with its link, never as a match
  not_found     the proposal is checkable and no such outflow exists in the data as of <date> -> "no transfer found as of <date>"
  not_checkable the text gives no usable amount, or the token is not USDC (the treasury data is USDC only) -> says why
  not_applicable the proposal did not pass, so no transfer is expected

The match looks only at USDC outflows that are not the team's monthly allowance (class team_budget) and not inflows.
A flow that the chain links to this very proposal (decision_ref / prior_vote_address) is preferred over one that only fits by amount.
"""
import datetime as dt
import re
from decimal import Decimal, InvalidOperation

EXPLORER_TX = "https://explorer.solana.com/tx/"
TOLERANCE = Decimal("0.01")
OUTFLOW_CLASSES = ("market_approved", "admin_after_vote", "other_out")
USDC_NAMES = {"USDC", "USD", "$", "US$", "USD COIN"}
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


def _linked(flow, address):
    return address in (flow.get("decision_ref", "").split()[-1:] + [flow.get("prior_vote_address", "")])


def _installments(proposal, amount, address, flows, after):
    """Paid in several transfers: the outflows the chain itself links to THIS proposal, to one counterparty, whose sum is within
    1% of the amount. Only chain-linked flows are added up, never flows that merely look similar."""
    by_counterparty = {}
    for f in flows:
        if (f["ticker"] == proposal["ticker"] and f["class"] in OUTFLOW_CLASSES and f["time_utc"] > after
                and _linked(f, proposal["address"]) and -Decimal(f["usdc"]) > 0):
            by_counterparty.setdefault(f["counterparty"], []).append(f)
    for cp, parts in sorted(by_counterparty.items()):
        if len(parts) > 1 and (address is None or address in _addresses(cp)) \
                and abs(sum(-Decimal(f["usdc"]) for f in parts) - amount) <= amount * TOLERANCE:
            return sorted(parts, key=lambda f: f["time_utc"])
    return None


def match_proposal(proposal, fields, flows, as_of):
    """proposal: {address, ticker, state, enqueued, duration_seconds}; fields: verify_fields() output (name -> {value, quote} | None);
    flows: dict rows of treasury-flows.csv; as_of: 'YYYY-MM-DD', the date of the data (shown in the not_found text)."""
    if proposal["state"] != "Passed":
        return {"status": "not_applicable", "text": f"did not pass ({proposal['state']}): no transfer expected"}
    amount = parse_amount((fields.get("amount") or {}).get("value"))
    if amount is None:
        return {"status": "not_checkable", "text": "not checked: the text does not state a single clear amount"}
    if not is_usdc(fields.get("token")):
        return {"status": "not_checkable", "text": "not checked: the token is not USDC or is not stated (the treasury data is USDC only)"}
    address = recipient_address(fields.get("recipient"))
    after = proposal_end_utc(proposal)
    hits = []
    for f in flows:
        if f["ticker"] != proposal["ticker"] or f["class"] not in OUTFLOW_CLASSES or f["time_utc"] <= after:
            continue
        paid = -Decimal(f["usdc"])
        if paid <= 0 or abs(paid - amount) > amount * TOLERANCE:
            continue
        if address is not None and address not in _addresses(f["counterparty"]):
            continue
        hits.append(f)
    hits.sort(key=lambda f: (not _linked(f, proposal["address"]), f["time_utc"]))
    # "matched" needs more than an equal amount: the text names the wallet that received it, or the chain itself links the
    # transfer to this proposal. An equal amount alone can be another proposal's payment.
    confirmed = [f for f in hits if address is not None or _linked(f, proposal["address"])]
    if hits and not confirmed:
        f = hits[0]
        return {"status": "unconfirmed", "signature": f["signature"], "url": EXPLORER_TX + f["signature"], "time_utc": f["time_utc"],
                "usdc": f["usdc"], "counterparty": f["counterparty"], "other_candidates": len(hits) - 1,
                "text": f"not confirmed: a transfer of the same amount exists ({EXPLORER_TX}{f['signature']}), but the text gives no "
                        "recipient address and the chain does not link it to this proposal"}
    hits = confirmed
    if not hits:
        parts = _installments(proposal, amount, address, flows, after)
        if parts:
            total = sum(-Decimal(f["usdc"]) for f in parts)
            urls = [EXPLORER_TX + f["signature"] for f in parts]
            return {"status": "matched", "text": f"matches ({len(parts)} transfers, total {total:f} USDC): " + " ".join(urls),
                    "signatures": [f["signature"] for f in parts], "urls": urls, "usdc": f"{-total:.6f}",
                    "counterparty": parts[0]["counterparty"], "linked_by_proposal": True, "recipient_checked": address is not None,
                    "other_candidates": 0}
        return {"status": "not_found", "text": f"no transfer found as of {as_of}"}
    f = hits[0]
    return {"status": "matched", "text": f"matches: {EXPLORER_TX}{f['signature']}", "signature": f["signature"],
            "url": EXPLORER_TX + f["signature"], "time_utc": f["time_utc"], "usdc": f["usdc"], "counterparty": f["counterparty"],
            "linked_by_proposal": _linked(f, proposal["address"]), "recipient_checked": address is not None,
            "other_candidates": len(hits) - 1}

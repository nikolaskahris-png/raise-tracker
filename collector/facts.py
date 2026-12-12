"""Facts without AI: for every proposal and every company on the site, a list of facts {id, kind, text, display_values, url}, made
by code from files the repository already has. Nothing here reads the network, opens a memo link or calls a model.

- `text` is English (the site is English) and is written by code.
- `display_values` are the ONLY spellings of numbers, amounts, dates, addresses and tickers a model may copy into a sentence that
  cites this fact (summaries.py checks every such token in its text against them). They are made here, by code.
- `url` is where a reader checks the fact: the explorer (as on the site), the team's filing, GitHub, or a page of the site.
- The on-chain memo is a fact of its own, with its whole text (it is on the chain). The links inside it are never opened.
- `for_model` False marks a fact the site shows but the model is never given and may not cite: the token's price and pool, the slot a
  balance was read at and the months since the raise. They change at every scan without anything happening, and only the facts the
  model is given go into the item's hash, so a scan does not silently replace text a human has read (decision of Nikolas, 11/12/2026).

Which items: every proposal in data/proposal-asks.csv except `not_launched`; every company the site shows (a complete raise with a
minimum of at least `min_real_raise_usd` and a DAO, the rule of site/src/model.ts buildSite()).

The "Done" wording of each label (DONE_TEXT) is fixed English in code: the site's "Done" column comes from here, never from a model.
"""
import csv
import datetime as dt
import json
import os
import re
from decimal import Decimal, ROUND_HALF_UP

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "data")
REGISTRY = os.path.join(ROOT, "registry")
EXPLORER = "https://explorer.solana.com"
SITE = "site:"   # a page of this site; the site turns it into its own relative link (no host in the facts)
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

# The site's "Done" column, one fixed English text per label (proposal-asks.csv `label`). A model never writes these.
DONE_TEXT = {
    "as_asked": "paid as asked: the linked treasury movement has the same amount and the same recipient",
    "linked_differs": "a linked treasury movement differs from what the instructions ask",
    "asked_not_found": "no linked outflow found",
    "moved_without_transfer_in_proposal": "a treasury movement the chain links to this proposal, with no transfer in the instructions",
    "admin_move_in_time_window": "an admin-key movement after the vote; the chain does not link it to this proposal",
    "failed_nothing_moved": "the proposal did not pass; no treasury movement is linked to it",
    "failed_but_moved": "the proposal did not pass, but a treasury movement is linked to it",
    "no_money": "no transfer in the instructions",
    "not_decoded": "not decoded",
    "not_launched": "never launched for trading",
    "pending": "not decided yet",
    "treasury_not_tracked": "this DAO's treasury is not one the site reads",
    "other_asset_only": "asks for a token other than USDC; USDC movements do not show it",
}
# The kind of the fact "the spending limit allows the same monthly amount the launch budget set". Its own kind, because
# collector/summaries.py refuses a sentence or question that cites it and speaks of the limit changing (the review of PR #50 found
# four questions that claimed a change the data does not show: ARL, COPE, SOLO, AVICI).
LIMIT_SAME_KIND = "limit_same"
# The kind of the fact "what the team says on its metadao.fi company page it has done" (team_facts below). Its own kind, because
# collector/summaries.py refuses a sentence that cites it without saying that the team says so: it is the team's word, not a fact.
TEAM_SAYS_KIND = "team_says"
# How a recorded spending-limit change was approved (treasury.csv `spending_limit_changes`, field `path`), in words.
LIMIT_PATH_TEXT = {"admin": "by an admin key",
                   "proposal": "by a proposal that passed a market vote",
                   "other": "by a transaction whose approval path was not read"}
NETTING = "netted"   # BASKET-1: the reason a missing outflow does not prove the transfer did not happen


def limit_changes(t):
    """Every spending-limit change treasury.csv recorded for this company, oldest first (`spending_limit_changes`).

    The list is complete, and that is why a fact may say that no change has been RECORDED since launch:
    scripts/treasury.mjs builds it with spendingLimitChanges() (scripts/classify.mjs), which walks allSignatures() of the limit
    account -- pages of 1000 until a short page, with no cap on the number of transactions and no time window -- and keeps every
    one that runs Squads MultisigAddSpendingLimit or MultisigRemoveSpendingLimit. The account is a PDA of the multisig and the DAO
    (scripts/treasury.mjs), so a limit that is removed and added again lands on the same address and stays in the same history.
    Measured on the chain 11/12/2026 for three companies whose limit equals the launch budget: ARL 7 transactions, AVICI 37,
    SOLO 17 -- one page each, all of them read, and the only MultisigAddSpendingLimit in each is the launch transaction itself
    (it equals that row's launch_signature, which spendingLimitChanges() skips). So an empty list means nothing moved the limit.
    """
    out = []
    for c in (t.get("spending_limit_changes") or "").split():
        time, signature, path, action, amount, period = c.split("|")
        out.append({"time": time, "signature": signature, "path": path, "action": action, "amount": amount, "period": period})
    return out


def _last_limit_change(changes):
    """The words for the last recorded change: 'the limit was last set on 27 October 2026 by a proposal...' -> (text, date forms)."""
    if not changes:
        return "no transaction that set this limit is recorded in the limit account's history", []
    c = changes[-1]
    when = date_forms(c["time"])
    verb = "set" if c["action"] == "set" else "changed"
    return f"the limit was last {verb} on {when[1]} {LIMIT_PATH_TEXT[c['path']]}", when


def done_text(label, label_reason):
    """The fixed "Done" text of a proposal. `asked_not_found` adds the netting reason when label_reason gives it; `not_decoded`
    adds label_reason (why it is not decoded). An unknown label raises: a new label needs its own fixed wording here first."""
    if label not in DONE_TEXT:
        raise KeyError(f"no fixed Done text for label {label!r}")
    t = DONE_TEXT[label]
    if label == "asked_not_found" and NETTING in (label_reason or ""):
        t += ("; the treasury data records the net change per transaction, so a transfer that shares its transaction with an "
              "inflow is netted and shows no outflow: this does not prove the transfer did not happen")
    if label == "not_decoded":
        reason = re.sub(r"^not_decoded:\s*", "", label_reason or "").strip().rstrip(".")
        # a raw amount the code wrote ('300000.000000 USDC') is spelt like every other amount ('300,000.00 USDC')
        reason = re.sub(r"\b(\d+\.\d+) ([A-Z][A-Z0-9]{1,11})\b", lambda m: amount_forms(m.group(1), m.group(2))[0], reason)
        t += f": {reason}" if reason else ""
    return t


# --- number and date spellings ------------------------------------------------------------------------------------------

def _q(x, places):
    return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def group(x, places=2):
    """Decimal -> '5,047,249.68' (places decimals, thousands separators)."""
    return f"{_q(Decimal(x), places):,.{places}f}"


def short_usd(x):
    """$5.05M / $2M / $356.9K / $382 (the short forms the site and a model would use). One form per size, by code."""
    x = Decimal(x)
    a = abs(x)
    if a >= 1_000_000:
        s = f"{_q(a / 1_000_000, 2):f}".rstrip("0").rstrip(".") + "M"
    elif a >= 1_000:
        s = f"{_q(a / 1_000, 1):f}".rstrip("0").rstrip(".") + "K"
    else:
        s = f"{_q(a, 0):f}"
    return ("-" if x < 0 else "") + "$" + s


def amount_forms(x, token):
    """Every spelling of one amount a model may use. token = 'USDC' or a symbol or a mint address."""
    x = Decimal(x)
    whole = x == x.to_integral_value()
    nums = [group(x, 2)] + ([group(x, 0)] if whole else [])
    out = []
    for n in nums:
        out += [f"{n} {token}", n]
        if token == "USDC":
            out.append(f"${n}")
    if token == "USDC":
        out.append(short_usd(x))
    return list(dict.fromkeys(out))


def usd_forms(x):
    """A dollar figure (raises, treasury, budgets): $1,234,567.89, $1,234,568 (whole), $1.23M."""
    x = Decimal(x)
    out = [f"${group(x, 2)}", f"${group(x, 0)}", short_usd(x)]
    return list(dict.fromkeys(out))


def date_forms(iso):
    """'2026-03-14T10:00:00.000Z' -> ['2026-03-14', '14 March 2026', 'March 2026']."""
    d = dt.date.fromisoformat(iso[:10])
    return [d.isoformat(), f"{d.day} {MONTHS[d.month - 1]} {d.year}", f"{MONTHS[d.month - 1]} {d.year}"]


def pct_forms(x, places=1):
    x = Decimal(x)
    return list(dict.fromkeys([f"{_q(x, places)}%", f"{_q(x, 0)}%"]))


# --- the facts' own token list, so a memo's numbers are allowed only as written ----------------------------------------------

# A token code checks in a model's text (summaries.py uses the same patterns): numbers (with $, %, k/M/B suffixes), base58
# addresses, all-caps tickers and number words.
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])[$€£]?\d(?:[\d,.]*\d)?(?:\s?(?:%|[kKmMbB](?![A-Za-z])|thousand\b|million\b|billion\b))?")
ADDRESS_RE = re.compile(r"(?<![A-Za-z0-9])[1-9A-HJ-NP-Za-km-z]{32,44}(?![A-Za-z0-9])")
TICKER_RE = re.compile(r"(?<![A-Za-z0-9$])\$?[A-Z][A-Z0-9]{1,11}(?![A-Za-z0-9])")
URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)   # links inside a memo: never opened, and never a source of allowed tokens
# Scale words and fractions: they pass only when a cited fact spells them out itself ("$1.4 million" in a display_value, a memo).
NUMBER_WORD_RE = re.compile(r"\b(?:hundred|thousand|million|billion|trillion|dozen|half|twice|thrice)s?\b", re.IGNORECASE)
# Counts written as words (g5c): "Two proposals", "all four Passed", "both passed". They pass only when a cited fact has a
# display_value equal to the digit ("4") or to the word itself (a memo). "one" is NOT here: it describes instead of counting
# ("remove one spending limit", "one time payment"), so checking it would reject true lines. "twenty-one" and anything above
# twenty is not matched at all, and so not checked.
COUNT_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
               "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
               "eighteen": 18, "nineteen": 19, "twenty": 20, "both": 2}
COUNT_WORD_RE = re.compile(r"(?<![-\w])(?:" + "|".join(sorted(COUNT_WORDS, key=len, reverse=True)) + r")(?![-\w])", re.IGNORECASE)


# A proposal id: letters and digits, a hyphen, a number ('ZKFG-5', '8PHuBBwq-1'). Checked as ONE token, so the digits inside it
# are never read as numbers; it must equal a display_value (every proposal fact carries its id).
ID_RE = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9]*[A-Za-z][A-Za-z0-9]*-\d+(?![A-Za-z0-9_]|[.,]\d)")
# A run of letters and digits that is a name, not a number: it starts with a letter, or holds 3+ letters ('8PHuBBwq', 'v2',
# 'open_dca_v2', a short base58 id). Numbers inside such a run are not extracted. '5M', '24h', '1st' have <3 letters and start with a
# digit, so their numbers are still checked.
RUN_RE = re.compile(r"[A-Za-z0-9_]+")


def _name_runs(text):
    out = []
    for m in RUN_RE.finditer(text):
        run = m.group(0)
        letters = sum(c.isalpha() for c in run)
        if letters and any(c.isdigit() for c in run) and (run[0].isalpha() or run[0] == "_" or letters >= 3):
            out.append((m.start(), m.end()))
    return out


def token_spans(text):
    """(start, end, token, regex) of every checkable token of `text`: proposal ids, addresses, numbers (not inside an id or a name
    run), tickers (not inside an id), scale words and counts written as words."""
    ids = [(m.start(), m.end()) for m in ID_RE.finditer(text)]
    runs = _name_runs(text)
    inside = lambda a, b, spans: any(s <= a and b <= e for s, e in spans)
    out = [(a, b, text[a:b], ID_RE) for a, b in ids]
    for rx in (ADDRESS_RE, NUMBER_RE, TICKER_RE, NUMBER_WORD_RE, COUNT_WORD_RE):
        for m in rx.finditer(text):
            a, b = m.start(), m.end()
            if inside(a, b, ids) or (rx is NUMBER_RE and inside(a, b, runs)):
                continue
            out.append((a, b, m.group(0), rx))
    return out


def tokens_in(text):
    """The checkable tokens of a text, in order: what a fact made from that text (a memo) allows a model to copy."""
    found = [t.strip() for a, b, t, rx in sorted(token_spans(text), key=lambda x: x[0])]
    return list(dict.fromkeys(t for t in found if t))


def fact(fid, kind, text, values, url, for_model=True):
    """One fact. `for_model` False = the site shows it, the model never sees it and may not cite it: a fact that changes at every
    scan without anything happening (the token's price and pool, the slot a balance was read at, the months since the raise).
    Only facts with for_model True go into the item's hash (summaries.item_hash), so a new scan does not throw away text a
    human has read and replace it with text nobody has (decision of Nikolas, 11/12/2026)."""
    f = {"id": fid, "kind": kind, "text": text, "display_values": list(dict.fromkeys(v for v in values if v)), "url": url,
         "for_model": bool(for_model)}
    return f


def for_model(facts):
    """The facts a model is given and may cite."""
    return [f for f in facts if f.get("for_model", True)]


def addr_url(a):
    return f"{EXPLORER}/address/{a}"


def tx_url(s):
    return f"{EXPLORER}/tx/{s}"


def company_url(mint):
    return f"{SITE}company/{mint}/"


# --- inputs -------------------------------------------------------------------------------------------------------------

def _csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_inputs(data_dir=DATA, registry_dir=REGISTRY, constants_path=None):
    constants_path = constants_path or os.path.join(os.path.dirname(data_dir), "constants.json")
    return {
        "asks": _csv(os.path.join(data_dir, "proposal-asks.csv")),
        "raises": _csv(os.path.join(data_dir, "raises.csv")),
        "treasury": _csv(os.path.join(data_dir, "treasury.csv")),
        "flows": _csv(os.path.join(data_dir, "treasury-flows.csv")),
        "market": _csv(os.path.join(data_dir, "market.csv")),
        "commits": _csv(os.path.join(data_dir, "commits-monthly.csv")),
        "shipped": _csv(os.path.join(data_dir, "shipped.csv")),
        "team": _json(os.path.join(registry_dir, "team.json")).get("teams", {}),
        "projects": _json(os.path.join(registry_dir, "projects.json")).get("projects", []),
        "names": _json(os.path.join(registry_dir, "names.json")),
        "min_real_raise_usd": Decimal(str(_json(constants_path)["min_real_raise_usd"])),
    }


def site_companies(inp):
    """The site's companies: decoded, state Complete, a DAO, minimum >= min_real_raise_usd (site/src/model.ts buildSite)."""
    out = []
    for r in inp["raises"]:
        if r.get("decoded") == "yes" and r.get("state") == "Complete" and r.get("dao") and \
                Decimal(r.get("minimum_raise_usd") or "0") >= inp["min_real_raise_usd"]:
            out.append(r)
    return out


def company_name(r, names):
    """As the site shows it: 'Project (SYMBOL)' with a press name, else the onchain name."""
    n = names.get(r["base_mint"])
    if isinstance(n, dict) and n.get("project"):
        return f"{n['project']} ({r['metadata_symbol']})"
    return r["metadata_name"] or r["base_mint"][:8]


# --- proposals ----------------------------------------------------------------------------------------------------------

def proposal_id(row):
    """'RNGR-4'; a proposal of a DAO with no known symbol is named by the first 8 characters of its account."""
    return f"{row['ticker']}-{row['number']}" if row["ticker"] else f"{row['proposal'][:8]}-{row['number']}"


def symbol_of_mint(inp):
    return {r["base_mint"]: r["metadata_symbol"] for r in inp["raises"] if r.get("base_mint") and r.get("metadata_symbol")}


def proposal_facts(row, inp, sym_by_mint=None):
    """Facts for one proposal (not the label: whether it was paid is shown by the site from the label, never by a model)."""
    sym_by_mint = sym_by_mint if sym_by_mint is not None else symbol_of_mint(inp)
    pid = proposal_id(row)
    who = row["ticker"] or f"the DAO {row['dao']}"
    facts = [fact(f"{pid}.state", "state",
                  f"{pid} is a futarchy proposal of {who}. Its state on the chain is {row['state']}"
                  + (f"; its Squads transaction status is {row['squads_status']}." if row["squads_status"] else "."),
                  [pid, row["ticker"], row["dao"] if not row["ticker"] else ""], addr_url(row["proposal"]))]
    mints, amounts = row["ask_mint"].split(), row["ask_amount"].split()
    if mints and len(mints) == len(amounts):
        parts, values = [], []
        for i, (m, a) in enumerate(zip(mints, amounts)):
            tok = "USDC" if m == USDC else sym_by_mint.get(m) or m
            forms = amount_forms(a, tok)
            parts.append(f"{forms[0]}" + ("" if tok in ("USDC",) or tok != m else " (token mint)"))
            values += forms + ([tok] if tok != m else [m])
        # '?' = onchain_asks could not read the owner of the receiving account: say so, never print the '?'
        recs = [r for r in dict.fromkeys(row["ask_recipient_owner"].split()) if r != "?"]
        unread = "?" in row["ask_recipient_owner"].split()
        to = (f" to the owner {recs[0]}" if len(recs) == 1 else f" to the owners {' and '.join(recs)}" if recs else "") \
            + (" (the owner of the receiving account was not read)" if unread and not recs
               else " (the owner of one receiving account was not read)" if unread else "")
        text = f"If {pid} passes, its instructions transfer {' and '.join(parts)} from the DAO{to}."
        facts.append(fact(f"{pid}.ask", "ask", text, values + recs, addr_url(row["vault_transaction"])))
    if row["programs"]:
        progs = row["programs"].split()
        facts.append(fact(f"{pid}.programs", "programs",
                          f"The instructions of {pid} call: {', '.join(progs)}.", progs, addr_url(row["vault_transaction"])))
    if row["memo"].strip():
        facts.append(fact(f"{pid}.memo", "memo",
                          f"{pid} carries an on-chain memo (its full text is given in <memo>).", tokens_in(URL_RE.sub(" ", row["memo"])),
                          addr_url(row["vault_transaction"])))
    for f in facts:   # the id (and ticker) is part of every fact the model sees, so a sentence may name what it cites
        f["display_values"] = list(dict.fromkeys(f["display_values"] + [pid] + ([row["ticker"]] if row["ticker"] else [])))
    return facts


def proposal_items(inp):
    """[{kind: 'proposal', id, facts, memo, row}] for every proposal except not_launched, in file order."""
    sym = symbol_of_mint(inp)
    items, seen = [], set()
    for row in inp["asks"]:
        if row["label"] == "not_launched":
            continue
        pid = proposal_id(row)
        if pid in seen:
            raise ValueError(f"two proposals share the id {pid}")
        seen.add(pid)
        items.append({"kind": "proposal", "id": pid, "facts": proposal_facts(row, inp, sym), "memo": row["memo"] or None,
                      "row": row})
    return items


# --- companies ----------------------------------------------------------------------------------------------------------

def company_facts(r, inp):
    mint, sym = r["base_mint"], r["metadata_symbol"]
    name = company_name(r, inp["names"])
    page = company_url(mint)
    facts = []
    closed = r.get("completed_utc") or r.get("closed_utc")
    raised = r.get("raised_usd")
    vals = [sym, name, mint] + (usd_forms(raised) if raised else []) + usd_forms(r["committed_usd"]) + usd_forms(r["minimum_raise_usd"]) \
        + (date_forms(closed) if closed else [])
    text = (f"{name if f'({sym})' in name else f'{name} ({sym})'} raised {usd_forms(raised)[0] if raised else 'an amount not read'} on the MetaDAO launchpad"
            f" ({r['track']} track); investors committed {usd_forms(r['committed_usd'])[0]}; the minimum was {usd_forms(r['minimum_raise_usd'])[0]}"
            + (f"; the raise completed on {date_forms(closed)[0]}." if closed else "."))
    facts.append(fact(f"{sym}.raise", "raise", text, vals, addr_url(r["launch"])))

    t = next((x for x in inp["treasury"] if x["base_mint"] == mint), None)
    # The launch budget and the spending limit are ONE fact when both monthly amounts are known (see the limit fact below): as two
    # facts side by side they invited the model to read a change into them that the data does not show. When only one of the two is
    # known, the launch budget stays a fact of its own, with the launch account as its source.
    budget = r.get("monthly_budget_usd")
    limit = (t or {}).get("spending_limit_now_usd")
    merged = bool(budget and limit and (t or {}).get("spending_limit_period") == "Month")
    if budget and not merged:
        facts.append(fact(f"{sym}.budget_at_launch", "budget",
                          f"At launch the team's monthly budget was set to {usd_forms(budget)[0]}.",
                          usd_forms(budget), addr_url(r["launch"])))
    if t:
        # The balance changes only when money moves, so the model sees it. The slot it was read at and the months since the raise
        # change at every scan: they are a fact of this site, not of the company, and are kept out of the model's facts.
        facts.append(fact(f"{sym}.treasury", "treasury",
                          f"The DAO treasury held {usd_forms(t['balance_now_usd'])[0]} USDC.",
                          usd_forms(t["balance_now_usd"]) + ["USDC"],
                          addr_url(t["treasury_usdc_account"])))
        facts.append(fact(f"{sym}.treasury_read", "treasury",
                          f"That balance was read at slot {t['balance_slot']}, {t['months_since_raise']} months after the raise.",
                          [t["balance_slot"], t["months_since_raise"]],
                          addr_url(t["treasury_usdc_account"]), for_model=False))
        tb = Decimal(t["team_budget_usd"] or "0")
        facts.append(fact(f"{sym}.team_budget", "budget",
                          f"The team drew {usd_forms(tb)[0]} through its spending limit; that is {pct_forms(t['team_budget_used_pct'])[0]} "
                          f"of the {usd_forms(t['budget_allowed_usd'])[0]} the launch budget allowed for the months started so far.",
                          usd_forms(tb) + pct_forms(t["team_budget_used_pct"]) + usd_forms(t["budget_allowed_usd"]), page))
        # The two monthly amounts in one fact (both known, the limit is a monthly one). The source is this company's page, which
        # shows the limit with its account and the launch budget with the launch account, each as its own link. What the fact says
        # about movement comes from the recorded history of the limit account, which is read whole (limit_changes above):
        #   equal amounts and an empty history -> the fact says no change has been RECORDED since launch, and its own kind, which
        #     summaries.py refuses to let a text call a movement of that limit;
        #   equal amounts but a recorded change (moved and set back, or set again to the same amount) -> a plain `budget` fact that
        #     gives that change, so a text MAY speak of it: a fact states it;
        #   amounts that differ -> both figures and the date and path of the last recorded change (or that none is recorded).
        changes = limit_changes(t)
        if merged and Decimal(limit) == Decimal(budget) and not changes:
            facts.append(fact(f"{sym}.limit_same", LIMIT_SAME_KIND,
                              f"The spending limit allows the same monthly amount the launch budget set: {usd_forms(limit)[0]}, "
                              "and no change to the limit has been recorded since launch.",
                              usd_forms(limit), page))
        elif merged and Decimal(limit) == Decimal(budget):
            last, when = _last_limit_change(changes)
            facts.append(fact(f"{sym}.limit_now", "budget",
                              f"The spending limit now allows {usd_forms(limit)[0]} per month, the same monthly amount the launch "
                              f"budget set; {last}.",
                              usd_forms(limit) + when, page))
        elif merged:
            last, when = _last_limit_change(changes)
            facts.append(fact(f"{sym}.limit_now", "budget",
                              f"The spending limit now allows {usd_forms(limit)[0]} per month; at launch the budget was set to "
                              f"{usd_forms(budget)[0]}; {last}.",
                              usd_forms(limit) + usd_forms(budget) + when, page))
        elif limit:
            # A limit whose period is not Month (Day, Week, OneTime) is never compared with the monthly launch budget: a daily
            # $5,000.00 and a monthly $5,000.00 are not the same allowance, and the code has no rate to convert one into the other.
            # So this fact gives only the current limit with its own period, the launch budget stays its own fact above (`merged`
            # is False), and neither fact says anything about the two being equal or about the limit having moved.
            facts.append(fact(f"{sym}.limit_now", "budget",
                              f"The spending limit now allows {usd_forms(limit)[0]} per {t['spending_limit_period'].lower()}.",
                              usd_forms(limit), addr_url(t["spending_limit_account"] or t["squads_multisig"])))
        if Decimal(t["market_approved_usd"] or "0"):
            facts.append(fact(f"{sym}.market_approved", "flows",
                              f"USDC paid out by a proposal that passed a market vote: {usd_forms(t['market_approved_usd'])[0]} in all.",
                              usd_forms(t["market_approved_usd"]) + ["USDC"], page))
        admin = Decimal(t["admin_after_vote_usd"] or "0")
        if admin:
            facts.append(fact(f"{sym}.admin_after_vote", "admin_move_in_time_window",
                              f"USDC moved by an admin key after a vote passed: {usd_forms(admin)[0]} in all. The chain does not link "
                              "these movements to a proposal; the site pairs them with the last passed vote by time only.",
                              usd_forms(admin) + ["USDC"], page))
        if Decimal(t["liquidation_usd"] or "0"):
            facts.append(fact(f"{sym}.liquidation", "flows",
                              f"USDC paid out in a liquidation: {usd_forms(t['liquidation_usd'])[0]}.", usd_forms(t["liquidation_usd"]) + ["USDC"], page))

    # The market fact (price, pool, date of the scan) is NOT given to the model: it changes at every scan while nothing happens,
    # and the site shows the price and the pool itself, with their own links. It stays here for the reader.
    m = next((x for x in inp["market"] if x["mint"] == mint), None)
    if m:
        when = m["scanned_at"]
        if m["price_usdc"]:
            price = Decimal(m["price_usdc"])
            pv = [f"${_q(price, 4)}", f"${_q(price, 2)}", f"{_q(price, 4)} USDC"]
            facts.append(fact(f"{sym}.market", "market",
                              f"At the scan of {date_forms(when)[0]} the token's price in the DAO pool was {pv[0]} and the pool held "
                              f"{usd_forms(m['pool_usdc'])[0]} USDC.",
                              pv + usd_forms(m["pool_usdc"]) + date_forms(when) + ["USDC"], addr_url(m["dao"]), for_model=False))
        else:
            facts.append(fact(f"{sym}.market", "market",
                              f"At the scan of {date_forms(when)[0]} the DAO's spot pool was empty, so there is no price.",
                              date_forms(when), addr_url(m["dao"]), for_model=False))

    facts += team_facts(sym, inp["team"].get(mint), page)

    proj = next((p for p in inp["projects"] if p.get("base_mint") == mint), None)
    if proj and proj.get("status") == "found" and proj.get("github"):
        org = proj["github"][0]
        rows = sorted((c for c in inp["commits"] if c["base_mint"] == mint), key=lambda c: c["month"])
        months = sorted({c["month"] for c in rows})[-6:]
        n6 = sum(int(c["commits"] or 0) for c in rows if c["month"] in months)
        last = max((c["last_commit"] for c in rows if c["last_commit"]), default="")
        vals = [org, str(n6)] + ([f"{len(months)}"] if months else []) + (date_forms(last) if last else [])
        text = (f"Public code on GitHub ({', '.join(proj['github'])}): {n6} commits in the last {len(months)} months read"
                + (f"; the last commit was on {date_forms(last)[0]}." if last else "."))
        facts.append(fact(f"{sym}.code", "code", text, vals + proj["github"], f"https://github.com/{org}"))
        sh = [s for s in inp["shipped"] if s["base_mint"] == mint]
        if sh:
            rel = sum(int(s["releases_since_raise"] or 0) for s in sh)
            facts.append(fact(f"{sym}.releases", "code", f"GitHub releases published since the raise, across its repositories: {rel}.",
                              [str(rel)], f"https://github.com/{org}"))
    else:
        what = {"private_declared": "The team's filing says its code is private.",
                "open_declared_not_found": "The team's filing says its code is open, but no repository was found."}.get(
            (proj or {}).get("status"), "No public GitHub repository was found for this project.")
        facts.append(fact(f"{sym}.code", "code", what, [], page))

    props = [x for x in inp["asks"] if x["ticker"] == sym and x["label"] != "not_launched"]
    if props:
        by_state = {}
        for x in props:
            by_state[x["state"]] = by_state.get(x["state"], 0) + 1
        st = ", ".join(f"{n} {s}" for s, n in sorted(by_state.items()))
        facts.append(fact(f"{sym}.proposals", "proposals", f"{len(props)} {'proposal was' if len(props) == 1 else 'proposals were'} launched for trading: {st}.",
                          [str(len(props))] + [str(n) for n in by_state.values()], page + "#asked-done"))
        for x in props:
            pid = proposal_id(x)
            ask = ""
            if x["ask_mint"] and len(x["ask_mint"].split()) == len(x["ask_amount"].split()):
                sym_by = symbol_of_mint(inp)
                ask_parts = []
                vals = []
                for m_, a in zip(x["ask_mint"].split(), x["ask_amount"].split()):
                    tok = "USDC" if m_ == USDC else sym_by.get(m_) or m_
                    f_ = amount_forms(a, tok)
                    ask_parts.append(f_[0])
                    vals += f_ + [tok]
                ask = f" Its instructions transfer {' and '.join(ask_parts)}."
            else:
                vals = []
            kind = "admin_move_in_time_window" if x["label"] == "admin_move_in_time_window" else "proposal_done"
            done = done_text(x["label"], x["label_reason"])   # written by code: its tokens may be copied
            facts.append(fact(f"{pid}.done", kind, f"{pid} ({x['state']}).{ask} Done: {done}.",
                              [pid, sym] + vals + tokens_in(done), page + "#asked-done"))
    else:
        facts.append(fact(f"{sym}.proposals", "proposals", "No proposal of this DAO was launched for trading.", [], page))
    for f in facts:   # the ticker is part of every fact the model sees, so a sentence may name the company it is about
        f["display_values"] = list(dict.fromkeys(f["display_values"] + [sym]))
    return facts


def team_facts(sym, team, page):
    """The team facts of one company, from registry/team.json. Two sources, never merged (DECISIONS.md 2026-12-07, 2026-12-12):

    - `{sym}.team`: the team's own Blockworks filing (top-level fields). Not made when no filing has been looked for yet
      (`not_checked`): that says nothing about the team.
    - `{sym}.team_page`: the team's own company page on metadao.fi, read by hand on a given date: the names and roles it gives, or
      that it names no one, or that no page was found.
    - `{sym}.team_says` (kind TEAM_SAYS_KIND): what the team says on that page it has done. The text opens with "The team says" and
      that this site has not checked it, so the model gets it as a statement of the team, never as a fact. It has NO display value
      of its own (only the ticker, added by company_facts): code refuses any number, date or ticker from it in AI text, and
      summaries.py refuses a sentence that cites it without saying that the team says so.
    When the two sources name different people or spell a name differently, both facts stand as each source gives them.
    """
    if not team:
        return [fact(f"{sym}.team", "team", "The site has not recorded this project's team yet; no people are named.", [], page)]
    out = []
    status = team.get("status")
    if status == "named":
        people = [p for p in team["people"] if p.get("table") != "DAO / Onchain Governance"] or team["people"]
        names = "; ".join(f"{p['name']} ({p['title']})" for p in people)
        out.append(fact(f"{sym}.team", "team", f"The team's own Blockworks filing names: {names}.",
                        [p["name"] for p in people] + [p["title"] for p in people], team["filing"]))
    elif status == "none_named":
        out.append(fact(f"{sym}.team", "team", "The team's Blockworks filing names no people.", [], team["filing"]))
    elif status == "no_filing_found":
        out.append(fact(f"{sym}.team", "team", "No Blockworks filing by the issuer was found.", [], page))
    m = team.get("metadao")
    if m:
        when = date_forms(m["read"])
        if m["status"] == "named":
            names = "; ".join(f"{p['name']} ({p['role']})" if p.get("role") else p["name"] for p in m["people"])
            out.append(fact(f"{sym}.team_page", "team",
                            f"The team's own company page on metadao.fi, read on {when[1]}, names: {names}."
                            + (f" Note: {m['note']}." if m.get("note") else ""),
                            [p["name"] for p in m["people"]] + [p["role"] for p in m["people"] if p.get("role")] + when, m["page"]))
        elif m["status"] == "none_named":
            out.append(fact(f"{sym}.team_page", "team",
                            f"The team's own company page on metadao.fi, read on {when[1]}, names no people."
                            + (f" Note: {m['note']}." if m.get("note") else ""), when, m["page"]))
        else:
            out.append(fact(f"{sym}.team_page", "team", f"No company page for this project was found on metadao.fi on {when[1]}.",
                            when, page))
        if m.get("says"):
            said = " | ".join(f"{s['who']}: {s['text'].rstrip('.')}" if s.get("who") else s["text"].rstrip(".") for s in m["says"])
            out.append(fact(f"{sym}.team_says", TEAM_SAYS_KIND,
                            f"The team says on its metadao.fi company page, and this site has not checked it: {said}.", [], m["page"]))
    if not out:   # not_checked and no metadao block
        out.append(fact(f"{sym}.team", "team", "The site has not recorded this project's team yet; no people are named.", [], page))
    return out


def company_items(inp):
    return [{"kind": "company", "id": r["base_mint"], "name": company_name(r, inp["names"]), "symbol": r["metadata_symbol"],
             "facts": company_facts(r, inp), "memo": None} for r in site_companies(inp)]


def all_items(inp=None):
    inp = inp or load_inputs()
    return proposal_items(inp) + company_items(inp)


OUT_PATH = os.path.join(DATA, "facts.json")


def snapshot(items):
    """data/facts.json: what the site shows without AI (facts, the fixed Done text, the Asked figures) and, per item, the hash an AI
    text must carry to be shown beside these facts (summaries.item_hash; a text written from older facts is not shown)."""
    import summaries   # here, not at the top: summaries imports this module
    props, comps = [], []
    for i in items:
        if i["kind"] == "proposal":
            r = i["row"]
            props.append({"id": i["id"], "ticker": r["ticker"], "number": int(r["number"]), "proposal": r["proposal"],
                          "state": r["state"], "label": r["label"], "done_text": done_text(r["label"], r["label_reason"]),
                          "vault_transaction": r["vault_transaction"], "ask_mint": r["ask_mint"].split(),
                          "ask_amount": r["ask_amount"].split(), "done_usdc": r["done_usdc"],
                          "done_signatures": r["done_signatures"].split(), "memo": i["memo"], "hash": summaries.item_hash(i),
                          "facts": i["facts"]})
        else:
            comps.append({"mint": i["id"], "symbol": i["symbol"], "name": i["name"], "hash": summaries.item_hash(i), "facts": i["facts"]})
    return {"_about": "Facts made by code from the files in data/ and registry/ (collector/facts.py); no AI. The site shows these, and "
                      "beside them only AI text whose hash equals the item's hash here (registry/ai-summaries.json).",
            "proposals": props, "companies": comps}


def write_snapshot(items, path=OUT_PATH):
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(snapshot(items), f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(path + ".tmp", path)


def main():
    items = all_items()
    props = [i for i in items if i["kind"] == "proposal"]
    comps = [i for i in items if i["kind"] == "company"]
    write_snapshot(items)
    print(f"{len(props)} proposals, {len(comps)} companies, {sum(len(i['facts']) for i in items)} facts "
          f"({sum(len(i['facts']) for i in props)} for proposals, {sum(len(i['facts']) for i in comps)} for companies); "
          f"{sum(1 for i in props if i['memo'])} proposals with a memo -> {os.path.relpath(OUT_PATH, ROOT)}")


if __name__ == "__main__":
    main()

"""'Asked -> Done' from the chain (collector/onchain_asks.py). Everything is offline: the accounts are real ones read from the Solana
chain on 2026-12-10/11 and stored in fixtures/onchain_asks.json (VaultTransactions, Squads proposals, lookup tables, token accounts,
mints), the flows are real rows of data/treasury-flows.csv. Any real network call fails the test."""
import base64
import csv
import hashlib
import io
import json
import os
import re
import sys
import urllib.request

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "collector"))
import onchain_asks as oa  # noqa: E402
import net  # noqa: E402

FX = json.load(open(os.path.join(HERE, "fixtures", "onchain_asks.json"), encoding="utf-8"))
ACC = FX["accounts"]
USDC = oa.USDC


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a real network request was attempted")
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(net, "rpc", boom)


def fetch(addresses):
    return {a: ((base64.b64decode(ACC[a]["data"]), ACC[a]["owner"]) if a in ACC else None) for a in addresses}


class FixtureChain:
    """Any object with .get(address) works for decode_proposal."""
    def __init__(self, drop=()):
        self.drop = set(drop)

    def get(self, a):
        return None if a in self.drop or a not in ACC else (base64.b64decode(ACC[a]["data"]), ACC[a]["owner"])


def prop(name):
    return FX["proposals"][name]


def vt_address(name):
    sq = oa.decode_squads_proposal(FixtureChain().get(prop(name)["squads_proposal"])[0])
    return oa.vault_transaction_address(sq["multisig"], sq["transaction_index"]), sq


def decode(name, chain=None):
    chain = chain or FixtureChain()
    va, _ = vt_address(name)
    return oa.decode_proposal(chain.get(va)[0], chain)


def flows(ticker=None):
    return [dict(f) for f in FX["flows"] if ticker is None or f["ticker"] == ticker]


def label(name, fl=None, state=None, tracked=True, chain=None):
    p = prop(name)
    va, sq = vt_address(name)
    dec = decode(name, chain)
    hard, soft = oa.link_flows(fl if fl is not None else flows(p["ticker"]), p["ticker"], p["address"])
    return oa.label_proposal(state or p["state"], tracked, dec, hard, soft, sq["status"])


# --- addresses and accounts ------------------------------------------------------------------------------------------------

def test_vault_transaction_and_vault_addresses_match_the_chain():
    # BASKET-1: the vault transaction account and the vault that signed its execution transaction, both read from the chain
    va, sq = vt_address("BASKET-1")
    assert va == "FHHhagKeoXKRrHPY62Ly7Mr3bWSzzC8VmKWeLmvpPYy3"
    assert sq["multisig"] == "3NcVQ5YcQg8L6E3xm4FjuZmZgM8rLv6JfH6tm6VYV58c"
    assert oa.vault_address(sq["multisig"], 0) == "ASBU3bH5EhBjC17CLWfMG8txwQSoSgrooz9CFQJzUEAB"


def test_squads_status_is_read_and_executed_follows_it():
    assert vt_address("BASKET-1")[1]["status"] == "Executed"
    assert vt_address("UMBRA-5")[1]["status"] == "Rejected"      # the Failed one


def test_a_squads_proposal_with_an_unknown_status_is_refused():
    b = bytearray(base64.b64decode(ACC[prop("BASKET-1")["squads_proposal"]]["data"]))
    b[48] = 9
    with pytest.raises(ValueError):
        oa.decode_squads_proposal(bytes(b))
    with pytest.raises(ValueError):
        oa.decode_squads_proposal(b"\0" * 80)


def test_lookup_table_resolution_order_is_static_then_all_writable_then_all_readonly():
    vt = {"keys": ["s0", "s1"], "lookups": [{"table": "T1", "writable": [2, 0], "readonly": [1]}, {"table": "T2", "writable": [1], "readonly": [0, 2]}]}
    tables = {"T1": ["a0", "a1", "a2"], "T2": ["b0", "b1", "b2"]}
    assert oa.resolve_keys(vt, tables) == ["s0", "s1", "a2", "a0", "b1", "a1", "b0", "b2"]
    with pytest.raises(oa.Unresolved):
        oa.resolve_keys(vt, {"T1": tables["T1"]})                 # a table that cannot be read
    with pytest.raises(oa.Unresolved):
        oa.resolve_keys(vt, {"T1": tables["T1"], "T2": ["b0"]})   # an index the table does not have


def test_lookup_table_account_layout():
    keys = [bytes([i]) * 32 for i in range(1, 4)]
    data = b"\0" * 56 + b"".join(keys)
    assert oa.decode_lookup_table(data) == [oa.b58encode(k) for k in keys]
    with pytest.raises(ValueError):
        oa.decode_lookup_table(b"\0" * 57)


# --- decoding what a proposal asks -----------------------------------------------------------------------------------------

def test_plain_transfer_without_mint_in_the_instruction_gets_its_mint_and_owners_from_the_chain():
    d = decode("SOLO-4")                                          # token Transfer: no mint in the instruction
    assert d["status"] == "ok"
    [a] = d["asks"]
    assert (a["mint"], a["amount"], a["amount_raw"], a["from_vault"]) == (USDC, "4500000.000000", 4_500_000_000_000, True)
    assert a["dest_owner"] == "8GVq1srBAZBsCeYpwdKUwEXzDffwAE5xSLWB1ec2gerr"
    assert a["source_owner"] == d["vault"] == "98SPcyUZ2rqM2dgjCqqSXS4gJrNTLSNUAAVCF38xYj9u"
    [ix] = [i for i in d["instructions"] if i["kind"] == "transfer"]
    assert ix["ix"] == "transfer" and ix["mint_in_ix"] is None   # the instruction itself names no mint


def test_transfer_checked_memo_and_usdc_amount_of_basket_1():
    d = decode("BASKET-1")
    t, u = d["asks"]
    assert (t["mint"], t["amount"]) == ("2rNBaMg5VAr1aMNCwAPdDZVgzzdTaNDebUnNqPFNmeta", "479000.000000")
    assert (u["mint"], u["amount"], u["dest_owner"]) == (USDC, "382.000000", "AtovZb5xYptRJghNJbuXo3Uku4Tvn6cxccGgtU9MsWys")
    assert d["memos"] == ["MetaDAO proposal\nTitle: Redeploy 25% of the futarchy AMM liquidity to Omnipair\nFull proposal: https://drive.proton.me/urls/6YSDVG1XMG#qbCDbazl3G0A"]
    assert "futarchy:withdraw_liquidity" in d["programs"] and "token:transfer_checked" in d["programs"]


def test_only_the_mint_on_the_chain_makes_a_transfer_usdc():
    [a] = decode("UMBRA-11")["asks"]                              # 546,890 of another token, from the vault
    assert a["from_vault"] and a["mint"] != USDC and a["mint"] == "PRVT6TB7uss3FrUd2D9xs2zqDBsa3GbMJMwCQsgmeta"
    # the same instruction with the source token account's mint bytes replaced by USDC's: now it IS usdc, because the chain says so
    src = decode("UMBRA-11")["instructions"]
    ix = [i for i in src if i["kind"] == "transfer"][0]
    acc = dict(ACC)
    raw = bytearray(base64.b64decode(ACC[ix["source"]]["data"]))
    raw[0:32] = oa.b58decode(USDC)
    acc[ix["source"]] = {"data": base64.b64encode(bytes(raw)).decode(), "owner": ACC[ix["source"]]["owner"]}
    class Altered(FixtureChain):
        def get(self, a):
            return (base64.b64decode(acc[a]["data"]), acc[a]["owner"]) if a in acc else None
    [b] = decode("UMBRA-11", Altered())["asks"]
    assert b["mint"] == USDC


def test_a_transfer_checked_whose_mint_differs_from_the_source_account_is_not_decoded():
    d = decode("BASKET-1")
    ix = [i for i in d["instructions"] if i["kind"] == "transfer"][1]
    ix = dict(ix, mint_in_ix="2rNBaMg5VAr1aMNCwAPdDZVgzzdTaNDebUnNqPFNmeta")     # claims the other mint for the USDC account
    a = oa.interpret_transfer(ix, d["vault"], FixtureChain())
    assert "differs" in a["reason"]


def test_dca_open_arguments_come_from_the_official_idl_with_and_without_options():
    f2, u7 = decode("FUTARDIO-2"), decode("UMBRA-7")
    [a], [b] = f2["asks"], u7["asks"]
    assert (a["kind"], a["mint"], a["amount"]) == ("dca", USDC, "7000.000000")          # 43 bytes: every Option is None
    assert (b["kind"], b["mint"], b["amount"]) == ("dca", USDC, "250000.000000")        # 51 bytes: one Option is Some
    assert [i for i in f2["instructions"] if i["kind"] == "dca_open"][0]["ix"] == "open_dca_v2"
    # a DCA instruction that does not parse is not guessed at
    bad = oa.decode_dca_open("open_dca_v2", ["a"] * 13, oa.ANCHOR_DISC[oa.JUPITER_DCA] and b"\0" * 8 + b"\1" * 40 + b"\7")
    assert "dca_error" in bad


def test_anchor_discriminators_are_sha256_of_global_name():
    d = oa.ANCHOR_DISC
    assert d[oa.JUPITER_DCA][bytes.fromhex("8e772b6da2340bb1")] == ("open_dca_v2", "money")
    assert d[oa.SQUADS][bytes.fromhex("0bf29f2a56c55973")] == ("multisig_add_spending_limit", "config")
    assert d[oa.FUTARCHY][bytes.fromhex("959e21b92ff3fd1f")] == ("withdraw_liquidity", "other")
    assert hashlib.sha256(b"global:update_dao").digest()[:8].hex() == "83484b1970d26d02"


def test_lookup_table_accounts_are_resolved_and_an_unreadable_table_is_a_stated_reason():
    d = decode("CRED-1")                                          # every account of its instructions is in a lookup table
    unknown = [i for i in d["instructions"] if i["kind"] == "unknown"]
    assert unknown and unknown[0]["program"] == "ChnryP5RcZtMvP8vvVyPGUhwCg6uDJc53vCe3sxr11Sz"
    assert not any(k.startswith("lookup-table") for i in d["instructions"] for k in [i["program"]])
    va, _ = vt_address("CRED-1")
    table = oa.decode_vault_transaction(FixtureChain().get(va)[0])["lookups"][0]["table"]
    gone = decode("CRED-1", FixtureChain(drop=[table]))
    assert gone["status"] == "not_decoded" and gone["instructions"] == [] and "not readable" in gone["reasons"][0]


def test_mint_account_gone_from_the_chain_takes_decimals_from_transfer_checked():
    [a] = decode("ACCRUE-1")["asks"]                              # a Token-2022 TransferChecked of a mint that no longer exists
    assert a["amount"] == "1" or a["amount"].startswith("1")
    assert "no longer on the chain" in a["note"] and not a["reason"]


def test_an_unreadable_destination_blocks_only_a_usdc_transfer():
    [a] = decode("KREW-1")["asks"]                                # not USDC, destination account closed: a note
    assert a["dest_owner"] is None and a["reason"] == "" and "not readable" in a["note"]
    d = decode("SOLO-4")
    ix = [i for i in d["instructions"] if i["kind"] == "transfer"][0]
    a = oa.interpret_transfer(dict(ix, destination="11111111111111111111111111111112"), d["vault"], FixtureChain())
    assert "not readable" in a["reason"]                          # a USDC transfer out of the vault: this blocks


def test_memo_only_and_squads_only_proposals_have_no_asks():
    r = decode("RNGR-4")
    assert r["asks"] == [] and r["programs"] == ["compute-budget", "memo"] or r["programs"] == ["memo"]
    assert "http" in "".join(r["memos"]) or r["memos"]
    s = decode("LASO-1")
    assert s["asks"] == [] and s["status"] == "ok"
    assert set(s["programs"]) == {"squads:multisig_add_spending_limit", "squads:multisig_remove_spending_limit"}


def test_every_named_program_has_a_source_at_a_fixed_commit_and_is_named_only_with_one():
    for addr, (name, url) in oa.PROGRAMS.items():
        assert re.search(r"/blob/[0-9a-f]{40}/", url), name
        assert oa.program_label(addr) == name
    assert oa.program_label("ChnryP5RcZtMvP8vvVyPGUhwCg6uDJc53vCe3sxr11Sz") == "ChnryP5RcZtMvP8vvVyPGUhwCg6uDJc53vCe3sxr11Sz"
    assert set(oa.ANCHOR_NAMES) <= set(oa.PROGRAMS)


# --- linking to treasury flows ---------------------------------------------------------------------------------------------

def test_link_flows_hard_soft_and_what_is_left_out():
    p = prop("UMBRA-5")
    base = {"ticker": "UMBRA", "usdc": "-10.000000", "decision_ref": "", "prior_vote_address": "", "market_decision": "", "counterparty": "x", "signature": "s"}
    hard_ref = dict(base, decision_ref=f"#5 {p['address']}", market_decision="Failed")
    hard_prior = dict(base, prior_vote_address=p["address"], market_decision="Passed")
    soft = dict(base, prior_vote_address=p["address"], market_decision="none")
    other_ticker = dict(hard_ref, ticker="SOLO")
    inflow = dict(hard_ref, usdc="10.000000")
    other_proposal = dict(base, decision_ref="#6 " + "1" * 32)
    hard, soft_ = oa.link_flows([hard_ref, hard_prior, soft, other_ticker, inflow, other_proposal], "UMBRA", p["address"])
    assert hard == [hard_ref, hard_prior] and soft_ == [soft]


def test_to_raw_is_exact():
    assert oa.to_raw("-5047249.684578") == 5_047_249_684_578
    assert oa.to_raw("-0.000001") == 1


# --- one test per label ----------------------------------------------------------------------------------------------------

def solo4_flow():
    return [f for f in flows("SOLO") if f["decision_ref"].startswith("#4 ")]


CASES = {
    "as_asked": lambda: label("SOLO-4"),
    "linked_differs": lambda: label("SOLO-4", fl=[dict(f, usdc="-4400000.000000") for f in solo4_flow()]),
    "asked_not_found": lambda: label("BASKET-1"),
    "moved_without_transfer_in_proposal": lambda: label("RNGR-4", fl=[dict(f, decision_ref=f"#4 {prop('RNGR-4')['address']}", market_decision="Passed") for f in flows("RNGR")]),
    "failed_nothing_moved": lambda: label("UMBRA-5"),
    "failed_but_moved": lambda: label("UMBRA-5", fl=[{"ticker": "UMBRA", "usdc": "-1568349.286818", "decision_ref": f"#5 {prop('UMBRA-5')['address']}", "prior_vote_address": "", "market_decision": "Failed", "counterparty": "z", "signature": "sig"}]),
    "no_money": lambda: label("LASO-1"),
    "not_decoded": lambda: label("CRED-1", fl=[]),
    "not_launched": lambda: label("SOLO-4", state="Draft"),
    "pending": lambda: label("SOLO-4", state="Pending"),
    "treasury_not_tracked": lambda: label("SOLO-4", tracked=False),
    "other_asset_only": lambda: label("UMBRA-11"),
    "admin_move_in_time_window": lambda: label("RNGR-4"),          # the real flows: admin_after_vote guessed from a time window
}


@pytest.mark.parametrize("want", sorted(CASES))
def test_label(want):
    got, reason, _ = CASES[want]()
    assert got == want, reason
    assert reason


def test_every_label_has_a_test():
    assert set(CASES) == set(oa.LABELS)


def test_as_asked_means_same_amount_and_same_owner_read_from_the_chain():
    lab, reason, kind = label("SOLO-4")
    assert (lab, kind) == ("as_asked", "decision_ref")
    assert "8GVq1srBAZBsCeYpwdKUwEXzDffwAE5xSLWB1ec2gerr" in reason


def test_linked_differs_says_what_differs_amount_and_recipient():
    amount = label("SOLO-4", fl=[dict(f, usdc="-4400000.000000") for f in solo4_flow()])
    owner = label("SOLO-4", fl=[dict(f, counterparty="SomeoneElse1111111111111111111111111111111") for f in solo4_flow()])
    assert amount[0] == owner[0] == "linked_differs"
    assert "asked 4500000.000000 USDC, moved 4400000.000000" in amount[1] and "recipient" not in amount[1]
    assert "asked recipient 8GVq1" in owner[1] and "SomeoneElse" in owner[1] and "moved 4" not in owner[1]


def test_one_cent_off_is_not_as_asked():
    lab, _, _ = label("SOLO-4", fl=[dict(f, usdc="-4499999.990000") for f in solo4_flow()])
    assert lab == "linked_differs"


def test_a_time_window_guess_never_confirms_an_ask():
    # SOLO-4's movement offered only as a prior_vote guess (market_decision none, no decision_ref): not counted
    fl = [dict(f, decision_ref="", prior_vote_address=prop("SOLO-4")["address"], market_decision="none") for f in solo4_flow()]
    lab, reason, kind = label("SOLO-4", fl=fl)
    assert lab == "asked_not_found" and kind == "time_window" and "not counted" in reason


def test_rngr_4_real_data_is_a_time_window_guess_not_a_chain_link():
    lab, reason, kind = label("RNGR-4")                           # the real flows: admin_after_vote, prior_vote guess
    assert (lab, kind) == ("admin_move_in_time_window", "time_window")
    assert "5047249.684578" in reason and "not a chain link" in reason
    # the name that says "the movement belongs to this proposal" is kept for a hard link only
    lab2, _, kind2 = CASES["moved_without_transfer_in_proposal"]()
    assert (lab2, kind2) == ("moved_without_transfer_in_proposal", "decision_ref")


def test_a_hard_link_beats_a_time_window_for_the_label_and_the_amount():
    p = prop("RNGR-4")
    hard = [dict(f, decision_ref=f"#4 {p['address']}", market_decision="Passed") for f in flows("RNGR")]
    soft = [dict(f, usdc="-1.000000", decision_ref="", prior_vote_address=p["address"], market_decision="none", signature="other") for f in flows("RNGR")[:1]]
    lab, reason, kind = label("RNGR-4", fl=hard + soft)
    assert (lab, kind) == ("moved_without_transfer_in_proposal", "decision_ref")
    assert "time window" not in reason


def test_basket_1_executed_but_no_outflow_is_explained_not_just_labelled():
    lab, reason, _ = label("BASKET-1")
    assert lab == "asked_not_found"
    assert "Executed" in reason and "netted" in reason and "withdraw_liquidity" in reason


def test_a_proposal_with_an_undecoded_sibling_still_compares_its_usdc_ask():
    # BASKET-1 holds futarchy:withdraw_liquidity (named, not modelled) next to a 382 USDC transfer: the ask is still compared
    d = decode("BASKET-1")
    assert d["status"] == "not_decoded"
    lab, reason, _ = label("BASKET-1")
    assert lab == "asked_not_found" and "Not decoded in the same proposal" in reason


def test_unknown_program_with_a_linked_movement_is_not_decoded_and_says_so():
    fl = [f for f in flows("CRED") if f["decision_ref"].startswith("#1 ")]
    lab, reason, kind = label("CRED-1", fl=fl)
    assert (lab, kind) == ("not_decoded", "decision_ref")
    assert "ChnryP5R" in reason and "250000.000000" in reason


def test_a_failed_proposal_in_an_untracked_dao_is_not_compared():
    assert label("UMBRA-5", tracked=False)[0] == "treasury_not_tracked"


# --- the whole table, from fixtures ----------------------------------------------------------------------------------------

def run_rows(drop=(), fl=None):
    proposals = []
    for name, p in FX["proposals"].items():
        proposals.append({"number": p["number"], "state": p["state"], "dao": p["dao"], "address": p["address"], "squads_proposal": p["squads_proposal"]})
    dao_ticker = {p["dao"]: p["ticker"] for p in FX["proposals"].values()}
    chain = oa.Chain(None, fetch=fetch)
    return oa.build_rows(proposals, dao_ticker, {}, FX["flows"] if fl is None else fl, chain, log=lambda *_: None), chain


def test_build_rows_end_to_end_with_stored_chain_data():
    rows, _ = run_rows()
    by = {f"{r['ticker']}-{r['number']}": r for r in rows}
    assert len(rows) == 12
    assert by["SOLO-4"]["label"] == "as_asked" and by["SOLO-4"]["done_usdc"] == "4500000.000000" and by["SOLO-4"]["executed"] == "yes"
    assert by["FUTARDIO-2"]["label"] == "as_asked" and "jupiter-dca:open_dca_v2" in by["FUTARDIO-2"]["programs"]
    assert by["UMBRA-7"]["label"] == "as_asked"
    assert by["BASKET-1"]["label"] == "asked_not_found" and by["BASKET-1"]["ask_mint"].split()[1] == USDC
    assert by["BASKET-1"]["memo_links"] == "https://drive.proton.me/urls/6YSDVG1XMG#qbCDbazl3G0A"
    assert by["RNGR-4"]["label"] == "admin_move_in_time_window" and by["RNGR-4"]["link_kind"] == "time_window"
    assert not any(r["label"] == "moved_without_transfer_in_proposal" and r["link_kind"] != "decision_ref" for r in rows)
    assert by["LASO-1"]["label"] == "no_money"
    assert by["UMBRA-5"]["label"] == "failed_nothing_moved" and by["UMBRA-5"]["executed"] == "no"
    assert by["UMBRA-11"]["label"] == "other_asset_only"
    assert by["CRED-1"]["label"] == "not_decoded" and by["CRED-1"]["decode_status"].startswith("not_decoded: program Chnry")
    assert by["FUTARDIO-3"]["label"] == "failed_nothing_moved"
    assert all(set(r) == set(oa.COLUMNS) for r in rows)
    assert all(r["label"] in oa.LABELS for r in rows)


def test_an_untracked_dao_and_a_missing_vault_transaction():
    proposals = [{"number": 4, "state": "Passed", "dao": "SomeDao" + "1" * 30, "address": prop("SOLO-4")["address"], "squads_proposal": prop("SOLO-4")["squads_proposal"]}]
    chain = oa.Chain(None, fetch=fetch)
    [r] = oa.build_rows(proposals, {}, {"SomeDao" + "1" * 30: "XYZ"}, FX["flows"], chain, log=lambda *_: None)
    assert (r["label"], r["tracked"], r["ticker"], r["done_usdc"]) == ("treasury_not_tracked", "no", "XYZ", "")
    # the Squads proposal exists but its VaultTransaction account is gone (closed): not_decoded, said so
    p2 = {"number": 4, "state": "Passed", "dao": prop("SOLO-4")["dao"], "address": prop("SOLO-4")["address"], "squads_proposal": prop("SOLO-4")["squads_proposal"]}
    va, _ = vt_address("SOLO-4")
    chain2 = oa.Chain(None, fetch=lambda addrs: {a: (None if a == va else fetch([a])[a]) for a in addrs})
    [r2] = oa.build_rows([p2], {p2["dao"]: "SOLO"}, {}, [], chain2, log=lambda *_: None)
    assert r2["label"] == "not_decoded" and r2["decode_status"] == "not_decoded: no VaultTransaction account"


def test_csv_is_written_with_lf_the_spec_columns_first_and_the_full_memo(tmp_path):
    rows, _ = run_rows()
    out = tmp_path / "proposal-asks.csv"
    oa.write_csv(rows, str(out))
    raw = out.read_bytes()
    assert b"\r" not in raw
    parsed = list(csv.DictReader(io.StringIO(raw.decode("utf-8"), newline="")))
    assert list(parsed[0].keys())[:17] == ["ticker", "number", "proposal", "state", "vault_transaction", "executed", "label", "label_reason", "ask_mint",
                                          "ask_amount", "ask_recipient_owner", "done_usdc", "done_signatures", "memo", "memo_links", "programs", "decode_status"]
    b = [r for r in parsed if r["ticker"] == "BASKET"][0]
    assert b["memo"].startswith("MetaDAO proposal\nTitle: Redeploy 25%") and b["memo"].endswith("#qbCDbazl3G0A")


# --- the chain cache -------------------------------------------------------------------------------------------------------

def test_cache_keeps_what_cannot_change_and_never_remembers_a_missing_account(tmp_path):
    calls = []

    def counting(addresses):
        calls.append(list(addresses))
        return fetch(addresses)

    path = str(tmp_path / "c.json")
    c = oa.Chain(path, fetch=counting)
    va, _ = vt_address("SOLO-4")
    c.load([va, "NotThere" + "1" * 30])
    c.load([va])                                                  # cached: no second read of it
    assert calls == [sorted([va, "NotThere" + "1" * 30])]
    assert c.get("NotThere" + "1" * 30) is None
    c.load(["NotThere" + "1" * 30])                               # asked for again, because absence is not remembered
    assert len(calls) == 2
    c.save()
    c2 = oa.Chain(path, fetch=lambda a: (_ for _ in ()).throw(AssertionError("read again")))
    c2.load([va])
    assert c2.get(va)[0] == c.get(va)[0]


def test_a_closed_proposal_is_not_read_again_but_an_open_one_is(tmp_path):
    reads = []

    def counting(addresses):
        reads.extend(addresses)
        return fetch(addresses)

    p = prop("SOLO-4")                                            # Squads status Executed: final
    proposals = [{"number": 4, "state": "Passed", "dao": p["dao"], "address": p["address"], "squads_proposal": p["squads_proposal"]}]
    c = oa.Chain(str(tmp_path / "c.json"), fetch=counting)
    oa.build_rows(proposals, {p["dao"]: "SOLO"}, {}, [], c, log=lambda *_: None)
    c.save()
    n = len(reads)
    c2 = oa.Chain(str(tmp_path / "c.json"), fetch=counting)
    oa.build_rows(proposals, {p["dao"]: "SOLO"}, {}, [], c2, log=lambda *_: None)
    assert len(reads) == n                                        # the second run read nothing at all
    # an Active (open) Squads proposal is read again every time: build one from a real account with status Active
    raw = bytearray(base64.b64decode(ACC[p["squads_proposal"]]["data"]))
    raw[48] = 1
    ACC["Open" + "1" * 40] = {"data": base64.b64encode(bytes(raw)).decode(), "owner": oa.SQUADS}
    try:
        op = dict(proposals[0], squads_proposal="Open" + "1" * 40)
        reads.clear()
        c3 = oa.Chain(None, fetch=counting)
        oa.build_rows([op], {p["dao"]: "SOLO"}, {}, [], c3, log=lambda *_: None)
        first = reads.count("Open" + "1" * 40)
        oa.build_rows([op], {p["dao"]: "SOLO"}, {}, [], c3, log=lambda *_: None)
        assert reads.count("Open" + "1" * 40) == first + 1
    finally:
        del ACC["Open" + "1" * 40]


def test_no_key_or_secret_is_involved():
    src = open(os.path.join(HERE, "..", "collector", "onchain_asks.py"), encoding="utf-8").read()
    assert "api-key" not in src and "ANTHROPIC" not in src and "metadao.fi" not in src.replace("metadao.fi, no", "").replace("no metadao.fi", "")


def test_a_usdc_transfer_from_an_account_the_vault_does_not_own_is_not_a_treasury_ask():
    ix = [i for i in decode("SOLO-4")["instructions"] if i["kind"] == "transfer"][0]
    acc = dict(ACC)
    raw = bytearray(base64.b64decode(ACC[ix["source"]]["data"]))
    raw[32:64] = oa.b58decode("8GVq1srBAZBsCeYpwdKUwEXzDffwAE5xSLWB1ec2gerr")      # somebody else owns the source account
    acc[ix["source"]] = {"data": base64.b64encode(bytes(raw)).decode(), "owner": ACC[ix["source"]]["owner"]}

    class Altered(FixtureChain):
        def get(self, a):
            return (base64.b64decode(acc[a]["data"]), acc[a]["owner"]) if a in acc else None
    [a] = decode("SOLO-4", Altered())["asks"]
    assert a["mint"] == USDC and a["from_vault"] is False
    lab, _, _ = label("SOLO-4", chain=Altered())
    assert lab != "as_asked"


def _proposal_account(number, state_tag, dao_byte, squads_byte):
    import struct
    b = oa.PROPOSAL_DISC + struct.pack("<I", number) + bytes([1]) * 32 + struct.pack("<q", 1_700_000_000) + bytes([state_tag])
    if state_tag == 0:
        b += struct.pack("<Q", 12345)
    b += bytes([2]) * 32 + bytes([3]) * 32 + bytes([dao_byte]) * 32 + bytes([1]) + bytes([4]) * 32 + struct.pack("<I", 259200) + bytes([squads_byte]) * 32
    return b + b"\0" * 100


def test_live_proposals_reads_every_futarchy_proposal_account(monkeypatch):
    seen = {}

    def fake_rpc(method, params):
        seen["call"] = (method, params)
        return [{"pubkey": oa.b58encode(bytes([7]) * 32), "account": {"data": [base64.b64encode(_proposal_account(3, 2, 9, 8)).decode(), "base64"]}},
                {"pubkey": oa.b58encode(bytes([6]) * 32), "account": {"data": [base64.b64encode(_proposal_account(1, 0, 9, 5)).decode(), "base64"]}}]
    monkeypatch.setattr(net, "rpc", fake_rpc)
    got = oa.live_proposals()
    assert seen["call"][0] == "getProgramAccounts" and seen["call"][1][0] == oa.FUTARCHY
    assert seen["call"][1][1]["filters"][0]["memcmp"]["bytes"] == oa.b58encode(oa.PROPOSAL_DISC)
    assert [(p["number"], p["state"], p["address"]) for p in got] == [(3, "Passed", oa.b58encode(bytes([7]) * 32)), (1, "Draft", oa.b58encode(bytes([6]) * 32))]
    assert got[0]["squads_proposal"] == oa.b58encode(bytes([8]) * 32) and got[0]["dao"] == oa.b58encode(bytes([9]) * 32)


def test_a_failed_rpc_read_never_prints_the_rpc_address(monkeypatch, capsys):
    def boom():
        raise net.FetchError("HTTP 429 https://mainnet.helius-rpc.com/?api-key=SECRETKEY123")
    monkeypatch.setattr(oa, "live_proposals", boom)
    assert oa.main(["--no-cache"]) == 1
    out = capsys.readouterr()
    assert "SECRETKEY123" not in out.out + out.err and "<rpc url>" in out.out

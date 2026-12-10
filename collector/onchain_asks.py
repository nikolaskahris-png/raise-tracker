"""Asked -> Done, read from the chain: what each futarchy proposal's Squads VaultTransaction asks for, set next to the treasury
movement the chain links to that proposal (data/treasury-flows.csv). No AI, no metadao.fi: Solana RPC only (DECISIONS.md 2026-12-10).

What it does, per futarchy Proposal the collector already stores (every state, every DAO):
  1. Squads Proposal account (status, executed or not) -> the Squads VaultTransaction it belongs to.
  2. VaultTransaction: its instructions, with address-lookup-table accounts resolved (static keys, then every lookup's writable
     indexes, then every lookup's readonly indexes: the order Squads itself uses, executable_transaction_message.rs).
  3. Token transfers: the mint and the owner come from the token accounts on the chain (mint = bytes 0-32, owner = 32-64), the
     decimals from the mint account. A transfer is called USDC only if that mint is EPjFWdd5...; never because of where it came from.
  4. Programs and instructions get a NAME only if it comes from the program's own published source (PROGRAMS, INSTRUCTIONS below,
     each with a link at a fixed commit). Anything else stays an address and counts as "not decoded". No guessed layouts.
  5. A label per proposal (LABELS), from what was asked and what the chain links to it. See label_proposal().

Output: data/proposal-asks.csv. Cache: .cache/onchain-asks-chain.json (git-ignored; the older probe wrote .cache/onchain-asks.json, a different file): only accounts that cannot change (the
VaultTransaction, lookup tables, token accounts, mints) and Squads statuses that can no longer change; a closed proposal is not
read again. The Squads status of an open one is always read fresh.
"""
import argparse
import base64
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(__file__))
from decode import PROPOSAL_DISC, b58encode, decode_b64, decode_proposal_prefix  # noqa: E402
import proposal_text as pt  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CACHE_PATH = os.path.join(ROOT, ".cache", "onchain-asks-chain.json")
OUT_PATH = os.path.join(ROOT, "data", "proposal-asks.csv")

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
SQUADS = "SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf"
SYSTEM = "11111111111111111111111111111111"
TOKEN = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
ATA = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
MEMO = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
COMPUTE_BUDGET = "ComputeBudget111111111111111111111111111111"
FUTARCHY = "FUTARELBfJfQ8RDGhg1wdhddq1odMAJUePHFuBYfUxKq"
DAMM_V2 = "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG"
JUPITER_DCA = "DCA265Vj8a9CEuX1eb1LWRnDT7uK6q1xMipnNyatn23M"
METAPLEX_METADATA = "metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s"
LIGHTHOUSE = "L2TExMFKdjpN9kozasaurPirfHy9P8sbXoAN1qA3S95"
TOKEN_PROGRAMS = (TOKEN, TOKEN_2022)

# Program name -> where the program's own source states its address (fixed commit). A program is shown by name only if listed here.
PROGRAMS = {
    SYSTEM: ("system", "https://github.com/anza-xyz/solana-sdk/blob/8f35636d7459dc5f221a03963c21fdbe33138c4e/system-interface/src/lib.rs#L34"),
    TOKEN: ("token", "https://github.com/solana-labs/solana-program-library/blob/7c6235d9e7f392129046fabc20ff51e6da1992ab/token/program/src/lib.rs#L79"),
    TOKEN_2022: ("token-2022", "https://github.com/solana-labs/solana-program-library/blob/7c6235d9e7f392129046fabc20ff51e6da1992ab/token/program-2022/src/lib.rs#L90"),
    ATA: ("associated-token", "https://github.com/solana-labs/solana-program-library/blob/c00194d2257302f028f44a403c6dee95c0f9c3bc/associated-token-account/program/src/lib.rs#L19"),
    MEMO: ("memo", "https://github.com/solana-labs/solana-program-library/blob/190e664dd1595276e56b4b29e2a63b84619159c7/memo/program/src/lib.rs#L16"),
    COMPUTE_BUDGET: ("compute-budget", "https://github.com/anza-xyz/solana-sdk/blob/8f35636d7459dc5f221a03963c21fdbe33138c4e/sdk-ids/src/lib.rs#L21"),
    SQUADS: ("squads", "https://github.com/Squads-Protocol/v4/blob/3a39735d0c56249bf2ce4b16b3229d7be87ad55f/programs/squads_multisig_program/src/lib.rs#L36"),
    FUTARCHY: ("futarchy", "https://github.com/metaDAOproject/programs/blob/594f8fdd9ea60617822276cc09972e7074fd8a53/programs/futarchy/src/lib.rs#L35"),
    DAMM_V2: ("damm-v2", "https://github.com/metaDAOproject/programs/blob/594f8fdd9ea60617822276cc09972e7074fd8a53/programs/damm_v2_cpi/src/lib.rs#L21"),
    JUPITER_DCA: ("jupiter-dca", "https://github.com/jup-ag/dca-cpi/blob/545c5ee7ac1324054157a04e028d6d5e512cc756/src/lib.rs"),
    METAPLEX_METADATA: ("metaplex-token-metadata", "https://github.com/metaplex-foundation/mpl-token-metadata/blob/7ce760f9e010cb9819ffd7dd86986a44691bd1f8/programs/token-metadata/program/src/lib.rs#L25"),
    LIGHTHOUSE: ("lighthouse", "https://github.com/Jac0xb/lighthouse/blob/9590da87a77f0f32091b6e5bf10d257d2f1d236f/programs/lighthouse/src/lib.rs#L26"),
}

# Anchor programs: an instruction is named only if sha256("global:<name>")[:8] equals its first 8 bytes AND <name> is a function of
# the program's own source at the commit above (Squads lib.rs, futarchy lib.rs, jup-ag/dca-cpi idl.json). Class: what we claim about it.
#   "config"  = changes settings only (a spending limit, a DAO field); moves no token by itself
#   "money"   = it is a money instruction we decode (DCA open)
#   "other"   = named, but what it does to money is not modelled here -> the proposal stays "not_decoded"
ANCHOR_NAMES = {
    SQUADS: {"multisig_add_spending_limit": "config", "multisig_remove_spending_limit": "config"},
    FUTARCHY: {"update_dao": "config", "withdraw_liquidity": "other"},
    DAMM_V2: {"claim_position_fee": "other"},
    JUPITER_DCA: {"open_dca": "money", "open_dca_v2": "money", "close_dca": "other", "withdraw": "other", "deposit": "other",
                  "withdraw_fees": "other", "initiate_flash_fill": "other", "fulfill_flash_fill": "other", "transfer": "other",
                  "end_and_close": "other"},
}
ANCHOR_DISC = {prog: {hashlib.sha256(("global:" + n).encode()).digest()[:8]: (n, c) for n, c in names.items()}
               for prog, names in ANCHOR_NAMES.items()}

# SPL Token instruction numbers (token/program/src/instruction.rs enum order, commit 7c6235d9...)
TOKEN_IX = {3: "transfer", 4: "approve", 6: "set_authority", 7: "mint_to", 8: "burn", 9: "close_account", 12: "transfer_checked",
            14: "mint_to_checked", 18: "initialize_account3"}
ATA_IX = {0: "create", 1: "create_idempotent"}                       # associated-token-account instruction.rs, commit c00194d2...
COMPUTE_BUDGET_IX = {2: "set_compute_unit_limit", 3: "set_compute_unit_price"}   # compute-budget-interface, commit 8f35636d...

LABELS = ("as_asked", "linked_differs", "asked_not_found", "moved_without_transfer_in_proposal", "failed_nothing_moved",
          "failed_but_moved", "no_money", "not_decoded",
          # not in the first list of nine; added because the 191 proposals include cases it does not cover (see 06-imerologio, 10/12):
          "not_launched", "pending", "treasury_not_tracked", "other_asset_only",
          # added after the Opus review of #48 (06-imerologio, 10/12 23:30): a movement tied to the proposal only by a time window
          "admin_move_in_time_window")

COLUMNS = ["ticker", "number", "proposal", "state", "vault_transaction", "executed", "label", "label_reason", "ask_mint", "ask_amount",
           "ask_recipient_owner", "done_usdc", "done_signatures", "memo", "memo_links", "programs", "decode_status",
           "dao", "tracked", "squads_status", "link_kind"]

A58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


# --- bytes, addresses ----------------------------------------------------------------------------------------------------

def b58decode(s):
    n = 0
    for c in s:
        n = n * 58 + A58.index(c)
    out = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return b"\0" * (len(s) - len(s.lstrip("1"))) + out


_P = 2 ** 255 - 19
_D = (-121665 * pow(121666, _P - 2, _P)) % _P


def _on_curve(h):
    y = int.from_bytes(h, "little")
    s = y >> 255
    y &= (1 << 255) - 1
    if y >= _P:
        return False
    u, v = (y * y - 1) % _P, (_D * y * y + 1) % _P
    x2 = u * pow(v, _P - 2, _P) % _P
    if x2 == 0:
        return s == 0
    return pow(x2, (_P - 1) // 2, _P) == 1


def pda(seeds, program):
    """Program-derived address (same algorithm as scripts/decode.mjs pda())."""
    pid = b58decode(program)
    for bump in range(255, -1, -1):
        h = hashlib.sha256(b"".join(seeds) + bytes([bump]) + pid + b"ProgramDerivedAddress").digest()
        if not _on_curve(h):
            return b58encode(h)
    raise ValueError("no pda")


def disc(account_name):
    return hashlib.sha256(f"account:{account_name}".encode()).digest()[:8]


class R:
    def __init__(self, b, o=0):
        self.b, self.o = b, o

    def take(self, n):
        x = self.b[self.o:self.o + n]
        if len(x) < n:
            raise ValueError("account data too short")
        self.o += n
        return x

    def u8(self): return self.take(1)[0]
    def u32(self): return int.from_bytes(self.take(4), "little")
    def u64(self): return int.from_bytes(self.take(8), "little")
    def i64(self): return int.from_bytes(self.take(8), "little", signed=True)
    def pk(self): return b58encode(self.take(32))


# --- Squads accounts -----------------------------------------------------------------------------------------------------
# Source: Squads-Protocol/v4 @ 3a39735d0c56249bf2ce4b16b3229d7be87ad55f, programs/squads_multisig_program/src/state/
# (proposal.rs, vault_transaction.rs, seeds.rs). Every Vec length is a u32 (Borsh).

SQUADS_STATUS = ["Draft", "Active", "Rejected", "Approved", "Executing", "Executed", "Cancelled"]   # Executing has no timestamp
SQUADS_TERMINAL = ("Executed", "Rejected", "Cancelled")


def decode_squads_proposal(b):
    if b[:8] != disc("Proposal"):
        raise ValueError("not a Squads Proposal")
    r = R(b, 8)
    multisig, index = r.pk(), r.u64()
    tag = r.u8()
    if tag >= len(SQUADS_STATUS):
        raise ValueError(f"unknown Squads proposal status {tag}")
    ts = None if SQUADS_STATUS[tag] == "Executing" else r.i64()
    return {"multisig": multisig, "transaction_index": index, "status": SQUADS_STATUS[tag], "status_time": ts}


def vault_transaction_address(multisig, index):
    return pda([b"multisig", b58decode(multisig), b"transaction", index.to_bytes(8, "little")], SQUADS)


def vault_address(multisig, vault_index):
    return pda([b"multisig", b58decode(multisig), b"vault", bytes([vault_index])], SQUADS)


def decode_vault_transaction(b):
    """Squads VaultTransaction -> header, static account keys, compiled instructions, address table lookups (not yet resolved)."""
    if b[:8] != disc("VaultTransaction"):
        raise ValueError("not a VaultTransaction")
    r = R(b, 8)
    out = {"multisig": r.pk(), "creator": r.pk(), "index": r.u64()}
    r.u8()                                         # bump
    out["vault_index"] = r.u8()
    r.u8()                                         # vault_bump
    r.take(r.u32())                                # ephemeral_signer_bumps: Vec<u8>
    r.u8(); r.u8(); r.u8()                         # num_signers, num_writable_signers, num_writable_non_signers
    out["keys"] = [r.pk() for _ in range(r.u32())]
    out["instructions"] = []
    for _ in range(r.u32()):
        prog = r.u8()
        accts = list(r.take(r.u32()))
        out["instructions"].append((prog, accts, r.take(r.u32())))
    out["lookups"] = []
    for _ in range(r.u32()):
        out["lookups"].append({"table": r.pk(), "writable": list(r.take(r.u32())), "readonly": list(r.take(r.u32()))})
    return out


def decode_lookup_table(data):
    """Address lookup table account: a 56-byte header, then 32-byte addresses (solana-sdk address-lookup-table-interface state.rs
    @ 8f35636d, LOOKUP_TABLE_META_SIZE = 56)."""
    if len(data) < 56 or (len(data) - 56) % 32:
        raise ValueError("not an address lookup table")
    return [b58encode(data[o:o + 32]) for o in range(56, len(data), 32)]


class Unresolved(Exception):
    pass


def resolve_keys(vt, tables):
    """Static keys, then the writable indexes of every lookup in order, then the readonly ones of every lookup in order
    (Squads executable_transaction_message.rs get_account_by_index, same as Solana's v0 message)."""
    writable, readonly = [], []
    for lk in vt["lookups"]:
        addrs = tables.get(lk["table"])
        if addrs is None:
            raise Unresolved(f"lookup table {lk['table']} not readable")
        for i in lk["writable"]:
            if i >= len(addrs):
                raise Unresolved(f"lookup table {lk['table']} has no index {i}")
            writable.append(addrs[i])
        for i in lk["readonly"]:
            if i >= len(addrs):
                raise Unresolved(f"lookup table {lk['table']} has no index {i}")
            readonly.append(addrs[i])
    return vt["keys"] + writable + readonly


# --- instructions --------------------------------------------------------------------------------------------------------

def program_label(addr):
    return PROGRAMS[addr][0] if addr in PROGRAMS else addr


def decode_instruction(program, accts, data):
    """One instruction -> {program, name, ...}. kind:
      memo / inert      known to move nothing (memo, compute budget, associated-token create)
      transfer          token Transfer / TransferChecked (mint and owners are filled in later, from the chain)
      sol_transfer      System Transfer
      dca_open          Jupiter DCA open_dca / open_dca_v2: deposits in_amount of the input mint
      config            named, settings only
      other             named, money effect not modelled
      unknown           not named (address only)
    """
    d = {"program": program, "name": program_label(program), "ix": None, "kind": "unknown"}
    if program == MEMO:
        d.update(kind="memo", ix="memo", memo=data.decode("utf-8", errors="replace"))
    elif program == COMPUTE_BUDGET and data and data[0] in COMPUTE_BUDGET_IX:
        d.update(kind="inert", ix=COMPUTE_BUDGET_IX[data[0]])
    elif program == ATA and (not data or data[0] in ATA_IX):
        d.update(kind="inert", ix=ATA_IX[data[0]] if data else "create")
    elif program in TOKEN_PROGRAMS and data and data[0] in TOKEN_IX:
        op = data[0]
        d["ix"] = TOKEN_IX[op]
        if op == 3 and len(data) == 9 and len(accts) >= 3:
            d.update(kind="transfer", amount_raw=int.from_bytes(data[1:9], "little"), source=accts[0], mint_in_ix=None, destination=accts[1], authority=accts[2])
        elif op == 12 and len(data) == 10 and len(accts) >= 4:
            d.update(kind="transfer", amount_raw=int.from_bytes(data[1:9], "little"), decimals_in_ix=data[9], source=accts[0], mint_in_ix=accts[1], destination=accts[2], authority=accts[3])
        else:
            d["kind"] = "other"
    elif program == SYSTEM and len(data) == 12 and data[:4] == (2).to_bytes(4, "little") and len(accts) >= 2:
        d.update(kind="sol_transfer", ix="transfer", lamports=int.from_bytes(data[4:12], "little"), source=accts[0], destination=accts[1])
    elif program in ANCHOR_DISC and len(data) >= 8 and data[:8] in ANCHOR_DISC[program]:
        name, cls = ANCHOR_DISC[program][data[:8]]
        d.update(kind={"money": "dca_open", "config": "config", "other": "other"}[cls], ix=name)
        if d["kind"] == "dca_open":
            d.update(decode_dca_open(name, accts, data))
    return d


def decode_dca_open(name, accts, data):
    """Jupiter DCA open_dca / open_dca_v2. Arguments and account order come from the program's own IDL (jup-ag/dca-cpi idl.json
    @ 545c5ee7ac1324054157a04e028d6d5e512cc756): application_idx u64, in_amount u64, in_amount_per_cycle u64, cycle_frequency i64,
    then Option<..> arguments (min_price u64, max_price u64, start_at i64, and for open_dca also close_wsol_in_ata bool).
    Accounts: open_dca [dca, user, input_mint, output_mint, user_ata, in_ata, out_ata, ...];
              open_dca_v2 [dca, user, payer, input_mint, output_mint, user_ata, in_ata, out_ata, ...]."""
    try:
        r = R(data, 8)
        r.u64()                                                       # application_idx
        in_amount = r.u64()
        r.u64(); r.take(8)                                            # in_amount_per_cycle, cycle_frequency
        for size in ((8, 8, 8) if name == "open_dca_v2" else (8, 8, 8, 1)):
            tag = r.u8()
            if tag not in (0, 1):
                raise ValueError("bad Option tag")
            if tag:
                r.take(size)
        if r.o != len(data):
            raise ValueError("trailing bytes")
        base = 1 if name == "open_dca" else 2                         # open_dca_v2 has the extra payer account
        dca, user, mint_in, user_ata, in_ata = accts[0], accts[1], accts[base + 1], accts[base + 3], accts[base + 4]
    except (ValueError, IndexError) as e:
        return {"dca_error": str(e)}
    return {"amount_raw": in_amount, "mint_in_ix": mint_in, "source": user_ata, "destination": in_ata, "authority": user, "dca": dca}


def parse_token_account(data, owner_program):
    """SPL Token / Token-2022 token account: mint = bytes 0-32, owner = 32-64 (token/program/src/state.rs @ 7c6235d9: Account)."""
    if owner_program not in TOKEN_PROGRAMS or len(data) < 165:
        return None
    return {"mint": b58encode(data[0:32]), "owner": b58encode(data[32:64])}


def parse_mint(data, owner_program):
    """SPL Mint: mint_authority COption<Pubkey> (36 bytes), supply u64, decimals u8 at offset 44 (state.rs @ 7c6235d9: Mint, LEN 82)."""
    if owner_program not in TOKEN_PROGRAMS or len(data) < 82:
        return None
    return {"decimals": data[44]}


# --- one proposal: what it asks ------------------------------------------------------------------------------------------

URL_RE = re.compile(r"https?://[^\s\"'<>)\]]+")


def amount_text(raw, decimals):
    return format(Decimal(raw).scaleb(-decimals), "f")


def tables_of(vt, chain):
    """The lookup tables a decoded VaultTransaction names, as {table address: [addresses]} for the ones the chain object has."""
    out = {}
    for lk in vt["lookups"]:
        got = chain.get(lk["table"])
        if got:
            try:
                out[lk["table"]] = decode_lookup_table(got[0])
            except ValueError:
                pass
    return out


def decode_proposal(vt_bytes, chain):
    """vt_bytes: the VaultTransaction account data. chain: {address: (data, owner_program) or None} for every account that
    resolve/interpret may need (lookup tables, token accounts, mints). Returns
    {status, reasons, instructions, asks, memos, programs, vault, vault_index} (status "ok" or "not_decoded")."""
    out = {"status": "ok", "reasons": [], "instructions": [], "asks": [], "memos": [], "programs": [], "vault": ""}
    try:
        vt = decode_vault_transaction(vt_bytes)
    except ValueError as e:
        return {**out, "status": "not_decoded", "reasons": [f"vault transaction not readable: {e}"]}
    out["vault"] = vault_address(vt["multisig"], vt["vault_index"])
    try:
        keys = resolve_keys(vt, tables_of(vt, chain))
    except Unresolved as e:
        return {**out, "status": "not_decoded", "reasons": [str(e)]}
    for prog_i, acct_is, data in vt["instructions"]:
        if prog_i >= len(keys) or any(a >= len(keys) for a in acct_is):
            out["reasons"].append("instruction points outside the account list")
            continue
        ix = decode_instruction(keys[prog_i], [keys[a] for a in acct_is], data)
        out["instructions"].append(ix)
    seen = []
    for ix in out["instructions"]:
        tag = ix["name"] + (":" + ix["ix"] if ix["ix"] and ix["kind"] not in ("memo", "inert") else "")
        if tag not in seen:
            seen.append(tag)
        if ix["kind"] == "memo":
            out["memos"].append(ix["memo"])
        elif ix["kind"] in ("transfer", "dca_open", "sol_transfer"):
            ask = interpret_transfer(ix, out["vault"], chain)
            if ask.get("reason"):
                out["reasons"].append(ask["reason"])
            out["asks"].append(ask)
        elif ix["kind"] == "other":
            out["reasons"].append(f"{ix['name']}:{ix['ix']} is named by the program's source but what it does to money is not modelled here")
        elif ix["kind"] == "unknown":
            out["reasons"].append(f"program {ix['program']} is not identified from a published source" if ix["name"] == ix["program"]
                                  else f"instruction of {ix['name']} not identified from the program's source")
        if ix.get("dca_error"):
            out["reasons"].append(f"DCA arguments not decoded: {ix['dca_error']}")
    out["programs"] = seen
    out["reasons"] = list(dict.fromkeys(out["reasons"]))
    if out["reasons"]:
        out["status"] = "not_decoded"
    return out


def interpret_transfer(ix, vault, chain):
    """A transfer instruction -> {kind, mint, amount_raw, decimals, amount, source_owner, dest_owner, from_vault, reason}.
    Mint and owners come from the token accounts on the chain; if they cannot be read, mint/owner stay None and `reason` says why."""
    if ix["kind"] == "sol_transfer":
        return {"kind": "sol", "mint": "SOL", "amount_raw": ix["lamports"], "decimals": 9, "amount": amount_text(ix["lamports"], 9),
                "source_owner": ix["source"], "dest_owner": ix["destination"], "from_vault": ix["source"] == vault, "reason": ""}
    if ix.get("amount_raw") is None:
        return {"kind": "dca", "mint": None, "amount_raw": None, "decimals": None, "amount": None, "source_owner": None, "dest_owner": None,
                "from_vault": False, "reason": "DCA arguments not decoded"}
    a = {"kind": "dca" if ix["kind"] == "dca_open" else "token", "amount_raw": ix["amount_raw"], "mint": None, "decimals": None,
         "amount": None, "source_owner": None, "dest_owner": None, "from_vault": False, "reason": ""}
    src, dst = chain.get(ix["source"]), chain.get(ix["destination"])
    s = parse_token_account(src[0], src[1]) if src else None
    d = parse_token_account(dst[0], dst[1]) if dst else None
    if not s:
        a["reason"] = f"source token account {ix['source']} not readable"
        return a
    a["mint"], a["source_owner"] = s["mint"], s["owner"]
    if ix.get("mint_in_ix") and ix["mint_in_ix"] != s["mint"]:
        a["reason"] = f"mint in the instruction ({ix['mint_in_ix']}) differs from the source account's mint ({s['mint']})"
        return a
    m = chain.get(s["mint"])
    mint = parse_mint(m[0], m[1]) if m else None
    if mint and ix.get("decimals_in_ix") is not None and ix["decimals_in_ix"] != mint["decimals"]:
        a["reason"] = "decimals in the instruction differ from the mint account"
        return a
    if mint:
        decimals = mint["decimals"]
    elif ix.get("decimals_in_ix") is not None:
        decimals = ix["decimals_in_ix"]          # the mint account is gone from the chain; TransferChecked carries the decimals itself
        a["note"] = f"mint account {s['mint']} is no longer on the chain; decimals taken from the TransferChecked instruction"
    else:
        a["reason"] = f"mint account {s['mint']} not readable, so its decimals are unknown"
        return a
    a["decimals"], a["amount"] = decimals, amount_text(ix["amount_raw"], decimals)
    a["from_vault"] = s["owner"] == vault
    # A problem with the destination matters (is "reason") only for a USDC transfer out of the vault, the one thing that is compared
    # with the treasury movements; for any other asset it is only a note.
    matters = a["from_vault"] and s["mint"] == USDC
    problem = ""
    if d:
        if d["mint"] != s["mint"]:
            problem = "destination account holds another mint than the source"
        a["dest_owner"] = d["owner"]
    elif ix["kind"] == "dca_open" and ix.get("dca"):
        a["dest_owner"] = ix["dca"]              # the in_ata of a DCA belongs to the DCA account; the in_ata itself is closed or unread
        a["note"] = f"{ix['destination']} (the DCA's token account) is not readable; the recipient is the DCA account {ix['dca']}"
    else:
        problem = f"destination token account {ix['destination']} not readable (closed?)"
    if problem:
        a["reason" if matters else "note"] = problem
    return a


# --- linking to treasury flows and the label -----------------------------------------------------------------------------

def to_raw(usdc_text):
    """'-105000.000000' -> 105000000000... exact base units (6 decimals) as a positive int."""
    return abs(int((Decimal(usdc_text) * 1_000_000).to_integral_value()))


def link_flows(flows, ticker, proposal):
    """The outflows of this ticker's treasury that the chain links to this proposal. Returns (hard, soft).
    hard: decision_ref names the proposal (the vault transaction's own proposal), or prior_vote_address names it with
          market_decision "Passed" (that row also carries decision_ref).
    soft: prior_vote_address names it but market_decision is "none": classify.mjs only guessed it from a time window (an admin-key
          movement after some proposal passed). DECISIONS.md 2026-12-09: a time guess, not a link. Never used to confirm an ask."""
    hard, soft = [], []
    for f in flows:
        if f["ticker"] != ticker or Decimal(f["usdc"]) >= 0:
            continue
        ref = f["decision_ref"].split()[1] if len(f["decision_ref"].split()) == 2 else ""
        if ref == proposal or (f["prior_vote_address"] == proposal and f["market_decision"] == "Passed"):
            hard.append(f)
        elif f["prior_vote_address"] == proposal:
            soft.append(f)
    return hard, soft


def money(raw, decimals=6):
    return amount_text(raw, decimals)


def label_proposal(state, tracked, dec, hard, soft, squads_status):
    """(label, reason, link_kind). Decision order and the meaning of each label are in 06-imerologio 10/12.
    dec: decode_proposal() result or None (vault transaction not found). hard/soft: link_flows() result."""
    link_kind = "decision_ref" if hard else ("time_window" if soft else "")
    done = sum(to_raw(f["usdc"]) for f in hard)
    if state == "Draft":
        return "not_launched", "the proposal was created but never launched for trading", link_kind
    if state == "Pending":
        return "pending", "trading is still open", link_kind
    if not tracked:
        return "treasury_not_tracked", "this DAO's treasury is not one the site tracks (no data/treasury-flows.csv rows to compare)", link_kind
    if state in ("Failed", "Removed"):
        note = "" if dec is not None else " (no VaultTransaction account was found to read)"
        if hard:
            return "failed_but_moved", f"{state}, yet the chain links a movement of {money(done)} USDC out of the treasury to it{note}", link_kind
        return "failed_nothing_moved", f"{state}; no treasury movement is linked to it{note}", link_kind
    if dec is None:
        return "not_decoded", "no VaultTransaction account was found for this proposal" + (f"; the chain links a movement of {money(done)} USDC" if hard else ""), link_kind
    # Passed from here
    if dec["status"] == "not_decoded" and not dec["instructions"]:     # the instructions could not even be listed
        extra = f" (the chain links a movement of {money(done)} USDC to it)" if hard else ""
        return "not_decoded", "; ".join(dec["reasons"]) + extra, link_kind
    if any(a["mint"] is None or (a["from_vault"] and a["mint"] == USDC and a["dest_owner"] is None) for a in dec["asks"]):
        extra = f" (the chain links a movement of {money(done)} USDC to it)" if hard else ""
        return "not_decoded", "; ".join(dec["reasons"]) + extra, link_kind
    usdc = [a for a in dec["asks"] if a["from_vault"] and a["mint"] == USDC]
    other = [a for a in dec["asks"] if not (a["from_vault"] and a["mint"] == USDC)]
    ask_raw = sum(a["amount_raw"] for a in usdc)
    other_txt = "; ".join(f"{a['amount']} of {a['mint']}" for a in other)
    undecoded = list(dec["reasons"])
    sibling = (" Not decoded in the same proposal: " + "; ".join(undecoded) + ".") if undecoded else ""
    if usdc:
        if not hard:
            tail = (f" A movement of {money(sum(to_raw(f['usdc']) for f in soft))} USDC by an admin key follows a vote in the time window, "
                    "which is a time guess, not a link, and is not counted.") if soft else ""
            if squads_status == "Executed":
                tail += (" The proposal was executed on the chain; treasury-flows records the net change of the treasury USDC account per "
                         "transaction, so a transfer that shares its transaction with an inflow (for example a liquidity withdrawal) is netted and "
                         "shows no outflow: no linked outflow does not prove the transfer did not happen.")
            return "asked_not_found", (f"asks {money(ask_raw)} USDC from the treasury; no outflow is linked to it "
                                       f"(Squads status {squads_status or 'unknown'}).{tail}{sibling}"), link_kind
        want_to = sorted({a["dest_owner"] for a in usdc})
        got_to = sorted({o for f in hard for o in f["counterparty"].split()})
        if done == ask_raw and want_to == got_to:
            return "as_asked", f"asks {money(ask_raw)} USDC to {' '.join(want_to)}; the linked movement is the same amount to the same owner.{sibling}", link_kind
        diffs = []
        if done != ask_raw:
            diffs.append(f"asked {money(ask_raw)} USDC, moved {money(done)}")
        if want_to != got_to:
            diffs.append(f"asked recipient {' '.join(want_to)}, moved to {' '.join(got_to) or 'nobody read'}")
        return "linked_differs", "; ".join(diffs) + "." + sibling, link_kind
    # no USDC ask from the vault: what the instructions could still hide is checked first
    if undecoded:
        extra = f" The chain links a movement of {money(done)} USDC to it." if hard else ""
        return "not_decoded", "; ".join(undecoded) + "." + extra, link_kind
    if hard:
        n = money(done)
        return "moved_without_transfer_in_proposal", f"no USDC transfer from the treasury in the instructions, yet a movement of {n} USDC is chain-linked to it" + (f"; other transfers: {other_txt}" if other_txt else ""), link_kind
    if soft:
        # Only a time-window guess: the movement is NOT shown to belong to this proposal, so the label must not say it does.
        n = money(sum(to_raw(f["usdc"]) for f in soft))
        return "admin_move_in_time_window", (f"no USDC transfer from the treasury in the instructions; a movement of {n} USDC by an admin key follows "
                                             "the vote in a time window, which is a time guess from classify.mjs, not a chain link to this proposal" + (f"; other transfers: {other_txt}" if other_txt else "")), link_kind
    if other:
        return "other_asset_only", f"asks {other_txt}; no USDC transfer from the treasury and no linked movement", link_kind
    names = ", ".join(sorted({i["name"] + ":" + i["ix"] for i in dec["instructions"] if i["kind"] == "config"})) or "memo or nothing"
    return "no_money", f"no transfer in the instructions ({names}) and no linked movement", link_kind


# --- running it ----------------------------------------------------------------------------------------------------------

class Chain:
    """getMultipleAccounts with a cache for accounts that cannot change. fetch(addresses) -> {address: (data, owner) | None}."""

    def __init__(self, cache_path=CACHE_PATH, fetch=None):
        self.path = cache_path
        self.fetch = fetch or self._rpc_fetch
        self.cache = {}
        if cache_path and os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as f:
                self.cache = json.load(f)

    @staticmethod
    def _rpc_fetch(addresses):
        from net import rpc
        out = {}
        for i in range(0, len(addresses), 100):
            chunk = addresses[i:i + 100]
            res = rpc("getMultipleAccounts", [chunk, {"encoding": "base64"}])["value"]
            for a, v in zip(chunk, res):
                out[a] = (base64.b64decode(v["data"][0]), v["owner"]) if v else None
        return out

    def load(self, addresses):
        """Make sure these accounts are in the cache (one read for the ones that are not). An account that is not on the chain is
        never remembered: it is simply asked for again next time."""
        todo = sorted({a for a in addresses if a not in self.cache})
        if todo:
            got = self.fetch(todo)
            for a in todo:
                v = got.get(a)
                if v is not None:
                    self.cache[a] = {"data": base64.b64encode(v[0]).decode(), "owner": v[1]}

    def read_fresh(self, addresses):
        """Read now, remember nothing (the Squads status of a proposal that is not finished)."""
        return self.fetch(sorted(set(addresses))) if addresses else {}

    def get(self, address):
        c = self.cache.get(address)
        return (base64.b64decode(c["data"]), c["owner"]) if c else None

    def save(self):
        if not self.path:
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.cache, f)
        os.replace(tmp, self.path)


def live_proposals():
    """Every futarchy Proposal account on the chain right now: the same list scripts/treasury.mjs indexes ("Futarchy proposals indexed:
    N" in data/treasury-report.md), so the two always cover the same proposals. The daily snapshot file can be a day old."""
    import net
    res = net.rpc("getProgramAccounts", [FUTARCHY, {"encoding": "base64", "filters": [{"memcmp": {"offset": 0, "bytes": b58encode(PROPOSAL_DISC)}}]}])
    out = []
    for a in res:
        p = decode_proposal_prefix(base64.b64decode(a["account"]["data"][0]))
        p["address"] = a["pubkey"]
        out.append(p)
    return out


def load_flows(path=None):
    with open(path or os.path.join(ROOT, "data", "treasury-flows.csv"), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def symbols_by_dao(raises):
    """Every DAO's on-chain symbol, tracked or not (for the ticker column of proposals on DAOs the site does not track)."""
    return {r["dao"]: r["metadata_symbol"] for r in raises if r.get("dao") and r.get("metadata_symbol")}


def build_rows(proposals, dao_ticker, dao_symbol, flows, chain, log=print):
    """One CSV row per futarchy proposal (all states, all DAOs). chain: Chain."""
    sq_addr = sorted({p["squads_proposal"] for p in proposals})
    sq = {a: chain.cache["squads:" + a] for a in sq_addr if "squads:" + a in chain.cache}      # finished ones, kept
    got = chain.read_fresh([a for a in sq_addr if a not in sq])
    for a in sq_addr:
        if a in sq:
            continue
        v = got.get(a)
        try:
            sq[a] = decode_squads_proposal(v[0]) if v else None
        except ValueError as e:
            sq[a] = {"error": str(e)}
        if sq[a] and "error" not in sq[a] and sq[a]["status"] in SQUADS_TERMINAL:
            chain.cache["squads:" + a] = sq[a]                                                  # cannot change any more
    vt_of = {p["squads_proposal"]: vault_transaction_address(sq[p["squads_proposal"]]["multisig"], sq[p["squads_proposal"]]["transaction_index"])
             for p in proposals if sq.get(p["squads_proposal"]) and "error" not in sq[p["squads_proposal"]]}
    chain.load(vt_of.values())
    heads = {}
    for p in proposals:
        v = chain.get(vt_of[p["squads_proposal"]]) if p["squads_proposal"] in vt_of else None
        if v:
            try:
                heads[p["address"]] = decode_vault_transaction(v[0])
            except ValueError:
                pass
    chain.load({lk["table"] for h in heads.values() for lk in h["lookups"]})
    need = set()
    for h in heads.values():
        try:
            keys = resolve_keys(h, tables_of(h, chain))
        except Unresolved:
            continue
        for prog_i, acct_is, data in h["instructions"]:
            if prog_i < len(keys) and all(a < len(keys) for a in acct_is):
                ix = decode_instruction(keys[prog_i], [keys[a] for a in acct_is], data)
                if ix["kind"] in ("transfer", "dca_open") and ix.get("source"):
                    need.update([ix["source"], ix["destination"]])
    chain.load(need)
    mints = set()
    for a in need:
        v = chain.get(a)
        t = parse_token_account(v[0], v[1]) if v else None
        if t:
            mints.add(t["mint"])
    chain.load(mints)
    log(f"chain: {len(sq_addr)} squads proposals, {len(heads)} vault transactions, {len(need)} token accounts, {len(mints)} mints")
    rows = []
    for p in proposals:
        tracked = p["dao"] in dao_ticker
        ticker = dao_ticker.get(p["dao"]) or dao_symbol.get(p["dao"]) or ""
        s = sq.get(p["squads_proposal"])
        va = vt_of.get(p["squads_proposal"], "")
        vt_data = chain.get(va) if va else None
        dec = None
        if vt_data:
            dec = decode_proposal(vt_data[0], chain)
        hard, soft = link_flows(flows, ticker, p["address"]) if tracked else ([], [])
        status = s["status"] if s and "error" not in s else ""
        label, reason, link_kind = label_proposal(p["state"], tracked, dec, hard, soft, status)
        asks = dec["asks"] if dec else []
        memos = dec["memos"] if dec else []
        rows.append({
            "ticker": ticker, "number": p["number"], "proposal": p["address"], "state": p["state"], "vault_transaction": va,
            "executed": ("yes" if status == "Executed" else "no") if status else "unknown",
            "label": label, "label_reason": reason,
            "ask_mint": " ".join(a["mint"] or "?" for a in asks), "ask_amount": " ".join(a["amount"] or "?" for a in asks),
            "ask_recipient_owner": " ".join(a["dest_owner"] or "?" for a in asks),
            "done_usdc": money(sum(to_raw(f["usdc"]) for f in hard)) if hard else "",
            "done_signatures": " ".join(f["signature"] for f in hard),
            "memo": "\n".join(memos), "memo_links": " ".join(dict.fromkeys(u for m in memos for u in URL_RE.findall(m))),
            "programs": " ".join(dec["programs"]) if dec else "",
            "decode_status": ("ok" if dec["status"] == "ok" else "not_decoded: " + "; ".join(dec["reasons"])) if dec else ("not_decoded: " + ("no Squads proposal account" if not s else "no VaultTransaction account")),
            "dao": p["dao"], "tracked": "yes" if tracked else "no", "squads_status": status, "link_kind": link_kind,
        })
    rows.sort(key=lambda r: (r["ticker"], r["number"], r["proposal"]))
    return rows


def write_csv(rows, path=OUT_PATH):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stored", action="store_true", help="use the newest data/YYYY/MM/DD/futarchy_proposals_raw.jsonl.gz instead of reading the proposals from the chain")
    ap.add_argument("--no-cache", action="store_true", help="read everything from the chain again; the cache file is not touched")
    a = ap.parse_args(argv)
    from net import FetchError
    with open(os.path.join(ROOT, "data", "raises.json"), encoding="utf-8") as f:
        raises = json.load(f)["rows"]
    chain = Chain(None if a.no_cache else CACHE_PATH)
    try:
        proposals = pt.load_proposals(pt.latest_proposals_file()) if a.stored else live_proposals()
        rows = build_rows(proposals, pt.tickers_by_dao(raises), symbols_by_dao(raises), load_flows(), chain)
    except FetchError as e:      # the RPC address can hold a key: never print it
        print("RPC read failed:", re.sub(r"https?://\S+", "<rpc url>", str(e)))
        return 1
    chain.save()
    write_csv(rows)
    counts = {}
    for r in rows:
        counts[r["label"]] = counts.get(r["label"], 0) + 1
    print(f"{len(rows)} proposals -> {OUT_PATH}")
    print(json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

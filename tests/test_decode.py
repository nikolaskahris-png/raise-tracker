"""Offline checks against a real account fetched on 2026-11-14 (Umbra's DAO, BLkBSE96kQys7SrMioKxeMiVbeo4Ckk2Y4n1JphKxYnv).
Expected values are the ones MetaDAO shows publicly for Umbra: token mint, treasury vault, $100K monthly limit."""
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "collector"))
from decode import b58encode, decode_b64, decode_dao, spot_liquidity_usdc, spot_price_usdc  # noqa: E402


def test_umbra_dao():
    raw = decode_b64(open(os.path.join(HERE, "fixtures", "umbra_dao.b64")).read().strip())
    d = decode_dao(raw)
    assert d["base_mint"] == "PRVT6TB7uss3FrUd2D9xs2zqDBsa3GbMJMwCQsgmeta"
    assert d["quote_mint"] == "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"  # USDC
    assert d["treasury_vault"] == "6VsC8PuKkXm5xo54c2vbrAaSfQipkpGHqNuKTxXFySx6"
    assert d["spending_limit"]["amount_per_month"] == 100_000 * 10**6
    assert d["migrated"] is True


def test_umbra_spot_price_matches_jupiter_within_1_percent():
    """Real DAO account, read with getAccountInfo (confirmed) from api.mainnet-beta.solana.com on 2026-12-08 19:27:35 UTC, slot 479109569.
    The price shown by Jupiter two seconds later (2026-12-08 19:27:37 UTC), GET https://lite-api.jup.ag/price/v3?ids=<UMBRA mint>:
    usdPrice 0.2255674304530777 (its own block 479082879; its 'liquidity' 525603.52 is one side of the pool, about the USDC reserve).
    Umbra token decimals: 6 (data/raises.csv token_decimals); USDC: 6."""
    raw = decode_b64(open(os.path.join(HERE, "fixtures", "umbra_dao_2026-12-08.b64")).read().strip())
    d = decode_dao(raw)
    assert d["pool_state"] == "spot"
    assert d["spot_pool"] == {"quote_reserves": 520936382733, "base_reserves": 2303544610761,
                              "quote_protocol_fee_balance": 1985287700, "base_protocol_fee_balance": 11533082126}
    price = spot_price_usdc(d["spot_pool"], 6)
    jupiter = 0.2255674304530777
    assert abs(price - jupiter) / jupiter < 0.01, (price, jupiter)
    assert spot_liquidity_usdc(d["spot_pool"]) == 2 * 520936.382733


def test_empty_spot_pool_has_no_price():
    pool = {"quote_reserves": 0, "base_reserves": 5}
    assert spot_price_usdc(pool, 6) is None and spot_liquidity_usdc(pool) is None


def test_b58_leading_zeros():
    assert b58encode(b"\0\0\x01") == "112"


if __name__ == "__main__":
    test_umbra_dao()
    test_umbra_spot_price_matches_jupiter_within_1_percent()
    test_empty_spot_pool_has_no_price()
    test_b58_leading_zeros()
    print("PASS")

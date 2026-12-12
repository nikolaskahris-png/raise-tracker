"""Rule (i) of collector/summaries.py against the texts of two reviews, word for word: 31 tests that all failed on 1b01011.

  - 27 from the review of PR #52 (erevna/29-tests-pr52.py): texts that cite the equal-limit fact and claim a movement of the
    limit but were published (HOLE_*), and true texts that were refused (UNJUST);
  - 4 from the review of PR #51 (erevna/29-tests-pr51-original.py) that PR #52 left failing: A1 ("raised $5,000.00"), A5 (the
    claim made while citing another fact), B1 ("now" of the balance) and B2 ("a lower amount than").

The texts are the reviews' own. One change to the reviews' fixtures, so that these tests test rule (i) and not rule (b): the real
treasury fact has "USDC" among its display_values (ARL.treasury: ['$9,000.25', '$9,000', '$9K', 'USDC', 'ARL']), the reviews'
fixtures did not, so a true text with "USDC" in it failed on the number check once rule (i) let it through. The balance fact below
has it, and the true texts of the PR #52 review cite a treasury fact that has it. On 1b01011 these two texts are still refused by
rule (i) ("moved", "now"), as before.

Rule (i) is a list of words (summaries.py says so, and so does the methodology page): passing these tests does not mean it catches
every way of writing that the limit moved.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "collector"))
import facts as fx  # noqa: E402
import summaries as sm  # noqa: E402


def F(fid, kind, values, text="t"):
    return {"id": fid, "kind": kind, "text": text, "display_values": values, "url": "https://explorer.solana.com/address/x"}


# --- the review of PR #52 ------------------------------------------------------------------------------------------------------

SAME = F("X.limit_same", fx.LIMIT_SAME_KIND, ["$1,650.00", "$650.00"],
         text="The spending limit allows the same monthly amount the launch budget set: $1,650.00, "
              "and no change to the limit has been recorded since launch.")
RAISE = F("X.raise", "raise", ["$8,000,000.00", "4"], text="The team raised $8,000,000.00.")
TREASURY = F("X.treasury", "treasury", ["$9,000.25", "USDC"], text="The DAO treasury held $9,000.25 USDC.")
BY = {f["id"]: f for f in (SAME, RAISE, TREASURY)}


def check(text, ids):
    q = text.endswith("?")
    return sm.check_text(text, list(ids), BY, sm.MAX_QUESTION if q else sm.MAX_REPORT_SENTENCE, one_sentence=not q, question=q)


# 1) The gate was "a word limit in the text": a text that cites limit_same but calls it something else was never checked.
HOLE_NO_LIMIT_WORD = [
    "How was the monthly allowance changed to $1,650.00?",
    "Who approved the increase of the $1,650.00 monthly cap?",
    "Was the $1,650.00 monthly budget adjusted after launch?",
    "Who raised the monthly allowance to $1,650.00?",
]

# 2) The "no change" / "any change" exemption, which is now the fact's own words only.
HOLE_NO_CHANGE = [
    "Any change to the spending limit was approved by an admin key.",             # asserts changes happened, and how
    "Any changes to the spending limit since launch were approved by an admin key.",
    "The spending limit has seen no change since launch.",                         # "unchanged" without "recorded"
    "There has been no change to the spending limit since launch.",
    "The spending limit of $1,650.00 has had no further change since launch.",     # "further" implies an earlier change
]

# 3) Movement words that were not in CHANGE_WORDS_RE.
HOLE_WORDS = [
    "The spending limit was updated to $1,650.00 per month after launch.",
    "The spending limit was modified to $1,650.00 per month.",
    "Who approved doubling the spending limit to $1,650.00?",
    "Who approved cutting the spending limit to $1,650.00?",
    "The spending limit was lifted to $1,650.00 per month.",
    "The spending limit was reset to $1,650.00 per month.",
    "Was the spending limit amended to $1,650.00?",
    "The spending limit grew to $1,650.00 per month.",
    "The spending limit remained at $1,650.00 per month.",       # the same claim as 'stayed', which is refused
    "The spending limit currently allows $1,650.00 per month.",  # the same claim as 'now', which is refused
    "The spending limit was initially $1,650.00 per month.",
    "Was the spending limit stepped up to $1,650.00?",
    "Was the spending limit scaled up to $1,650.00?",
]

# 4) rais*: the amount exception held whatever stood before the word.
HOLE_RAISE = [
    "Was the spending limit raised $650.00 above the launch budget?",
]

# 5) True texts that were refused by rule (i).
UNJUST = [
    "What share of the $8,000,000.00 raised has the team drawn through its spending limit?",
    "Since the raise, how much has the team drawn through its spending limit?",
    "How much USDC has the team moved through its spending limit since launch?",
    "What changed after the 4 proposals failed, and does the spending limit cover the team's costs?",
]


@pytest.mark.parametrize("text", HOLE_NO_LIMIT_WORD + HOLE_NO_CHANGE + HOLE_WORDS + HOLE_RAISE)
def test_pr52_review_a_claim_that_the_equal_limit_moved_is_refused(text):
    reason = check(text, ("X.limit_same", "X.raise"))
    assert reason and "no fact says that limit moved" in reason, "PUBLISHED: " + text


@pytest.mark.parametrize("text", UNJUST)
def test_pr52_review_a_true_text_passes(text):
    assert check(text, ("X.limit_same", "X.raise", "X.treasury")) is None


# --- the review of PR #51: the 4 of its 20 tests that PR #52 left failing ------------------------------------------------------

LIMIT_SAME = F("X.limit_same", fx.LIMIT_SAME_KIND, ["$1,650.00", "$5,000.00", "$100,000.00"],
               text="The spending limit allows the same monthly amount the launch budget set.")
BALANCE = F("X.balance", "balance", ["$0.05", "USDC"], text="The treasury holds $0.05 USDC.")
BY51 = {LIMIT_SAME["id"]: LIMIT_SAME, BALANCE["id"]: BALANCE}


def sentence(text, facts=("X.limit_same",)):
    return sm.check_text(text, list(facts), BY51, sm.MAX_REPORT_SENTENCE, one_sentence=True)


def question(text, facts=("X.limit_same",)):
    return sm.check_text(text, list(facts), BY51, sm.MAX_QUESTION, question=True)


def test_pr51_review_a1_an_amount_after_raised_does_not_hide_a_limit_that_was_raised():
    reason = sentence("The spending limit was raised $5,000.00 per month.")
    assert reason and reason.startswith('says "raised" of a spending limit')


def test_pr51_review_a5_the_claim_is_refused_when_another_fact_is_cited():
    """M2: the company has the equal-limit fact; the text cites only its balance and speaks of the limit."""
    reason = question("Why was the spending limit changed after the launch budget was set?", facts=("X.balance",))
    assert reason and reason.startswith('says "changed" of a spending limit')


def test_pr51_review_b1_now_of_another_fact_in_the_same_sentence_passes():
    text = "The treasury now holds $0.05 USDC and the spending limit allows the monthly amount the launch budget set."
    assert sentence(text, facts=("X.balance", "X.limit_same")) is None


def test_pr51_review_b2_a_true_use_of_lower_passes():
    assert sentence("The team drew a lower amount than the spending limit allows.") is None


# --- the other side of each exception: the same construction about the limit itself is still refused --------------------------

@pytest.mark.parametrize("word,text", [
    ("changed", "What changed about the spending limit after launch?"),                    # exception 2: a limit noun in the clause
    ("now", "The spending limit now allows $1,650.00 and the treasury holds $0.05 USDC."),  # 3: "now" is in the limit's clause
    ("now", "The treasury holds $0.05 USDC and now allows $1,650.00 a month."),             # 3: no number of another fact
    ("higher", "The spending limit is higher than the launch budget."),                     # 4: the limit before it
    ("moved", "The spending limit moved through $1,650.00 a month."),                       # 5: the limit before it
    ("raise", "A raise of the spending limit brought it to $1,650.00 per month."),          # 6b: the limit is its complement
    ("change", "Who decides on any future change to the $1,650.00 monthly spending limit?"),  # 1: not the fact's words
])
def test_each_exception_stops_where_the_limit_itself_is_meant(word, text):
    reason = sm.check_text(text, ["X.limit_same", "X.balance"], BY51, sm.MAX_QUESTION if text.endswith("?") else
                           sm.MAX_REPORT_SENTENCE, one_sentence=not text.endswith("?"), question=text.endswith("?"))
    assert reason and reason.startswith(f'says "{word}" of a spending limit')


def test_a_text_of_a_company_without_the_equal_limit_fact_is_not_checked():
    """The second arm of the gate needs the equal-limit fact in the item: UMBRA-like companies, whose own fact says "now"."""
    now = F("X.limit_now", "budget", ["$150,000.00", "$34,091.00"],
            text="The spending limit now allows $150,000.00 per month; at launch the budget was set to $34,091.00.")
    by = {now["id"]: now, BALANCE["id"]: BALANCE}
    assert sm.check_text("How was the spending limit changed to $150,000.00 per month?", ["X.limit_now"], by, sm.MAX_QUESTION,
                         question=True) is None

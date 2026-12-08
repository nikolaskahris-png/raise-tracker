"""registry/team.json: every 'named' entry must be traceable to its own Blockworks filing."""
import json
import os

PATH = os.path.join(os.path.dirname(__file__), "..", "registry", "team.json")
FILING_PREFIX = "https://app.blockworks.com/"


def _teams():
    return json.loads(open(PATH, encoding="utf-8").read())["teams"]


def test_registry_has_named_entries():
    named = [t for t in _teams().values() if t["status"] == "named"]
    assert len(named) >= 1


def test_named_entries_have_blockworks_filing_names_titles_and_checked():
    for mint, t in _teams().items():
        if t["status"] != "named":
            continue
        who = f"{t.get('company')} ({mint})"
        assert isinstance(t.get("filing"), str) and t["filing"].startswith(FILING_PREFIX), who
        assert t.get("checked"), f"{who}: checked is empty"
        assert t["people"], f"{who}: named but no people"
        for p in t["people"]:
            assert (p.get("name") or "").strip(), f"{who}: empty name"
            assert (p.get("title") or "").strip(), f"{who}: empty title"

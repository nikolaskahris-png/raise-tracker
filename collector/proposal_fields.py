"""Step 4b of "Asked -> Done": strictly incremental extraction. registry/proposal-fields.json holds, per proposal account, the
fields extracted from ONE version of its text (key = account + sha256 of the normalized text).
- The model runs only for a proposal with no entry, or whose text hash changed.
- An entry with the same hash is never rewritten. When the text changed, the new extraction becomes `current` and the old one is
  kept under `previous` (oldest first), so nothing is lost.
- Nothing is run without ANTHROPIC_API_KEY: the step prints a message and exits 0 (the scan must not fail for it).
The file holds our own fields and short quotes only, never page text (the text lives in the git-ignored .cache/).
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import extract  # noqa: E402
import proposal_text  # noqa: E402

ROOT = proposal_text.ROOT
STORE_PATH = os.path.join(ROOT, "registry", "proposal-fields.json")
ABOUT = ("Fields extracted from each MetaDAO proposal's own text by a small model (collector/extract.py), then checked by code: a field "
         "is kept only when its quote occurs word for word in the page. Key = proposal account; `text_sha256` = hash of the text read. "
         "`previous` keeps older extractions when the text changed. Sources: DECISIONS.md 2026-12-08.")


def empty_store():
    return {"_about": ABOUT, "proposals": {}}


def load(path=STORE_PATH):
    if not os.path.exists(path):
        return empty_store()
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(store, path=STORE_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(store, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def needs_extraction(store, account, text_hash):
    cur = store["proposals"].get(account, {}).get("current")
    return cur is None or cur["text_sha256"] != text_hash


def record(store, account, text_hash, entry):
    """Add an extraction. Returns True if the store changed. Same hash = no change at all (the first result stays)."""
    slot = store["proposals"].setdefault(account, {"current": None, "previous": []})
    cur = slot["current"]
    if cur is not None and cur["text_sha256"] == text_hash:
        return False
    if cur is not None:
        slot["previous"].append(cur)
    slot["current"] = {"text_sha256": text_hash, **entry}
    return True


def pending_from_cache(store, cache_dir=None, accounts=None):
    """{account: text} for every cached page that was read ok and has no extraction of its current text."""
    pending, hashes = {}, {}
    cache_dir = cache_dir or proposal_text.CACHE_DIR
    if not os.path.isdir(cache_dir):
        return pending, hashes
    for fn in sorted(os.listdir(cache_dir)):
        if not fn.endswith(".json"):
            continue
        e = proposal_text.read_cache(fn[:-5], cache_dir)
        if not e or e.get("status") != "ok" or (accounts is not None and e["account"] not in accounts):
            continue
        h = proposal_text.text_sha256(e["text"])
        if needs_extraction(store, e["account"], h):
            pending[e["account"]], hashes[e["account"]] = e["text"], h
    return pending, hashes


def run(store, cache_dir=None, key=None, client=None, now=None, log=print):
    """Extract what is missing and record it. Returns (result, changed)."""
    pending, hashes = pending_from_cache(store, cache_dir)
    if not pending:
        log("nothing to extract: every cached proposal text already has its fields")
        return {"status": "done", "extracted": {}, "failed": {}, "usage": {}, "pending": 0}, False
    res = extract.run_batch(pending, key=key, client=client, log=log)
    if res["status"] == "skipped":
        res["pending"] = len(pending)
        return res, False
    stamp = (now or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds")
    changed = False
    for acct, r in res["extracted"].items():
        cached = proposal_text.read_cache(acct, cache_dir)
        entry = {"extracted_utc": stamp, "model": extract.MODEL, "source": cached["final_url"], "ticker": cached["ticker"],
                 "number": cached["number"], "fields": r["fields"], "dropped": [list(d) for d in r["dropped"]]}
        changed |= record(store, acct, hashes[acct], entry)
    res["pending"] = len(pending)
    return res, changed


def main(argv=None):
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args(argv)
    store = load()
    res, changed = run(store)
    if changed:
        save(store)
    print(json.dumps({k: (len(v) if isinstance(v, dict) and k in ("extracted", "failed") else v)
                      for k, v in res.items() if k != "message"}))
    return 0   # a skipped or partly failed extraction never fails the scan; failures are in the printed counts


if __name__ == "__main__":
    sys.exit(main())

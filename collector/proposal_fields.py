"""Step 4b of "Asked -> Done": strictly incremental extraction. registry/proposal-fields.json holds, per proposal account, the
fields extracted from ONE version of its text (key = account + sha256 of the normalized text).
- The model runs only for a proposal with no entry, or whose text hash changed.
- An entry with the same hash is never rewritten. When the text changed, the new extraction becomes `current` and the old one is
  kept under `previous` (oldest first), so nothing is lost.
- Nothing is run without ANTHROPIC_API_KEY: the step prints a message and exits 0 (the scan must not fail for it).
- The key comes from the environment (a GitHub secret in Actions); only when it is not set there, main() reads the repo's `.env` with
  the standard library, takes that one variable and nothing else, and never prints or writes it.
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
ENV_PATH = os.path.join(ROOT, ".env")                  # git-ignored; secrets live here locally and in GitHub Secrets in Actions
KEY_NAME = "ANTHROPIC_API_KEY"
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


def run(store, cache_dir=None, key=None, client=None, now=None, log=print, limit=None):
    """Extract what is missing and record it. Returns (result, changed).
    limit: send at most this many proposals (the first by account), for the first live trial. It does not apply while a batch from
    an earlier run is still open: that batch is continued whole, so its results are not thrown away."""
    pending, hashes = pending_from_cache(store, cache_dir)
    if not pending and not extract.open_batches():
        log("nothing to extract: every cached proposal text already has its fields")
        return {"status": "done", "extracted": {}, "failed": {}, "usage": {}, "pending": 0}, False
    total = len(pending)
    if limit is not None and not extract.open_batches():
        pending = {a: pending[a] for a in sorted(pending)[:limit]}
    res = extract.run_batch(pending, key=key, client=client, log=log)
    res["left_over"] = total - len(pending)
    if res["status"] != "done":               # skipped (no key) or waiting (batch still running): nothing to record, scan does not fail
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


def load_key_from_env_file(path=None, environ=None):
    """If ANTHROPIC_API_KEY is not already in the environment, read it from the repo's .env (standard library, one variable only:
    `NAME=value`, optional `export `, optional quotes, `#` comment lines). The file is not even opened when the key is already set.
    Returns True if the key was taken from the file. A missing or unreadable file is not an error. The value is never printed."""
    environ = os.environ if environ is None else environ
    if environ.get(KEY_NAME):
        return False
    try:
        with open(path or ENV_PATH, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
    except OSError:
        return False
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, sep, value = line.partition("=")
        if sep and name.strip() == KEY_NAME:
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if value.strip():
                environ[KEY_NAME] = value.strip()
                return True
    return False


def _positive_int(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--limit", type=_positive_int, default=None, metavar="N",
                    help="send only N proposals (for the first live trial); the rest wait for a later run")
    args = ap.parse_args(argv)
    load_key_from_env_file()
    store = load(STORE_PATH)
    res, changed = run(store, limit=args.limit)
    if changed:
        save(store, STORE_PATH)
    print(json.dumps({k: (len(v) if isinstance(v, dict) and k in ("extracted", "failed") else v)
                      for k, v in res.items() if k != "message"}))
    return 0   # a skipped or partly failed extraction never fails the scan; failures are in the printed counts


if __name__ == "__main__":
    sys.exit(main())

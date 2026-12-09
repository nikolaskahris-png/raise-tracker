"""Step 1 of "Asked -> Done": read each proposal's text from its metadao.fi decision page, one request at a time, and keep it
in a local cache that is NEVER published (.cache/ is git-ignored; nothing here writes to data/ or site/).

Source and rules: DECISIONS.md 2026-12-08 "proposal text from metadao.fi decision pages, with MetaDAO's permission".
- Only the proposals that the collector already downloads (data/YYYY/MM/DD/futarchy_proposals_raw.jsonl.gz).
- metadao.fi/projects/{project}/proposal/{account} redirects to /decisions/{ticker}-{nnn}; the text is in the HTML.
- One request at a time, a pause between requests, and only pages not already read (cache hit = no request).
- NOTHING is fetched until the saved copy of MetaDAO's permission exists (erevna/25-adeia-metadao.txt, or the file named by
  METADAO_PERMISSION_FILE). Without it fetch_page() raises before any network call. --dry-run needs no permission and makes no request.

Not verified live yet (no request has been made): the {project} part of the URL. We build it from the lowercase ticker, with
overrides in registry/metadao-slugs.json if that file exists. The first live run must check it on one page.
"""
import argparse
import datetime as dt
import glob
import gzip
import hashlib
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(__file__))
from decode import decode_b64, decode_proposal_prefix  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CACHE_DIR = os.path.join(ROOT, ".cache", "proposal-text")
SITE = "https://metadao.fi"
UA = "raise-tracker/0.1 (+https://github.com/nikolaskahris-png/raise-tracker)"
DELAY_SECONDS = 3.0          # pause between two requests; they are never sent in parallel
TIMEOUT = 30
RETRY_404_AFTER_DAYS = 7     # a page that was not found (or turned out not to be a decision page) is asked again only after this long
DECISION_PATH = "/decisions/"   # a page we read counts only if the request ended on metadao.fi/decisions/... (the site may redirect elsewhere)
# Draft = created but not launched, so it has no decision page to read.
READABLE_STATES = ("Pending", "Passed", "Failed", "Removed")


class PermissionMissing(Exception):
    pass


def permission_file():
    return os.environ.get("METADAO_PERMISSION_FILE") or os.path.join(ROOT, "..", "erevna", "25-adeia-metadao.txt")


def require_permission():
    p = permission_file()
    if not (os.path.isfile(p) and os.path.getsize(p) > 0):
        raise PermissionMissing(
            f"no saved copy of MetaDAO's permission at {os.path.abspath(p)}: nothing is fetched from metadao.fi until it exists")
    return p


# --- which proposals -------------------------------------------------------------------------------------------------

def latest_proposals_file(data_root=None):
    files = sorted(glob.glob(os.path.join(data_root or os.path.join(ROOT, "data"), "*", "*", "*", "futarchy_proposals_raw.jsonl.gz")))
    if not files:
        raise FileNotFoundError("no futarchy_proposals_raw.jsonl.gz under data/")
    return files[-1]


def load_proposals(path):
    """Decoded Proposal accounts of one scan: [{address, number, state, dao, enqueued, duration_seconds, squads_proposal}]."""
    out = []
    with gzip.open(path, "rt") as f:
        for line in f:
            row = json.loads(line)
            p = decode_proposal_prefix(decode_b64(row["raw_b64"]))
            p["address"] = row["address"]
            out.append(p)
    return out


def tickers_by_dao(raises):
    """DAO address -> ticker, for the raises the site tracks (data/raises.json rows). Same filter as scripts/treasury.mjs:
    decoded, Complete, minimum raise at least constants.json min_real_raise_usd, with a vault and a DAO. Test launches are left out."""
    with open(os.path.join(ROOT, "constants.json"), encoding="utf-8") as f:
        floor = json.load(f)["min_real_raise_usd"]
    return {r["dao"]: r["metadata_symbol"] for r in raises
            if r.get("decoded") == "yes" and r.get("state") == "Complete" and float(r.get("minimum_raise_usd") or 0) >= floor
            and r.get("dao_vault") and r.get("dao") and r.get("metadata_symbol")}


def project_slug(ticker, overrides=None):
    return (overrides or {}).get(ticker) or ticker.lower()


def decision_url(slug, account):
    return f"{SITE}/projects/{slug}/proposal/{account}"


def plan(proposals, dao_ticker, overrides=None):
    """The proposals to read: readable state and a DAO whose ticker we know. Returns (rows, skipped_counts)."""
    rows, skipped = [], {"draft": 0, "other_state": 0, "dao_not_tracked": 0}
    for p in proposals:
        if p["state"] == "Draft":
            skipped["draft"] += 1
        elif p["state"] not in READABLE_STATES:
            skipped["other_state"] += 1
        elif p["dao"] not in dao_ticker:
            skipped["dao_not_tracked"] += 1
        else:
            t = dao_ticker[p["dao"]]
            rows.append({**p, "ticker": t, "url": decision_url(project_slug(t, overrides), p["address"])})
    rows.sort(key=lambda r: (r["ticker"], r["number"]))
    return rows, skipped


# --- page -> text ----------------------------------------------------------------------------------------------------

_SKIP = {"script", "style", "noscript", "template", "svg", "head", "nav", "footer"}   # menus and page footers are not the proposal
_BLOCK = {"p", "div", "br", "li", "ul", "ol", "tr", "td", "th", "table", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "header",
          "blockquote", "pre", "hr", "dt", "dd"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(re.sub(r"\s+", " ", data))   # a line break inside a paragraph is a space; only block tags start a line


def normalize_ws(s):
    """All whitespace runs -> one space. Used for the text we keep, its hash, and the quote check, so all three agree."""
    return re.sub(r"\s+", " ", s).strip()


def html_to_text(html):
    p = _Text()
    p.feed(html)
    p.close()
    lines = [normalize_ws(x) for x in "".join(p.parts).split("\n")]
    return "\n".join(x for x in lines if x)


def text_sha256(text):
    return hashlib.sha256(normalize_ws(text).encode("utf-8")).hexdigest()


# --- cache -----------------------------------------------------------------------------------------------------------

def cache_path(account, cache_dir=None):
    if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", account):
        raise ValueError(f"not an account address: {account!r}")
    return os.path.join(cache_dir or CACHE_DIR, account + ".json")


def read_cache(account, cache_dir=None):
    try:
        with open(cache_path(account, cache_dir), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def write_cache(entry, cache_dir=None):
    path = cache_path(entry["account"], cache_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entry, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, path)


def is_unread(entry, now=None):
    """True when the page still has to be requested. A read page is never requested again (a deliberate refresh deletes its file)."""
    if entry is None:
        return True
    if entry["status"] == "ok":
        return False
    if entry["status"] in ("not_found", "empty", "wrong_page"):
        age = (now or dt.datetime.now(dt.timezone.utc)) - dt.datetime.fromisoformat(entry["fetched_utc"])
        return age >= dt.timedelta(days=RETRY_404_AFTER_DAYS)
    return True  # a transient failure is tried again


# --- network ---------------------------------------------------------------------------------------------------------

def fetch_page(url, opener=None):
    """One GET, following the redirect to /decisions/{ticker}-{nnn}. Returns (status_code, final_url, html, info).
    info is {} normally; {"retry_after": <header or None>} for an HTTP error; {"error": "<Type: message>"} (status 0) when the
    request itself failed (DNS, connection, timeout): a failure is a status, never a crash.
    Raises PermissionMissing before any network call when the permission copy is not saved."""
    require_permission()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT) as resp:
            return resp.status, resp.geturl(), resp.read().decode("utf-8", errors="replace"), {}
    except urllib.error.HTTPError as e:
        return e.code, url, "", {"retry_after": e.headers.get("Retry-After") if e.headers is not None else None}
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:     # URLError, timeouts and resets are all OSError
        return 0, url, "", {"error": f"{type(e).__name__}: {e}"}


def is_decision_page(final_url):
    """True when the request ended on metadao.fi/decisions/... : the PATH starts with /decisions/ (a login page that merely mentions
    it in a query string is not one)."""
    u = urllib.parse.urlparse(final_url)
    return u.netloc in ("metadao.fi", "www.metadao.fi") and u.path.startswith(DECISION_PATH)


def stops_the_run(status):
    """429 (too many requests) or any 5xx: the site is telling us to stop. The run ends, nothing is retried automatically."""
    return status == 429 or status >= 500


def read_one(row, cache_dir=None, fetch=fetch_page, now=None):
    """Request one page and record the outcome in the cache. Returns the cache entry.
    status: ok (a decision page with text), empty (a decision page without text), wrong_page (the request ended somewhere other
    than /decisions/: no text is kept), not_found (404), error (anything else, including a failed request)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    status, final_url, html, *rest = fetch(row["url"])
    info = rest[0] if rest else {}
    entry = {"account": row["address"], "ticker": row["ticker"], "number": row["number"], "url": row["url"],
             "final_url": final_url, "fetched_utc": now.isoformat(), "http_status": status}
    if status == 200 and html:
        if not is_decision_page(final_url):
            entry["status"] = "wrong_page"
        else:
            text = html_to_text(html)
            entry.update(status="ok" if text else "empty", text=text, text_sha256=text_sha256(text))
    elif status == 404:
        entry["status"] = "not_found"
    else:
        entry["status"] = "error"
        if info.get("error"):
            entry["error"] = info["error"]
        if info.get("retry_after"):
            entry["retry_after"] = info["retry_after"]
    write_cache(entry, cache_dir)
    return entry


def run(rows, cache_dir=None, fetch=fetch_page, sleep=time.sleep, limit=None, now=None, log=print):
    """Read the pages that are not in the cache yet, one at a time. Stops at the first PermissionMissing.
    On a 429 or 5xx the run STOPS: no other page is requested, the page is recorded as an error (with Retry-After if the site
    sent one) and result["stopped"] says so. Nothing is retried automatically; the next run is the operator's decision."""
    todo = [r for r in rows if is_unread(read_cache(r["address"], cache_dir), now)]
    if limit is not None:
        todo = todo[:limit]
    done = {"requested": 0, "ok": 0, "not_found": 0, "error": 0, "empty": 0, "wrong_page": 0,
            "already_read": len(rows) - len(todo) if limit is None else None}
    for i, r in enumerate(todo):
        if i:
            sleep(DELAY_SECONDS)
        e = read_one(r, cache_dir, fetch, now)
        done["requested"] += 1
        done[e["status"]] += 1
        log(f"{r['ticker']}-{r['number']} {r['address']}: {e['status']}")
        if stops_the_run(e["http_status"]):
            ra = e.get("retry_after")
            done["stopped"] = {"http_status": e["http_status"], "retry_after": ra, "account": r["address"]}
            log(f"HTTP {e['http_status']} from metadao.fi" + (f" (Retry-After: {ra})" if ra else "") +
                f": stopping now, no other page is requested in this run and nothing is retried automatically ({len(todo) - i - 1} left)")
            break
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", help="folder with the day's futarchy_proposals_raw.jsonl.gz (default: newest under data/)")
    ap.add_argument("--limit", type=int, help="read at most N pages in this run")
    ap.add_argument("--dry-run", action="store_true", help="list what would be requested; no request, no permission needed")
    a = ap.parse_args(argv)
    path = os.path.join(a.data, "futarchy_proposals_raw.jsonl.gz") if a.data else latest_proposals_file()
    with open(os.path.join(ROOT, "data", "raises.json"), encoding="utf-8") as f:
        raises = json.load(f)["rows"]
    slugs_path = os.path.join(ROOT, "registry", "metadao-slugs.json")
    overrides = json.load(open(slugs_path, encoding="utf-8")) if os.path.exists(slugs_path) else {}
    rows, skipped = plan(load_proposals(path), tickers_by_dao(raises), overrides)
    unread = [r for r in rows if is_unread(read_cache(r["address"]))]
    print(f"{len(rows)} proposals to read, {len(unread)} not read yet; skipped {skipped}")
    if a.dry_run:
        for r in unread[: a.limit or len(unread)]:
            print(r["ticker"], r["number"], r["state"], r["url"])
        return 0
    try:
        require_permission()
    except PermissionMissing as e:
        print(e)
        return 2
    result = run(rows, limit=a.limit)
    print(json.dumps(result))
    return 3 if "stopped" in result else 0     # 3 = the site said 429/5xx: the run was stopped on purpose


if __name__ == "__main__":
    sys.exit(main())

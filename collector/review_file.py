"""Material for the review of the AI text: 20 items side by side (facts | AI text | what was rejected and why).

12 proposals: at least one of every label present, plus RNGR-4, BASKET-1, ZKFG-5, one not_decoded and one whose memo holds a link.
8 companies: with and without a named team, with and without a public repository, with and without a price.
Usage: python collector/review_file.py OUT.md [--store PATH]   (reads data via facts.py and the store; no network)
--store reads another store than registry/ai-summaries.json, so a preview run can be reviewed without committing the CI's store.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import facts as fx  # noqa: E402
import summaries as sm  # noqa: E402

MUST = ["RNGR-4", "BASKET-1", "ZKFG-5"]


def pick_proposals(items, n=12):
    props = [i for i in items if i["kind"] == "proposal"]
    by = {i["id"]: i for i in props}
    chosen = [by[x] for x in MUST if x in by]
    def add(pred):
        for i in props:
            if pred(i) and i not in chosen:
                chosen.append(i)
                return
    add(lambda i: i["row"]["label"] == "not_decoded")
    add(lambda i: bool(i["row"]["memo_links"]) and i["id"] not in MUST)
    for label in sorted({i["row"]["label"] for i in props}):
        if not any(c["row"]["label"] == label for c in chosen):
            add(lambda i, l=label: i["row"]["label"] == l)
    for i in props:                                   # fill up with memo-carrying proposals, then any
        if len(chosen) >= n:
            break
        if i["memo"] and i not in chosen:
            chosen.append(i)
    return chosen[:n]


def pick_companies(items, inp, n=8):
    comps = [i for i in items if i["kind"] == "company"]
    def kinds(c):
        f = {x["id"].split(".", 1)[1]: x for x in c["facts"] if x["id"].startswith(c["symbol"] + ".")}
        team = "people" if f.get("team") and "names:" in f["team"]["text"] else "no_people"
        repo = "repo" if f.get("code") and f["code"]["url"].startswith("https://github.com/") else "no_repo"
        price = "price" if f.get("market") and "price" in f["market"]["text"] and "no price" not in f["market"]["text"] else "no_price"
        return team, repo, price
    chosen, seen = [], set()
    for c in comps:                                    # one per combination first, so every side is covered
        k = kinds(c)
        if k not in seen:
            seen.add(k)
            chosen.append(c)
    for c in comps:
        if len(chosen) >= n:
            break
        if c not in chosen:
            chosen.append(c)
    return chosen[:n], kinds


def facts_md(item):
    """Every fact, with the ones the model was never given marked as such (facts.for_model: the price, the pool, the date of the
    scan, the slot of a balance, the months since the raise). Without the mark the review file would read as if the model had seen
    them, and a reader could blame it for not using a figure it never got."""
    def line(f):
        mark = "" if f.get("for_model", True) else " **(δεν δόθηκε στο μοντέλο)**"
        return (f"- `{f['id']}` ({f['kind']}){mark}: {f['text']}  \n"
                f"  values: {', '.join(f['display_values']) or '—'} · <{f['url']}>")
    return "\n".join(line(f) for f in item["facts"])


def ai_md(item, store):
    sec = "proposals" if item["kind"] == "proposal" else "companies"
    e = store[sec].get(item["id"])
    if not e:
        return "_No AI text yet (not run)._", "—"
    stale = " **(written from other facts: not shown on the site)**" if e["hash"] != sm.item_hash(item) else ""
    if e.get("error"):
        return f"_Error: {e['error']}_{stale}", "—"
    out, lines = e["output"] or {}, []
    if item["kind"] == "proposal":
        if out.get("line"):
            lines.append(f"> {out['line']['text']}  \n> facts: {', '.join(out['line']['facts'])}")
        if out.get("memo_quote"):
            lines.append(f"> memo quote: “{out['memo_quote']}”")
    else:
        for p in out.get("report", []):
            lines.append(f"> {p['text']}  \n> facts: {', '.join(p['facts'])}")
        for p in out.get("questions", []):
            lines.append(f"> Q: {p['text']}  \n> facts: {', '.join(p['facts'])}")
    rej = "\n".join(f"- {r['part']}: “{r.get('text')}” → **{r['reason']}**" for r in e.get("rejected", [])) or "nothing"
    meta = f"\n\n_{e['model']}, {e['written_utc']}, usage {e.get('usage')}_{stale}"
    return ("\n".join(lines) or "_nothing passed_") + meta, rej


def build(store=None, inp=None, store_path=None):
    inp = inp or fx.load_inputs()
    items = fx.all_items(inp)
    store = store or sm.load_store(store_path or sm.STORE_PATH)
    props = pick_proposals(items)
    comps, kinds = pick_companies(items, inp)
    out = ["# 27 — Υλικό ελέγχου AI (γ5)", "",
           "Παράγεται από `python collector/review_file.py <αρχείο>` (repo). Για κάθε item: τα γεγονότα (κώδικας), το κείμενο AI που "
           "πέρασε τον έλεγχο, και ό,τι απορρίφθηκε με τον λόγο. Ξαναβγάλε το αρχείο μετά από κάθε live run.", ""]
    out += ["## Proposals (12)", ""]
    for i in props:
        ai, rej = ai_md(i, store)
        r = i["row"]
        out += [f"### {i['id']} — {r['state']} · label `{r['label']}`", "",
                f"**Done (κώδικας):** {fx.done_text(r['label'], r['label_reason'])}", "",
                "**Γεγονότα**", facts_md(i), "",
                "**Memo (on-chain, αυτούσιο)**", "", "```", r["memo"] or "(κανένα)", "```", "",
                "**Κείμενο AI**", "", ai, "", "**Απορρίφθηκαν**", "", rej, ""]
    out += ["## Εταιρείες (8)", ""]
    for c in comps:
        ai, rej = ai_md(c, store)
        team, repo, price = kinds(c)
        out += [f"### {c['name']} — {team} · {repo} · {price}", "", "**Γεγονότα**", facts_md(c), "",
                "**Κείμενο AI**", "", ai, "", "**Απορρίφθηκαν**", "", rej, ""]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", nargs="?", default=None, metavar="OUT.md", help="where to write (stdout when left out)")
    ap.add_argument("--store", default=None, metavar="PATH",
                    help="read this store instead of registry/ai-summaries.json (a relative path is taken from the repo root)")
    args = ap.parse_args(argv)
    store_path = None
    if args.store:
        store_path = args.store if os.path.isabs(args.store) else os.path.join(fx.ROOT, args.store)
    text = build(store_path=store_path)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Collect the annotators' results, keep only the mistakes that check out, and sort them into buckets.

A mistake is kept only when its quote occurs in the message it cites. Writes into the work directory:
  annotations.json   every kept mistake, rates per 1,000 words by category and by month, what was rejected
  buckets/<slug>.txt one line per mistake: "<n> <id> <typed|spoken> | <quote> => <fix> | <rule>"
  buckets/index.json the buckets with their sizes: the `buckets` argument of the pages stage
  typos.tsv          misspelled words with counts;  misheard.tsv  what the dictation app heard wrongly

Usage: harvest.py --work DIR [--journal FILE ...] [--min-bucket 30]
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import agent_results, cap, load_categories, read_jsonl, squash, tokens  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", required=True)
    parser.add_argument("--journal", action="append", default=[], help="journal.jsonl of an annotate workflow run")
    parser.add_argument("--min-bucket", type=int, default=30, help="a smaller bucket is folded into the last one")
    args = parser.parse_args()
    work = args.work

    # Message ids are renumbered by every corpus build, so annotations made before the last build cite other messages.
    built = os.path.getmtime(os.path.join(work, "corpus.jsonl"))
    stale = [path for path in args.journal if os.path.getmtime(path) < built]
    if stale:
        sys.exit(f"made before the corpus was last built, so its message ids no longer match: {stale}. Annotate again.")
    corpus = {m["id"]: m for m in read_jsonl(os.path.join(work, "corpus.jsonl"))}
    speech = {d["id"]: d for d in read_jsonl(os.path.join(work, "speech.jsonl"))}
    with open(os.path.join(work, "chunk_index.json")) as handle:
        index = json.load(handle)
    categories = load_categories(work)
    known = {c["key"] for c in categories}
    fallback = categories[-1]["key"]

    results = {label.replace(".txt", ""): res for label, res in agent_results(work, args.journal).items()}
    expected = [name.replace(".txt", "") for name in index["w"] + index["s"]]
    missing = [name for name in expected if name not in results]

    skip, other_language, errors, typos, misheard = set(), set(), [], [], []
    rejected = collections.Counter()
    for label in expected:
        res = results.get(label)
        if res is None:
            continue
        stream = "typed" if label.startswith("w_") else "spoken"
        source, field = (corpus, "text") if stream == "typed" else (speech, "spoken")
        skip.update(res.get("skip", []))
        other_language.update(res.get("other_language", []))
        for e in res.get("errors", []):
            item = source.get(e.get("id"))
            quote, fix = squash(e.get("quote", "")), squash(e.get("fix", ""))
            if not item:
                rejected["unknown message id"] += 1
            elif len(quote) < 4 or quote not in squash(item[field]):
                rejected["quote is not in the message"] += 1
            elif quote == fix:
                rejected["fix changes only case or punctuation"] += 1
            else:
                cat = e.get("cat") if e.get("cat") in known else fallback
                errors.append(dict(id=e["id"], quote=e["quote"], fix=e["fix"], cat=cat, rule=e.get("rule", ""),
                                   stream=stream, day=item["local"][:10]))
        for t in res.get("typos", []):
            item = corpus.get(t.get("id"))
            wrong, right = (t.get("wrong") or "").strip(), (t.get("right") or "").strip()
            if item and item["input"] != "dictated" and wrong and wrong.lower() != right.lower() \
                    and wrong.lower() in item["text"].lower():
                typos.append(dict(id=t["id"], wrong=wrong, right=right, kind=t.get("kind", "slip")))
        for h in res.get("misheard", []):
            item = source.get(h.get("id"))
            if item and squash(h.get("heard", "")) and squash(h["heard"]) in squash(item[field]):
                misheard.append(dict(id=h["id"], heard=h["heard"], meant=h.get("meant", ""), stream=stream))

    dropped = skip | other_language
    seen, unique = set(), []
    for e in errors:
        key = (e["id"], squash(e["quote"]), e["cat"])
        if e["id"] not in dropped and key not in seen:
            seen.add(key)
            unique.append(e)
    errors = sorted(unique, key=lambda e: (e["stream"], e["id"]))

    # The rates divide by the words of the person's own prose in the chunks that were annotated.
    shown = set()
    for label in expected:
        if label in results:
            with open(os.path.join(work, "chunks", f"{label}.txt")) as handle:
                shown.update(line.split()[1] for line in handle if line.startswith("### "))
    typed = [m for m in corpus.values() if m["id"] in shown and m["id"] not in dropped]
    words = dict(typed=sum(len(tokens(cap(m["text"]))) for m in typed),
                 spoken=sum(len(tokens(cap(d["spoken"]))) for d in speech.values() if d["id"] in shown))
    per_1000 = lambda n, stream: round(n / max(words[stream], 1) * 1000, 2)

    by_cat = collections.defaultdict(collections.Counter)
    for e in errors:
        by_cat[e["cat"]][e["stream"]] += 1
    table = [dict(cat=cat, typed=c["typed"], spoken=c["spoken"], typed_per_1000_words=per_1000(c["typed"], "typed"),
                  spoken_per_1000_words=per_1000(c["spoken"], "spoken"))
             for cat, c in sorted(by_cat.items(), key=lambda kv: -sum(kv[1].values()))]

    month_words, month_errors = collections.Counter(), collections.Counter()
    for m in typed:
        month_words[m["local"][:7]] += len(tokens(cap(m["text"])))
    for e in errors:
        if e["stream"] == "typed":
            month_errors[e["day"][:7]] += 1
    by_month = [dict(month=mo, words=month_words[mo], mistakes=month_errors[mo],
                     per_1000_words=round(month_errors[mo] / month_words[mo] * 1000, 1))
                for mo in sorted(month_words) if month_words[mo] >= 3000]

    # What happens to a spoken mistake once the dictation app has rewritten the speech.
    fate = collections.Counter()
    for e in errors:
        pasted = squash(speech[e["id"]].get("pasted") or "") if e["stream"] == "spoken" else ""
        if pasted:
            fate["pasted as said" if squash(e["quote"]) in pasted
                 else "corrected by the dictation app" if squash(e["fix"]) in pasted else "reworded"] += 1

    # ---- buckets ------------------------------------------------------------------------------
    order, titles, bucket_of = [], {}, {}
    for c in categories:
        bucket_of[c["key"]] = c["bucket"]
        if c["bucket"] not in titles:
            order.append(c["bucket"])
            titles[c["bucket"]] = c["title"]
    last = bucket_of[fallback]
    lines = collections.defaultdict(list)
    for e in errors:
        lines[bucket_of[e["cat"]]].append(e)
    for slug in order:
        if slug != last and 0 < len(lines[slug]) < args.min_bucket:
            lines[last] += lines.pop(slug)
    folder = os.path.join(work, "buckets")
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):
        os.remove(os.path.join(folder, name))
    buckets = []
    for slug in sorted((s for s in order if lines.get(s)), key=lambda s: -len(lines[s])):
        rows = lines[slug]
        with open(os.path.join(folder, f"{slug}.txt"), "w") as handle:
            for n, e in enumerate(rows, 1):
                one_line = lambda s: " ".join(str(s).split())
                handle.write(f"{n:04d} {e['id']} {e['stream']} | {one_line(e['quote'])} => {one_line(e['fix'])} "
                             f"| {one_line(e['rule'])}\n")
        buckets.append(dict(slug=slug, title=titles[slug], lines=len(rows),
                            typed=sum(e["stream"] == "typed" for e in rows),
                            spoken=sum(e["stream"] == "spoken" for e in rows)))
    with open(os.path.join(folder, "index.json"), "w") as handle:
        json.dump(buckets, handle, ensure_ascii=False, indent=1)

    # ---- typos and mishearings ----------------------------------------------------------------
    pairs = collections.defaultdict(collections.Counter)
    for t in typos:
        pairs[(t["wrong"].lower(), t["right"].lower())][t["kind"]] += 1
    with open(os.path.join(work, "typos.tsv"), "w") as handle:
        handle.write("wrong\tright\tkind\ttimes\n")
        for (wrong, right), kinds in sorted(pairs.items(), key=lambda kv: -sum(kv[1].values())):
            handle.write(f"{wrong}\t{right}\t{kinds.most_common(1)[0][0]}\t{sum(kinds.values())}\n")
    heard = collections.defaultdict(collections.Counter)
    for h in misheard:
        if h["meant"].strip():
            heard[h["meant"].strip().lower()][h["heard"].strip().lower()] += 1
    with open(os.path.join(work, "misheard.tsv"), "w") as handle:
        handle.write("meant\ttimes\theard as\n")
        for meant, variants in sorted(heard.items(), key=lambda kv: -sum(kv[1].values())):
            handle.write(f"{meant}\t{sum(variants.values())}\t{' / '.join(v for v, _ in variants.most_common(5))}\n")

    with open(os.path.join(work, "annotations.json"), "w") as handle:
        json.dump(dict(words=words, mistakes=len(errors), by_category=table, typed_by_month=by_month,
                       spoken_fate=dict(fate), rejected=dict(rejected), skipped_messages=len(skip),
                       other_language_messages=len(other_language), chunks_missing=missing,
                       typos=len(typos), misheard=len(misheard), errors=errors), handle, ensure_ascii=False)

    print(f"chunks: {len(expected) - len(missing)}/{len(expected)} annotated" + (f" | missing: {missing}" if missing else ""))
    print(f"messages set aside: {len(skip)} not the person's prose, {len(other_language)} in another language")
    print(f"words: {words} | mistakes kept: {len(errors)} | rejected: {dict(rejected)}")
    print(f"typos: {len(typos)} | misheard: {len(misheard)} | spoken mistakes after the dictation app: {dict(fate)}")
    for row in table:
        print(f"  {row['cat']:20} typed {row['typed']:5} ({row['typed_per_1000_words']:5}/1000w)   "
              f"spoken {row['spoken']:5} ({row['spoken_per_1000_words']:5}/1000w)")
    print("workflow args:", json.dumps(dict(buckets=buckets, words=words), ensure_ascii=False))


if __name__ == "__main__":
    main()

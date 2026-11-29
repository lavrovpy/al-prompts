#!/usr/bin/env python3
"""Turn the page writers' results into study pages.

Step 1 (with --journal, or when results/ holds page results): save each bucket's page as pages/<slug>.json and
the plan as pages/plan.json. A page that already exists is kept, so corrections made by hand survive.
Step 2: render pages/*.json into study/00-index.md and study/NN-<slug>.md, in the plan's study order.

Usage: render.py --work DIR [--journal FILE ...] [--format markdown|notion] [--force]
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import agent_results  # noqa: E402


def collect(work, journals, force):
    results = agent_results(work, journals)
    folder = os.path.join(work, "pages")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(work, "buckets", "index.json")) as handle:
        buckets = json.load(handle)

    def save(name, value):
        path = os.path.join(folder, name)
        if value is not None and (force or not os.path.exists(path)):
            with open(path, "w") as handle:
                json.dump(value, handle, ensure_ascii=False, indent=1)

    for b in buckets:
        page = results.get(f"check:{b['slug']}") or results.get(f"write:{b['slug']}")
        defined = results.get(f"define:{b['slug']}")
        if not page or not defined:
            continue
        # The same tally as workflow.js: an unknown key counts as misc, and a line's first row wins.
        counts = {s["key"]: 0 for s in defined["subpatterns"]}
        counts.update({"not-a-mistake": 0, "misc": 0})
        seen = set()
        labels = [k for k in results if k.startswith(f"count:{b['slug']}:")]
        for label in sorted(labels, key=lambda k: int(k.rsplit(":", 1)[1])):
            for row in results[label].get("rows", []):
                if row["n"] not in seen:
                    seen.add(row["n"])
                    counts[row["sub"] if row["sub"] in counts else "misc"] += 1
        save(f"{b['slug']}.json", dict(b, counts=counts, page=page))
    save("plan.json", results.get("plan"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", required=True)
    parser.add_argument("--journal", action="append", default=[], help="journal.jsonl of a pages workflow run")
    parser.add_argument("--format", choices=["markdown", "notion"], default="markdown")
    parser.add_argument("--force", action="store_true", help="overwrite pages/*.json from the results")
    args = parser.parse_args()
    work, notion = args.work, args.format == "notion"
    collect(work, args.journal, args.force)

    def t(text):
        text = re.sub(r"\s*\n\s*", " ", str(text)).strip()
        return text.replace("<", "\\<").replace("___", "\\_\\_\\_") if notion else text.replace("<", "&lt;")

    cell = lambda text: t(text).replace("|", "\\|")

    def answers(lines):
        if notion:
            return '<toggle heading="h4">\nAnswers\n\n' + "\n".join(lines) + "\n</toggle>"
        return "<details>\n<summary>Answers</summary>\n\n" + "\n".join(lines) + "\n\n</details>"

    def table(headers, rows):
        return ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)] + \
               ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]

    folder = os.path.join(work, "pages")
    pages = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".json") and name != "plan.json":
            with open(os.path.join(folder, name)) as handle:
                pages[name[:-5]] = json.load(handle)
    plan_path = os.path.join(folder, "plan.json")
    plan = None
    if os.path.exists(plan_path):
        with open(plan_path) as handle:
            plan = json.load(handle)
    with open(os.path.join(work, "annotations.json")) as handle:
        ann = json.load(handle)

    ranked = [p["slug"] for p in sorted(plan["priority"], key=lambda p: p["rank"]) if p["slug"] in pages] if plan else []
    order = ranked + sorted((s for s in pages if s not in ranked), key=lambda s: -pages[s]["lines"])
    why = {p["slug"]: p["why"] for p in plan["priority"]} if plan else {}
    real = lambda b: b["lines"] - b["counts"].get("not-a-mistake", 0)

    out_dir = os.path.join(work, "study")
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, name))
    listing = []

    for rank, slug in enumerate(order, 1):
        b = pages[slug]
        page, counts = b["page"], b["counts"]
        title = f'{rank:02d} · {page["title"]}'
        lead = (f'{t(page["one_line"])} {real(b)} mistakes in this bucket: {b["typed"]} in typed messages, '
                f'{b["spoken"]} in raw dictation.')
        out = [f'<callout icon="🎯">\n{lead}\n</callout>'] if notion else [f"# {title}", "", f"> {lead}"]
        out += ["", "## Why it matters", t(page["why_it_matters"]), "", "## Why it happens", t(page["why_it_happens"]),
                "", "## The patterns", ""]
        for i, s in enumerate(sorted(page["subpatterns"], key=lambda s: -counts.get(s["key"], 0)), 1):
            out += [f'### {i}. {t(s["name"])} ({counts.get(s["key"], 0)} times)', t(s["problem"]), "",
                    f'**Rule.** {t(s["rule"])}', "", f'**Check before sending.** {t(s["self_check"])}', ""]
            out += table(["You wrote", "Correct"], [(e["wrong"], e["right"]) for e in s["examples"]]) + [""]
        numbered = lambda rows, text: [f"{i}. {text(e)}" for i, e in enumerate(rows, 1)]
        out += ["## Exercises", "", "### A. Fix your own sentences",
                "Each sentence is one you wrote or said. Correct it, then open the answers.", ""]
        out += numbered(page["exercises_fix"], lambda e: t(e["sentence"]))
        out += ["", answers(numbered(page["exercises_fix"], lambda e: t(e["answer"]))), "", "### B. Fill the gap", ""]
        out += numbered(page["exercises_gap"], lambda e: t(e["sentence"]))
        out += ["", answers(numbered(page["exercises_gap"], lambda e: f'**{t(e["answer"])}**: {t(e["why"])}')), "",
                "### C. Translate", ""]
        out += numbered(page["exercises_translate"], lambda e: t(e["native"]))
        out += ["", answers(numbered(page["exercises_translate"], lambda e: t(e["answer"]))), ""]
        links = [r for r in page.get("resources", []) if str(r.get("url", "")).startswith("http")]
        if links:
            out += ["## Resources", ""] + [f'- [{t(r["title"])}]({r["url"]}): {t(r["what"])}' for r in links]
        name = f"{rank:02d}-{slug}.md"
        with open(os.path.join(out_dir, name), "w") as handle:
            handle.write("\n".join(out) + "\n")
        listing.append(dict(title=title, file=name, slug=slug))

    # ---- index page ---------------------------------------------------------------------------
    words = ann["words"]
    typed = sum(r["typed"] for r in ann["by_category"])
    spoken = sum(r["spoken"] for r in ann["by_category"])
    numbers = f'{typed:,} mistakes in {words["typed"]:,} typed words ({typed / max(words["typed"], 1) * 1000:.1f} per 1,000 words)'
    if words["spoken"]:
        numbers += f' and {spoken:,} in {words["spoken"]:,} dictated words ({spoken / words["spoken"] * 1000:.1f} per 1,000 words)'
    out = [] if notion else ["# Your writing mistakes", ""]
    out += ([t(plan["headline"]), ""] if plan else []) + [numbers + ".", ""]
    if plan:
        out += ["## Typed and spoken", t(plan["typed_vs_spoken"]), ""]
    out += ["## What to study first", ""]
    out += table(["#", "Page", "Mistakes", "Why this rank"],
                 [(rank, pages[slug]["page"]["title"] if notion else f'[{pages[slug]["page"]["title"]}]({listing[rank - 1]["file"]})',
                   real(pages[slug]), why.get(slug, "")) for rank, slug in enumerate(order, 1)])
    if plan:
        out += ["", "## Ten habits that remove the most mistakes", ""]
        out += table(["Habit", "You write", "Write", "Times"],
                     [(q["habit"], q["wrong"], q["right"], q["count"]) for q in plan["quick_wins"]])
        out += ["", "## Daily routine", ""] + [f"{i}. {t(s)}" for i, s in enumerate(plan["routine"], 1)]
        out += ["", "## Four weeks", ""]
        out += table(["Week", "Focus", "What to do"], [(w["week"], w["focus"], w["do_this"]) for w in plan["weeks"]])
    if len(ann["typed_by_month"]) > 1:
        out += ["", "## Typed mistakes by month", ""]
        out += table(["Month", "Words", "Mistakes", "Per 1,000 words"],
                     [(m["month"], f'{m["words"]:,}', m["mistakes"], m["per_1000_words"]) for m in ann["typed_by_month"]])

    def top(name, limit=15):
        path = os.path.join(work, name)
        if not os.path.exists(path):
            return []
        with open(path) as handle:
            return [r for r in csv.DictReader(handle, delimiter="\t") if int(r["times"]) >= 2][:limit]

    if top("typos.tsv"):
        out += ["", "## Words you mistype most", ""]
        out += table(["You type", "You mean", "Times"], [(r["wrong"], r["right"], r["times"]) for r in top("typos.tsv")])
    if top("misheard.tsv"):
        out += ["", "## What dictation mishears", "",
                "Add the names in the first column to the dictation app's dictionary.", ""]
        out += table(["You said", "It wrote", "Times"], [(r["meant"], r["heard as"], r["times"]) for r in top("misheard.tsv")])
    with open(os.path.join(out_dir, "00-index.md"), "w") as handle:
        handle.write("\n".join(out) + "\n")
    with open(os.path.join(out_dir, "pages.json"), "w") as handle:
        json.dump(dict(index="00-index.md", pages=listing), handle, ensure_ascii=False, indent=1)
    print(f"{len(listing)} bucket pages and the index in {out_dir}" + ("" if plan else " (no plan: the index has no study order)"))


if __name__ == "__main__":
    main()

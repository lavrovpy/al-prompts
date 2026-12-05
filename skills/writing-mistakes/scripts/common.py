"""Helpers shared by the writing-mistakes scripts."""
import json
import os
import re
import sqlite3
from datetime import datetime, timezone

# A message longer than this is shown to the annotators as its head and its tail.
HEAD_CHARS, TAIL_CHARS = 2000, 500


def ro(path):
    """Open a SQLite database read-only: the file is the user's history."""
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def norm(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def squash(text):
    """Lower-case letters, digits and apostrophes only, so a quote matches whatever its punctuation."""
    text = text.lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"[^\w']+", " ", text).replace("_", " ").strip()


def tokens(text):
    return re.findall(r"[\w'’-]+", text.lower())


def cap(text, head=HEAD_CHARS, tail=TAIL_CHARS):
    if len(text) <= head + tail + 20:
        return text
    return text[:head] + "\n[… cut …]\n" + text[-tail:]


def parse_ts(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
    value = str(value).strip().replace(" +00:00", "+00:00").replace("Z", "+00:00")
    if " " in value and "T" not in value:
        value = value.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, errors="ignore") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def agent_results(work, journals):
    """Results of the subagents by label: from workflow journals, then from <work>/results/*.json.

    A journal has one "started" line (key, label) and one "result" line (key, result) per agent.
    A file in results/ is named after its label, with ":" written as "__".
    """
    found = {}
    for path in journals:
        labels = {}
        for rec in read_jsonl(path):
            if rec.get("type") == "started":
                labels[rec.get("key")] = rec.get("label")
            elif rec.get("type") == "result" and isinstance(rec.get("result"), dict) and labels.get(rec.get("key")):
                found[labels[rec["key"]]] = rec["result"]
    folder = os.path.join(work, "results")
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if name.endswith(".json"):
                with open(os.path.join(folder, name)) as handle:
                    found[name[:-5].replace("__", ":")] = json.load(handle)
    return found


def load_categories(work):
    """<work>/categories.json when the run wrote one, else the English set shipped with the skill."""
    own = os.path.join(work, "categories.json")
    shipped = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "categories.en.json")
    with open(own if os.path.exists(own) else shipped) as handle:
        return json.load(handle)

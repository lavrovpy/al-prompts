#!/usr/bin/env python3
"""Build one deduplicated corpus of the messages a person wrote to coding agents.

Reads every harness's history read-only and writes into the work directory:
  corpus.jsonl  one message per line (id, source, ts, local, text, thread, project, input, words)
  speech.jsonl  raw dictations made into agent apps, when a dictation history exists
  sample.txt    60 random and 20 longest kept messages, for checking that only the person's prose is left

Usage: corpus.py --work DIR [--since YYYY-MM-DD] [--filters FILE] [--extra FILE ...]
                 [--dictations FILE | --no-dictation] [--dictation-app BUNDLE_ID ...] [--list] [--force]
"""
import argparse
import collections
import difflib
import glob
import hashlib
import json
import os
import random
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import norm, parse_ts, read_jsonl, ro, tokens, write_jsonl  # noqa: E402

# Text a harness wraps around or injects into a user message. Removed from inside a message.
WRAPPERS = [
    r"<system-reminder>.*?</system-reminder>",
    r"<timestamp>.*?</timestamp>",
    r"<environment_context>.*?</environment_context>",
    r"<user_instructions>.*?</user_instructions>",
    r"<attached_files>.*?</attached_files>",
    r"<pasted_content[^>]*>.*?</pasted_content[^>]*>",
    r"<ide_selection>.*?</ide_selection>",
    r"<ide_opened_file>.*?</ide_opened_file>",
    r"<runtime_info>.*?</runtime_info>",
    r"<external_links>.*?</external_links>",
    r"<available_subagent_types>.*?</available_subagent_types>",
    r"<pull_request_linking>.*?</pull_request_linking>",
    r"<open_and_recently_viewed_files>.*?</open_and_recently_viewed_files>",
    r"<git_status>.*?</git_status>",
    r"<[a-z0-9_]+_instructions>.*?</[a-z0-9_]+_instructions>",
    r"<t3_context.*?</t3_context>",
    r"<image_files>.*?</image_files>",
    r"<assistant_citations>.*?</assistant_citations>",
    r"\[User attached one or more files[^\]]*\]",
    r"\[Attached (?:image|file) [^\]]*\]",
    r"\[Image #\d+\]",
    r"\[Image: [^\]]*\]",
    r"^\[Image\]\s*",
    r"\[assistant-quote-\d+\]",
    r"!\[[^\]]*\]\([^)]*\)",
    r"</?user_query>",
]
# A message that starts with one of these (lower case) was written by a harness, a hook or another agent.
SKIP_PREFIXES = [
    "<", "caveat:", "this session is being continued", "[request interrupted", "# agents.md instructions",
    "base directory for this skill", "stop hook feedback", "context handoff (", "provider context handoff",
    "the following is the codex agent history", "automation:", "[historical user", "you are a subagent",
    "another claude session sent a message", "generate a title that will help", "you generate concise",
    "generate a concise", "you are generating", "return json with keys", "reply with exactly",
    "[t3 code:", "note: the t3 server restarted",
]
# Apps where a dictation is a message to an agent: agent apps, editors with an agent pane, terminals.
AGENT_APPS = {
    "", "com.anthropic.claudefordesktop", "com.openai.codex", "com.openai.chat", "com.t3tools.t3code",
    "com.todesktop.230313mzl4w4u92", "com.google.antigravity", "com.google.GeminiMacOS", "com.exafunction.windsurf",
    "dev.zed.Zed", "com.microsoft.VSCode", "com.microsoft.VSCodeInsiders", "com.github.Electron",
    "com.mitchellh.ghostty", "com.googlecode.iterm2", "com.apple.Terminal", "dev.warp.Warp-Stable",
    "net.kovidgoyal.kitty", "com.github.wez.wezterm", "io.alacritty",
}


# ---- sources: each yields dict(source, ts, text, thread, project[, device][, by_agent]) -----------------------

def claude_code(home):
    # Subagent transcripts sit one folder deeper and are not matched.
    for path in glob.glob(f"{home}/.claude/projects/*/*.jsonl"):
        try:
            with open(path, errors="ignore") as handle:
                for line in handle:
                    if '"type":"user"' not in line and '"type": "user"' not in line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if rec.get("type") != "user" or rec.get("isMeta") or rec.get("isSidechain") \
                            or rec.get("isCompactSummary") or rec.get("toolUseResult") is not None:
                        continue
                    content = (rec.get("message") or {}).get("content")
                    if isinstance(content, list):
                        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                            continue
                        content = "\n".join(b.get("text", "") for b in content
                                            if isinstance(b, dict) and b.get("type") == "text")
                    yield dict(source="claude-code", ts=parse_ts(rec.get("timestamp")), text=content,
                               thread=rec.get("sessionId"), project=rec.get("cwd"))
        except OSError:
            continue


def codex(home):
    paths = glob.glob(f"{home}/.codex/sessions/**/*.jsonl", recursive=True) \
        + glob.glob(f"{home}/.codex/archived_sessions/**/*.jsonl", recursive=True)
    for path in paths:
        cwd = None
        try:
            with open(path, errors="ignore") as handle:
                for line in handle:
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    payload = rec.get("payload") or {}
                    if rec.get("type") == "session_meta":
                        cwd = payload.get("cwd")
                        if payload.get("thread_source") == "subagent":
                            break
                        continue
                    if rec.get("type") == "response_item" and payload.get("type") == "message" \
                            and payload.get("role") == "user":
                        text = "\n".join(c.get("text", "") for c in payload.get("content") or []
                                         if isinstance(c, dict) and c.get("type") == "input_text")
                        yield dict(source="codex", ts=parse_ts(rec.get("timestamp")), text=text,
                                   thread=os.path.basename(path), project=cwd)
        except OSError:
            continue


def cursor(home):
    for path in glob.glob(f"{home}/.cursor/projects/*/agent-transcripts/*/*.jsonl"):
        mtime = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
        try:
            with open(path, errors="ignore") as handle:
                for line in handle:
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if rec.get("role") != "user":
                        continue
                    content = (rec.get("message") or {}).get("content") or []
                    text = "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
                    # Cursor stamps the message text, in local time; the file's mtime is the fallback.
                    ts, stamp = mtime, re.search(r"<timestamp>(.*?)</timestamp>", text)
                    if stamp:
                        try:
                            ts = datetime.strptime(re.sub(r"\s*\(UTC.*\)", "", stamp.group(1)),
                                                   "%A, %b %d, %Y, %I:%M %p").astimezone()
                        except ValueError:
                            pass
                    yield dict(source="cursor", ts=ts, text=text, thread=os.path.basename(path),
                               project=path.split("/projects/")[1].split("/")[0])
        except OSError:
            continue


def t3code(home):
    path = f"{home}/.t3/userdata/statev2.sqlite"
    if os.path.exists(path):
        try:
            db = ro(path)
            projects = {}
            try:
                projects = dict(db.execute("select project_id, title from projection_projects"))
            except sqlite3.Error:
                pass
            threads = {}
            for tid, pid, payload in db.execute(
                    "select thread_id, project_id, payload_json from orchestration_v2_projection_threads"):
                lineage = (json.loads(payload).get("lineage") or {})
                threads[tid] = (projects.get(pid, pid), lineage.get("relationshipToParent") == "subagent")
            for tid, created, payload in db.execute(
                    "select thread_id, created_at, payload_json from orchestration_v2_projection_messages "
                    "where role='user'"):
                p = json.loads(payload)
                project, subagent = threads.get(tid, (None, False))
                yield dict(source="t3code", ts=parse_ts(created), text=p.get("text") or "", thread=tid,
                           project=project, device=p.get("creationSource"),
                           by_agent=(p.get("createdBy") or "user") != "user" or subagent)
            db.close()
        except sqlite3.Error as exc:
            print("t3code: skipped,", exc, file=sys.stderr)
    legacy = f"{home}/.t3/userdata/state.sqlite"
    if os.path.exists(legacy):
        try:
            db = ro(legacy)
            for tid, created, text in db.execute(
                    "select thread_id, created_at, text from projection_thread_messages where role='user'"):
                yield dict(source="t3code", ts=parse_ts(created), text=text, thread=tid, project=None)
            db.close()
        except sqlite3.Error as exc:
            print("t3code (legacy): skipped,", exc, file=sys.stderr)


def antigravity_cli(home):
    # Only the CLI keeps prompts as text; the desktop app stores conversations in a binary format.
    for rec in read_jsonl(f"{home}/.gemini/antigravity-cli/history.jsonl"):
        if rec.get("type") != "slash_command":
            yield dict(source="antigravity-cli", ts=parse_ts(rec.get("timestamp")), text=rec.get("display"),
                       thread=rec.get("conversationId"), project=rec.get("workspace"))


SOURCES = [("t3code", t3code), ("claude-code", claude_code), ("codex", codex), ("cursor", cursor),
           ("antigravity-cli", antigravity_cli)]


def wispr_flow(home):
    path = f"{home}/Library/Application Support/Wispr Flow/flow.sqlite"
    if not os.path.exists(path):
        return
    db = ro(path)
    for ts, app, asr, formatted, edited, lang in db.execute(
            "select timestamp, app, asrText, formattedText, editedText, detectedLanguage from History "
            "where numWords > 0 order by timestamp"):
        yield dict(ts=ts, app=app or "", spoken=asr or "", pasted=edited or formatted or "", lang=lang)
    db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", required=True)
    parser.add_argument("--since", help="first day to read, YYYY-MM-DD (default: everything)")
    parser.add_argument("--filters", help="JSON with extra wrappers, skip_prefixes and skip_regex")
    parser.add_argument("--extra", action="append", default=[], help="JSONL of messages from another harness")
    parser.add_argument("--dictations", help="JSONL of dictations from another dictation app")
    parser.add_argument("--no-dictation", action="store_true")
    parser.add_argument("--dictation-app", action="append", default=[], help="one more app id where dictations go to an agent")
    parser.add_argument("--home", default=os.path.expanduser("~"))
    parser.add_argument("--list", action="store_true", help="only count what each source holds")
    parser.add_argument("--force", action="store_true", help="rebuild although annotation results exist")
    args = parser.parse_args()

    since = datetime.strptime(args.since, "%Y-%m-%d").astimezone() if args.since else None
    wrappers, prefixes, skip_regex = list(WRAPPERS), list(SKIP_PREFIXES), []
    if args.filters:
        with open(args.filters) as handle:
            extra = json.load(handle)
        wrappers += extra.get("wrappers", [])
        prefixes += [p.lower() for p in extra.get("skip_prefixes", [])]
        skip_regex = [re.compile(p, re.S | re.I) for p in extra.get("skip_regex", [])]
    prefixes = tuple(prefixes)

    def clean(text):
        if not isinstance(text, str):
            return ""
        for pattern in wrappers:
            text = re.sub(pattern, "", text, flags=re.S | re.M)
        return text.strip()

    if args.list:
        for name, read in SOURCES:
            rows = [r for r in read(args.home) if r["ts"] and (since is None or r["ts"] >= since)]
            days = sorted(r["ts"].astimezone().strftime("%Y-%m-%d") for r in rows)
            print(f"{name:16} {len(rows):7} user messages" + (f"   {days[0]} to {days[-1]}" if days else ""))
        found = sum(1 for _ in wispr_flow(args.home))
        print(f"{'wispr-flow':16} {found:7} dictations")
        return

    results = os.path.join(args.work, "results")
    if os.path.isdir(results) and os.listdir(results) and not args.force:
        sys.exit("results/ holds annotations that cite this corpus's message ids; rebuilding renumbers them. "
                 "Use a new work directory, or pass --force and annotate again.")
    os.makedirs(args.work, exist_ok=True)

    # ---- read, clean, drop harness noise -------------------------------------------------------
    messages, agent_authored, raw = [], set(), collections.Counter()
    order = {name: i for i, (name, _) in enumerate(SOURCES)}

    def take(row):
        text = clean(row.get("text"))
        ts = row.get("ts")
        if ts is None or (since and ts < since):
            return
        if row.pop("by_agent", False):
            agent_authored.add(norm(text)[:200])
            return
        low = text.lower()
        if not low or low.startswith(prefixes) or any(p.search(text) for p in skip_regex):
            return
        raw[row["source"]] += 1
        messages.append(dict(row, text=text))

    for name, read in SOURCES:
        for row in read(args.home):
            take(row)
    for path in args.extra:
        for rec in read_jsonl(path):
            order.setdefault(rec.get("source", "extra"), len(order))
            take(dict(source=rec.get("source", "extra"), ts=parse_ts(rec.get("ts")), text=rec.get("text"),
                      thread=rec.get("thread"), project=rec.get("project"), by_agent=bool(rec.get("by_agent"))))

    # ---- drop agent-written briefs, then deduplicate across harnesses ---------------------------
    messages.sort(key=lambda m: (m["ts"], order[m["source"]]))
    kept, seen, dropped_agent = [], {}, 0
    for m in messages:
        key = norm(m["text"])
        if key[:200] in agent_authored:
            dropped_agent += 1
            continue
        digest = hashlib.sha1(key.encode()).hexdigest()
        prior = seen.get(digest)
        # A resumed or forked session replays earlier messages, sometimes days later. A long message that
        # repeats within a week is the same message; a short one ("yes") only within 30 minutes.
        window = 7 * 86400 if len(key) >= 25 else 1800
        if prior is not None and abs((m["ts"] - prior["ts"]).total_seconds()) < window:
            prior["also_in"] = sorted(set(prior.get("also_in", [])) | {m["source"]})
            if not prior.get("device") and m.get("device"):
                prior["device"] = m["device"]
            continue
        seen[digest] = m
        kept.append(m)

    # ---- dictations: which messages were spoken, and the raw speech itself ----------------------
    dictations, other_apps = [], collections.Counter()
    if not args.no_dictation:
        apps = AGENT_APPS | set(args.dictation_app)
        rows = read_jsonl(args.dictations) if args.dictations else wispr_flow(args.home)
        try:
            for d in rows:
                d = dict(d, ts=parse_ts(d.get("ts")), app=d.get("app") or "")
                if d["ts"] is None or (since and d["ts"] < since):
                    continue
                if d["app"] not in apps:
                    other_apps[d["app"]] += 1
                    continue
                dictations.append(d)
        except sqlite3.Error as exc:
            print("dictation history: skipped,", exc, file=sys.stderr)
        dictations.sort(key=lambda d: d["ts"])

    first_dictation = dictations[0]["ts"] if dictations else None
    used, j0 = set(), 0
    for m in kept:
        m_tokens = tokens(m["text"])
        covered = [False] * len(m_tokens)
        while j0 < len(dictations) and dictations[j0]["ts"] < m["ts"] - timedelta(hours=3):
            j0 += 1
        j = j0
        while j < len(dictations) and dictations[j]["ts"] <= m["ts"] + timedelta(minutes=2):
            d, j = dictations[j], j + 1
            d_tokens = tokens(d.get("pasted") or "")
            if id(d) in used or len(d_tokens) < 3:
                continue
            blocks = difflib.SequenceMatcher(None, d_tokens, m_tokens, autojunk=False).get_matching_blocks()
            if sum(b.size for b in blocks) / len(d_tokens) >= 0.75:
                used.add(id(d))
                for b in blocks:
                    covered[b.b:b.b + b.size] = [True] * b.size
        m["words"] = len(m_tokens)
        m["dictated_share"] = round(sum(covered) / len(covered), 2) if covered else 0.0
        if first_dictation is None or m["ts"] < first_dictation:
            m["input"] = "unknown"
        elif m["dictated_share"] >= 0.7:
            m["input"] = "dictated"
        elif m["dictated_share"] >= 0.15:
            m["input"] = "mixed"
        else:
            m["input"] = "typed"

    for i, m in enumerate(kept):
        m["id"] = f"m{i:05d}"
        m["local"] = m["ts"].astimezone().strftime("%Y-%m-%d %H:%M")
        m["chars"] = len(m["text"])
        m["ts"] = m["ts"].isoformat()
    write_jsonl(os.path.join(args.work, "corpus.jsonl"), kept)

    speech = []
    for d in dictations:
        words = len(tokens(d.get("spoken") or ""))
        if words >= 8:
            speech.append(dict(id=f"d{len(speech):05d}", ts=d["ts"].isoformat(),
                               local=d["ts"].astimezone().strftime("%Y-%m-%d %H:%M"), app=d["app"],
                               lang=d.get("lang"), words=words, spoken=d["spoken"], pasted=d.get("pasted") or ""))
    write_jsonl(os.path.join(args.work, "speech.jsonl"), speech)

    rng = random.Random(7)
    sample = rng.sample(kept, min(60, len(kept))) + sorted(kept, key=lambda m: -m["chars"])[:20]
    with open(os.path.join(args.work, "sample.txt"), "w") as handle:
        for m in sample:
            handle.write(f"### {m['id']} [{m['source']}; {m['input']}; {m['chars']} chars]\n{m['text'][:600]}\n\n")

    count = lambda field: dict(collections.Counter(m.get(field) for m in kept))
    print("read per source:", dict(raw))
    print("dropped as written by an agent:", dropped_agent, "| dropped as repeats:", len(messages) - dropped_agent - len(kept))
    print("kept:", len(kept), "messages,", sum(m["words"] for m in kept), "words | per source:", count("source"))
    print("input:", count("input"))
    print("by month:", sorted(collections.Counter(m["local"][:7] for m in kept).items()))
    print("dictations into agent apps:", len(dictations), "| matched to a message:", len(used),
          "| raw speech kept:", len(speech), "dictations,", sum(s["words"] for s in speech), "words")
    if other_apps:
        print("dictations into other apps (not read):", other_apps.most_common(8))


if __name__ == "__main__":
    main()

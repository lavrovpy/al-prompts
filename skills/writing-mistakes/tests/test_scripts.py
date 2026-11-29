"""Run: python3 -m unittest discover -s skills/writing-mistakes/tests"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(SKILL, "scripts")


def run(script, *args):
    done = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], capture_output=True, text=True)
    return done.returncode, done.stdout + done.stderr


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def read_jsonl(path):
    with open(path) as fh:
        return [json.loads(line) for line in fh]


def read(path):
    with open(path) as fh:
        return fh.read()


def load(path):
    return json.loads(read(path))


TYPED = "I want you to fix a bug in login page because users is not able to sign in since yesterday."
DICTATED = "Please take look at failing test and tell me what the root cause is today."
SPOKEN = "please take look at failing test and tell me what is the root cause today"


def claude_user(ts, text, **extra):
    return dict(type="user", timestamp=ts, sessionId="s1", cwd="/home/u/proj", message=dict(content=text), **extra)


def build_home(home):
    write_jsonl(f"{home}/.claude/projects/-home-u-proj/s1.jsonl", [
        claude_user("2026-10-01T10:00:00Z", f"<system-reminder>be nice</system-reminder>{TYPED}"),
        claude_user("2026-10-01T10:01:00Z", [dict(type="tool_result", tool_use_id="t1", content="ok")]),
        claude_user("2026-10-01T10:02:00Z", "<command-name>/compact</command-name>"),
        claude_user("2026-10-01T10:03:00Z", "This session is being continued from a previous conversation."),
        claude_user("2026-10-01T10:04:00Z", "You are a subagent. Review the diff and report findings.", isSidechain=True),
        claude_user("2026-10-01T10:05:00Z", DICTATED),
        claude_user("2026-10-01T10:06:00Z", "Brief from another agent: audit the repository and report back."),
        claude_user("2026-09-01T09:00:00Z", "This old message is from before the window and must be left out."),
    ])
    # The same typed message replayed in a Codex session two days later is one message.
    write_jsonl(f"{home}/.codex/sessions/2026/10/03/rollout-1.jsonl", [
        dict(timestamp="2026-10-03T08:00:00Z", type="session_meta", payload=dict(cwd="/home/u/proj")),
        dict(timestamp="2026-10-03T08:00:01Z", type="response_item",
             payload=dict(type="message", role="user", content=[dict(type="input_text", text=TYPED)])),
        dict(timestamp="2026-10-03T08:00:02Z", type="response_item",
             payload=dict(type="message", role="user", content=[dict(type="input_text", text="yes")])),
    ])
    folder = f"{home}/Library/Application Support/Wispr Flow"
    os.makedirs(folder)
    db = sqlite3.connect(f"{folder}/flow.sqlite")
    db.execute("create table History (timestamp, app, asrText, formattedText, editedText, detectedLanguage, numWords)")
    db.executemany("insert into History values (?,?,?,?,?,?,?)", [
        ("2026-10-01 09:59:00.000 +00:00", "com.apple.Terminal", "an earlier dictation that marks the start of the history ok",
         "An earlier dictation that marks the start of the history, ok.", None, "en", 11),
        ("2026-10-01 10:04:30.000 +00:00", "com.apple.Terminal", SPOKEN, DICTATED, None, "en", 17),
        ("2026-10-01 10:04:40.000 +00:00", "com.tinyspeck.slackmacgap", "a private note to a friend that is not for agents at all",
         "A private note to a friend.", None, "en", 12),
    ])
    db.commit()
    db.close()


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home, self.work = os.path.join(self.tmp.name, "home"), os.path.join(self.tmp.name, "work")
        build_home(self.home)
        with open(os.path.join(self.tmp.name, "filters.json"), "w") as fh:
            json.dump(dict(skip_prefixes=["Brief from another agent:"]), fh)
        self.corpus_args = ["--work", self.work, "--home", self.home, "--since", "2026-09-15",
                            "--filters", os.path.join(self.tmp.name, "filters.json")]

    def tearDown(self):
        self.tmp.cleanup()

    def test_pipeline(self):
        code, out = run("corpus.py", *self.corpus_args)
        self.assertEqual(code, 0, out)
        corpus = read_jsonl(f"{self.work}/corpus.jsonl")
        self.assertEqual([m["text"] for m in corpus], [TYPED, DICTATED, "yes"])
        typed, dictated = corpus[0], corpus[1]
        self.assertEqual((typed["input"], typed["also_in"], dictated["input"]), ("typed", ["codex"], "dictated"))
        speech = read_jsonl(f"{self.work}/speech.jsonl")
        self.assertEqual([d["spoken"] for d in speech][-1], SPOKEN)
        self.assertNotIn("private note", json.dumps(speech))
        self.assertIn("com.tinyspeck.slackmacgap", out)

        code, out = run("chunks.py", "--work", self.work)
        self.assertEqual(code, 0, out)
        chunk = read(f"{self.work}/chunks/w_000.txt")
        self.assertIn(f"### {typed['id']} [desktop; typed]", chunk)
        self.assertNotIn(DICTATED, chunk)
        said = speech[-1]["id"]

        # One result arrives through a workflow journal, the other as a file.
        write_jsonl(f"{self.work}/journal.jsonl", [
            dict(type="started", key="k1", label="w_000"),
            dict(type="result", key="k1", result=dict(skip=[], other_language=[], misheard=[], errors=[
                dict(id=typed["id"], quote="fix a bug in login page", fix="fix a bug in the login page", cat="article", rule="'the' before a known thing"),
                dict(id=typed["id"], quote="because users is not able", fix="because users are not able", cat="agreement", rule="plural subject takes 'are'"),
                dict(id=typed["id"], quote="this text is not in the message", fix="x y z w", cat="article", rule="invented"),
                dict(id=typed["id"], quote="users is not able", fix="Users is not able.", cat="agreement", rule="no change"),
                dict(id="m99999", quote="fix a bug", fix="fix the bug", cat="article", rule="unknown id"),
            ], typos=[dict(id=typed["id"], wrong="yesterday", right="yesterdya", kind="slip"),
                      dict(id=typed["id"], wrong="absent", right="present", kind="slip")])),
        ])
        os.makedirs(f"{self.work}/results")
        with open(f"{self.work}/results/s_000.json", "w") as fh:
            json.dump(dict(errors=[
                dict(id=said, quote="take look at failing test", fix="take a look at the failing test", cat="article", rule="'a' in 'take a look'"),
                dict(id=said, quote="tell me what is the root cause", fix="tell me what the root cause is", cat="question_form", rule="statement order in an embedded question"),
            ], misheard=[]), fh)

        code, out = run("harvest.py", "--work", self.work, "--journal", f"{self.work}/journal.jsonl", "--min-bucket", "2")
        self.assertEqual(code, 0, out)
        ann = load(f"{self.work}/annotations.json")
        self.assertEqual(ann["mistakes"], 4)
        self.assertEqual(ann["rejected"], {"quote is not in the message": 1, "fix changes only case or punctuation": 1,
                                           "unknown message id": 1})
        self.assertEqual(ann["typos"], 1)
        self.assertEqual(ann["chunks_missing"], [])
        # The dictation app fixed the word order but pasted the missing article as said.
        self.assertEqual(ann["spoken_fate"], {"pasted as said": 1, "corrected by the dictation app": 1})
        buckets = load(f"{self.work}/buckets/index.json")
        self.assertEqual(buckets[0], dict(slug="articles", title="Articles: a, an, the", lines=2, typed=1, spoken=1))
        # Agreement and questions have one mistake each: under --min-bucket they fold into the last bucket.
        self.assertEqual([(b["slug"], b["lines"]) for b in buckets[1:]], [("other", 2)])
        self.assertIn(f"0001 {said} spoken | take look at failing test => take a look at the failing test", read(f"{self.work}/buckets/articles.txt"))

        code, out = run("corpus.py", *self.corpus_args)
        self.assertNotEqual(code, 0)
        self.assertIn("renumbers", out)
        # A rebuilt corpus makes the earlier journal stale.
        code, out = run("corpus.py", *self.corpus_args, "--force")
        self.assertEqual(code, 0, out)
        code, out = run("harvest.py", "--work", self.work, "--journal", f"{self.work}/journal.jsonl")
        self.assertNotEqual(code, 0)
        self.assertIn("Annotate again", out)
        os.utime(f"{self.work}/journal.jsonl")

        page = dict(title="Articles: a, an, the", one_line="You drop articles.", why_it_matters="It costs polish.",
                    why_it_happens="Your first language has none.", subpatterns=[dict(
                        key="missing-the", name="No 'the' before a known thing", problem="The noun is known.", rule="Use 'the'.",
                        self_check="Does the reader know which one?", examples=[dict(id=typed["id"], wrong="in login page", right="in the login page")])],
                    exercises_fix=[dict(sentence="fix a bug in login page", answer="fix a bug in the login page")],
                    exercises_gap=[dict(sentence="Open ___ pull request <now>.", answer="the", why="known thing")],
                    exercises_translate=[dict(native="Відкрий сторінку входу.", answer="Open the login page.")],
                    resources=[dict(title="Articles", url="https://example.org/articles", what="rules"), dict(title="bad", url="none", what="x")])
        write_jsonl(f"{self.work}/pages.jsonl", [
            dict(type="started", key="a", label="define:articles"),
            dict(type="result", key="a", result=dict(subpatterns=[dict(key="missing-the", name="n", definition="d", example="e")])),
            dict(type="started", key="b", label="count:articles:1"),
            dict(type="result", key="b", result=dict(rows=[dict(n=1, sub="missing-the"), dict(n=2, sub="not-a-mistake"), dict(n=2, sub="missing-the")])),
            dict(type="started", key="c", label="write:articles"),
            dict(type="result", key="c", result=dict(page, one_line="Draft.")),
            dict(type="started", key="d", label="check:articles"),
            dict(type="result", key="d", result=page),
            dict(type="started", key="e", label="plan"),
            dict(type="result", key="e", result=dict(headline="Articles first.", typed_vs_spoken="Speech carries more.",
                 priority=[dict(slug="articles", rank=1, why="one rule")], quick_wins=[dict(habit="the", wrong="in login page", right="in the login page", count=1, slug="articles")],
                 routine=["Reread before sending."], weeks=[dict(week=1, focus="Articles", do_this="Page 01.")], corrections=[])),
        ])
        code, out = run("render.py", "--work", self.work, "--journal", f"{self.work}/pages.jsonl")
        self.assertEqual(code, 0, out)
        saved = load(f"{self.work}/pages/articles.json")
        self.assertEqual(saved["counts"], {"missing-the": 1, "not-a-mistake": 1, "misc": 0})
        text = read(f"{self.work}/study/01-articles.md")
        self.assertIn("You drop articles. 1 mistakes in this bucket: 1 in typed messages, 1 in raw dictation.", text)
        self.assertIn("| in login page | in the login page |", text)
        self.assertIn("<summary>Answers</summary>", text)
        self.assertIn("&lt;now>", text)
        self.assertNotIn("(none)", text)
        index = read(f"{self.work}/study/00-index.md")
        self.assertIn("[Articles: a, an, the](01-articles.md)", index)
        self.assertIn("Articles first.", index)

        # A correction made by hand in pages/ survives a second render; the Notion format uses toggles.
        saved["page"]["one_line"] = "Edited by hand."
        with open(f"{self.work}/pages/articles.json", "w") as fh:
            json.dump(saved, fh)
        code, out = run("render.py", "--work", self.work, "--journal", f"{self.work}/pages.jsonl", "--format", "notion")
        self.assertEqual(code, 0, out)
        text = read(f"{self.work}/study/01-articles.md")
        self.assertIn("Edited by hand.", text)
        self.assertIn('<toggle heading="h4">', text)
        self.assertIn("\\<now>", text)


if __name__ == "__main__":
    unittest.main()

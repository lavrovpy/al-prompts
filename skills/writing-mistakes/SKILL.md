---
name: writing-mistakes
description: Catalogue the language mistakes in your own messages to coding agents, read from local session history. Every mistake is checked against the message it came from and sorted into buckets, each with a study page of rules, your own sentences and exercises.
disable-model-invocation: true
argument-hint: "[window, e.g. '90 days' or 'all'; the language to audit when it is not English]"
---

# Writing mistakes

An **audit** of the language mistakes one person makes in the messages they write and dictate to coding agents, read from their own session history. It runs as **scope**, **corpus** (the person's own prose and nothing else), **annotate** (a cheap model marks every mistake), **harvest** (a mistake survives only when its quote is found in the message it cites, then joins a **bucket**), **pages** (a study page per bucket and a plan above them) and **report**.

`<skill>` below is this file's folder. Work in `~/.cache/writing-mistakes/<today>/` (the **work directory**, `<work>`; create it first). The defaults are English and the last 90 days; an argument changes either.

## Guardrails

- **History is read-only.** Session files and databases are the person's chat history: the scripts open them read-only, and nothing under a harness's directories is written, moved or deleted.
- **The person's words stay on the machine.** The work directory holds their messages and dictations in plain text. It stays out of git and out of synced folders, and study pages go only to the place the person names in phase 1.
- **Only the person's own prose is judged.** Text from a harness, a hook or another agent, and pasted logs, code and documents, are set aside before annotation. Dictations are read only when they were made into an app where the person talks to an agent.
- **Precision before coverage.** The person learns from every line, so a wrong correction teaches something false. A mistake is a definite error whose quote stands word for word in the message; chat shorthand, deliberate fragments and wording that is merely a style preference stay out.

## Phase 1: Scope

Settle these before the long part starts, in one round of questions, taking whatever the person's instructions or memory already state:

- the **language** audited and the person's **first language**. The pages explain each bucket by the contrast with the first language, and the translation exercises start from it;
- the **window**;
- where the study pages go: Markdown files in the work directory, or a place the person names (a Notion page, a docs folder).

Write `person`, one or two sentences every subagent receives: what the person does and whom they write to, without their name.

English uses `<skill>/references/categories.en.json`. For another language, write `<work>/categories.json` in the same shape: 12 to 20 categories a learner of that language gets wrong, each with the rule family it `means`, the `bucket` it is studied under and that bucket's `title`. The last entry is the catch-all.

Done when the language, the first language, the window and the destination are known and a categories file exists for the language.

## Phase 2: Corpus

1. `python3 <skill>/scripts/corpus.py --work <work> --list` counts the user messages each built-in source holds. Bring in a harness it misses through [SOURCES.md § Another harness](references/SOURCES.md#another-harness).
2. Build: `python3 <skill>/scripts/corpus.py --work <work> --since <first day of the window>`. It strips harness wrappers, drops what agents wrote, counts a message replayed by a resumed session once, and marks each message `typed`, `dictated` or `mixed` from the dictation app's history ([SOURCES.md § Dictation](references/SOURCES.md#dictation)).
3. Read `<work>/sample.txt`: 60 random and the 20 longest kept messages. For each one the person did not write, add its opening words or its wrapper to `<work>/filters.json` ([SOURCES.md § Filters](references/SOURCES.md#filters)) and rebuild with `--filters <work>/filters.json`.

Done when all three hold:

- a fresh `sample.txt` holds at most two messages the person did not write (the annotators set stragglers aside);
- every harness with history in the window is in the corpus, or has a line in `<work>/notes.md` saying why it cannot be read;
- the line *dictations into other apps* names no app where the person talks to an agent (add one with `--dictation-app <id>`).

## Phase 3: Annotate

1. Cut the corpus: `python3 <skill>/scripts/chunks.py --work <work> [--language <code>]`. It writes one file per annotator: `w_NNN.txt` for typed messages and `s_NNN.txt` for raw speech, the words the person said before the dictation app rewrote them.
2. Tell the person the size before spending: the words typed and dictated, and one cheap-model call per chunk. A run of 250,000 words took 99 annotator calls, then about 90 calls for 14 bucket pages.
3. **Pilot.** Annotate the first chunk of each stream:
   ```js
   Workflow({ scriptPath: '<skill>/scripts/workflow.js', args: {
     stage: 'annotate', work: '<work>', person, language: 'English', native: '<first language>',
     categories: [/* the categories file */], written: 14, spoken: 4,   // chunk counts, printed by chunks.py
     limit: 1 } })
   ```
   Harvest it (phase 4), then check 30 kept mistakes from `annotations.json` against their messages. Done when at least 27 are real mistakes with a correct fix. Below that, find what the false ones share and remove the cause: a filter in phase 2 for machine text taken as the person's, a sharper `means` in the categories file, or one sentence for the annotators in `args.notes`. Then pilot again. A corpus rebuild renumbers the messages, so rebuild the chunks after it; harvest refuses a journal older than the corpus.
4. **Full run.** The same call without `limit`. `models: { cheap, writer, planner }` in `args` changes the tiers (defaults: `haiku`, `opus`, the session model).

Without a Workflow tool, start one subagent per chunk on the cheapest model with the prompt and result shape that `annotate()` in `workflow.js` builds, each saving its result as `<work>/results/<chunk>.json` (`w_000.json` for `w_000.txt`).

Done when phase 4 prints every chunk as annotated. Run the missing ones again with the same call and `resumeFromRunId`.

## Phase 4: Harvest

`python3 <skill>/scripts/harvest.py --work <work> --journal <transcript dir>/journal.jsonl`, with one `--journal` per workflow run; the Workflow tool prints each run's transcript directory.

It rejects a mistake whose quote is missing from the cited message, whose message id is unknown, or whose fix changes only case or punctuation. It then writes `annotations.json` (rates per 1,000 words by category, typed against spoken, and by month; for spoken mistakes, whether the dictation app pasted them as said, corrected them or reworded them), one `buckets/<slug>.txt` per bucket, `typos.tsv` and `misheard.tsv`. A bucket under 30 mistakes joins the catch-all (`--min-bucket`).

Done when every chunk is annotated and the rejected quotes are under 5% of the kept mistakes. Above that the annotators are paraphrasing: tell them through `args.notes` to copy each quote character for character, and annotate again.

## Phase 5: Pages

1. Run the pages stage with the `buckets` and `words` that harvest printed as *workflow args*:
   ```js
   Workflow({ scriptPath: '<skill>/scripts/workflow.js', args: {
     stage: 'pages', work: '<work>', person, language: 'English', native: '<first language>', buckets, words } })
   ```
   For each bucket a writer names its **sub-patterns** (one learnable rule each), a cheap model assigns every mistake to one, the writer builds the page, and a second writer proofreads it with fresh eyes. The planner then ranks the buckets for study and lists what it found wrong in the pages.
2. Render: `python3 <skill>/scripts/render.py --work <work> --journal <transcript dir>/journal.jsonl`. It saves each page as `pages/<slug>.json` and writes `study/00-index.md` and `study/NN-<slug>.md` in study order.
3. Apply each line of `corrections` in `pages/plan.json` to its `pages/<slug>.json`, or note why it is wrong, and render again without `--force`: pages already saved keep your edits.
4. Read every rule and every *why it happens* yourself. You are the last reader before the person.
5. Publish where phase 1 said. `--format notion` renders Notion-flavoured Markdown (a callout, toggles for the answers); `study/pages.json` lists the titles in order, the index page first as the parent. After publishing, open two pages and confirm that the tables and the answer toggles render.

Without a Workflow tool, run the same four roles per bucket and the planner as subagents, with the prompts and result shapes in `workflow.js`, each saving `<work>/results/<label>.json` with `:` written as `__` (`define__articles.json`, `count__articles__1.json`, `write__articles.json`, `check__articles.json`, `plan.json`).

Done when every bucket in `buckets/index.json` has a page in `study/`, the index has a study order, and every correction is applied or rejected with its reason.

## Phase 6: Report

Tell the person, findings first:

- mistakes per 1,000 words, typed against spoken, with the totals behind them;
- the three largest buckets with their share of all mistakes, and the three habits from the plan that remove the most;
- how the typed rate moved by month, when three or more months have data;
- how many spoken mistakes still reach the reader after the dictation app, when speech was read;
- where the pages are;
- the limits: harnesses in `notes.md` that were not read, how many messages the annotators set aside, and the share of mistakes the page stage judged *not a mistake*, which is the annotators' error rate.

Close with when to run again: after the plan's four weeks, over a window of the same length, comparing the rate per 1,000 words bucket by bucket.

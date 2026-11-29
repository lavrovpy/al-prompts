A personal library of [Agent Skills](https://agentskills.io/specification) for software engineering, writing, interview prep, translation, language learning, and visual design.

Each tool under `skills/` is packaged as an [Agent Skill](https://agentskills.io/specification) containing a `SKILL.md` instruction file, installable directly into modern agent environments and AI coding tools. `prompts/` holds plain prompts to paste as they are: into tools that are not coding agents (voice-mode chat, image models), or into a coding agent for a quick result without installing a skill. `workflows/` holds Claude Code workflows (multi-agent scripts) that a skill starts by name; the plugin registers them for you.

## Installing Skills

### 1) Manual install (clone + copy)

Clone the repository, then copy one or more skill folders from `skills/` to the local skills directory used by your tool.

```bash
git clone https://github.com/lavrovpy/al-prompts.git
cp -R al-prompts/skills/<skill-name> <your-tool-skills-directory>/
```

A skill that starts a workflow (`qa-sweep-kit`) also needs that workflow copied, because Claude Code starts named workflows only from a `.claude/workflows/` folder (user or project) or a plugin:

```bash
cp al-prompts/workflows/qa-sweep.js ~/.claude/workflows/
```

### 2) Claude Code plugin

Add the marketplace and install the plugin:

```
/plugin marketplace add lavrovpy/al-prompts
/plugin install alavreniuk-skills@alavreniuk-skills
```

After installation, skills are available as slash commands namespaced by the plugin (e.g. `/alavreniuk-skills:study-questions`; the bare `/study-questions` also works when no other command uses that name).

Third-party marketplaces don't auto-update by default. To update, run `/plugin`, open the **Marketplaces** tab, select `alavreniuk-skills`, and choose **Update marketplace** (or **Enable auto-update** to keep it current). From a shell:

```bash
claude plugin marketplace update alavreniuk-skills
claude plugin update alavreniuk-skills@alavreniuk-skills
```

### 3) Codex

Use Codex's `skill-installer` to install skills from this repository (GitHub repo/path installs are supported):

```bash
~/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py --repo lavrovpy/al-prompts --path skills/<skill-name>
```

Or use a GitHub URL:

```bash
~/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py --url https://github.com/lavrovpy/al-prompts/tree/main/skills/<skill-name>
```

After installing a skill in Codex, restart Codex to pick up new skills.

Some skills use Claude Code-only frontmatter (`disable-model-invocation`, `argument-hint`, `arguments`, `user-invocable`). Codex ignores these fields; uploading such a skill to claude.ai fails until they are removed, since only `name`, `description`, `license`, `compatibility`, `metadata`, and `allowed-tools` are portable.

---

## Skills Catalog

### Software Engineering & Agent Workflows

- `skills/address-review-comments`: Work through the review comments on open pull or merge requests, from a person or a review bot. Checks each comment against the code (is it true, did this PR introduce it, who reaches it), fixes the ones worth fixing with a test first, and declines the rest with the reason on the thread: a false claim, a rule the project does not have, a change that predates the PR, a case no caller reaches. Declined threads stay open so you can overrule them. Right after `ship` pushes, it can wait for the repo's review bot, if past PRs show one, and address its review: one round, never a loop. Works on GitHub and GitLab.
  - Example: Ask it to address the comments on your open PRs; get the fixes pushed, a reply on every thread, and a report with the declined comments grouped by reason.
- `skills/agent-tool-call-latency`: Measure every agent tool call on the machine from local session history and find where the time goes: slow commands, harness overhead (approval checks, automatic reviewers, slow releases), foreground waits hitting the tool's timeout, and locks that serialise parallel agents. Time agents spent waiting on you (approval prompts, questions) is reported on its own line, apart from waste. Ships adapters for Claude Code, Codex, T3 Code, Cursor and Antigravity; for any other harness the agent writes an adapter to a shared record format, or captures calls live through hooks.
  - Example: Run `/agent-tool-call-latency` (or `/agent-tool-call-latency 14 days`); get fixes ranked by hours recovered per month, each with confirmed evidence, then approve the ones to apply.
- `skills/qa-sweep-kit`: Turn a running web app into verified, evidenced Jira tickets with a team of browser agents. One explorer per area of the app (search, upload, security, accessibility, mobile and so on) drives it through `agent-browser` and records screenshots and video; a fresh verifier re-reproduces each finding and tries to refute it; triage merges duplicates and drops what the tracker already has. Scripts file the survivors with inline screenshots and MP4s, link related tickets, and total the spend. The first run turned 211 findings into 141 tickets for about $271. Claude Code only: the sweep itself is the `qa-sweep` workflow in `workflows/qa-sweep.js`, which the plugin registers as `alavreniuk-skills:qa-sweep` (manual installs: see above). Needs `agent-browser`, Node 18+, ffmpeg and jq. The bundled sign-in helper is for Clerk; for another auth provider the agent writes one with the same arguments.
  - Example: Run `/qa-sweep-kit` for the app on `localhost:3000` and Jira project `APP`; it clones the database, creates test users and area charters, runs the sweep, then files one ticket and checks how it renders before filing the rest.
- `skills/remove-merged-worktrees`: Remove the git worktrees whose branch is merged, with no local changes and no process running inside, and delete their local branches. A branch counts as merged when its commits are on the default branch, which works on any git host, or when GitHub (`gh`) or GitLab (`glab`) shows a merged PR whose head matches the branch, which catches squash merges. A worktree created moments ago from the default branch stays, because its branch has no commits of its own yet. Never uses `--force`, and moves any leftover folder to the trash. Suits a daily scheduled run.
  - Example: Run `/remove-merged-worktrees ~/code`; get the removed worktrees with their PR links, and the merged ones left in place because of local changes or a running dev server.
- `skills/review-branch`: Review the current branch against its base with two independent reviewers, Claude Code (Opus 5.5) and Codex (GPT-6.1 Sol), both read-only and at high reasoning effort, while every runnable test suite runs beside them. Ranks the merged findings and test failures P0–P3, fixes P0–P2 where the fix is local and unambiguous, and reruns the suites to revert any fix that broke a test. Needs the `claude` and `codex` CLIs and a `code-review` skill for Claude Code.
  - Example: Run `/review-branch` (or `/review-branch origin/release`); get findings by priority, each fixed or left with a one-line reason, plus pass and fail counts per suite before and after the fixes.
- `skills/whiteboard`: Explain code, architecture or a planned change on an Excalidraw+ board: one frame per question, flow diagrams with labelled arrows, and code panels that quote the real repo. You edit the board in the browser and leave `@claude` notes on it; a background watcher picks them up and the agent answers each one with a sticky note next to it. Syncs merge three ways, so the agent's redraws never overwrite your edits. Needs Node, Python 3 and an Excalidraw+ personal API key.
  - Example: Give it a board link and ask how a request moves through your service; get a frame whose title is the answer, then write `@claude why is this cached?` on the board and get a reply beside your note.

### Writing & Editing

- `skills/ai-setup-audit`: Audit every AI coding tool on the machine (Claude Code, Codex, Cursor, agent CLIs, IDE MCP configs): usage evidence, plaintext secrets, blanket permissions, broken skill chains, duplicated or drifted skills, context cost, stale versions, and leftovers.
  - Example: Run `/ai-setup-audit` (or `/ai-setup-audit security only`); get a ranked DELETE / UPDATE / CHANGE / KEEP list with evidence, then approve fixes.
- `skills/boil-the-ocean`: Hunt for performance wins at every layer, from algorithms to hardware to the requirement itself, extreme measures included. Measures a baseline, profiles, then returns three proposals differing in kind, each with expected gain, cost, and a first step.
  - Example: Run `/boil-the-ocean the search endpoint`; get three ranked proposals, the last one radical, plus a one-line list of other levers found.
- `skills/codebase-study-plan`: Senior architect-led codebase audit and tailored study roadmap to get productive in a specific repository and stack.
  - Example: Point it at your repo; get an evidence-based audit with code anchors and a week-by-week learning plan tied to real examples in the codebase.
- `skills/intent-rich-pr`: Write and open a GitHub PR or GitLab MR whose description a reviewer can act on: the problem it solves first, then the 1–3 places a human must still read, plus before/after screenshots whenever something visible changed. Refuses to open the PR when no purpose is given or inferable.
  - Example: Ask it to open a PR for your branch; get a cause-named title, a two-to-five-sentence Summary, a Review focus with paths and the decision waiting at each, and a draft PR listing the screenshots still owed.
- `skills/ship`: Commit, push with lease, and open the PR/MR in one step, without confirmation prompts. Prefers [stacked PRs](https://docs.github.com/en/pull-requests/get-started/about-stacked-prs) when the work splits into reviewable steps, using `gh stack` on GitHub and `glab stack` on GitLab, writes each body with `intent-rich-pr`, and stages only the files the task changed. When past PRs show a review bot, hands the PR to `address-review-comments` for one round of fixes.
  - Example: Run `/ship` at the end of a refactor-plus-feature session; get two stacked PRs and one line per PR with sha, branch and URL.
- `skills/self-reflection`: Retro over a repo's last coding-agent sessions (Claude Code and Codex, worktrees included). Finds detours, where an agent took too long to reach a file, command, or convention; stale docs it trusted; and code that misleads agents (sprawling files, look-alike module names, dead code). Proposes targeted navigational fixes and refactors.
  - Example: Run `/self-reflection` in a repo; get candidates ranked by how many tool calls each would have saved.
- `skills/deepen`: Rewrite a task as a deeper version of itself, not a bigger one. Names the professional whose job this is and what they would do that you didn't ask for, traces each input upstream to its rawest source and checks whether it is reachable, picks methods and tools that change the work rather than its vocabulary, and names an outside judge with a concrete pass condition. Adapted from Felix Rieseberg's [How to be more ambitious](https://felixrieseberg.com/how-to-be-more-ambitious-a-tutorial-for-humans-with-models/).
  - Example: Run `/deepen find out why customers churn`; get a self-contained prompt that works from raw event logs, fits a survival model, and is judged by prediction on held-out customers, plus the access it needs from you.
- `skills/editor`: Senior English editor and writing coach for polishing professional text (emails, Slack messages, documents) for clarity, tone, and grammar. Keeps a log of your recurring mistakes in `~/writing-log.md` and flags repeat offenders.
  - Example: Provide draft text; receive an edited version, a change rationale, the patterns you keep repeating, and an overall rating. Ask "how am I doing?" for a progress summary.
- `skills/writing-mistakes`: Catalogue the language mistakes in your own messages to coding agents, read from local session history (Claude Code, Codex, Cursor, T3 Code, Antigravity CLI; other harnesses through a small adapter file). A cheap model marks every mistake, and a mistake is kept only when its quote stands word for word in the message it cites. The mistakes are sorted into buckets (articles, prepositions, verb forms and so on), each with a study page: the rule per sub-pattern, your own sentences corrected, why your first language produces the mistake, and three sets of exercises. With a Wispr Flow history it separates what you typed from what you dictated, and reads the raw speech too. English by default; another language needs a categories file. In Claude Code the fan-out runs as the workflow bundled in the skill folder; other harnesses run the same stages with subagents. For a first result in about ten minutes without installing anything, paste `prompts/my-writing-mistakes.md`.
  - Example: Run `/writing-mistakes` (or `/writing-mistakes 30 days`); get mistakes per 1,000 words typed and spoken, a study order, the ten habits that remove the most mistakes, and a page per bucket as Markdown or in Notion.

### Interview Preparation

- `skills/interview-coach`: FAANG-style interview coach for constructive feedback and scoring on technical interview answers.
  - Example: Provide an interview question and your answer; get an evaluation, score, strengths, and areas for improvement.
- `skills/interview-scorecard`: Technical recruiter assistant that turns raw shorthand interview notes into a structured internal scorecard with a clear hiring recommendation.
  - Example: Paste rough interview notes; get an objective breakdown of strengths, gaps, seniority calibration, and pass/fail decision.

### Translation & Language Learning

- `skills/foreign-language-a2-tutor`: Patient conversational language tutor for A2–B1 learners in any target language, with gentle inline corrections, vocabulary building, and an end-of-session summary. For Polish it also watches for Ukrainian-to-Polish false friends and preposition traps.
  - Example: Chat in your target language; receive natural conversational replies with inline corrections and new vocabulary.
- `skills/translator-en-ukr`: English ↔ Ukrainian translator with nuance notes, tone detection, and context awareness.
  - Example: Provide text in English or Ukrainian; receive fluent translations with polysemy and tone notes.

### Visual & Presentation

- `skills/text-to-svg-for-slide`: Generate self-contained, portable SVG slides and diagrams that render reliably in Miro, Figma, Notion, Google Slides, and email clients without relying on external styles.

### Study & Verification

- `skills/notes-verification`: Academic verifier that audits study notes for factual accuracy and rewrites them into high-density, easily memorizable study materials.
  - Example: Paste study notes; receive a factual verification report and a restructured, high-signal version.
- `skills/study-questions`: Generate closed-book study questions from course material and record an answer key in a `study-log.md` next to the material. Serves questions due for review before new ones. Also has an interview mode: FAANG-style questions from any technical material, no log.
  - Example: Point it at a course module; get 5–7 questions (how, why, compare, apply, find the error) plus a line listing concepts not covered this round.
- `skills/study-coach`: Grade answers to study questions against course material, quote the source for each correction, and schedule the next review in `study-log.md` (1, 3, 7, 21 days).
  - Example: Give it a question ID and your answer; get a score, hints on the first attempt, and the full answer with source quote after the second.

### Prompts (not skills)

- `prompts/duolingo-at-home.md`: "Video call with Lily", a sarcastic teenage character for CEFR A2 conversation practice. Written for voice-mode chat apps; paste it as a system prompt.
- `prompts/language-learning-infographic.md`: Illustrated vocabulary poster generator in textbook style. Written for image models; approve the copy deck, then generate a 16:9 poster.
- `prompts/my-writing-mistakes.md`: The short version of `skills/writing-mistakes`. Paste it into a coding agent on the machine that holds your session history (Claude Code, Codex, Cursor) and replace `[FIRST_LANGUAGE]`; it reads your 300 most recent messages and replies with your English mistakes by category, three of your own sentences corrected per category, and the three habits that remove the most.

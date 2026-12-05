A personal library of [Agent Skills](https://agentskills.io/specification) for software engineering, writing, interview prep, language learning, and visual design.

`skills/` holds the skills (one `SKILL.md` each), `workflows/` the Claude Code multi-agent scripts some skills start, and `prompts/` plain prompts for coding agents, chat apps, and image models.

## Install

**Claude Code plugin** (registers the workflows too):

```
/plugin marketplace add lavrovpy/al-prompts
/plugin install alavreniuk-skills@alavreniuk-skills
```

Skills appear as `/alavreniuk-skills:<skill>` (or bare `/<skill>`). Third-party marketplaces don't auto-update; update with `claude plugin marketplace update alavreniuk-skills`, or enable auto-update under `/plugin` → **Marketplaces**.

**Manual:** copy `skills/<skill-name>` into your tool's skills directory. For `qa-sweep-kit`, also copy `workflows/qa-sweep.js` to `~/.claude/workflows/`.

**Codex:**

```bash
~/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py --repo lavrovpy/al-prompts --path skills/<skill-name>
```

Then restart Codex. Some skills use Claude Code-only frontmatter (`disable-model-invocation`, `argument-hint`, `arguments`, `user-invocable`): Codex ignores it, claude.ai rejects it.

## Skills

### Code review & shipping

- [`address-review-comments`](skills/address-review-comments): Verify each PR/MR review comment against the code, fix the valid ones test-first, and decline the rest with a reason on the thread.
- [`intent-rich-pr`](skills/intent-rich-pr): Open a PR/MR whose description leads with the problem, the places a reviewer must read, and before/after screenshots.
- [`review-branch`](skills/review-branch): Review the branch with Claude Code and Codex in parallel while tests run, then fix P0–P2 findings. Needs both CLIs.
- [`ship`](skills/ship): Commit, push, and open the PR in one step, as stacked PRs when the work splits.
- [`remove-merged-worktrees`](skills/remove-merged-worktrees): Remove git worktrees whose branch is merged, clean, and idle, squash merges included.

### Agents & codebase

- [`agent-tool-call-latency`](skills/agent-tool-call-latency): Find where agent tool-call time goes across Claude Code, Codex, Cursor, T3 Code and Antigravity, and rank fixes by hours saved.
- [`ai-setup-audit`](skills/ai-setup-audit): Audit every AI coding tool on the machine for secrets, broad permissions, drifted skills, and leftovers.
- [`self-reflection`](skills/self-reflection): Retro over recent agent sessions in a repo: find detours, stale docs, and misleading code, and propose fixes.
- [`boil-the-ocean`](skills/boil-the-ocean): Profile a slow path and return three performance proposals of different kinds, the last one radical.
- [`deepen`](skills/deepen): Rewrite a task as a deeper version of itself, with raw inputs, sharper methods, and an outside judge.
- [`codebase-study-plan`](skills/codebase-study-plan): Audit a repo and build a week-by-week study plan anchored in its code.
- [`qa-sweep-kit`](skills/qa-sweep-kit): Explore a running web app with browser agents and file verified Jira tickets with screenshots and video. Claude Code only; needs `agent-browser`, Node 18+, ffmpeg, jq.
- [`record-feature-video`](skills/record-feature-video) records captioned browser demos in `agent-browser`, assembles scenes with ffmpeg, and checks for names on screen with OCR. Needs Tesseract and Python 3.
- [`whiteboard`](skills/whiteboard): Explain code on an Excalidraw+ board and answer `@claude` notes left on it. Needs an Excalidraw+ API key.

### Writing

- [`editor`](skills/editor): Edit emails, Slack messages and documents, and log your recurring mistakes in `~/writing-log.md`.
- [`writing-mistakes`](skills/writing-mistakes): Find recurring language mistakes in your coding-agent messages and build study pages with corrected examples and exercises.
- [`text-to-svg-for-slide`](skills/text-to-svg-for-slide): Generate self-contained SVG slides and diagrams for Miro, Figma, Notion, Google Slides, and email.

### Interviews

- [`interview-coach`](skills/interview-coach): Score technical interview answers FAANG-style, with strengths and gaps.
- [`interview-scorecard`](skills/interview-scorecard): Turn shorthand interview notes into a structured scorecard with a hiring recommendation.

### Languages & study

- [`foreign-language-a2-tutor`](skills/foreign-language-a2-tutor): A2–B1 conversation tutor with inline corrections; for Polish, watches Ukrainian false friends.
- [`translator-en-ukr`](skills/translator-en-ukr): English ↔ Ukrainian translation with tone and nuance notes.
- [`notes-verification`](skills/notes-verification): Fact-check study notes and rewrite them for memorization.
- [`study-questions`](skills/study-questions): Generate closed-book questions from course material, with spaced review in `study-log.md`.
- [`study-coach`](skills/study-coach): Grade answers against the source and schedule the next review.

### Prompts (not skills)

- [`duolingo-at-home.md`](prompts/duolingo-at-home.md): Sarcastic teenage character for A2 voice-mode conversation practice.
- [`language-learning-infographic.md`](prompts/language-learning-infographic.md): Textbook-style vocabulary poster for image models.
- [`my-writing-mistakes.md`](prompts/my-writing-mistakes.md): Audit your 300 most recent coding-agent messages for English mistakes and get corrected examples.

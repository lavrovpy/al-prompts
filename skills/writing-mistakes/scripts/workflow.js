export const meta = {
  name: 'writing-mistakes',
  description: 'Annotate a person\'s own messages for language mistakes (stage "annotate"), then write a study page per bucket of mistakes and a study plan (stage "pages")',
  phases: [
    { title: 'Annotate', detail: 'one annotator per chunk of typed messages or raw speech' },
    { title: 'Define', detail: 'name the sub-patterns of each bucket' },
    { title: 'Count', detail: 'assign every mistake to a sub-pattern' },
    { title: 'Write', detail: 'rule, examples and exercises per bucket' },
    { title: 'Check', detail: 'proofread each page with fresh eyes' },
    { title: 'Plan', detail: 'what to study first, and how' },
  ],
}

// args, both stages: { stage, work, person, language, native, models? }
//   stage "annotate": + categories (the categories file as an array), written, spoken (chunk counts),
//                     limit? (a pilot: the first N chunks of each stream), notes? (one more instruction for the annotators)
//   stage "pages":    + buckets (buckets/index.json), words ({ typed, spoken })
// Every agent's result is read back from this run's journal.jsonl by its label (harvest.py, render.py).
const A = args
const M = { cheap: 'haiku', writer: 'opus', planner: undefined, ...(A.models || {}) }
const LANG = A.language || 'English'
const NATIVE = A.native
const PERSON = `${A.person} The language being audited is ${LANG}; their first language is ${NATIVE}.`
const NOTES = A.notes ? `${A.notes}\n\n` : ''
const pad = n => String(n).padStart(3, '0')

// ------------------------------------------------------------------------------------------------ annotate
async function annotate() {
  const cats = A.categories
  const guide = `Categories (use exactly one of these values for "cat"):\n${cats.map(c => `- ${c.key}: ${c.means}`).join('\n')}`
  const ERR = { type: 'object', properties: {
    id: { type: 'string' },
    quote: { type: 'string', description: 'verbatim fragment from the message, 3-14 words, containing the mistake' },
    fix: { type: 'string', description: 'the same fragment corrected' },
    cat: { type: 'string', enum: cats.map(c => c.key) },
    rule: { type: 'string', description: 'the specific rule in 12 words or fewer' },
  }, required: ['id', 'quote', 'fix', 'cat', 'rule'] }
  const HEARD = { type: 'array', items: { type: 'object', properties: {
    id: { type: 'string' }, heard: { type: 'string' }, meant: { type: 'string' } }, required: ['id', 'heard', 'meant'] } }
  const W_SCHEMA = { type: 'object', properties: {
    skip: { type: 'array', items: { type: 'string' }, description: 'ids not written by the person in prose' },
    other_language: { type: 'array', items: { type: 'string' } },
    errors: { type: 'array', items: ERR },
    typos: { type: 'array', items: { type: 'object', properties: {
      id: { type: 'string' }, wrong: { type: 'string' }, right: { type: 'string' },
      kind: { type: 'string', enum: ['slip', 'spelling'] } }, required: ['id', 'wrong', 'right', 'kind'] } },
    misheard: HEARD,
  }, required: ['skip', 'other_language', 'errors', 'typos', 'misheard'] }
  const S_SCHEMA = { type: 'object', properties: { errors: { type: 'array', items: ERR }, misheard: HEARD }, required: ['errors', 'misheard'] }

  const typed = f => `You annotate chat messages that one person wrote to AI coding agents. ${PERSON} The goal is a personal list of their ${LANG} mistakes to study from, so precision matters: a wrong "mistake" teaches them something false.

Read the whole file ${A.work}/chunks/${f} with the Read tool. Each message starts with a header line "### <id> [device; input mode]" and runs until the next header.

Return these lists:

1. skip: ids of messages the person did not write in their own prose. That means text written by another AI agent or a program (a structured brief, a report, an auto-generated prompt), and messages that are only pasted material (logs, code, documents, links) or only a shell or slash command.

2. other_language: ids written mostly in a language other than ${LANG}.

3. errors: every definite ${LANG} mistake in the person's own prose in the remaining messages. When a message mixes the person's words with pasted logs, code or quoted text, look only at the person's words. For each mistake give: id; quote (copy the fragment character for character from the message, 3-14 words, enough to see the mistake); fix (that fragment corrected, changing only what is wrong); cat; rule (the specific rule in 12 words or fewer, naming the words involved).
${guide}
Do NOT report: missing capital letters, a missing full stop, chat abbreviations, deliberate short fragments ("yes, do it", "now the second one"), a dropped subject or auxiliary in a casual note or question ("looks good", "will check", "you sure?"), technical jargon, product names, code identifiers, or style you would merely phrase differently. Do not put misspelled words in this list.

4. typos: misspelled words in the person's own prose: id; wrong (the token exactly as it appears); right (the intended word); kind = "slip" when the fingers slipped (letters swapped, missing, doubled, a neighbouring key, a missing space) or "spelling" when the person seems not to know how the word is spelled.

5. misheard: only for messages that read like dictated speech: a word or phrase that looks like a speech-recognition error, a real word that sounds like the intended one but makes no sense here. Give id, heard, meant.

${NOTES}Go through every message in the file; do not stop early. A message with no mistakes contributes nothing.`

  const spoken = f => `You annotate raw speech-to-text transcripts: one person dictated these messages to AI coding agents. ${PERSON} The goal is a personal list of their spoken ${LANG} mistakes to study from, so precision matters: a wrong "mistake" teaches them something false.

Read the whole file ${A.work}/chunks/${f} with the Read tool. Each dictation starts with a header line "### <id>" and runs until the next header.

Return two lists:

1. errors: every definite grammar or vocabulary mistake the speaker made. For each give: id; quote (copy the fragment character for character from the transcript, 3-14 words); fix (that fragment corrected, changing only what is wrong); cat; rule (the specific rule in 12 words or fewer, naming the words involved).
${guide}
This is speech, so do NOT report: filler words, repetitions, false starts and self-corrections ("the the", "I want, I would like"), missing or odd punctuation and capitalization, casual spoken style, technical jargon and product names. Do not report a word that the speech recognizer probably got wrong; that goes in the second list.

2. misheard: words or phrases that look like a speech-recognition error: a real word that sounds like the intended one but makes no sense in context (often a product or technical name). Give id, heard, meant.

${NOTES}Go through every dictation in the file; do not stop early.`

  let jobs = []
  for (let i = 0; i < (A.written || 0); i++) jobs.push({ label: `w_${pad(i)}`, prompt: typed, schema: W_SCHEMA })
  for (let i = 0; i < (A.spoken || 0); i++) jobs.push({ label: `s_${pad(i)}`, prompt: spoken, schema: S_SCHEMA })
  // A pilot takes the first chunks of both streams.
  if (A.limit) jobs = jobs.filter(j => Number(j.label.slice(2)) < A.limit)

  const out = await parallel(jobs.map(j => () =>
    agent(j.prompt(`${j.label}.txt`), { label: j.label, phase: 'Annotate', model: M.cheap, schema: j.schema })
      .then(r => ({ label: j.label, mistakes: r && r.errors ? r.errors.length : -1 }))))
  const failed = jobs.map((j, i) => (out[i] && out[i].mistakes >= 0 ? null : j.label)).filter(Boolean)
  log(`${jobs.length - failed.length}/${jobs.length} chunks annotated`)
  return { chunks: jobs.length, failed, mistakes: out.filter(Boolean).reduce((n, r) => n + Math.max(r.mistakes, 0), 0) }
}

// --------------------------------------------------------------------------------------------------- pages
const SUBS_SCHEMA = { type: 'object', properties: {
  subpatterns: { type: 'array', items: { type: 'object', properties: {
    key: { type: 'string', description: 'short kebab-case id' },
    name: { type: 'string', description: 'plain name, 8 words or fewer' },
    definition: { type: 'string', description: 'what goes wrong, one sentence, so that another reader can assign examples to it' },
    example: { type: 'string', description: 'one wrong => right pair from the file' },
  }, required: ['key', 'name', 'definition', 'example'] } },
}, required: ['subpatterns'] }

const ASSIGN_SCHEMA = { type: 'object', properties: {
  rows: { type: 'array', items: { type: 'object', properties: { n: { type: 'integer' }, sub: { type: 'string' } }, required: ['n', 'sub'] } },
}, required: ['rows'] }

const EX = { type: 'object', properties: { id: { type: 'string' }, wrong: { type: 'string' }, right: { type: 'string' } }, required: ['id', 'wrong', 'right'] }
const PAGE_SCHEMA = { type: 'object', properties: {
  title: { type: 'string' },
  one_line: { type: 'string', description: 'what the person does, in one sentence addressed to them as "you"' },
  why_it_matters: { type: 'string', description: 'how it reads to a native reader or to an agent, 1-2 sentences' },
  why_it_happens: { type: 'string', description: 'the contrast with the first language, with one sentence in it and its word-for-word rendering' },
  subpatterns: { type: 'array', items: { type: 'object', properties: {
    key: { type: 'string' }, name: { type: 'string' },
    problem: { type: 'string', description: 'what goes wrong, one sentence' },
    rule: { type: 'string', description: 'the rule in plain words, 50 words or fewer' },
    self_check: { type: 'string', description: 'one question to ask before sending' },
    examples: { type: 'array', items: EX, description: '4-6 real mistakes, copied from the file' },
  }, required: ['key', 'name', 'problem', 'rule', 'self_check', 'examples'] } },
  exercises_fix: { type: 'array', items: { type: 'object', properties: {
    sentence: { type: 'string' }, answer: { type: 'string' } }, required: ['sentence', 'answer'] } },
  exercises_gap: { type: 'array', items: { type: 'object', properties: {
    sentence: { type: 'string' }, answer: { type: 'string' }, why: { type: 'string' } }, required: ['sentence', 'answer', 'why'] } },
  exercises_translate: { type: 'array', items: { type: 'object', properties: {
    native: { type: 'string' }, answer: { type: 'string' } }, required: ['native', 'answer'] } },
  resources: { type: 'array', items: { type: 'object', properties: {
    title: { type: 'string' }, url: { type: 'string' }, what: { type: 'string' } }, required: ['title', 'url', 'what'] } },
  changes: { type: 'array', items: { type: 'string' }, description: 'only from the proofreader: what was corrected' },
}, required: ['title', 'one_line', 'why_it_matters', 'why_it_happens', 'subpatterns', 'exercises_fix', 'exercises_gap', 'exercises_translate', 'resources'] }

const PLAN_SCHEMA = { type: 'object', properties: {
  headline: { type: 'string', description: '2-3 sentences: what the mistakes are, in order of weight, with numbers' },
  typed_vs_spoken: { type: 'string' },
  priority: { type: 'array', items: { type: 'object', properties: {
    slug: { type: 'string' }, rank: { type: 'integer' }, why: { type: 'string' } }, required: ['slug', 'rank', 'why'] } },
  quick_wins: { type: 'array', items: { type: 'object', properties: {
    habit: { type: 'string' }, wrong: { type: 'string' }, right: { type: 'string' }, count: { type: 'integer' }, slug: { type: 'string' } },
    required: ['habit', 'wrong', 'right', 'count', 'slug'] } },
  routine: { type: 'array', items: { type: 'string' }, description: 'a daily routine of at most 15 minutes, 3-5 steps' },
  weeks: { type: 'array', items: { type: 'object', properties: {
    week: { type: 'integer' }, focus: { type: 'string' }, do_this: { type: 'string' } }, required: ['week', 'focus', 'do_this'] } },
  corrections: { type: 'array', items: { type: 'string' }, description: 'errors found in the bucket pages, each as "slug: what is wrong -> what it should be"' },
}, required: ['headline', 'typed_vs_spoken', 'priority', 'quick_wins', 'routine', 'weeks', 'corrections'] }

const fileNote = b => `The file ${A.work}/buckets/${b.slug}.txt holds all ${b.lines} verified mistakes of this bucket ("${b.title}"), one per line: "<line number> <message id> <typed|spoken> | <what the person wrote or said> => <correction> | <rule>". "typed" lines come from messages they typed; "spoken" lines come from raw dictation transcripts. A smaller model found the mistakes, so some corrections are wrong or are only a style preference.`

async function bucket(b) {
  const defined = await agent(`${PERSON}

${fileNote(b)}

Read the whole file (use Read with offset and limit in steps of at most 500 lines until you have seen every line). Then define the sub-patterns of this bucket: the 3 to 8 distinct, recurring ways the person goes wrong here. A good sub-pattern is one rule they can learn and one check they can run before sending. Split by the rule that is broken, not by topic. Prefer fewer, larger sub-patterns; fold rare ones into the closest sub-pattern.

Return each sub-pattern with a short kebab-case key, a plain name, a one-sentence definition precise enough that another reader can assign each line to it, and one example line. Do not create a sub-pattern for false positives or for leftovers; those are handled separately.`, { label: `define:${b.slug}`, phase: 'Define', model: M.writer, schema: SUBS_SCHEMA })
  if (!defined || !defined.subpatterns || !defined.subpatterns.length) return null
  const subs = defined.subpatterns
  const keys = subs.map(s => s.key)

  const SIZE = 110
  const ranges = []
  for (let from = 1; from <= b.lines; from += SIZE) ranges.push([from, Math.min(b.lines, from + SIZE - 1)])
  const assigned = (await parallel(ranges.map(([from, to]) => () =>
    agent(`You sort ${LANG} mistakes into sub-patterns. The file ${A.work}/buckets/${b.slug}.txt has one mistake per line: "<line number> <message id> <typed|spoken> | <what the person wrote or said> => <correction> | <rule>". The person is not a native speaker of ${LANG}; a smaller model found these mistakes, and some are not real mistakes.

Read lines ${from} to ${to} of the file (Read with offset ${from} and limit ${to - from + 1}). For every one of those lines return its line number n and one key "sub":
${subs.map(s => `- ${s.key}: ${s.name}. ${s.definition}`).join('\n')}
- not-a-mistake: the original is acceptable ${LANG} (casual chat style, a deliberate fragment, a style preference, or the correction itself is wrong).
- misc: a real mistake that fits none of the keys above.

Return exactly one row per line from ${from} to ${to}.`, { label: `count:${b.slug}:${from}`, phase: 'Count', model: M.cheap, schema: ASSIGN_SCHEMA })))).filter(Boolean)

  // render.py repeats this tally from the journal: an unknown key counts as misc, and a line's first row wins.
  const counts = {}
  for (const k of [...keys, 'not-a-mistake', 'misc']) counts[k] = 0
  const lineSub = {}
  for (const a of assigned) for (const r of a.rows || []) {
    const k = counts[r.sub] === undefined ? 'misc' : r.sub
    if (lineSub[r.n] === undefined) { lineSub[r.n] = k; counts[k]++ }
  }
  const perSub = {}
  for (const [n, k] of Object.entries(lineSub)) (perSub[k] = perSub[k] || []).push(Number(n))

  const written = await agent(`${PERSON}

You write their study page for one bucket of mistakes: "${b.title}". ${fileNote(b)}

Every line was assigned to a sub-pattern (${Object.keys(lineSub).length} of ${b.lines} lines assigned; ${counts['not-a-mistake']} were judged not a mistake and ${counts.misc} fit no sub-pattern):
${subs.map(s => `- ${s.key} (${s.name}): ${counts[s.key]} mistakes. ${s.definition}`).join('\n')}

Line numbers per sub-pattern (the first 160 of each), so you can open real examples:
${keys.map(k => `${k}: ${(perSub[k] || []).sort((x, y) => x - y).slice(0, 160).join(' ')}`).join('\n')}

Write the page content as the structured result, addressing the person as "you":
- title: "${b.title}".
- one_line: what they do, in one plain sentence.
- why_it_matters: how these mistakes read to a native reader or to an AI agent. Be honest: if they rarely cause misunderstanding, say that they cost polish and not meaning.
- why_it_happens: the contrast with ${NATIVE} that produces this mistake, with one ${NATIVE} sentence and its word-for-word ${LANG}. If ${NATIVE} is not the cause, say what is.
- subpatterns: one entry per sub-pattern above, ordered by count, dropping any with fewer than 3 mistakes. Keep the given key. For each: the problem in one sentence; the rule in plain words (50 words or fewer; when a grammar term is needed, explain it in a few words the first time); one self_check question to ask before sending; and 4 to 6 of the person's real mistakes as examples. Copy "id" and "wrong" exactly from the file lines of that sub-pattern. Check each correction yourself: use only examples where the original is clearly wrong, and write "right" as a native editor would, changing only what is wrong. Prefer examples whose fix is short and typical, and mix typed and spoken.
- exercises_fix: 10 of their own sentences from the file, different from the examples above, each given with its mistake for them to correct, and the answer.
- exercises_gap: 10 new sentences about their working life (messages to coding agents, pull requests, demos, colleagues, tickets), each with one blank "___" or a choice in brackets like "[a / the / –]", the answer, and a why of 12 words or fewer. Spread them across the sub-patterns in proportion to their counts.
- exercises_translate: 5 short ${NATIVE} sentences from their working life whose natural ${LANG} translation needs this rule, each with the ${LANG} answer.
- resources: 2 to 4 free web pages that teach exactly this topic with explanations or exercises. Find them with web search and open each one with web fetch before listing it; list only pages that loaded and cover the topic, with the exact URL you fetched. If you cannot verify any page, return an empty list.
Leave "changes" empty.`, { label: `write:${b.slug}`, phase: 'Write', model: M.writer, schema: PAGE_SCHEMA })
  if (!written) return null

  const checked = await agent(`${PERSON}

Another writer produced the study page below for the bucket "${b.title}". You are the proofreader with fresh eyes; the person will learn from this page, so one wrong correction teaches them something false. ${fileNote(b)}

Check, and fix in place:
1. Every example and every exercises_fix item: is the original really wrong, and is the correction what a careful native editor would write? Replace a doubtful item with a clear one from the file (grep the file for candidates). Confirm that each example's "wrong" text occurs in the file under that message id.
2. Every rule: is it true as stated, including its exceptions? Fix overstatements such as "always".
3. Every exercises_gap answer and "why", and every ${NATIVE} sentence and its translation (natural ${NATIVE}, correct ${LANG}).
4. The why_it_happens claim about ${NATIVE}.
5. Resources: open each URL with web fetch; remove any that does not load or does not cover the topic.
6. Wording: plain sentences that say who does what; no grammar jargon without a few-word explanation.

Return the whole page in the same structure with your fixes applied, and list each fix you made in "changes" (an empty list if none).

The page:
${JSON.stringify(written)}`, { label: `check:${b.slug}`, phase: 'Check', model: M.writer, schema: PAGE_SCHEMA })

  return { ...b, counts, page: checked || written }
}

async function pages() {
  const done = (await parallel(A.buckets.map(b => () => bucket(b)))).filter(Boolean)
  log(`${done.length}/${A.buckets.length} bucket pages written`)
  const digest = done.map(b => ({
    slug: b.slug, title: b.title, mistakes: b.lines, typed: b.typed, spoken: b.spoken,
    not_a_mistake: b.counts['not-a-mistake'], one_line: b.page.one_line,
    subpatterns: b.page.subpatterns.map(s => ({ key: s.key, name: s.name, count: b.counts[s.key] || 0, rule: s.rule,
      example: s.examples[0] ? `${s.examples[0].wrong} => ${s.examples[0].right}` : '' })),
  }))

  const plan = await agent(`${PERSON}

${done.length} study pages now exist, one per bucket of their verified mistakes, found in ${A.words.typed} typed words and ${A.words.spoken} dictated words. You write the page that sits above them: what to work on first and how. Address the person as "you".

The buckets, with counts per sub-pattern, each sub-pattern's rule and one example:
${JSON.stringify(digest)}

Read ${A.work}/annotations.json for the rest: mistakes per 1,000 words by category, typed against spoken (by_category); the typed rate by month (typed_by_month); and what happened to spoken mistakes once the dictation app rewrote the speech (spoken_fate). The mistake lists are in ${A.work}/buckets/<slug>.txt.

Return:
- headline: what their ${LANG} mistakes are, in order of weight, with numbers.
- typed_vs_spoken: how the two differ, with rates per 1,000 words, and what that means for where proofreading pays. Raw speech always carries more slips than edited writing, so compare with that in mind; use spoken_fate to say how many spoken mistakes still reach the reader. When there are no dictated words, say in one sentence that only typed text was read.
- priority: every bucket ranked for study. Rank by how many mistakes one learnable rule removes and by how much the mistake costs clarity or impression, not by raw count alone. Give the reason in one sentence each.
- quick_wins: up to 10 single habits that remove the most mistakes for the least effort, each with a typical wrong and right form, its bucket slug, and count: how many of the listed mistakes this one habit removes. Count them in the mistake lists; two habits from one sub-pattern share its total between them.
- routine: a daily routine of at most 15 minutes built on writing they already do (they write to agents all day), with nothing to maintain. 3 to 5 steps.
- weeks: a 4-week order of work, one focus per week, each with what to do.
- corrections: while reading the sub-pattern rules and examples above, list anything that is wrong ${LANG} teaching (a rule stated falsely, an example whose correction is wrong). An empty list if none.

Write plainly, with sentences that say who does what. No motivational language.`, { label: 'plan', phase: 'Plan', model: M.planner, schema: PLAN_SCHEMA })

  return { pages: done.map(b => b.slug), plan: !!plan, corrections: plan ? plan.corrections : [] }
}

return A.stage === 'pages' ? await pages() : await annotate()

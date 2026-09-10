---
name: epub-translator
description: Translate a Japanese novel in EPUB format to Traditional Chinese, preserving formatting, structure and styling
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
  - Glob
  - Grep
  - Agent
---

# Japanese EPUB translator

Translates a Japanese novel to Traditional Chinese while keeping the EPUB's
markup, CSS, images and reading order intact.

Two stages. `jp-zhtw-study` (Opus 5) reads the entire book once and writes the
style card, glossary and story bible; `jp-zhtw` (Sonnet 5) then translates
chapter by chapter from those documents. There is no chunking and no
parallelism: a volume is roughly 123K tokens of source and 85K of output, about
a fifth of a 1M context window, so sharding buys nothing and costs consistency.

The model split is measured, not assumed — see **Model choice** below.

## Setup

```bash
pip install beautifulsoup4 lxml
```

## Pipeline

```bash
# 1. Unpack. Writes work/source (never modified), work/build, chapter sources,
#    and work/ruby_index.json.
python scripts/run.py extract "book.epub"

# 2a. Read-through. Launch the jp-zhtw-study subagent (Opus 5).
# 2b. Translate.   Launch the jp-zhtw subagent (Sonnet 5).

# 3. Validate.
python scripts/run.py qa

# 4. Repair anything that failed, then re-run qa.
python scripts/run.py fix -c ch05
#    Hand work/chapters/ch05.fix.md back to the subagent; merge its reply into
#    work/chapters/ch05.tsv, then: python scripts/run.py qa -c ch05

# 5. Write translations into work/build.
python scripts/run.py apply

# 6. Translate the package metadata. The renderings come from the agent - it
#    settled the author's name in work/glossary.json while reading the book.
python scripts/run.py metadata --title "..." --creator "..." --lang zh-TW

# 7. Repackage.
python scripts/run.py assemble -o "translated.epub"

# Progress at any point:
python scripts/run.py status
```

## Launching the two stages

**Read-through** — `.claude/agents/jp-zhtw-study.md`:

```
Read the book in work/ and write the reference documents. Follow your agent
instructions: read every work/chapters/*.src.tsv and work/ruby_index.json in
full, then write work/style.md, work/glossary.json and work/bible.md. Do not
translate any chapters.
```

**Translation** — `.claude/agents/jp-zhtw.md`:

```
Translate the book in work/. Follow your agent instructions: read work/style.md,
work/glossary.json and work/bible.md first, then translate chapter by chapter,
writing work/chapters/chNN.tsv after each one.
```

Do not pass a model override to either — the tiers are set deliberately.

For a revision round, send the translator the contents of
`work/chapters/chNN.fix.md` and merge the `id<TAB>text` lines it returns into
that chapter's `.tsv`.

## Model choice

Opus 5 for the read-through, Sonnet 5 for translation. This was measured on 250
paragraphs of a real book, both stages given identical style card, glossary and
bible:

| | Opus 5 | Sonnet 5 |
|---|---|---|
| Mechanical errors | 0 | 1 (dropped a character name) |
| Blind dialogue comparison (20 items) | 6 | 11, 3 tie |
| Relative quota | 2.3× | 1× |

The blind result is 11-6 over 17 judged items, two-sided p = 0.33 — the honest
reading is that register quality is indistinguishable, not that Sonnet is
better. Sonnet is 2.3× cheaper and matched on the prose, so it translates.

Both of Sonnet's residual failures were whole-book properties: it replaced a
character's name with a pronoun, and it spent a locked motif word on two
ordinary lines, which the validator cannot see. The read-through is what
produces the constraints that prevent both, it runs once per book, and every
downstream paragraph inherits it — so that stage keeps the stronger model. Its
findings on the sample book were not derivable from any single chapter: the
whole novel has one POV character despite three chapter titles naming others,
and a translator who did not read to the end would very plausibly switch
narrative voice mid-book.

To re-run the comparison after a model release, repeat that design: same slice,
same reference documents, `run.py qa` for the mechanical counts, and a blind
sheet for register. Do not change the tier on impressions.

## Work directory

```
work/
  source/     pristine extraction - never a write target
  build/      seeded from source; the only write target
  chapters/   chNN.src.tsv (source), chNN.tsv (translation),
              chNN.qa.json (report), chNN.fix.md (revision request)
  state/      progress.json
  style.md  bible.md  glossary.json  ruby_index.json
```

`apply` always reads `source/` and writes `build/`, and refuses to write over its
own input, so every step is re-runnable and a dead run resumes from `status`.

## What QA checks

`run.py qa` reports, per chapter: kana left untranslated, Simplified characters,
Japanese shinjitai forms, dropped character and place names, length ratios
outside the range real translations occupy, markup or JSON leaking into the
prose, degenerate repetition, and punctuation problems. Thresholds are
calibrated against 2683 paragraphs of real output, so a clean chapter really is
quiet — on that corpus the whole validator reports two findings, both genuine.

Exit codes: `0` clean, `1` warnings only, `2` errors, `3` structural failure.

Punctuation warnings are fixable without a model: `qa_check.py <stem> --fix-punct`.

**A clean report does not mean the translation is good.** No mechanical check
can see whether 僕 and 俺 still sound like different people, whether a joke
survived, or whether the register held. That is why the model tier in the agent
definition is set where it is.

## Multi-volume series

Carry `work/glossary.json`, `work/style.md` and `work/bible.md` from the finished
volume into the next one's `work/` before launching the agent. It will extend
them rather than invent new renderings for names you have already settled.

## Scripts

| Script | Purpose |
|--------|---------|
| `run.py` | The pipeline: `extract`, `status`, `qa`, `fix`, `apply`, `metadata`, `assemble` |
| `epub_text.py` | The single traversal both extraction and application use |
| `batch_translator.py` | `extract` / `apply` for one XHTML file |
| `qa_check.py` | Validate one chapter |
| `ruby_index.py` | Index furigana readings the translator would otherwise never see |
| `metadata_translator.py` | OPF title/author/language (driven by `run.py metadata`) |
| `epub_assembler.py` | Standalone EPUB validation |
| `epub_extractor.py` | Size and structure report for a book, before you start |
| `tools/gen_charsets.py` | Regenerate `data/*.txt` from OpenCC (dev only) |

## Tests

```bash
python tests/test_roundtrip.py    # paragraph placement, TSV codec, idempotence
python tests/test_qa_check.py     # every check, and silence on real prose
```

Both use the sample book in `../epub-translator_backup/` when it is present and
skip those cases when it is not.

## Reference

- `EPUB_FORMAT.md` — EPUB 3.0 structure

There is no static translation guide. The translation conventions for a book are
produced per book by the read-through stage, into `work/style.md`, with examples
from that book's own text — a generic table cannot say how *this* narrator
sounds. The Japanese-side reading traps that are worth checking every time live
in `.claude/agents/jp-zhtw-study.md`.

## Troubleshooting

- **`refusing to overwrite the source file`** — `apply` never writes into
  `source/`. Pass a path under `build/`. This is the guard against the pipeline
  destroying its own input.
- **`N paragraph(s) had no translation`** — the `.tsv` is missing ids. Check
  `run.py status`, then re-translate the chapter.
- **`translation id(s) not present in the source`** — the `.tsv` has ids the
  chapter does not contain, usually a merge that crossed chapters.
- **QA reports Simplified characters everywhere** — `data/simp_only.txt` is
  missing or stale. Regenerate with `tools/gen_charsets.py`.

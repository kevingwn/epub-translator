# Phase 3.5 — measuring the model tier

Which model translates, and which reads the book through, decided by measurement
rather than by argument. Re-run this before changing either tier.

## Design

One 250-paragraph slice of a real book (a chapter's middle, 52% dialogue,
12,183 Japanese characters). Both candidates were given the **same** `style.md`,
`glossary.json` and `bible.md`, produced once by an Opus 5 read-through, so the
only variable is the translation itself.

- Mechanical quality: `run.py qa` / `qa_check.py`, errors only (`W_PUNCT` is
  repaired deterministically in Python and does not count).
- Register: 20 dialogue lines where the two renderings actually differ, presented
  blind with per-item shuffled order, judged without the key.
- Quota: initial pass plus one Opus revision round over the failed ids, weighted
  by list pricing.

## Result (2026-09-10, Opus 5 vs Sonnet 5)

| | Opus 5 | Sonnet 5 |
|---|---|---|
| Paragraphs translated | 250/250 | 250/250 |
| Mechanical errors | 0 | 1 (`E_GLOSSARY`, dropped a character name) |
| Median length ratio | 0.714 | 0.753 |
| Blind dialogue comparison | 6 | 11 (3 tie) |
| Relative quota incl. revision | 2.3× | 1× |

11–6 over 17 judged items is two-sided p = 0.33. The honest reading is that
register quality is **indistinguishable**, not that Sonnet is better. Sonnet held
position 1 in 10 of 20 items and won from both positions, so the result is not a
position artifact.

**Decision: Sonnet 5 translates, Opus 5 reads through.** Both of Sonnet's
residual failures were whole-book properties — a name replaced by a pronoun, and
a locked motif word spent on two ordinary lines, which the validator cannot see.
The read-through produces the constraints that prevent both, runs once per book,
and every downstream paragraph inherits it.

Caveat worth carrying forward: the judge was the model running the experiment,
not a native zh-TW reader. A human check on `blind.md` would strengthen this.

## Files

| | |
|---|---|
| `score.py` | Mechanical scoring and the quota model |
| `blind.py` | Builds the shuffled blind sheet and its key |
| `score.json` | Metrics from the run above (text excerpts stripped) |
| `blind.key.json` | Which candidate sat in which position, per item |

**The book text is deliberately not in this repository** — the slice, both
translations and the blind sheet are all substantial extracts from a
commercially published novel. Regenerate them from a book you own:

```bash
python scripts/run.py extract "book.epub" -w work
# launch jp-zhtw-study, then two translators at the tiers you want to compare
python experiments/phase3.5/score.py slice.src.tsv A.tsv B.tsv
python experiments/phase3.5/blind.py slice.src.tsv A.tsv B.tsv -n 20
```

Judge `blind.md` before opening `blind.key.json`.

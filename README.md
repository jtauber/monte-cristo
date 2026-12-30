# monte-cristo

The Count of Monte Cristo (Le Comte de Monte-Cristo) by Alexandre Dumas (père) and Auguste Maquet.

French and English texts, aligned paragraph by paragraph.

* `pg/` — Project Gutenberg originals
* `txt/` — converted text files with paragraph references
* `mt/` — a machine translation of the French, made with DeepL in 2021
* `alignment/` — the French and English matched up
* `scripts/` — processing scripts

## The alignment

`alignment/auto.tsv` covers the whole book. It has a row for each of the 18,468 French paragraphs, with these columns:

* `fra_ref` — the French paragraph
* `eng_refs` — the English paragraph or paragraphs its English comes from
* `status` — see below
* `fra` and `eng` — the text of both

| Status | Rows | Meaning |
| --- | --- | --- |
| `hand` | 266 | chapters 1 and 2, aligned by hand |
| `auto` | 17,156 | matched automatically |
| `check` | 742 | matched automatically, but the two sides share few words or differ a lot in length |
| `none` | 304 | no English found: the translation leaves the paragraph out, or has joined it to one beside it |

Every word of the English is there once, in its own order, except for the footnotes at the end. Where an English paragraph covers several French ones, it's divided between them.

**How it was made.** `scripts/align.py` compares the English translation with the machine translation of the French, so it matches English with English. It was written with Claude in December 2026.

**How good it is.** The settings were chosen to fit chapters 1 and 2, where it puts over 99% of the text in the same place as the alignment by hand. In the other chapters, Claude read 150 matches marked `auto`, chosen at random. One had a sentence missing from its start, which was put right by a change to the settings, and the other 149 were right. Of 45 places where an English paragraph was divided, one was cut too late. Nobody has read the whole of it. Most of the rows marked `check` that were read were right too.

**Chapters 39 and 40.** The two editions divide these in different places, so much of the French chapter 39 is matched with the English chapter 40.

`alignment/eng.txt` and `alignment/fra.txt` hold the alignment by hand, line for line. Only chapters 1 and 2 are aligned in them.

To make `auto.tsv` again (it takes a few seconds):

```bash
python3 scripts/align.py > alignment/auto.tsv
```

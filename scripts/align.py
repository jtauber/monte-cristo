#!/usr/bin/env python3

"""Align the English of every chapter with the French, paragraph by paragraph.

The matching is English against English: each part of the English translation is
compared with the machine translation of the French in `mt/`. Chapters 1 and 2 were
aligned by hand, and are copied from `alignment/eng.txt` and `alignment/fra.txt`.

    python3 scripts/align.py > alignment/auto.tsv
"""

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import math
import re
import sys

HAND = ("001", "002")
# The two editions divide these chapters in different places.
JOINED = {"040": "039"}
# Costs and rewards, chosen to fit the two chapters aligned by hand.
SKIP = 1.0  # passing over a French paragraph
BREAK = 1.0  # dividing an English paragraph
INSIDE = 0.5  # dividing one in the middle of a sentence
MERGE = 2.0  # putting two English paragraphs together
SPEECH = 0.7  # agreeing on whether a paragraph starts with speech


def read(filename):
    with open(filename, encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f]


def squash(text):
    return "".join(text.split())


def words(text):
    return [word[:6] for word in re.findall(r"[a-zà-ÿœ0-9]+", text.lower())]


def split(text):
    """Parts of a paragraph that could belong to different French paragraphs."""
    # A stand-in keeps the space after an abbreviation from ending a part.
    text = re.sub(r"\b(M|MM|Mme|Mlle|Mr|Mrs|Dr|St)\. ", "\\1.\ue000", text)
    text = re.sub(r"\bNo\. (?=\d)", "No.\ue000", text)
    parts = re.findall(r".+?(?:[.!?:;,—]?[”]\s*|[.!?:;]+[’]?—?\s+|, (?=“)|[,:’]?—(?=[“‘])|$)", text)
    return [part.strip().replace("\ue000", " ") for part in parts if part.strip()]


def align(parts, paragraphs, weight):
    """The French paragraph for each English part, never going backwards.

    `parts` is a list of (ref, part), and `paragraphs` of (ref, French, machine English).
    """
    bags = [Counter(words(mt)) for *_, mt in paragraphs]
    sizes = [sum(weight(w) for w in words(mt)) + 1 for *_, mt in paragraphs]
    speech = [french.startswith(("«", "--")) for _, french, _ in paragraphs]
    n, m = len(parts), len(paragraphs)
    back, best = [], None
    for i, (ref, part) in enumerate(parts):
        bag = set(words(part))
        scores = [
            sum(weight(w) for w in bag if w in bags[j]) / sizes[j] ** 0.35
            - 0.002 * abs(i / n - j / m) * m
            for j in range(m)
        ]
        starts = [SPEECH if speech[j] == part.startswith(("“", "‘")) else -SPEECH for j in range(m)]
        if best is None:
            back.append([0] * m)
            best = [scores[j] + starts[j] - SKIP * j for j in range(m)]
            continue
        same = ref == parts[i - 1][0]
        stay, move = (0, BREAK + INSIDE * part[0].islower()) if same else (MERGE, 0)
        now, pointers = [0] * m, [0] * m
        run, came_from = -1e9, 0
        for j in range(m):
            run -= SKIP
            if j and best[j - 1] > run:
                run, came_from = best[j - 1], j - 1
            if best[j] - stay >= run - move + starts[j]:
                now[j], pointers[j] = best[j] - stay + scores[j], j
            else:
                now[j], pointers[j] = run - move + starts[j] + scores[j], came_from
        back.append(pointers)
        best = now
    j = max(range(m), key=lambda j: best[j] - SKIP * (m - 1 - j))
    chosen = [0] * n
    for i in range(n - 1, -1, -1):
        chosen[i] = j
        j = back[i][j]
    return chosen


def load():
    """Paragraphs by chapter: English (ref, text), French (ref, text, machine English)."""
    eng, fra = defaultdict(list), defaultdict(list)
    for line in read("txt/eng.txt"):
        ref, _, text = line.split("\t")
        chapter = ref.split(".")[0]
        if chapter != "FN":
            eng[JOINED.get(chapter, chapter)].append((ref, text))
    # The machine translation is line for line, but spoiled some of the references.
    for line, mt in zip(read("txt/fra.txt"), read("mt/fra-eng.txt"), strict=True):
        ref, text = line.split("\t")
        chapter = ref.split(".")[0]
        mt = re.sub(r"^\d+\. ?\d+\s*", "", mt)
        fra[JOINED.get(chapter, chapter)].append((ref, text, mt))
    return eng, fra


def idf(counts, total, word):
    return math.log(total / (1 + counts[word]))


def weights(fra):
    counts = Counter(w for paras in fra.values() for *_, mt in paras for w in set(words(mt)))
    total = sum(len(paras) for paras in fra.values())
    return partial(idf, counts, total)


def align_chapter(eng, fra, weight):
    """(French ref, [(English ref, part)]) for each French paragraph, in order."""
    parts = [(ref, part) for ref, text in eng for part in split(text)]
    chosen = align(parts, fra, weight)
    found = [[] for _ in fra]
    for (ref, part), j in zip(parts, chosen):
        found[j].append((ref, part))
    # Every word of the English must still be there, in its own order.
    kept = "".join(part for row in found for _, part in row)
    assert squash(kept) == squash("".join(text for _, text in eng))
    return found


def by_hand(fra):
    """The same for the chapters aligned by hand, whose files are line for line."""
    found = {ref: [] for chapter in HAND for ref, *_ in fra[chapter]}
    for eng_line, fra_line in zip(read("alignment/eng.txt"), read("alignment/fra.txt")):
        fra_ref = fra_line.split("\t")[0].rstrip("abcdefgh")
        eng_ref, _, text = eng_line.partition("\t")
        if fra_ref in found and text:
            found[fra_ref].append((eng_ref.rstrip("abcdefgh"), text))
    return found


def doubtful(mt, english, weight):
    """Whether a pair shares few words, or one side is much longer than the other."""
    a, b = set(words(mt)), set(words(english))
    if not a or not b:
        return True
    shared = sum(weight(w) for w in a & b)
    smaller = min(sum(weight(w) for w in a), sum(weight(w) for w in b))
    long, short = sorted((len(words(mt)), len(words(english))), reverse=True)
    return shared < 0.2 * smaller or long > 2.5 * short + 6


def join(parts):
    """The parts put back together, and the references they come from."""
    refs = list(dict.fromkeys(ref for ref, _ in parts))
    return " ".join(refs), " ".join(part for _, part in parts)


def main():
    eng, fra = load()
    weight = weights(fra)
    hand = by_hand(fra)
    chapters = [chapter for chapter in fra if chapter not in HAND]
    with ProcessPoolExecutor(4) as pool:
        found = dict(zip(chapters, pool.map(
            align_chapter, (eng[c] for c in chapters), (fra[c] for c in chapters),
            [weight] * len(chapters))))
    counts = Counter()
    print("fra_ref", "eng_refs", "status", "fra", "eng", sep="\t")
    for chapter, paragraphs in fra.items():
        for i, (ref, french, mt) in enumerate(paragraphs):
            parts = hand[ref] if chapter in HAND else found[chapter][i]
            refs, english = join(parts)
            if not parts:
                status = "none"
            elif chapter in HAND:
                status = "hand"
            else:
                status = "check" if doubtful(mt, english, weight) else "auto"
            counts[status] += 1
            print(ref, refs, status, french, english, sep="\t")
    print(dict(counts), file=sys.stderr)


if __name__ == "__main__":
    main()

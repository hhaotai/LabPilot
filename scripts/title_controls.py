"""Pure title/abstract indexing variants and length-matched position controls."""

from __future__ import annotations

from labpilot.literature import Paper, tokenize


def variants(paper: Paper) -> dict[str, Paper]:
    """Return baseline, title/abstract ablations, and equal-length position controls."""
    title_words = tokenize(paper.title, english=True)
    text_words = tokenize(paper.text, english=True)
    k = min(len(title_words), len(text_words))
    boost_title = " ".join((paper.title,) * 3) if paper.title.strip() else ""
    extra_title = f"{paper.text} {' '.join(title_words[:k] * 2)}" if k else paper.text
    extra_tail = f"{paper.text} {' '.join(text_words[-k:] * 2)}" if k else paper.text
    return {
        "original": paper,
        "title": Paper(paper.id, paper.title, "", paper.location),
        "boost": Paper(paper.id, boost_title, paper.text, paper.location),
        "short": Paper(paper.id, paper.title, " ".join(text_words[:36]), paper.location),
        "matched_title": Paper(paper.id, paper.title, extra_title, paper.location),
        "matched_tail": Paper(paper.id, paper.title, extra_tail, paper.location),
    }

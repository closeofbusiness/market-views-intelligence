"""Labelled examples, and a score for your own extractor or classifier.

`split` is fixed per document: a sentence from a test document never appears in training.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "training"


def load(name: str, split: str | None = None) -> list[dict]:
    """name: forecasts, views or documents."""
    with open(FOLDER / f"{name}.jsonl", encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    return [r for r in rows if split in (None, r["split"])]


def score(function, name: str = "forecasts", label: str = "variable_id", split: str = "test") -> dict:
    """Share of rows where function(row without its labels) gives the label. None counts as open."""
    given = ("source_quote", "raw_value_text", "raw_horizon_text", "document_title",
             "institution", "as_of_date", "title", "url")
    counts: Counter = Counter()
    for r in load(name, split):
        if label not in r:
            continue
        got = function({k: r[k] for k in given if k in r and k != label})
        counts["open" if got is None else "right" if got == r[label] else "wrong"] += 1
    n = sum(counts.values())
    return {"rows": n, **{k: counts[k] for k in ("right", "wrong", "open")},
            "accuracy": counts["right"] / n if n else None}

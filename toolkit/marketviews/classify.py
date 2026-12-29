"""The slot for YOUR classifier. This toolkit ships none.

Which kinds of research you want, which model reads it and how sure it has to be depend on your
documents and your risk. Write a function

    def classify(path: pathlib.Path, document: dict, classes: dict) -> dict:
        return {"doc_class": "long_outlook",       # an id from taxonomy/document_classes.yaml
                "as_of_date": "2026-11-20",         # the date the document states, or None
                "evidence": {"quote": "...", "page": 3}}

and run `python -m marketviews classify --with your_module:classify`. Return None to leave a
document open. Before you trust it, measure it: marketviews/training.py scores a function against the
labelled examples in training/.
"""
from __future__ import annotations

import importlib
from datetime import date

from .http import Refused


def load(spec: str):
    module, _, name = spec.partition(":")
    if not name:
        raise Refused("name your classifier as module:function")
    return getattr(importlib.import_module(module), name)


def run(store, function, classes: dict) -> dict:
    counts = {"classified": 0, "left_open": 0}
    for doc in store.unclassified():
        answer = function(store.root / doc["path"], doc, classes)
        if answer is None:
            counts["left_open"] += 1
            continue
        if answer["doc_class"] not in classes:
            raise Refused(f"unknown class {answer['doc_class']!r}")
        as_of = answer.get("as_of_date")
        if as_of:
            date.fromisoformat(as_of)
        store.set_class(doc["document_id"], answer["doc_class"], as_of_date=as_of,
                        evidence=answer.get("evidence"))
        counts["classified"] += 1
    return counts

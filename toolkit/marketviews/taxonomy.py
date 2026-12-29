"""Load and check the taxonomy files."""
from __future__ import annotations

from pathlib import Path

import yaml

FOLDER = Path(__file__).resolve().parents[1] / "taxonomy"


def load(name: str) -> dict:
    return yaml.safe_load((FOLDER / f"{name}.yaml").read_text(encoding="utf-8"))


def variable_for(label: str) -> dict | None:
    """The variable a table row or a phrase names, by exact alias. No fuzzy match: 'close to'
    another name is how a two-year yield becomes a ten-year one."""
    return load("aliases")["aliases"].get(" ".join(label.lower().split()))


def problems() -> list[str]:
    v, a, d = load("variables"), load("aliases")["aliases"], load("drivers_and_events")
    out = [f"alias {k!r} names unknown {x['variable_id']}" for k, x in a.items()
           if x["variable_id"] not in v["variables"]]
    for name, x in v["variables"].items():
        out += [f"{name}: unknown {f} {y!r}" for f in ("value_types", "period_kinds")
                for y in x.get(f, []) if y not in v[f]]
    known = set(v["variables"]) | set(load("indicators")["indicators"]) | set(d["events"]) | set(d["drivers"])
    out += [f"{k}: unknown indicator {i}" for k, x in d["drivers"].items()
            for i in x["indicators"] if i not in known]
    return out

"""python -m marketviews <command>"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import requests
import yaml

from . import classify, research, taxonomy
from .browser import chromium
from .http import Client, Refused
from .store import Store


def fetch_all(client, store, banks: dict, only: list[str] | None = None, *, limit: int = 10,
              browser=None) -> Counter:
    unknown = set(only or []) - set(banks)
    if unknown:
        raise Refused(f"not in the bank list: {sorted(unknown)}")
    counts: Counter = Counter()
    for bank_id, bank in banks.items():
        if (only and bank_id not in only) or not bank.get("enabled", True):
            continue
        try:
            got = research.fetch(client, store, bank_id, bank, limit=limit, browser=browser)
        except Refused as e:
            got = [store.log(bank_id, bank["url"], "refused", str(e))]
        except (requests.RequestException, ValueError, SyntaxError) as e:
            got = [store.log(bank_id, bank["url"], "error", f"{type(e).__name__}: {e}"[:300])]
        print(f"{bank['name']}: {dict(Counter(got))}")
        counts.update(got)
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="marketviews", description=__doc__)
    ap.add_argument("--data", default="data", help="folder for the files and the database")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch", help="download new research from the banks in the list")
    p.add_argument("--banks", default="config/banks.yaml")
    p.add_argument("--only", nargs="+", metavar="BANK", help="keys from the bank list")
    p.add_argument("--limit", type=int, default=10, help="documents per bank")
    p.add_argument("--browser", action="store_true", help="also read pages that need JavaScript (playwright)")
    p = sub.add_parser("classify", help="run your own classifier over new documents")
    p.add_argument("--with", dest="function", required=True, metavar="module:function")
    sub.add_parser("list", help="what is held")
    sub.add_parser("check-taxonomy")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check-taxonomy":
            found = taxonomy.problems()
            print("\n".join(found) or "taxonomy ok")
            return bool(found)
        store = Store(a.data)
        if a.cmd == "list":
            for d in store.db.execute("SELECT * FROM documents ORDER BY bank_id, fetched_at"):
                print(f"{d['bank_id']:24} {d['as_of_date'] or 'date not read':14}"
                      f" {d['doc_class'] or 'not classified':16} {d['title'] or d['source_url']}")
            return 0
        if a.cmd == "classify":
            sys.path.insert(0, str(Path.cwd()))
            print(classify.run(store, classify.load(a.function),
                               taxonomy.load("document_classes")["classes"]))
            return 0
        banks = yaml.safe_load(Path(a.banks).read_text(encoding="utf-8"))["banks"]
        client = Client()
        with chromium(client.user_agent) if a.browser else nullcontext() as browser:
            counts = fetch_all(client, store, banks, a.only, limit=a.limit, browser=browser)
        print(dict(counts))
        return 1 if counts["error"] else 0
    except (Refused, FileNotFoundError) as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

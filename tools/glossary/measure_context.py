"""Measure actual assignment JSON. Requires tiktoken only for this offline benchmark."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess

from .catalog import ROOT, domains
from .units import resolve
from .worker import Assignment


def measure(db, baseline):
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")

    def count(text):
        return len(enc.encode_ordinary(text))

    def compact(data):
        return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    blob = subprocess.check_output(["git", "show", baseline + ":docs/glossary/glossary.json"],
                                   cwd=ROOT).decode("utf8")
    snapshot = resolve(db)
    result = {"encoding": enc.name, "tiktoken": tiktoken.__version__,
              "baseline": baseline, "raw_v3": count(blob),
              "compact_v3": count(compact(json.loads(blob))),
              "compact_v4_domains": count(compact(domains())), "samples": {}}
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        rows = conn.execute("SELECT id, description, unit_id, target_unit_id FROM unit_comments "
                            "WHERE unit_id IN (113201,138201,112501,139301) ORDER BY id").fetchall()
    anna = [r for r in rows if r[2] == 113201]
    if len(rows) != 24 or len(anna) != 6:
        raise ValueError("Expected the benchmark's original 24 comments and six Anna lines")
    for label, batch in [("location", [(1, "ランドソル", None, None)]), ("anna", anna[:1]),
                         ("anna_six", anna), ("four_units", rows)]:
        task = Assignment(snapshot=snapshot)
        separate = 0
        for key, text, uid, target in batch:
            task.add(key, text, unit=uid, comment_target=target)
            single = Assignment(snapshot=snapshot)
            single.add(key, text, unit=uid, comment_target=target)
            separate += count(single.payload())
        if task.gaps:
            raise ValueError(task.gaps)
        full = count(task.payload())
        lines = count(compact({"lines": task.prompt["lines"]}))
        result["samples"][label] = dict(payload=full, lines=lines, context_delta=full-lines,
                                        separate=separate, speakers=len(task.prompt["speakers"]))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("--baseline", default="663d98c58725bacb91c3bbbbdd2aeaf4d60bfe79")
    args = parser.parse_args()
    print(json.dumps(measure(args.db, args.baseline), indent=2))

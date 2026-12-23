"""Matched synthetic stress test. Generate only fictional records."""

import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from extract import extract
from layout_benchmark import EFFECTS, labels, render
from review_graph import verify

IDS = range(81, 101, 2)  # odd IDs start with matching documents


def insurance(i, effect, changed, path):
    fields = labels(i, 2)
    if changed:
        vin = fields["VIN"]
        fields["VIN"] = vin[:-1] + str((int(vin[-1]) + 3) % 10)
    render(i, 2, 11, effect, override=fields, destination=path)
    return fields["VIN"]


def price_screen(a, b):
    values = [d["fields"].get("Sale price") for d in (a, b)]
    if not all(values):
        return "unreadable"
    return "different" if values[0] != values[1] else "same"


def price_check(values):
    """Only ignore horizontal whitespace immediately before the decimal point."""
    normalized = []
    for value in values:
        if not value or not re.fullmatch(
            r"\$[0-9]{1,3}(?:,[0-9]{3})*[ \t]*\.[0-9]{2}", value
        ):
            return "unreadable"
        normalized.append(re.sub(r"[ \t]+(?=\.)", "", value))
    return "same" if normalized[0] == normalized[1] else "different"


def trial(pair):
    i, effect = pair
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "scan.pdf"

        def read(j, patch=False):
            return extract(
                render(i, j, 9 + j, effect, destination=path, price_patch=patch)
            )

        agreement, bill, edited = read(0), read(1), read(1, True)
        row = {
            "index": i,
            "effect": effect,
            "prices": [
                d["fields"].get("Sale price") for d in (agreement, bill, edited)
            ],
            "control": price_screen(agreement, bill),
            "patched": price_screen(agreement, edited),
        }
        a, b, c = row["prices"]
        row.update(clean_control=price_check([a, b]), clean_patched=price_check([a, c]))
        for key in ("match", "conflict"):
            expected = insurance(i, effect, key == "conflict", path)
            cert = extract(path)
            docs = [agreement, bill, cert]
            outcome = verify({"packet": {"docs": docs}})
            row[key] = {
                "expected": expected,
                "observed": cert["fields"].get("VIN"),
                "route": outcome["status"],
                "reason": outcome.get("reason"),
            }
        return row


if __name__ == "__main__":
    out = Path("demo")
    out.mkdir(exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        for name, ids in [("paired", IDS), ("replication", range(101, 121, 2))]:
            rows = list(pool.map(trial, [(i, e) for i in ids for e in EFFECTS]))
            (out / (name + ".json")).write_text(json.dumps(rows, indent=2) + "\n")

"""Rescore archived synthetic trials without calling a model."""

import json
from collections import Counter
from pathlib import Path

from paired import EFFECTS
from vision_trial import exact, unique_vin


def report(directory):
    for name in ("paired", "replication"):
        rows = json.loads((directory / f"{name}.json").read_text())
        print(name, len(rows), "pairs")
        for effect in EFFECTS:
            group = [r for r in rows if r["effect"] == effect]
            for k in ("match", "conflict"):
                print(effect, k, dict(Counter(r[k]["route"] for r in group)))
        for key in ("control", "patched", "clean_control", "clean_patched"):
            print(key, dict(Counter(r[key] for r in rows)))
    for name in ("vision", "vision_long"):
        rows = json.loads((directory / f"{name}.json").read_text())
        print(name, len(rows), "certificates")
        for k in ("ocr", "vision"):
            print(k, "exact", sum(exact(r[k], r["expected"]) for r in rows))
        print(
            "vision unique candidate correct",
            sum(unique_vin(r["vision"]) == r["expected"] for r in rows),
        )


if __name__ == "__main__":
    report(Path(__file__).parent / "evidence")

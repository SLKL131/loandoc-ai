"""Optional OCR path. Keep the original PDF and record for inspection."""

import re

from pipeline import read_scan

ALIASES = ("VIN", "Vehicle identification number", "Vehicle ID number")
LABELS = ("File", "Applicant", "Sale price", "Policy", *ALIASES)


def parse_lines(lines):
    fields = {}
    for raw in lines:
        line = raw.strip(" \t|.,~‘’")
        for label in LABELS:
            found = re.fullmatch(re.escape(label) + r"\s*:?\s+(.+)", line, re.I)
            if not found:
                continue
            key = "VIN" if label in ALIASES else label
            value = found[1].strip(" \t|.,~")
            if key == "VIN":
                value = "".join(value.split())
            if key == "Policy":
                value = value.upper().replace("—", "-").replace("–", "-")
            # A repeated label is ambiguous even when one of its values looks valid.
            fields[key] = "" if key in fields else value
            break
    return fields


def extract(path):
    record = read_scan(path, denoise=True)
    record["fields"] = parse_lines(record["raw"])
    record.pop("scores", None)  # Scores belong to the original parser's token spans.
    return record


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    from review_graph import verify

    parser = argparse.ArgumentParser(
        description="Inspect three trusted single-page synthetic scans using the updated parser"
    )
    parser.add_argument("paths", nargs=3, type=Path)
    args = parser.parse_args()
    packet = {"docs": [extract(path) for path in args.paths]}
    print(json.dumps({"packet": packet, "route": verify({"packet": packet})}, indent=2))

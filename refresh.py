"""Regenerate the labelled documents, read them with OCR and score the raw + normalized records."""

import json
from concurrent.futures import ProcessPoolExecutor

from new_cases import generate
from pipeline import OUT, compare, evaluate, process, read_scan
from review import normalize


def fresh_data():
    with ProcessPoolExecutor(max_workers=3) as pool:
        scans = list(pool.map(process, [(i, j) for i in range(12) for j in range(3)]))
    original = [
        {"docs": scans[k : k + 3], "checks": compare(scans[k : k + 3])}
        for k in range(0, len(scans), 3)
    ]
    metrics = {
        "raw": evaluate(original),
        "normalized": evaluate([normalize(p) for p in original]),
    }
    generate()
    layouts = [
        {"docs": original[0]["docs"][:2] + [read_scan(OUT / f)]}
        for f in ("reordered.pdf", "renamed.pdf")
    ]
    (OUT / "fresh_ocr.json").write_text(
        json.dumps(
            {"packets": original, "layouts": layouts, "metrics": metrics}, indent=2
        )
    )
    return original, layouts, metrics


if __name__ == "__main__":
    print(fresh_data()[2])

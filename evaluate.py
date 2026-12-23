"""Reproducible local inference on synthetic LoanDoc records. No mock responder."""

import argparse
import json
import time
from copy import deepcopy
from pathlib import Path

from review_graph import Command, build, config, local_model, samples

BASE = Path(__file__).resolve().parent


def cases(data, layouts):
    for i, p in enumerate(data, 1):
        yield "benchmark", str(i), p, ("pending" if i in (1, 4, 7, 10) else "match")
    yield "layout", "short-label", layouts[0], "pending"
    yield "layout", "long-label", layouts[1], "manual review"
    for label, ends, expected in [
        ("leading-zero", ("0431", "0431", "0437"), "pending"),
        ("two-digits", ("8352", "8352", "8370"), "pending"),
        ("three-different", ("4201", "4202", "4203"), "manual review"),
        ("agreement-outlier", ("5001", "5002", "5002"), "manual review"),
        ("identical", ("3032", "3032", "3032"), "match"),
        ("missing-policy", ("2121", "2121", "2127"), "manual review"),
    ]:
        p = deepcopy(data[0])
        for doc, end in zip(p["docs"], ends):
            doc["fields"]["VIN"] = "2ABCD57F8KX17" + end
            # Mutations are structured-field cases, not additional OCR runs.
            doc.pop("raw", None)
        if label == "missing-policy":
            del p["docs"][2]["fields"]["Policy"]
        yield "additional", label, p, expected


def run(model, data, layouts):
    respond = local_model(model)
    events = []

    def trace(data):
        call = {"input": data.copy()}
        events.append(call)
        start = time.monotonic()
        msg = respond(data)
        call.update(
            seconds=round(time.monotonic() - start, 3),
            usage=msg.usage_metadata,
            tools=[dict(name=c["name"], args=c["args"]) for c in msg.tool_calls],
        )
        return msg

    graph = build(trace)
    rows = []
    for suite, label, p, expected in cases(data, layouts):
        cfg = config()
        events.clear()
        result = graph.invoke({"packet": p}, cfg)
        row = {
            "suite": suite,
            "case": label,
            "expected": expected,
            "actual": result["status"],
            "reason": result.get("reason", ""),
            "calls": events.copy(),
            "draft": result["draft"],
        }
        ok = result["status"] == expected and len(events) == int(expected == "pending")
        if result.get("__interrupt__"):
            fields = [x["fields"]["VIN"][-4:] for x in p["docs"]]
            ok = (
                ok
                and fields[0] == fields[1] != fields[2]
                and all(f in row["draft"] for f in fields)
            )
            decision = "approve" if label in ("1", "7", "leading-zero") else "reject"
            final = graph.invoke(Command(resume=decision), cfg)
            row.update(simulated_review=decision, final=final["status"])
            ok = ok and final["status"] == (
                "approved draft only" if decision == "approve" else "rejected"
            )
            ok = (
                ok
                and len(events) == 1
                and bool(final["draft"]) == (decision == "approve")
            )
        else:
            ok = ok and expected != "pending" and not result["draft"]
        row["passed"] = ok
        rows.append(row)
        print(suite, label, row["actual"], row["reason"], ok, flush=True)
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="loandoc-qwen")
    ap.add_argument("--out", default="run_results.json")
    ap.add_argument(
        "--fresh", action="store_true", help="Rebuild synthetic scans with Tesseract"
    )
    a = ap.parse_args()
    metrics = None
    if a.fresh:
        from refresh import fresh_data

        data, layouts, metrics = fresh_data()
    else:
        data = samples()
        layouts = json.loads((BASE / "layout_examples.json").read_text())
    rows = run(a.model, data, layouts)
    Path(a.out).write_text(
        json.dumps(
            {
                "model": a.model,
                "mode": "live local model, simulated review decisions",
                "ocr_metrics": metrics,
                "results": rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        f"{sum(r['passed'] for r in rows)}/{len(rows)} expected outcomes. {sum(len(r['calls']) for r in rows)} model calls."
    )
    if not all(r["passed"] for r in rows):
        raise SystemExit(1)

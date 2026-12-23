"""Local, full-page VIN transcription pilot on the first two paired IDs."""

import argparse
import base64
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

import fitz

from paired import EFFECTS, IDS, extract, insurance

PROMPT = "Read the Vehicle ID number (VIN). Return only the 17-character VIN."


def predict(path, limit):
    with fitz.open(path) as doc:
        png = doc[0].get_pixmap(dpi=180).tobytes("png")
    url = "data:image/png;base64," + base64.b64encode(png).decode()
    content = [
        {"type": "image_url", "image_url": {"url": url}},
        {"type": "text", "text": PROMPT},
    ]
    payload = {
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
        "seed": 42,
        "max_tokens": limit,
    }
    req = Request(
        "http://127.0.0.1:18082/v1/chat/completions",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=120) as response:
        return json.load(response)["choices"][0]["message"]["content"].strip()


def unique_vin(text):
    """Do not resolve contradictory answers by consulting the target."""
    found = set(re.findall(r"\b[A-Z0-9]{17}\b", text or ""))
    return next(iter(found)) if len(found) == 1 else None


def exact(text, expected):
    return "".join((text or "").split()) == expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, choices=[48, 128], default=128)
    limit = parser.parse_args().limit
    rows = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "certificate.pdf"
        for i in IDS[:2]:
            for effect in EFFECTS:
                for changed in (False, True):
                    expected = insurance(i, effect, changed, path)
                    observed = extract(path)["fields"].get("VIN")
                    answer = predict(path, limit)
                    rows.append(
                        {
                            "index": i,
                            "effect": effect,
                            "changed": changed,
                            "expected": expected,
                            "ocr": observed,
                            "vision": answer,
                        }
                    )
                    print(len(rows), observed, answer, flush=True)
    Path("demo").mkdir(exist_ok=True)
    Path("demo/vision.json" if limit == 48 else "demo/vision_long.json").write_text(
        json.dumps(rows, indent=2) + "\n"
    )

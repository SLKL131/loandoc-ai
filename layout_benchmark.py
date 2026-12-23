"""Deterministic, synthetic OCR study. Reserve the last three layouts for evaluation."""

import argparse
import io
import json
import random
import statistics
import time
from concurrent.futures import ProcessPoolExecutor

import fitz
from PIL import Image, ImageFilter
from reportlab.pdfgen.canvas import Canvas

from extract import extract
from pipeline import NAMES, OUT, TYPES, read_scan, truth
from review_graph import verify

ALIASES = ("VIN", "Vehicle identification number", "Vehicle ID number")
EFFECTS = ("clean", "tilt", "blur", "noise")
# Each entry fixes field order, font, x origin and vertical spacing.
STYLES = [
    ("0123", "Helvetica", 32, 62),
    ("1203", "Times-Roman", 52, 66),
    ("3012", "Courier", 35, 54),
    ("2301", "Helvetica-Bold", 50, 58),
    ("0312", "Times-Bold", 35, 60),
    ("2013", "Helvetica", 60, 48),
    ("1023", "Courier-Bold", 30, 56),
    ("3201", "Helvetica", 34, 70),
    ("2130", "Times-Roman", 55, 66),
    ("3102", "Helvetica-Bold", 45, 55),
    ("0231", "Courier", 27, 62),
    ("1302", "Times-Bold", 40, 65),
]


def labels(i, j):
    fields = truth(i % 12, j)
    fields["File"] = f"AL-{3100 + i}"
    fields["Applicant"] = NAMES[i % len(NAMES)]
    fields["Sale price" if j < 2 else "Policy"] = (
        f"${21000 + i * 151:,}.00" if j < 2 else f"PC-{50000 + i}"
    )
    vin = f"2ABCD57F8KX{300000 + i * 127:06d}"
    if i % 2 == 0 and j == 2:
        vin = vin[:-1] + str((int(vin[-1]) + 3) % 10)
    fields["VIN"] = vin
    return fields


def render(i, j, style, effect, *, override=None, destination=None, price_patch=False):
    order, font, x, step = STYLES[style]
    page = io.BytesIO()
    c = Canvas(page, pagesize=(600, 500), invariant=1)
    c.setFillColorRGB(0.09, 0.18, 0.29)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(x, 435, TYPES[j])
    c.setFont(font, 16)
    fields = list((override or labels(i, j)).items())
    for row, idx in enumerate(order):
        name, value = fields[int(idx)]
        if name == "VIN":
            name = ALIASES[style % 3]
        c.drawString(x, 365 - row * step, name + "   " + value)
    c.setFont("Helvetica", 10)
    c.drawString(x, 30, "FICTIONAL SAMPLE   /   FOR TESTING ONLY")
    c.save()
    with fitz.open(stream=page.getvalue(), filetype="pdf") as doc:
        pix = doc[0].get_pixmap(dpi=144, colorspace=fitz.csGRAY)
        image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    if price_patch:
        # Paste an edited price onto the raster before applying scan effects.
        from PIL import ImageDraw, ImageFont

        if j != 1 or style != 10:
            raise ValueError("Price patch requires the benchmark bill layout")
        y = 2 * (500 - 365 + order.index("3") * step)
        left = 2 * x + round(13 * 16 * 0.6 * 2)
        draw = ImageDraw.Draw(image)
        draw.rectangle((left - 3, y - 30, left + 230, y + 9), fill=255)
        draw.text(
            (left, y),
            "$39,999.00",
            fill=42,
            font=ImageFont.load_default(size=32),
            anchor="ls",
        )
    if effect == "tilt":
        image = image.rotate(1.8, Image.Resampling.BICUBIC, fillcolor=255)
    if effect == "blur":
        image = image.filter(ImageFilter.GaussianBlur(1.6))
    if effect == "noise":
        rng = random.Random(i * 3 + j)
        for k in range(3000):
            image.putpixel(
                (rng.randrange(image.width), rng.randrange(image.height)),
                rng.randrange(256),
            )
    png = io.BytesIO()
    image.save(png, format="PNG")
    path = destination or OUT / f"layout_{i:02}_{j}.pdf"
    with fitz.open() as out:
        p = out.new_page(width=600, height=500)
        p.insert_image(p.rect, stream=png.getvalue())
        out.save(path)
    return path


def scan(pair):
    i, j = pair
    style = (i % 3) + 3 * j if i < 60 else 9 + j
    effect = EFFECTS[(i + j) % 4]
    path = render(i, j, style, effect)
    start = time.monotonic()
    result = read_scan(path)
    duration = time.monotonic() - start
    start = time.monotonic()
    revised = extract(path)
    return dict(
        index=i,
        doc=j,
        style=style,
        effect=effect,
        record=result,
        seconds=round(duration, 4),
        revised=revised,
        updated_seconds=round(time.monotonic() - start, 4),
    )


def score(rows, expanded):
    exact = types = tp = fp = fn = tn = manual = 0
    errors = []
    cases = []
    for k in range(0, len(rows), 3):
        group = rows[k : k + 3]
        docs = []
        for r in group:
            doc = r["revised"] if expanded else r["record"]
            fields = doc["fields"].copy()
            if "VIN" in fields:
                fields["VIN"] = "".join(fields["VIN"].split())
            docs.append(dict(kind=doc["kind"], fields=fields))
            types += int(doc["kind"] == TYPES[r["doc"]])
            for field, v in labels(r["index"], r["doc"]).items():
                if fields.get(field) == v:
                    exact += 1
                else:
                    errors.append(
                        dict(
                            file=doc["source"],
                            field=field,
                            observed=fields.get(field),
                            expected=v,
                        )
                    )
        route = verify({"packet": {"docs": docs}})["status"]
        positive = group[0]["index"] % 2 == 0
        detected = route == "candidate"
        tp += int(detected and positive)
        fp += int(detected and not positive)
        fn += int(not detected and positive)
        tn += int(not detected and not positive)
        manual += int(route == "manual review")
        cases.append(dict(index=group[0]["index"], planted=positive, route=route))

    def ratio(a, b):
        return round(a / b, 4) if b else None

    return dict(
        exact=exact,
        fields=4 * len(rows),
        types=types,
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
        manual=manual,
        cases=cases,
        errors=errors,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("split", choices=["development", "holdout"])
    a = p.parse_args()
    ids = range(60) if a.split == "development" else range(60, 80)
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(scan, [(i, j) for i in ids for j in range(3)]))
    study = dict(
        split=a.split,
        pages=len(rows),
        styles=sorted({r["style"] for r in rows}),
        updated_median_seconds=round(
            statistics.median(r["updated_seconds"] for r in rows), 4
        ),
        median_seconds=round(statistics.median(r["seconds"] for r in rows), 4),
        baseline=score(rows, False),
        expanded=score(rows, True),
        records=rows,
    )
    (OUT / (a.split + ".json")).write_text(json.dumps(study, indent=2))
    for version in ["baseline", "expanded"]:
        print(
            version,
            {k: v for k, v in study[version].items() if k not in ("cases", "errors")},
        )

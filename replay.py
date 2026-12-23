"""Build a self-contained timeline from measured calls. No browser uploads or inference."""

from pathlib import Path
from html import escape
import json

base = Path(__file__).resolve().parent


def read(name):
    return json.loads((base / "evidence" / name).read_text())


first = read("fresh_results.json")["results"][0]
follow = {x["case"]: x for x in read("followup.json")}
study = read("holdout.json")


def tool(case):
    return follow[case]["tools"][0]["args"]["question"]


def screen(step, title, items, caption):
    content = "".join(
        f'<div class="row {tone}"><b>{escape(key)}</b><span>{escape(val)}</span></div>'
        for tone, key, val in items
    )
    return f"<section><small>{step}</small><h1>{title}</h1><article>{content}</article><p>{caption}</p></section>"


screens = [
    screen(
        "01   /   DOCUMENT CHECK",
        "Three records, one discrepancy",
        [
            (
                "",
                "Loan agreement",
                "VIN ending in " + first["calls"][0]["input"]["agreement"],
            ),
            (
                "",
                "Bill of sale",
                "VIN ending in " + first["calls"][0]["input"]["agreement"],
            ),
            (
                "warn",
                "Insurance certificate",
                "VIN ending in " + first["calls"][0]["input"]["insurance"],
            ),
        ],
        "Python checks the records. Only the two VIN endings go to the local model.",
    ),
    screen(
        "02   /   LOCAL INFERENCE",
        "Verify the tool call before review",
        [
            ("", "Qwen3 tool", first["calls"][0]["tools"][0]["name"]),
            ("", "Dealer draft", first["draft"]),
            ("good", "LangGraph", "Both endings verified. Paused for human review."),
        ],
        "A reviewer can approve or discard the draft. The application cannot send it.",
    ),
    screen(
        "03   /   FOLLOW-UP",
        "Ask only for what is missing",
        [
            ("", "Agreement received", tool("A1")),
            ("", "Bill of sale received", tool("A2")),
            (
                "good",
                "Insurance received",
                "All three records are present. No new request.",
            ),
        ],
        "The same application is checked again after each synthetic document arrives.",
    ),
    screen(
        "04   /   EXCEPTION",
        "Block a plausible but wrong request",
        [
            ("", "Only item missing", "Loan agreement"),
            ("warn", "Blocked model output", tool("B1")),
            (
                "good",
                "Validator",
                "Extra topics detected. Withhold the draft and request manual review.",
            ),
        ],
        "The correct request needs no sale price or policy number.",
    ),
    screen(
        "05   /   BASELINE",
        "Did the model beat the template?",
        [
            ("", "Fixed template", "6 of 6 requests passed the topic checks."),
            ("", "Local Qwen3", "4 of 6 requests passed the same checks."),
            (
                "warn",
                "Two withheld",
                "The model requested extra information in both cases.",
            ),
        ],
        "For these routine requests, the fixed template was more reliable.",
    ),
    screen(
        "06   /   NEW LAYOUTS",
        "60 held-out synthetic scans",
        [
            (
                "",
                "Exact matches",
                f"{study['baseline']['exact']} → {study['expanded']['exact']} of 240 fields after filtering and label cleanup",
            ),
            (
                "",
                "VIN discrepancies",
                "5 of 10 flagged automatically. The other 5 went to manual review.",
            ),
            (
                "good",
                "Matching applications",
                "9 of 10 matched automatically. One required review.",
            ),
        ],
        "Different layouts exposed errors that the original 36-page test missed.",
    ),
]
page = (
    """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LoanDoc AI · Evidence replay</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0a1b30;color:white;font-family:'Liberation Sans',Arial,sans-serif}
main{width:min(100vw,177.7778vh);margin:auto;aspect-ratio:16/9;padding:3.8% 6%;position:relative;container-type:inline-size}
header,footer{display:flex;align-items:center;justify-content:space-between}header{font-weight:700;font-size:2.2cqw}header span,footer{font-size:1.32cqw;font-weight:400;color:#b8cce0}
em{font-style:normal;color:#66dec9}section{display:none}section.on{display:block}
small{display:block;color:#66dec9;font-weight:bold;font-size:1.4cqw;letter-spacing:.18em;margin-top:4.3cqw}
h1{font-size:4cqw;letter-spacing:-.03em;margin:1cqw 0 2cqw}
article{border-radius:1cqw;overflow:hidden}
.row{display:grid;grid-template-columns:28% 72%;padding:1.6cqw 2cqw;line-height:1.35;font-size:2.05cqw;background:#f3f7fa;color:#142e49;border-bottom:1px solid #d5e1eb;align-items:center}
b{font-size:1.7cqw}span{white-space:normal}.warn{background:#ffebd8;color:#85350a}.good{color:#115344;background:#d5f3e9}
p{margin:2.3cqw 0;font-size:1.94cqw;line-height:1.35;color:#d4e4f4}
footer{position:absolute;bottom:5%;left:6%;width:88%}button{background:none;border:0;color:#d4e4f4;font:inherit;padding:.5cqw;cursor:pointer}
i{display:inline-block;width:5cqw;margin-left:.4cqw;height:.38cqw;background:#304662}
i.done{background:#66dec9}#caption{letter-spacing:.06em}#controls{margin-right:auto}
@media(max-aspect-ratio:1/1){main{margin-top:20vh}}
</style>
<main><header><div>LoanDoc <em>AI</em></div><span id="caption">SHAN LI &nbsp; / &nbsp; SYNTHETIC DATA &nbsp; / &nbsp; RECORDED RESULTS</span></header>
"""
    + "".join(screens)
    + """
<footer><div id="controls"><button onclick="move(-1)">← Back</button> <button onclick="move(1)">Next →</button></div><div id="steps"></div></footer>
</main><script>
let i=0;const slides=[...document.querySelectorAll('section')];
function show(n){i=n;slides.forEach((s,k)=>s.classList.toggle('on',k===i));document.querySelector('#steps').innerHTML=slides.map((s,k)=>'<i class="'+(k<=i?'done':'')+'"></i>').join('')}
function move(d){show((i+d+slides.length)%slides.length)}
document.addEventListener('keydown',e=>{if(e.key==='ArrowRight')move(1);if(e.key==='ArrowLeft')move(-1)});show(0)
</script></html>"""
)
(base / "LoanDoc_Review.html").write_text(page, encoding="utf-8")

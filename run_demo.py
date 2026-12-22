"""Run the unmodified OCR parser and compare three single-page PDFs."""
from pathlib import Path
from html import escape
from base64 import b64encode
import argparse
import webbrowser
import json
import fitz
from pipeline import read_scan, OUT
from new_cases import generate
from review import normalize, draft

ROOT=Path(__file__).resolve().parent
S = OUT
CSS="""
*{box-sizing:border-box}body{background:#f3f5fb;color:#142340;font:17px/1.55 system-ui,sans-serif;margin:0}
main,header{max-width:1110px;margin:auto;padding:25px 4%}header{display:flex;justify-content:space-between;align-items:center;font-weight:700;border-bottom:1px solid #cdd6e8}
header span,small{font-size:13px;letter-spacing:.09em;font-weight:700;color:#3856b6}h1{font-size:clamp(30px,4vw,44px);line-height:1.1;letter-spacing:-.04em;margin:8px 0}
h2{font-size:26px;letter-spacing:-.03em;margin:8px 0 20px}section{background:white;padding:26px;border:1px solid #d9e0ef;border-radius:18px;margin:22px 0}
td,th{text-align:left;padding:12px 8px;border-bottom:1px solid #e7ebf3}th{font-size:14px;color:#506088}
table{width:100%;white-space:nowrap;border-collapse:collapse}code,pre{font:16px/1.6 Consolas,monospace}
mark{background:#ffddca;color:#822a0a;font-weight:bold}strong{color:#a23d0c}p{color:#485b78;margin:12px 0}
summary{padding:12px 0;font-weight:650;cursor:pointer;color:#324eaf}details{border-top:1px solid #e1e6f2}
pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:16px;background:#f4f6fc;border-radius:10px}
img{width:100%;border:1px solid #d4dcee}article{display:grid;grid-template-columns:1fr 1fr;gap:20px}
article>*{min-width:0}.scroll{overflow-x:auto}label{display:block;font-weight:600;margin-top:20px}
input{width:18px;height:18px;vertical-align:middle}section:has(input:not(:checked)) .draft{display:none}
@media(max-width:780px){article{display:block}section{padding:18px}body{font-size:16px}}
"""
def image(path):
    with fitz.open(path) as doc:
        pix=doc[0].get_pixmap(dpi=110)
        return b64encode(pix.tobytes('png')).decode()

def inspect(paths, title):
    """Generate the comparison table and expandable evidence from local scans."""
    records=[]
    for path in paths:
        with fitz.open(path) as doc:
            if doc.needs_pass or doc.page_count!=1 or max(doc[0].rect.width,doc[0].rect.height)>1400:
                raise ValueError('Use three unlocked single-page test PDFs of ordinary page size.')
        records.append(read_scan(path))
    result=normalize({'docs':records})
    print(title,result['checks'])
    vins=[r['fields'].get('VIN','') for r in result['docs']]
    complete=all(len(v)==17 and v.isascii() and v.isalnum() for v in vins)
    allow=complete and all(v=='Match' for k,v in result['checks'].items() if k!='VIN')
    rows='';evidence=''
    for path,src,v in zip(paths,records,vins):
        show=''.join('<mark>'+escape(a)+'</mark>' if complete and len({x[j] for x in vins})>1 else escape(a) for j,a in enumerate(v))
        if not show:show='<strong>Missing</strong>'
        val=escape(src['fields'].get('VIN','—'))
        rows+=f'<tr><td>{escape(src["kind"])}</td><td><code>{val}</code></td><td><code>{show}</code></td></tr>'
        raw=escape('\n'.join(src['raw']))
        fields=escape(json.dumps(src['fields'],indent=2))
        evidence+=f'<details><summary>{escape(src["kind"])} · {escape(path.name)}</summary><article><div><small>SOURCE SCAN</small><img alt="Rendered test page" src="data:image/png;base64,{image(path)}"></div><div><small>OCR TEXT</small><pre>{raw}</pre><small>PARSED FIELDS</small><pre>{fields}</pre></div></article></details>'
    checks=' · '.join(f'{escape(k)} — {escape(v)}' for k,v in result['checks'].items())
    if not complete:
        note='The parser did not return three usable VINs. Check the raw OCR text against the scans. No draft is available.'
    elif result['checks']['VIN']=='Mismatch':
        note='The VINs disagree. Review the scans before requesting clarification.'
    else:note='The three extracted VINs agree. This check does not establish document authenticity.'
    follow=''
    if allow and result['checks']['VIN']=='Mismatch' and len({v[-4:] for v in vins})==2:
        try:message=draft(result)
        except (ValueError,KeyError):pass
        else:follow=f'<label><input type="checkbox" autocomplete="off"> I checked the scans and want to see the template draft.</label><div class="draft"><pre>{escape(message)}</pre><small>DRAFT ONLY · NOTHING SENT</small></div>'
    return f'<section><small>VIN CHECK &nbsp; / &nbsp; {escape(result["checks"]["VIN"].upper())}</small><h2>{escape(title)}</h2><div class="scroll"><table><tr><th>Document</th><th>Parsed VIN</th><th>Whitespace removed</th></tr>{rows}</table></div><p>{checks}</p><p><b>{note}</b></p>{evidence}{follow}</section>'

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('files',nargs='*',type=Path)
    args.add_argument('--open',action='store_true')
    opt=args.parse_args()
    if len(opt.files) not in [0,3]:args.error('Supply exactly three files or none.')
    if opt.files:
        heading='Custom test packet'
        intro='Inspect each scan alongside the text and parsed fields. Only use synthetic test records.'
        panels=inspect(opt.files,'Three supplied documents')
    else:
        generate()
        fixed=[S/'packet01_scan1.pdf',S/'packet01_scan2.pdf']
        heading='Can the parser handle a new layout?'
        intro='Both tests use the same loan agreement and bill of sale. Only the field label changes between the two new insurance scans. Expand each record to compare the page, OCR text and extracted fields.'
        panels=inspect(fixed+[S/'reordered.pdf'],'01  /  New layout with the label “VIN”')
        panels+=inspect(fixed+[S/'renamed.pdf'],'02  /  Same layout with “Vehicle identification number”')
    page=f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LoanDoc · OCR inspection</title><style>{CSS}</style><header>LoanDoc <span>LOCAL OCR &nbsp; / &nbsp; TEST DATA</span></header><main><small>SHAN LI &nbsp; / &nbsp; AUTO FINANCE PROTOTYPE</small><h1>{heading}</h1><p>{intro}</p>{panels}<p>This report contains snapshots of an OCR run. The checkboxes reveal a precomputed template and do not store decisions. No lending decision or external messaging is available.</p></main></html>"""
    OUT.mkdir(exist_ok=True)
    dest = OUT / ('Custom_Report.html' if opt.files else 'LoanDoc_Layout_Test.html')
    dest.write_text(page,encoding='utf-8')
    print(dest)
    if opt.open:webbrowser.open(dest.as_uri())

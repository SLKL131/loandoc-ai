"""Offline OCR prototype for synthetic auto-loan packets."""
from pathlib import Path
import csv
import io
import json
import os
import re
import shutil
import subprocess
import fitz
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
OUT = Path(__file__).resolve().parent / 'demo'

def tesseract_path():
    """Look for the Tesseract executable on PATH or in the standard Windows folder."""
    found = shutil.which('tesseract')
    if found:
        return found
    if os.name == 'nt':
        exe = Path(os.environ.get('ProgramFiles', 'C:\\Program Files')) / 'Tesseract-OCR' / 'tesseract.exe'
        if exe.is_file():
            return str(exe)
    raise FileNotFoundError('Install Tesseract with English language data and add it to PATH.')
TYPES = ['Loan agreement', 'Bill of sale', 'Insurance certificate']
ISSUERS = ['BAY  /  AUTO FINANCE', 'RIDGE  /  MOTORS', 'COVE  /  INSURANCE']
COLORS = ['#314fda', '#147967', '#803cbc']
NAMES = ['Avery Park', 'Jamie Lee', 'Evan Hall', 'Morgan Fox', 'Robin Diaz', 'Drew Patel', 'Kelly Wu', 'Quinn Reed', 'Riley Nash', 'Jules Green', 'Alex Kim', 'Blair Cole']

def truth(i, j):
    """Return the labels for one generated document in a synthetic packet."""
    vin = f'2ABCD57F8KX{174526 + i * 341:06d}'
    if j == 2 and i in (0, 3, 6, 9):
        vin = vin[:-2] + str((int(vin[-2]) + 7) % 10) + vin[-1]
    row = {'File': f'AL-{2048 + i}', 'Applicant': NAMES[i], 'VIN': vin}
    if j < 2:
        row['Sale price'] = '$' + f'{24800 + 350 * i:,}.00'
    else:
        row['Policy'] = f'PC-{88324 + i}'
    return row

def make_scan(i, j):
    """Create an image-only PDF from a labelled synthetic template."""
    OUT.mkdir(exist_ok=True)
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(490, 560), invariant=1)

    def label(x, y, s, size=16, font='Helvetica', ink='#15203d'):
        c.setFillColor(HexColor(ink))
        c.setFont(font, size)
        c.drawString(x, 560 - y, s)
    color = COLORS[j]
    c.setFillColor(HexColor(color))
    c.rect(0, 551, 490, 9, fill=1, stroke=0)
    label(32, 53, ISSUERS[j], 13, 'Helvetica-Bold', color)
    label(32, 107, TYPES[j], 31, 'Helvetica-Bold')
    for k, (field, val) in enumerate(truth(i, j).items()):
        y = 192 + 73 * k
        c.setStrokeColor(HexColor('#cfd6e8'))
        c.line(32, 560 - y + 41, 458, 560 - y + 41)
        label(32, y, field, 16, 'Helvetica', '#46516a')
        label(160, y, val, 18, 'Helvetica-Bold')
    c.line(32, 111, 458, 111)
    label(32, 494, 'SYNTHETIC SAMPLE    /    FOR TESTING ONLY', 12, 'Helvetica-Bold', color)
    label(32, 519, 'Fictional record. No legal or financial validity.', 12)
    c.save()
    pdf = fitz.open(stream=buf.getvalue(), filetype='pdf')
    dpi = [200, 144, 96, 72][i // 3]
    pix = pdf[0].get_pixmap(dpi=dpi)
    dest = fitz.open()
    page = dest.new_page(width=490, height=560)
    page.insert_image(page.rect, stream=pix.tobytes('png'))
    path = OUT / f'packet{i + 1:02}_scan{j + 1}.pdf'
    dest.save(path, deflate=True)
    dest.close()
    return (path, dpi)

def read_scan(path, *, denoise=False):
    """Read one page with Tesseract, preserving raw lines and token scores."""
    with fitz.open(path) as doc:
        png = doc[0].get_pixmap(dpi=180).tobytes('png')
    if denoise:
        from PIL import Image, ImageFilter
        output = io.BytesIO()
        with Image.open(io.BytesIO(png)) as src:
            src.convert('L').filter(ImageFilter.MedianFilter(3)).save(output,format='PNG')
        png=output.getvalue()
    result = subprocess.run([tesseract_path(), 'stdin', 'stdout', '-l', 'eng', '--psm', '6', 'tsv'], input=png, capture_output=True, check=True, timeout=45, env=dict(os.environ, OMP_THREAD_LIMIT='1'))
    words = csv.DictReader(io.StringIO(result.stdout.decode()), delimiter='\t', quoting=csv.QUOTE_NONE)
    lines = {}
    for w in words:
        if w['level'] != '5':
            continue
        key = tuple((w[k] for k in ['block_num', 'par_num', 'line_num']))
        lines.setdefault(key, []).append(w)
    fields, scores, text = ({}, {}, [])
    for line in lines.values():
        s = ' '.join((w['text'] for w in line))
        text.append(s)
        m = re.match('^(File|Applicant|VIN|Sale price|Policy)\\s+(.+)$', s, re.I)
        if m:
            key = next((k for k in ['File', 'Applicant', 'VIN', 'Sale price', 'Policy'] if k.lower() == m[1].lower()))
            fields[key] = m[2].strip()
            scores[key] = round(min((float(w['conf']) for w in line[len(key.split()):])), 1)
    kind = next((t for t in TYPES if t.lower() in ' '.join(text).lower()), 'Unknown')
    return dict(source=path.name, kind=kind, fields=fields, scores=scores, raw=text)

def process(pair):
    path, dpi = make_scan(*pair)
    rec = read_scan(path)
    rec['dpi'] = dpi
    return rec

def compare(rows):
    """Compare equivalent fields across a single pre-grouped packet."""
    checks = {}
    for k in ['File', 'Applicant', 'Sale price', 'VIN']:
        vals = [r['fields'].get(k, '') for r in rows if k != 'Sale price' or r['kind'] != TYPES[2]]
        checks[k] = 'Missing' if len(vals) != (2 if k == 'Sale price' else 3) or not all(vals) else 'Match' if len(set(vals)) == 1 else 'Mismatch'
    if sorted((r['kind'] for r in rows)) != sorted(TYPES):
        checks['Documents'] = 'Review'
    if any((r['kind'] == TYPES[2] and (not r['fields'].get('Policy')) for r in rows)):
        checks['Policy'] = 'Missing'
    return checks

def evaluate(packets):
    """Score the original benchmark in generation order using the generator labels."""
    errors = []
    correct_types = 0
    fields = 0
    vin_hits = 0
    false_alerts = 0
    for i, p in enumerate(packets):
        for j, r in enumerate(p['docs']):
            correct_types += int(r['kind'] == TYPES[j])
            for k, v in truth(i, j).items():
                fields += 1
                got = r['fields'].get(k, '')
                if got != v:
                    errors.append(dict(file=r['source'], field=k, expected=v, observed=got))
        if p['checks']['VIN'] == 'Mismatch':
            if truth(i, 0)['VIN'] != truth(i, 2)['VIN']:
                vin_hits += 1
            else:
                false_alerts += 1
    return dict(total=fields, exact=fields - len(errors), types=correct_types, vin_hits=vin_hits, false_alerts=false_alerts, errors=errors)
if __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=4) as pool:
        docs = list(pool.map(process, [(i, j) for i in range(len(NAMES)) for j in range(3)]))
    packets = [dict(docs=docs[n:n + 3], checks=compare(docs[n:n + 3])) for n in range(0, len(docs), 3)]
    data = dict(packets=packets, metrics=evaluate(packets))
    (OUT / 'results.json').write_text(json.dumps(data, indent=2))
    print('Raw benchmark metrics')
    print(json.dumps(data['metrics'], indent=1))

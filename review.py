"""Reproduce the comparison in the film using the saved OCR output."""
import copy
import json
import sys
from pathlib import Path
from pipeline import OUT, compare, evaluate

def normalize(packet):
    cleaned = copy.deepcopy(packet)
    for document in cleaned['docs']:
        fields = document['fields']
        if 'VIN' in fields:
            fields['VIN'] = ''.join(fields['VIN'].split())
    cleaned['checks'] = compare(cleaned['docs'])
    return cleaned

def draft(packet):
    rows = {d['kind']: d['fields'] for d in packet['docs']}
    a = rows['Loan agreement']['VIN']
    b = rows['Bill of sale']['VIN']
    c = rows['Insurance certificate']['VIN']
    if a != b or a[-4:] == c[-4:] or any(len(x) != 17 for x in [a,b,c]):
        raise ValueError('This draft requires the specific mismatch in the demonstration.')
    return (f"Hello,\n\nThe insurance certificate lists a VIN ending in {c[-4:]}. "
            f"The loan agreement and bill of sale both show {a[-4:]}.\n\n"
            "Could you confirm the correct VIN and provide an updated document if needed?"
            "\n\nThank you.")

if __name__ == '__main__':
    source = OUT / 'results.json' if '--fresh' in sys.argv else Path(__file__).with_name('benchmark.json')
    packets = json.loads(source.read_text(encoding='utf-8'))['packets']
    cleaned = [normalize(p) for p in packets]
    for label, run in [('Raw OCR', packets), ('VIN whitespace removed', cleaned)]:
        print(label, json.dumps(evaluate(run), indent=2))
    print('First packet after cleanup')
    for row in cleaned[0]['docs']:
        print(row['kind'], row['fields'])
    print(cleaned[0]['checks'])
    print('Example draft for review only. Nothing is sent.')
    print(draft(cleaned[0]))

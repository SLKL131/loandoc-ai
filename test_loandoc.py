"""Regression tests using saved OCR records. No Tesseract installation needed."""
import json
from pathlib import Path
import unittest

from pipeline import compare, evaluate
from review import draft, normalize


class LoanDocTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).with_name('benchmark.json')
        self.packets = json.loads(source.read_text(encoding='utf-8'))['packets']

    def test_benchmark(self):
        before = evaluate(self.packets)
        after = evaluate([normalize(p) for p in self.packets])
        self.assertEqual((before['exact'], before['total']), (141, 144))
        self.assertEqual((after['exact'], after['total']), (144, 144))
        self.assertEqual((before['vin_hits'], after['vin_hits']), (4, 4))
        self.assertEqual((before['false_alerts'], after['false_alerts']), (1, 0))

    def test_whitespace_is_reversible(self):
        source = self.packets[1]
        self.assertEqual(normalize(source)['checks']['VIN'], 'Match')
        self.assertIn(' ', source['docs'][0]['fields']['VIN'])

    def test_missing_value_is_not_a_match(self):
        rows = normalize(self.packets[0])['docs']
        del rows[2]['fields']['VIN']
        self.assertEqual(compare(rows)['VIN'], 'Missing')

    def test_duplicate_document_triggers_review(self):
        loan, sale, insurance = self.packets[0]['docs']
        self.assertEqual(compare([loan, loan, insurance])['Documents'], 'Review')

    def test_draft_mentions_both_endings(self):
        text = draft(normalize(self.packets[0]))
        self.assertIn('4526', text)
        self.assertIn('4596', text)

    def test_no_draft_when_vins_match(self):
        with self.assertRaises(ValueError):
            draft(normalize(self.packets[1]))


if __name__ == '__main__':
    unittest.main()

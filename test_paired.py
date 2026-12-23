import json
import unittest
from itertools import product
from pathlib import Path

from paired import EFFECTS, IDS, price_check
from vision_trial import exact, unique_vin


def saved(name):
    return json.loads((Path(__file__).parent / "evidence" / name).read_text())


class PairedTests(unittest.TestCase):
    def test_only_decimal_whitespace(self):
        self.assertEqual(price_check(["$33,231 .00", "$33,231.00"]), "same")
        self.assertEqual(price_check(["$33,231 .00", "$33,231.01"]), "different")

    def test_reject_ambiguous_prices(self):
        for value in [None, "$33,23 1.00", "$3,33.00", "$33,231", "$33,231.0O"]:
            self.assertEqual(price_check([value, value]), "unreadable")

    def test_pairing(self):
        for name, ids in [
            ("paired.json", IDS),
            ("replication.json", range(101, 121, 2)),
        ]:
            rows = saved(name)
            self.assertCountEqual(
                [(r["index"], r["effect"]) for r in rows], product(ids, EFFECTS)
            )
            for r in rows:
                a, b = (r[k]["expected"] for k in ("match", "conflict"))
                self.assertEqual(a[:-1], b[:-1])
                self.assertNotEqual(a, b)

    def test_price_evidence(self):
        for name in ["paired.json", "replication.json"]:
            for row in saved(name):
                a, b, c = row["prices"]
                self.assertEqual(price_check([a, b]), row["clean_control"])
                self.assertEqual(price_check([a, c]), row["clean_patched"])

    def test_vision_parser(self):
        vin = "2ABCD57F8KX310287"
        self.assertTrue(exact(" " + vin, vin))
        self.assertFalse(exact("VIN: " + vin, vin))
        self.assertEqual(unique_vin("VIN: " + vin), vin)
        self.assertIsNone(unique_vin(vin + " " + vin[:-1] + "2"))

    def test_same_vision_inputs(self):
        paired = {
            (r["index"], r["effect"], k == "conflict"): r[k]
            for r in saved("paired.json")
            if r["index"] in IDS[:2]
            for k in ["match", "conflict"]
        }
        for name in ["vision.json", "vision_long.json"]:
            rows = saved(name)
            self.assertCountEqual(
                [(r["index"], r["effect"], r["changed"]) for r in rows], paired.keys()
            )
            for r in rows:
                ref = paired[r["index"], r["effect"], r["changed"]]
                self.assertEqual(
                    (r["expected"], r["ocr"]), (ref["expected"], ref["observed"])
                )

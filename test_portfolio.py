import json
import unittest
from copy import deepcopy
from pathlib import Path

from langchain_core.messages import AIMessage

from extract import parse_lines
from followup import Command, config, graph_for, outstanding, scenarios, template, valid
from layout_benchmark import score


class PacketTests(unittest.TestCase):
    def test_missing_changes_with_receipts(self):
        for case, docs, expected in scenarios():
            with self.subTest(case=case):
                self.assertEqual(outstanding({"docs": docs}), expected)
                if expected:
                    self.assertTrue(valid(template(expected), expected))

    def test_uncertain_vin_requires_review(self):
        docs = deepcopy(next(scenarios())[1])
        del docs[0]["fields"]["VIN"]
        self.assertIsNone(outstanding({"docs": docs}))

    def test_cannot_request_already_received_document(self):
        self.assertFalse(
            valid(
                "Could you provide the bill of sale and insurance certificate?",
                ["bill of sale"],
            )
        )
        self.assertFalse(
            valid(
                "Could you provide the bill of sale and account details?",
                ["bill of sale"],
            )
        )

    def test_model_failure_withholds_request(self):
        def outage(_):
            raise TimeoutError()

        out = graph_for(outage).invoke({"topics": ["sale price"]}, config())
        self.assertEqual((out["route"], out["draft"]), ("manual review", ""))

    def test_one_call_per_approval(self):
        calls = []

        def ask(topics):
            calls.append(topics)
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "one",
                        "name": "draft_request",
                        "args": {"question": template(topics)},
                    }
                ],
            )

        g = graph_for(ask)
        for choice in ["approve", "reject"]:
            cfg = config()
            self.assertTrue(
                g.invoke({"topics": ["policy number"]}, cfg)["__interrupt__"]
            )
            self.assertEqual(
                bool(g.invoke(Command(resume=choice), cfg)["draft"]),
                choice == "approve",
            )
        self.assertEqual(calls, [["policy number"]] * 2)

    def test_new_labels_and_duplicates(self):
        lines = ["Vehicle identification number 123 456"]
        self.assertEqual(parse_lines(lines)["VIN"], "123456")
        self.assertEqual(parse_lines(lines + ["VIN 123456"])["VIN"], "")
        self.assertEqual(parse_lines(["Vehicle ID number: 123456"])["VIN"], "123456")

    def test_splits_do_not_overlap_and_scores_reproduce(self):
        seen = set()
        for split, size in [("development", 180), ("holdout", 60)]:
            study = json.loads(
                (Path(__file__).parent / "evidence" / (split + ".json")).read_text()
            )
            self.assertEqual(len(study["records"]), size)
            styles = {row["style"] for row in study["records"]}
            self.assertFalse(seen & styles)
            seen.update(styles)
            for key in ("baseline", "expanded"):
                self.assertEqual(study[key], score(study["records"], key == "expanded"))
        self.assertEqual(len(seen), 12)

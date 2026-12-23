import unittest

from review_graph import AIMessage, Command, build, config, fixture, samples


class TestReview(unittest.TestCase):
    def test_benchmark(self):
        graph = build(fixture)
        for i, packet in enumerate(samples(), 1):
            result = graph.invoke({"packet": packet}, config())
            self.assertEqual(
                result["status"], "pending" if i in (1, 4, 7, 10) else "match"
            )
            self.assertEqual(bool(result.get("__interrupt__")), i in (1, 4, 7, 10))

    def test_approve(self):
        g = build(fixture)
        cfg = config()
        r = g.invoke({"packet": samples()[0]}, cfg)
        self.assertIn("4526", r["draft"])
        self.assertIn("4596", r["draft"])
        self.assertEqual(
            g.invoke(Command(resume="approve"), cfg)["status"], "approved draft only"
        )

    def test_reject(self):
        g = build(fixture)
        cfg = config()
        g.invoke({"packet": samples()[0]}, cfg)
        r = g.invoke(Command(resume="reject"), cfg)
        self.assertEqual((r["status"], r["draft"]), ("rejected", ""))

    def assert_manual(self, packet, respond=fixture):
        r = build(respond).invoke({"packet": packet}, config())
        self.assertEqual((r["status"], r["draft"]), ("manual review", ""))

    def test_missing(self):
        packet = samples()[0]
        del packet["docs"][2]["fields"]["VIN"]
        self.assert_manual(packet)

    def test_duplicate(self):
        packet = samples()[0]
        packet["docs"][2] = packet["docs"][0]
        self.assert_manual(packet)

    def test_wrong_ending(self):
        self.assert_manual(samples()[0], lambda x: fixture(dict(x, insurance="0000")))

    def test_bad_output(self):
        self.assert_manual(samples()[0], lambda x: AIMessage(content="No tool call"))

    def test_model_unavailable(self):
        def failed(_):
            raise TimeoutError()

        self.assert_manual(samples()[0], failed)

    def test_only_endings(self):
        seen = []

        def record(x):
            seen.append(x)
            return fixture(x)

        build(record).invoke({"packet": samples()[0]}, config())
        self.assertEqual(seen, [{"agreement": "4526", "insurance": "4596"}])

    def test_question_guard(self):
        for question in (
            "Send payment?",
            "Can you confirm VIN 1234?",
            "Could you verify the VIN and bank account?",
            "Please verify the VIN.",
        ):

            def invalid(x):
                m = fixture(x)
                m.tool_calls[0]["args"]["question"] = question
                return m

            self.assert_manual(samples()[0], invalid)

    def test_multiple_calls(self):
        def twice(x):
            r = fixture(x)
            r.tool_calls *= 2
            return r

        self.assert_manual(samples()[0], twice)

    def test_explicit_defer(self):
        def defer(x):
            return AIMessage(
                content="",
                tool_calls=[
                    dict(id="a", name="defer_to_reviewer", args={"reason": "ambiguous"})
                ],
            )

        self.assert_manual(samples()[0], defer)


if __name__ == "__main__":
    unittest.main()

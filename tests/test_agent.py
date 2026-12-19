import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.pop("SENTRY_DSN", None)  # tests run in local/no-DSN mode

from stokwarung import agent, tools


class TestTools(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(tools.slugify("Minyak Goreng 1L"), "minyak_goreng_1l")
        self.assertEqual(tools.slugify("Gas LPG 3kg"), "gas_lpg_3kg")

    def test_supplier_price_slug_ok_display_name_breaks(self):
        self.assertGreater(tools.supplier_price("minyak_goreng_1l"), 0)
        with self.assertRaises(KeyError):
            tools.supplier_price("Minyak Goreng 1L")

    def test_ledger_summary_compact(self):
        summary = tools.ledger_summary()
        self.assertEqual(len(summary), 12)
        self.assertTrue(all(v > 0 for v in summary.values()))


class TestAgentModes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v1 = agent.run("v1")
        cls.v2 = agent.run("v2")

    def test_v1_has_broken_tool_calls_v2_has_none(self):
        self.assertGreater(self.v1["tool_errors"], 0)
        self.assertEqual(self.v2["tool_errors"], 0)

    def test_v2_uses_far_fewer_tokens(self):
        self.assertLess(self.v2["total_tokens"], self.v1["total_tokens"] * 0.5)

    def test_v2_fewer_model_and_tool_calls(self):
        self.assertLess(self.v2["model_calls"], self.v1["model_calls"])
        self.assertLess(self.v2["tool_calls"], self.v1["tool_calls"])

    def test_v2_order_complete_v1_order_empty(self):
        # v1 never gets a price (broken tool), so its order is empty:
        # the agent "ran fine" but produced nothing useful.
        self.assertEqual(self.v1["order_lines"], [])
        self.assertGreaterEqual(len(self.v2["order_lines"]), 5)
        self.assertIn("Total: Rp", self.v2["order_text"])

    def test_span_tree_shape(self):
        for run in (self.v1, self.v2):
            ops = [s["op"] for s in run["spans"]]
            self.assertIn("gen_ai.invoke_agent", ops)
            self.assertIn("gen_ai.chat", ops)
            self.assertIn("gen_ai.execute_tool", ops)
            root = [s for s in run["spans"] if s["op"] == "gen_ai.invoke_agent"][0]
            self.assertIsNone(root["parent"])
            self.assertIn("gen_ai.usage.total_tokens", root["attributes"])
            chats = [s for s in run["spans"] if s["op"] == "gen_ai.chat"]
            for c in chats:
                self.assertIn("gen_ai.usage.input_tokens", c["attributes"])
                self.assertEqual(c["parent"], root["name"])  # sibling of tools

    def test_error_spans_carry_error_type(self):
        errors = [s for s in self.v1["spans"] if s["status"] == "error"]
        self.assertTrue(errors)
        self.assertTrue(all(s["attributes"].get("error.type") == "KeyError"
                            for s in errors))

    def test_no_dsn_local_mode(self):
        self.assertEqual(self.v2["tracing_backend"], "local")


if __name__ == "__main__":
    unittest.main()

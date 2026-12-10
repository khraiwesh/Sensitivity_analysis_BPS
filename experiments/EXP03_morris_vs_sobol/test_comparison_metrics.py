import math
import unittest

from budget import budget, theoretical_combined_extension, theoretical_extension
from comparison_metrics import compare_scores


class ComparisonTests(unittest.TestCase):
    def test_ties_negative_indices_and_pairwise_agreement(self):
        actual = compare_scores({"a": 1, "b": 1, "c": -0.02},
                                {"a": 1, "b": 1, "c": -0.01})
        result = actual["comparison"]
        self.assertEqual(result["top_k"]["1"]["left"], ["a", "b"])
        self.assertEqual(result["top_k"]["1"]["jaccard"], 1)
        self.assertTrue(result["full_ranking_agreement"])
        self.assertEqual(result["pairwise_order_agreement"], 1)
        self.assertLess(result["left_ranking"][-1]["score"], 0)

    def test_undefined_and_constant(self):
        self.assertIsNone(compare_scores({"a": None}, {"a": 0})["comparison"])
        constant = compare_scores({"a": 0, "b": 0}, {"a": 1, "b": 2})
        self.assertIsNone(constant["comparison"]["spearman"])
        with self.assertRaises(ValueError):
            compare_scores({"a": math.nan}, {"a": 1})
        with self.assertRaises(ValueError):
            compare_scores({"a": 1}, {"b": 1})

    def test_budget_counts(self):
        self.assertEqual(budget("sobol", 4, 1)["total"], 60)
        self.assertEqual(budget("morris", 2, 1)["total"], 26)
        self.assertEqual(budget("sobol", 2048, 3, 3, 3)["total"], 829440)
        self.assertEqual(budget("morris", 40, 1, 4, 3)["total"], 6240)
        self.assertEqual(budget("sobol", 32, 1, 4, 3)["total"], 5760)
        self.assertEqual(budget("sobol", 2048, 3, 4, 3)["total"], 1105920)
        with self.assertRaises(ValueError):
            budget("sobol", 3, 1)
        extension = theoretical_extension("sobol", 16, 32, 3)
        self.assertEqual(extension["with_gateway"], 384)
        self.assertEqual(extension["without_gateway"], 336)
        self.assertEqual(extension["total"], 720)
        with self.assertRaises(ValueError):
            theoretical_extension("morris", 40, 20, 1)

    def test_combined_sample_and_replication_budget(self):
        result = theoretical_combined_extension("sobol", 4, 1, 8, 3, 5, 3)
        self.assertEqual((result["reusable"], result["total"]), (900, 4500))
        self.assertEqual(theoretical_combined_extension("morris", 40, 1, 40, 3, 5, 3)["total"], 15600)
        for size, replications in ((4, 1), (2, 3), (8, 0)):
            with self.subTest(size=size, replications=replications), self.assertRaises(ValueError):
                theoretical_combined_extension("sobol", 4, 1, size, replications)


if __name__ == "__main__":
    unittest.main()

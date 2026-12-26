import copy
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.compare import compare, main


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parents[1] / "evaluation/results.json"
        self.baseline = json.loads(path.read_text(encoding="utf-8"))
        self.candidate = copy.deepcopy(self.baseline)
        self.rows = self.candidate["models"]["hybrid"]["per_profile"]

    def test_profile_order_does_not_matter(self):
        self.rows.reverse()
        self.assertEqual(compare(self.baseline, self.candidate),
                         (0, "Compared 8 model/profile pairs; 0 metric regressions."))

    def test_loss_cannot_hide_behind_a_matching_mean(self):
        rows = self.baseline["models"]["hybrid"]["per_profile"]
        rows[0]["mrr_at_5"] = 0.5
        self.rows[1]["mrr_at_5"] = 0.5
        losses, message = compare(self.baseline, self.candidate)
        self.assertEqual(losses, 1)
        self.assertIn("hybrid/frontend: mrr_at_5 1 -> 0.5 (REGRESSION)", message)
        self.assertIn("hybrid/java-backend: mrr_at_5 0.5 -> 1 (improvement)", message)

    def test_top_five_change_with_identical_scores_is_visible(self):
        self.rows[0]["top_5"][-1] = "other"
        losses, message = compare(self.baseline, self.candidate)
        self.assertEqual(losses, 0)
        self.assertIn("hybrid/java-backend: top_5", message)

    def test_incompatible_reports_are_rejected(self):
        for field in ("dataset", "profiles", "listings"):
            with self.subTest(field=field):
                changed = {**self.baseline, field: "different"}
                with self.assertRaises(ValueError):
                    compare(self.baseline, changed)
        self.rows[0]["profile"] = "unseen"
        with self.assertRaisesRegex(ValueError, "IDs differ"):
            compare(self.baseline, self.candidate)
        self.rows[0]["profile"] = self.rows[1]["profile"]
        with self.assertRaisesRegex(ValueError, "duplicate profile"):
            compare(self.baseline, self.candidate)

    def test_invalid_scores_and_duplicate_ids_are_rejected(self):
        for score in (True, -1, float("nan"), float("inf"), 1.01, "1"):
            with self.subTest(score=score):
                self.rows[0]["recall_at_5"] = score
                with self.assertRaisesRegex(ValueError, "invalid recall_at_5"):
                    compare(self.baseline, self.candidate)
        self.rows[0]["recall_at_5"] = 1
        self.rows[0]["top_5"] = ["a", "a"]
        with self.assertRaisesRegex(ValueError, "invalid top_5"):
            compare(self.baseline, self.candidate)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            before, after = Path(folder) / "before.json", Path(folder) / "after.json"
            before.write_text(json.dumps(self.baseline))
            after.write_text(json.dumps(self.candidate))
            self.assertEqual(main([str(before), str(after)]), 0)
            self.rows[0]["ndcg_at_5"] = 0.0
            after.write_text(json.dumps(self.candidate))
            self.assertEqual(main([str(before), str(after)]), 1)
            after.write_text("not JSON")
            self.assertEqual(main([str(before), str(after)]), 2)

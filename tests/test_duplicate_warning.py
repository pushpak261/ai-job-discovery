import unittest

from examples.duplicate_warning import run_example


class DuplicateWarningExampleTests(unittest.TestCase):
    def test_second_copy_adds_a_warning_without_changing_the_rank(self):
        before, after = run_example()
        self.assertEqual((before["input_count"], before["unique_count"]), (4, 3))
        self.assertEqual(before["results"][0]["id"], "demo-1")
        self.assertEqual(before["results"][0]["source_ids"], ["demo-1", "demo-2"])
        self.assertEqual(before["results"][0]["listing_risk"]["score"], 0)
        self.assertEqual(after["results"][0]["listing_risk"],
                         {"score": 60, "signals": ["Upfront payment language"]})
        self.assertEqual(before["results"][1:], after["results"][1:])
        self.assertEqual(before["results"][0]["similarity"], after["results"][0]["similarity"])
        self.assertEqual(run_example(), (before, after))

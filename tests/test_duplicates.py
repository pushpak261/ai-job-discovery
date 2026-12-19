import unittest
from itertools import permutations

from job_discovery.pipeline import shortlist


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        self.profile = {"skills": ["Java"]}
        self.job = dict(id="a", title="Java Developer", company="Example",
                        location="Pune", skills=["Java"], description="Build services")

    def rank(self, *jobs):
        return shortlist(list(jobs), self.profile)

    def test_every_permutation_has_same_rank_evidence_and_warnings(self):
        duplicate = dict(self.job, id="b", title=" JAVA   developer ",
                         description="Registration fee", application_status="applied")
        other = dict(self.job, id="c", location="Mumbai")
        expected = self.rank(self.job, duplicate, other)
        for batch in permutations([self.job, duplicate, other]):
            self.assertEqual(self.rank(*batch), expected)
        self.assertEqual(expected["unique_count"], 2)
        row = expected["results"][0]
        self.assertEqual(row["source_ids"], ["a", "b"])
        self.assertEqual(row["listing_risk"]["score"], 60)
        self.assertEqual(row["evidence"]["recommendation"], "already_in_progress")

    def test_each_rule_counts_once_across_sources(self):
        first = dict(self.job, description="WhatsApp")
        second = dict(self.job, id="b", description="Telegram and registration fee")
        row = self.rank(first, second)["results"][0]
        self.assertEqual(row["listing_risk"]["score"], 80)

    def test_phrases_cannot_span_two_descriptions(self):
        row = self.rank(dict(self.job, description="registration"),
                        dict(self.job, id="b", description="fee"))["results"][0]
        self.assertEqual(row["listing_risk"]["score"], 0)

    def test_reused_source_id_has_stable_tie_break(self):
        other = dict(self.job, skills=["Python"], description="Python")
        self.assertEqual(self.rank(self.job, other), self.rank(other, self.job))

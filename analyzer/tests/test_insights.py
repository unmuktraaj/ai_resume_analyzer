from types import SimpleNamespace

from django.test import SimpleTestCase

from analyzer.services.insights import build_insights


def item(pk, job, score, missing):
    return SimpleNamespace(pk=pk, job_id=job, score=score, missing_skills=missing)


class InsightsTests(SimpleTestCase):
    def test_no_analyses_gives_nothing(self):
        self.assertIsNone(build_insights([]))

    def test_newest_result_per_job_wins(self):
        result = build_insights([item(3, 1, 83, []), item(2, 2, 40, ["Docker"]), item(1, 1, 56, ["Docker"])])
        self.assertEqual(result['job_count'], 2)
        self.assertEqual(result['best'].pk, 3)
        self.assertEqual(result['weakest'].pk, 2)
        self.assertEqual(result['latest'].pk, 3)

    def test_skills_missing_from_several_jobs_are_ranked(self):
        result = build_insights([
            item(3, 3, 50, ["Docker", "Go"]),
            item(2, 2, 40, ["Docker", "AWS"]),
            item(1, 1, 60, ["AWS", "Docker"]),
        ])
        self.assertEqual(result['skills'], [{'name': 'Docker', 'jobs': 3}, {'name': 'AWS', 'jobs': 2}])
        self.assertIsNone(result['focus'])

    def test_single_job_focuses_on_its_missing_skills(self):
        result = build_insights([item(1, 1, 56, ["Docker", "AWS", "Go", "Rust", "Zig"])])
        self.assertIsNone(result['weakest'])
        self.assertEqual(result['focus']['skills'], ["Docker", "AWS", "Go", "Rust"])

    def test_no_shared_skill_focuses_on_the_weakest_job(self):
        result = build_insights([item(2, 2, 70, ["Go"]), item(1, 1, 30, ["Docker"])])
        self.assertEqual(result['skills'], [])
        self.assertEqual(result['focus']['analysis'].pk, 1)

    def test_nothing_missing(self):
        result = build_insights([item(1, 1, 90, [])])
        self.assertEqual(result['focus']['skills'], [])
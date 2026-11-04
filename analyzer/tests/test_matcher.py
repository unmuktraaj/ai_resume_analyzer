from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase

from analyzer.models import JobDescription, Resume
from analyzer.services.matcher import run_analysis, text_similarity


class TextSimilarityTests(TestCase):
    def test_identical_texts_score_high(self):
        self.assertGreater(text_similarity("python django developer", "python django developer"), 0.9)

    def test_empty_text_scores_zero(self):
        self.assertEqual(text_similarity("", "python"), 0.0)

    def test_only_stop_words_does_not_crash(self):
        self.assertEqual(text_similarity("the and of", "the and of"), 0.0)


class RunAnalysisTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('tester', password='pass12345')
        self.resume = Resume(
            owner=self.user,
            extracted_text="Python Django SQL",
            skills=["Django", "Python", "SQL"],
            status=Resume.Status.PROCESSED,
        )
        self.resume.file.save('r.pdf', ContentFile(b'x'), save=False)
        self.resume.save()
        self.addCleanup(self.resume.file.delete, False)

    def test_matched_and_missing_skills(self):
        job = JobDescription.objects.create(
            owner=self.user, text="Need Python and AWS", skills=["AWS", "Python"]
        )
        analysis = run_analysis(self.resume, job)
        self.assertEqual(analysis.matched_skills, ["Python"])
        self.assertEqual(analysis.missing_skills, ["AWS"])
        self.assertEqual(analysis.skill_score, 50.0)

    def test_score_is_between_0_and_100(self):
        job = JobDescription.objects.create(
            owner=self.user, text="Python Django SQL", skills=["Django", "Python", "SQL"]
        )
        analysis = run_analysis(self.resume, job)
        self.assertGreaterEqual(analysis.score, 0)
        self.assertLessEqual(analysis.score, 100)

    def test_job_without_known_skills_uses_similarity_only(self):
        job = JobDescription.objects.create(
            owner=self.user, text="Python Django SQL", skills=[]
        )
        analysis = run_analysis(self.resume, job)
        self.assertEqual(analysis.skill_score, 0.0)
        self.assertEqual(analysis.score, analysis.similarity_score)
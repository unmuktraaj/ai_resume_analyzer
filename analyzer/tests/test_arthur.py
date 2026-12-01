from django.urls import reverse

from analyzer.models import Analysis, JobDescription

from . import test_views


class ArthurTests(test_views.ViewTestBase):
    def setUp(self):
        super().setUp()
        self.client.login(username='alice', password='pass12345')
        self.coach_url = reverse('analyzer:coach', args=[self.analysis.pk])

    def test_dashboard_shows_next_steps_and_arthur_link(self):
        response = self.client.get(reverse('analyzer:dashboard'))
        self.assertContains(response, "Next steps")
        self.assertContains(response, self.coach_url + "?ask=learn_first")

    def test_dashboard_hides_next_steps_without_analyses(self):
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        response = self.client.get(reverse('analyzer:dashboard'))
        self.assertNotContains(response, "Next steps")

    def test_dashboard_lists_skills_missing_from_several_jobs(self):
        for i in range(2):
            job = JobDescription.objects.create(owner=self.alice, text=f"job {i}", skills=["Docker"])
            Analysis.objects.create(
                resume=self.resume, job=job, score=40, skill_score=0, similarity_score=10,
                matched_skills=[], missing_skills=["Docker"],
            )
        response = self.client.get(reverse('analyzer:dashboard'))
        self.assertContains(response, "missing from 2 of 3 jobs")

    def test_coach_page_is_named_arthur(self):
        response = self.client.get(self.coach_url)
        self.assertContains(response, "Arthur")

    def test_known_starter_is_prefilled(self):
        response = self.client.get(self.coach_url + "?ask=learn_first")
        self.assertContains(response, "Which missing skill should I learn first?")

    def test_unknown_starter_is_ignored(self):
        response = self.client.get(self.coach_url + "?ask=zzz_unknown")
        self.assertNotContains(response, "zzz_unknown")
from django.core.files.base import ContentFile
from django.urls import reverse

from analyzer.models import TailoredResume

from . import test_views

FEEDBACK = {
    "summary": "Good fit overall.",
    "strengths": ["Python"],
    "gaps": ["AWS"],
    "suggestions": [{"section": "Skills", "advice": "Add AWS if you have used it."}],
    "extra_job_skills": ["Kafka"],
}


class PageRenderTests(test_views.ViewTestBase):
    def setUp(self):
        super().setUp()
        self.client.login(username='alice', password='pass12345')

    def test_dashboard_renders(self):
        response = self.client.get(reverse('analyzer:dashboard'))
        self.assertContains(response, "Your resumes")

    def test_history_renders(self):
        response = self.client.get(reverse('analyzer:history'))
        self.assertContains(response, "Analysis history")

    def test_resume_page_renders(self):
        response = self.client.get(reverse('analyzer:result', args=[self.resume.pk]))
        self.assertContains(response, "Skills we found")

    def test_match_page_renders(self):
        response = self.client.get(reverse('analyzer:match', args=[self.resume.pk]))
        self.assertContains(response, "Match with a job")

    def test_analysis_page_shows_feedback_and_downloads(self):
        self.analysis.ai_feedback = FEEDBACK
        self.analysis.save()
        tailored = TailoredResume(analysis=self.analysis, added_skills=["AWS"])
        tailored.file.save("t.docx", ContentFile(b"x"), save=True)
        self.addCleanup(tailored.file.delete, False)
        response = self.client.get(reverse('analyzer:analysis', args=[self.analysis.pk]))
        self.assertContains(response, "Good fit overall.")
        self.assertContains(response, reverse('analyzer:tailored_download', args=[tailored.pk]))
        self.assertContains(response, "Add AWS if you have used it.")
from unittest.mock import patch

from django.urls import reverse

from analyzer.services import ai_analysis
from analyzer.services.ai_client import AIError

from . import test_views

VALID = {
    "summary": "Good fit.",
    "strengths": ["Python"],
    "gaps": ["AWS"],
    "suggestions": [{"section": "Skills", "advice": "Add AWS if you have used it."}],
    "extra_job_skills": ["Kafka"],
}


class GetAIFeedbackTests(test_views.ViewTestBase):
    @patch('analyzer.services.ai_analysis.generate_json', return_value=VALID)
    def test_returns_validated_feedback(self, mocked):
        result = ai_analysis.get_ai_feedback(self.analysis)
        self.assertEqual(result['summary'], "Good fit.")
        self.assertIn("<resume>", mocked.call_args[0][0])

    @patch('analyzer.services.ai_analysis.generate_json', return_value={"summary": "x"})
    def test_incomplete_answer_raises(self, _):
        with self.assertRaises(AIError):
            ai_analysis.get_ai_feedback(self.analysis)


class AnalysisAIViewTests(test_views.ViewTestBase):
    def url(self):
        return reverse('analyzer:analysis_ai', args=[self.analysis.pk])

    @patch('analyzer.views.get_ai_feedback', return_value=VALID)
    def test_owner_saves_feedback(self, _):
        self.client.login(username='alice', password='pass12345')
        self.client.post(self.url())
        self.analysis.refresh_from_db()
        self.assertEqual(self.analysis.ai_feedback['summary'], "Good fit.")

    @patch('analyzer.views.get_ai_feedback', side_effect=AIError("The AI is busy."))
    def test_ai_failure_shows_message_and_saves_nothing(self, _):
        self.client.login(username='alice', password='pass12345')
        response = self.client.post(self.url(), follow=True)
        self.assertContains(response, "The AI is busy.")
        self.analysis.refresh_from_db()
        self.assertIsNone(self.analysis.ai_feedback)

    @patch('analyzer.views.get_ai_feedback', return_value=VALID)
    def test_other_user_gets_404(self, _):
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.post(self.url()).status_code, 404)

    def test_get_is_not_allowed(self):
        self.client.login(username='alice', password='pass12345')
        self.assertEqual(self.client.get(self.url()).status_code, 405)
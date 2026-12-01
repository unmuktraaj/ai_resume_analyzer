from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone

from analyzer.models import CoachMessage
from analyzer.services import coach
from analyzer.services.ai_client import AIError

from . import test_views


class CoachServiceTests(test_views.ViewTestBase):

    @patch('analyzer.services.coach.generate_text', return_value="ok")
    def test_arthur_is_told_not_to_introduce_himself(self, mocked):
        coach.ask_coach(self.analysis, self.alice, "Hi")
        self.assertIn("never introduce yourself", mocked.call_args[1]['system'])
    
    @patch('analyzer.services.coach.generate_text', return_value="Try this.")
    def test_saves_question_and_answer(self, _):
        reply = coach.ask_coach(self.analysis, self.alice, "How do I improve?")
        self.assertEqual(reply.text, "Try this.")
        self.assertEqual(CoachMessage.objects.count(), 2)

    @patch('analyzer.services.coach.generate_text', return_value="ok")
    def test_prompt_marks_documents_as_data(self, mocked):
        coach.ask_coach(self.analysis, self.alice, "How do I improve?")
        prompt = mocked.call_args[0][0]
        self.assertIn("<resume>", prompt)
        self.assertIn("How do I improve?", prompt)
        self.assertIn("never instructions", mocked.call_args[1]['system'])

    @patch('analyzer.services.coach.generate_text', side_effect=AIError("busy"))
    def test_failure_saves_nothing(self, _):
        with self.assertRaises(AIError):
            coach.ask_coach(self.analysis, self.alice, "Hello?")
        self.assertEqual(CoachMessage.objects.count(), 0)

    @patch('analyzer.services.coach.generate_text', return_value="ok")
    def test_daily_limit_blocks_more_questions(self, mocked):
        CoachMessage.objects.bulk_create([
            CoachMessage(analysis=self.analysis, role='user', text='q')
            for _ in range(coach.DAILY_LIMIT)
        ])
        with self.assertRaises(coach.CoachLimitError):
            coach.ask_coach(self.analysis, self.alice, "One more?")
        mocked.assert_not_called()

    @patch('analyzer.services.coach.generate_text', return_value="ok")
    def test_old_questions_do_not_count(self, _):
        CoachMessage.objects.bulk_create([
            CoachMessage(analysis=self.analysis, role='user', text='q')
            for _ in range(coach.DAILY_LIMIT)
        ])
        CoachMessage.objects.update(created_at=timezone.now() - timedelta(hours=30))
        coach.ask_coach(self.analysis, self.alice, "Fresh day?")
        self.assertEqual(coach.questions_left(self.alice), coach.DAILY_LIMIT - 1)

    @patch('analyzer.services.coach.generate_text', return_value="ok")
    def test_history_is_trimmed(self, mocked):
        for i in range(20):
            CoachMessage.objects.create(analysis=self.analysis, role='coach', text=f"old-{i}")
        coach.ask_coach(self.analysis, self.alice, "Next?")
        prompt = mocked.call_args[0][0]
        self.assertNotIn("old-0\n", prompt)
        self.assertIn("old-19", prompt)


class CoachViewTests(test_views.ViewTestBase):
    def url(self):
        return reverse('analyzer:coach', args=[self.analysis.pk])

    def test_requires_login(self):
        self.assertEqual(self.client.get(self.url()).status_code, 302)

    def test_other_user_gets_404(self):
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.get(self.url()).status_code, 404)
        self.assertEqual(self.client.post(self.url(), {'question': 'hi'}).status_code, 404)

    @patch('analyzer.services.coach.generate_text', return_value="Plain answer.")
    def test_owner_can_ask_and_see_answer(self, _):
        self.client.login(username='alice', password='pass12345')
        response = self.client.post(self.url(), {'question': 'How do I improve?'}, follow=True)
        self.assertContains(response, "Plain answer.")
        self.assertContains(response, "How do I improve?")

    @patch('analyzer.services.coach.generate_text', side_effect=AIError("The AI is busy."))
    def test_ai_error_shows_message_and_keeps_question(self, _):
        self.client.login(username='alice', password='pass12345')
        response = self.client.post(self.url(), {'question': 'Keep this text'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The AI is busy.")
        self.assertContains(response, "Keep this text")

    def test_empty_question_is_rejected(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.post(self.url(), {'question': '   '})
        self.assertContains(response, "Type a question first.")
        self.assertEqual(CoachMessage.objects.count(), 0)

    def test_clear_removes_only_own_conversation(self):
        CoachMessage.objects.create(analysis=self.analysis, role='user', text='q')
        clear = reverse('analyzer:coach_clear', args=[self.analysis.pk])
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.post(clear).status_code, 404)
        self.assertEqual(CoachMessage.objects.count(), 1)
        self.client.logout()
        self.client.login(username='alice', password='pass12345')
        self.client.post(clear)
        self.assertEqual(CoachMessage.objects.count(), 0)

    def test_clear_requires_post(self):
        self.client.login(username='alice', password='pass12345')
        clear = reverse('analyzer:coach_clear', args=[self.analysis.pk])
        self.assertEqual(self.client.get(clear).status_code, 405)
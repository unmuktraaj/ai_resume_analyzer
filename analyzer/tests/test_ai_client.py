from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings

from analyzer.services import ai_client


@override_settings(GEMINI_API_KEY='', GEMINI_MODEL='')
class AIConfigTests(SimpleTestCase):
    def test_missing_config_raises(self):
        with self.assertRaises(ai_client.AIError):
            ai_client.generate_text("hi")


@override_settings(GEMINI_API_KEY='k', GEMINI_MODEL='m', AI_TIMEOUT_SECONDS=5)
class AIResponseTests(SimpleTestCase):
    @patch('analyzer.services.ai_client.genai.Client')
    def test_returns_trimmed_text(self, client_cls):
        client_cls.return_value.models.generate_content.return_value = MagicMock(text=' hello ')
        self.assertEqual(ai_client.generate_text("hi"), "hello")

    @patch('analyzer.services.ai_client.genai.Client')
    def test_json_is_parsed(self, client_cls):
        client_cls.return_value.models.generate_content.return_value = MagicMock(text='{"a": 1}')
        self.assertEqual(ai_client.generate_json("hi"), {"a": 1})

    @patch('analyzer.services.ai_client.genai.Client')
    def test_invalid_json_raises(self, client_cls):
        client_cls.return_value.models.generate_content.return_value = MagicMock(text='not json')
        with self.assertRaises(ai_client.AIError):
            ai_client.generate_json("hi")
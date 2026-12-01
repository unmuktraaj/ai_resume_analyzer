from django.template.loader import render_to_string
from django.test import TestCase


class ErrorPageTests(TestCase):
    def test_missing_page_uses_our_404(self):
        response = self.client.get('/no-such-page/')
        self.assertContains(response, "We can’t find that page", status_code=404)

    def test_500_page_renders_on_its_own(self):
        html = render_to_string('500.html')
        self.assertIn("Something went wrong", html)

    def test_400_page_renders_on_its_own(self):
        html = render_to_string('400.html')
        self.assertIn("That request didn’t work", html)
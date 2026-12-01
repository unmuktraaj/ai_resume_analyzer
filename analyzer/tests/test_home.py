from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class HomeTests(TestCase):
    def setUp(self):
        User.objects.create_user('alice', password='pass12345')

    def test_anonymous_sees_landing_page(self):
        response = self.client.get(reverse('analyzer:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Upload your resume")

    def test_logged_in_user_goes_to_dashboard(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('analyzer:home'))
        self.assertRedirects(response, reverse('analyzer:dashboard'))

    def test_upload_page_has_dropzone(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('analyzer:upload'))
        self.assertContains(response, 'id="dropzone"')
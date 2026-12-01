import os
import tempfile

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from analyzer.models import Analysis, JobDescription, Resume, TailoredResume


class AccountTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        ctx = override_settings(MEDIA_ROOT=media.name)
        ctx.enable()
        self.addCleanup(ctx.disable)

        self.alice = User.objects.create_user('alice', password='pass12345')
        self.bob = User.objects.create_user('bob', password='pass12345')
        self.alice_resume, self.alice_analysis = self.make_data(self.alice)
        self.bob_resume, self.bob_analysis = self.make_data(self.bob)

    def make_data(self, owner):
        resume = Resume(
            owner=owner, extracted_text="Python", skills=["Python"],
            status=Resume.Status.PROCESSED,
        )
        resume.file.save("r.docx", ContentFile(b"x"), save=False)
        resume.save()
        job = JobDescription.objects.create(owner=owner, text="Python", skills=["Python"])
        analysis = Analysis.objects.create(
            resume=resume, job=job, score=50, skill_score=50, similarity_score=50,
            matched_skills=["Python"], missing_skills=[],
        )
        tailored = TailoredResume(analysis=analysis, added_skills=["Docker"])
        tailored.file.save("t.docx", ContentFile(b"x"), save=True)
        return resume, analysis

    def test_account_page_requires_login(self):
        self.assertEqual(self.client.get(reverse('analyzer:account')).status_code, 302)

    def test_account_page_shows_the_user(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('analyzer:account'))
        self.assertContains(response, "alice")

    def test_delete_requires_post(self):
        self.client.login(username='alice', password='pass12345')
        self.assertEqual(self.client.get(reverse('analyzer:account_delete')).status_code, 405)

    def test_wrong_confirmation_deletes_nothing(self):
        self.client.login(username='alice', password='pass12345')
        self.client.post(reverse('analyzer:account_delete'), {'confirm_username': 'nope'})
        self.assertTrue(User.objects.filter(username='alice').exists())
        self.assertEqual(Resume.objects.filter(owner=self.alice).count(), 1)

    def test_delete_removes_everything_for_that_user_only(self):
        resume_path = self.alice_resume.file.path
        tailored_path = TailoredResume.objects.get(analysis=self.alice_analysis).file.path
        bob_path = self.bob_resume.file.path
        self.client.login(username='alice', password='pass12345')
        self.client.post(reverse('analyzer:account_delete'), {'confirm_username': 'alice'})

        self.assertFalse(User.objects.filter(username='alice').exists())
        self.assertEqual(Resume.objects.filter(pk=self.alice_resume.pk).count(), 0)
        self.assertEqual(Analysis.objects.filter(pk=self.alice_analysis.pk).count(), 0)
        self.assertEqual(JobDescription.objects.filter(text="Python").count(), 1)  # only bob's
        self.assertFalse(os.path.exists(resume_path))
        self.assertFalse(os.path.exists(tailored_path))
        self.assertTrue(User.objects.filter(username='bob').exists())
        self.assertTrue(os.path.exists(bob_path))

    def test_user_is_logged_out_after_deleting(self):
        self.client.login(username='alice', password='pass12345')
        self.client.post(reverse('analyzer:account_delete'), {'confirm_username': 'alice'})
        response = self.client.get(reverse('analyzer:dashboard'))
        self.assertEqual(response.status_code, 302)

    def test_password_change_works(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.post(reverse('analyzer:password_change'), {
            'old_password': 'pass12345',
            'new_password1': 'new-pass-98765',
            'new_password2': 'new-pass-98765',
        })
        self.assertRedirects(response, reverse('analyzer:password_change_done'))
        self.client.logout()
        self.assertTrue(self.client.login(username='alice', password='new-pass-98765'))
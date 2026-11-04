from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase
from django.urls import reverse

from analyzer.models import Analysis, JobDescription, Resume


def make_resume(owner):
    resume = Resume(
        owner=owner,
        extracted_text="Python",
        skills=["Python"],
        status=Resume.Status.PROCESSED,
    )
    resume.file.save('r.pdf', ContentFile(b'x'), save=False)
    resume.save()
    return resume


def make_analysis(resume):
    job = JobDescription.objects.create(owner=resume.owner, text="Python", skills=["Python"])
    return Analysis.objects.create(
        resume=resume, job=job, score=50, skill_score=50, similarity_score=50,
        matched_skills=["Python"], missing_skills=[],
    )


class ViewTestBase(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='pass12345')
        self.bob = User.objects.create_user('bob', password='pass12345')
        self.resume = make_resume(self.alice)
        self.addCleanup(self.resume.file.delete, False)
        self.analysis = make_analysis(self.resume)


class LoginRequiredTests(ViewTestBase):
    def test_pages_redirect_anonymous_users_to_login(self):
        urls = [
            reverse('analyzer:upload'),
            reverse('analyzer:dashboard'),
            reverse('analyzer:history'),
            reverse('analyzer:result', args=[self.resume.pk]),
            reverse('analyzer:analysis', args=[self.analysis.pk]),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn(reverse('analyzer:login'), response.url)


class PrivacyTests(ViewTestBase):
    def test_owner_can_view_own_analysis(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('analyzer:analysis', args=[self.analysis.pk]))
        self.assertEqual(response.status_code, 200)

    def test_other_user_gets_404_for_analysis(self):
        self.client.login(username='bob', password='pass12345')
        response = self.client.get(reverse('analyzer:analysis', args=[self.analysis.pk]))
        self.assertEqual(response.status_code, 404)

    def test_other_user_gets_404_for_resume(self):
        self.client.login(username='bob', password='pass12345')
        response = self.client.get(reverse('analyzer:result', args=[self.resume.pk]))
        self.assertEqual(response.status_code, 404)

    def test_history_shows_only_own_analyses(self):
        self.client.login(username='bob', password='pass12345')
        response = self.client.get(reverse('analyzer:history'))
        self.assertEqual(len(response.context['analyses']), 0)

    def test_other_user_cannot_delete_resume(self):
        self.client.login(username='bob', password='pass12345')
        response = self.client.post(reverse('analyzer:delete_resume', args=[self.resume.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Resume.objects.filter(pk=self.resume.pk).exists())


class DeleteTests(ViewTestBase):
    def test_delete_requires_post(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('analyzer:delete_resume', args=[self.resume.pk]))
        self.assertEqual(response.status_code, 405)

    def test_owner_can_delete_analysis_and_orphan_job(self):
        self.client.login(username='alice', password='pass12345')
        self.client.post(reverse('analyzer:delete_analysis', args=[self.analysis.pk]))
        self.assertFalse(Analysis.objects.filter(pk=self.analysis.pk).exists())
        self.assertEqual(JobDescription.objects.count(), 0)

    def test_owner_can_delete_resume_and_its_analyses(self):
        self.client.login(username='alice', password='pass12345')
        self.client.post(reverse('analyzer:delete_resume', args=[self.resume.pk]))
        self.assertFalse(Resume.objects.filter(pk=self.resume.pk).exists())
        self.assertEqual(Analysis.objects.count(), 0)


class UploadValidationTests(ViewTestBase):
    def test_rejects_txt_files(self):
        self.client.login(username='alice', password='pass12345')
        before = Resume.objects.count()
        txt = ContentFile(b'hello', name='notes.txt')
        response = self.client.post(reverse('analyzer:upload'), {'file': txt})
        self.assertEqual(response.status_code, 200)  # form shown again with an error
        self.assertEqual(Resume.objects.count(), before)
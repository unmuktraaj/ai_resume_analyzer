import io
import os
import tempfile
from pathlib import Path

import docx
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from analyzer.models import Analysis, JobDescription, Resume, TailoredResume
from analyzer.services.docx_preview import PreviewError, render_docx_html

from .test_tailor import build_docx


def docx_bytes(paragraphs):
    d = docx.Document()
    for text in paragraphs:
        d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    buf.seek(0)
    return buf


class PreviewRenderTests(SimpleTestCase):
    def test_escapes_html(self):
        out = render_docx_html(docx_bytes(["<script>alert(1)</script>"]))
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)

    def test_highlights_only_changed_paragraphs(self):
        base = docx_bytes(["Skills", "Python", "Docker is fun"])
        new = docx_bytes(["Skills", "Python, Docker", "Docker is fun"])
        out = render_docx_html(new, ["Docker"], baseline_file=base)
        self.assertEqual(out.count('class="added"'), 1)

    def test_no_baseline_means_no_highlight(self):
        out = render_docx_html(docx_bytes(["Python, Docker"]), ["Docker"])
        self.assertNotIn('class="added"', out)

    def test_invalid_file_raises(self):
        with self.assertRaises(PreviewError):
            render_docx_html(io.BytesIO(b"not a word file"))


class TailoredToolsTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        ctx = override_settings(MEDIA_ROOT=media.name)
        ctx.enable()
        self.addCleanup(ctx.disable)

        self.alice = User.objects.create_user('alice', password='pass12345')
        self.bob = User.objects.create_user('bob', password='pass12345')
        src = Path(media.name) / "src.docx"
        build_docx(src)
        self.resume = Resume(
            owner=self.alice, extracted_text="Python SQL", skills=["Python", "SQL"],
            status=Resume.Status.PROCESSED,
        )
        self.resume.file.save("r.docx", ContentFile(src.read_bytes()), save=False)
        self.resume.save()
        job = JobDescription.objects.create(
            owner=self.alice, text="Python Docker", skills=["Docker", "Python"]
        )
        self.analysis = Analysis.objects.create(
            resume=self.resume, job=job, score=50, skill_score=50, similarity_score=50,
            matched_skills=["Python"], missing_skills=["Docker"],
        )

    def make_tailored(self):
        self.client.login(username='alice', password='pass12345')
        self.client.post(
            reverse('analyzer:tailor', args=[self.analysis.pk]),
            {'skills': ['Docker'], 'confirm': 'on'},
        )
        return TailoredResume.objects.get()

    def url(self, name, tailored):
        return reverse(f'analyzer:{name}', args=[tailored.pk])

    # preview
    def test_preview_highlights_added_skill(self):
        tailored = self.make_tailored()
        response = self.client.get(self.url('tailored_preview', tailored))
        self.assertContains(response, '<mark class="added">Docker</mark>')

    def test_preview_other_user_gets_404(self):
        tailored = self.make_tailored()
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.get(self.url('tailored_preview', tailored)).status_code, 404)

    # delete
    def test_delete_removes_file_and_record(self):
        tailored = self.make_tailored()
        path = tailored.file.path
        self.assertTrue(os.path.exists(path))
        self.client.post(self.url('tailored_delete', tailored))
        self.assertFalse(os.path.exists(path))
        self.assertEqual(TailoredResume.objects.count(), 0)

    def test_delete_other_user_gets_404_and_keeps_file(self):
        tailored = self.make_tailored()
        path = tailored.file.path
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.post(self.url('tailored_delete', tailored)).status_code, 404)
        self.assertTrue(os.path.exists(path))

    def test_delete_requires_post(self):
        tailored = self.make_tailored()
        self.assertEqual(self.client.get(self.url('tailored_delete', tailored)).status_code, 405)

    # compare
    def test_compare_scores_tailored_resume_against_same_job(self):
        tailored = self.make_tailored()
        response = self.client.post(self.url('tailored_compare_run', tailored))
        self.assertRedirects(response, self.url('tailored_compare', tailored))
        tailored.refresh_from_db()
        after = tailored.compared_analysis
        self.assertEqual(after.job_id, self.analysis.job_id)
        self.assertIn("Docker", after.matched_skills)
        self.assertGreater(after.score, self.analysis.score)

    def test_compare_twice_creates_only_one_copy(self):
        tailored = self.make_tailored()
        self.client.post(self.url('tailored_compare_run', tailored))
        self.client.post(self.url('tailored_compare_run', tailored))
        self.assertEqual(Resume.objects.count(), 2)
        self.assertEqual(Analysis.objects.count(), 2)

    def test_compare_page_shows_before_and_after(self):
        tailored = self.make_tailored()
        self.client.post(self.url('tailored_compare_run', tailored))
        response = self.client.get(self.url('tailored_compare', tailored))
        self.assertContains(response, "Before and after tailoring")
        self.assertContains(response, "Original resume")

    def test_compare_page_redirects_when_not_compared(self):
        tailored = self.make_tailored()
        response = self.client.get(self.url('tailored_compare', tailored))
        self.assertRedirects(response, reverse('analyzer:analysis', args=[self.analysis.pk]))

    def test_compare_other_user_gets_404(self):
        tailored = self.make_tailored()
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.post(self.url('tailored_compare_run', tailored)).status_code, 404)
        self.assertEqual(self.client.get(self.url('tailored_compare', tailored)).status_code, 404)

    def test_compare_run_requires_post(self):
        tailored = self.make_tailored()
        self.assertEqual(self.client.get(self.url('tailored_compare_run', tailored)).status_code, 405)

    def test_analysis_page_shows_the_new_buttons(self):
        self.make_tailored()
        response = self.client.get(reverse('analyzer:analysis', args=[self.analysis.pk]))
        for label in ("Preview", "Compare score", "Download", "Delete"):
            self.assertContains(response, label)
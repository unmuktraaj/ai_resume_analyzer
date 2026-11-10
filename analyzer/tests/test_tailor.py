import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import docx
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from analyzer.models import Analysis, JobDescription, Resume, TailoredResume
from analyzer.services import docx_tailor
from analyzer.services.docx_tailor import TailorError


def build_docx(path, skill_lines=("Python, SQL",), with_skills=True):
    d = docx.Document()
    d.add_paragraph("EXPERIENCE")
    d.add_paragraph("Built APIs.")
    if with_skills:
        d.add_paragraph("SKILLS")
        for line in skill_lines:
            d.add_paragraph(line)
    d.add_paragraph("EDUCATION")
    d.add_paragraph("B.Sc IT")
    d.save(str(path))


def read(path):
    return [p.text for p in docx.Document(str(path)).paragraphs]


class DocxTailorTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.src = self.dir / "src.docx"
        self.out = self.dir / "out.docx"

    def test_appends_to_skills_line(self):
        build_docx(self.src)
        docx_tailor.tailor_docx(self.src, self.out, ["Docker"], use_ai=False)
        self.assertIn("Python, SQL, Docker", read(self.out))

    def test_other_lines_unchanged(self):
        build_docx(self.src)
        docx_tailor.tailor_docx(self.src, self.out, ["Docker"], use_ai=False)
        before, after = read(self.src), read(self.out)
        self.assertEqual(len(before), len(after))
        self.assertEqual(before[:3], after[:3])
        self.assertEqual(before[4:], after[4:])

    def test_skills_already_present_are_skipped(self):
        build_docx(self.src)
        with self.assertRaises(TailorError):
            docx_tailor.tailor_docx(self.src, self.out, ["Python"], use_ai=False)

    def test_pdf_is_rejected(self):
        with self.assertRaises(TailorError):
            docx_tailor.tailor_docx(self.dir / "x.pdf", self.out, ["Docker"])

    def test_creates_section_when_missing(self):
        build_docx(self.src, with_skills=False)
        docx_tailor.tailor_docx(self.src, self.out, ["Docker", "AWS"], use_ai=False)
        lines = read(self.out)
        self.assertEqual(lines[0], "SKILLS")
        self.assertEqual(lines[1], "Docker, AWS")

    def test_ai_cannot_add_unknown_skills(self):
        build_docx(self.src, skill_lines=("Python, SQL", "Git, Linux"))
        reply = {"assignments": [
            {"skill": "Docker", "line": 3},
            {"skill": "HACKED", "line": 3},
        ]}
        with patch.object(docx_tailor, "generate_json", return_value=reply):
            docx_tailor.tailor_docx(self.src, self.out, ["Docker"])
        text = "\n".join(read(self.out))
        self.assertIn("Docker", text)
        self.assertNotIn("HACKED", text)


class TailorViewTests(TestCase):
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
        self.original_lines = read(src)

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
        self.url = reverse('analyzer:tailor', args=[self.analysis.pk])

    def post(self, **data):
        self.client.login(username='alice', password='pass12345')
        return self.client.post(self.url, data)

    def test_owner_creates_tailored_copy(self):
        self.post(skills=["Docker"], confirm="on")
        tailored = TailoredResume.objects.get()
        self.assertIn("Python, SQL, Docker", read(tailored.file.path))
        self.assertEqual(read(self.resume.file.path), self.original_lines)

    def test_requires_confirmation(self):
        self.post(skills=["Docker"])
        self.assertEqual(TailoredResume.objects.count(), 0)

    def test_rejects_skill_that_was_not_offered(self):
        self.post(skills=["Kubernetes"], confirm="on")
        self.assertEqual(TailoredResume.objects.count(), 0)

    def test_other_user_gets_404(self):
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_pdf_resume_is_redirected_with_message(self):
        pdf = Resume(owner=self.alice, status=Resume.Status.PROCESSED)
        pdf.file.save("r.pdf", ContentFile(b"x"), save=False)
        pdf.save()
        analysis = Analysis.objects.create(
            resume=pdf, job=self.analysis.job, score=1, skill_score=1,
            similarity_score=1, matched_skills=[], missing_skills=["Docker"],
        )
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('analyzer:tailor', args=[analysis.pk]))
        self.assertEqual(response.status_code, 302)

    def test_download_is_private(self):
        self.post(skills=["Docker"], confirm="on")
        tailored = TailoredResume.objects.get()
        url = reverse('analyzer:tailored_download', args=[tailored.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        b"".join(response.streaming_content)
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_deleting_resume_removes_tailored_file(self):
        self.post(skills=["Docker"], confirm="on")
        path = TailoredResume.objects.get().file.path
        self.assertTrue(os.path.exists(path))
        self.client.post(reverse('analyzer:delete_resume', args=[self.resume.pk]))
        self.assertFalse(os.path.exists(path))
import re
from django.conf import settings
from django.db import models
from pathlib import Path


class Resume(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSED = 'processed', 'Processed'
        FAILED = 'failed', 'Failed'

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='resumes',
    )
    file = models.FileField(upload_to='resumes/%Y/%m/')
    docx_version = models.FileField(upload_to='resumes/docx/%Y/%m/', blank=True, null=True)
    extracted_text = models.TextField(blank=True)
    skills = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    error_message = models.CharField(max_length=255, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.file.name


    @property
    def editable_file(self):
        """The Word file tailoring can edit, or None."""
        if self.docx_version:
            return self.docx_version
        if self.file and self.file.name.lower().endswith('.docx'):
            return self.file
        return None
    
    @property
    def display_name(self):
        if not self.file:
            return ""
        name = Path(self.file.name).name
        stripped = re.sub(r'^(tailored_)+', '', name)
        return f"tailored_{stripped}" if stripped != name else name


class JobDescription(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='job_descriptions',
    )
    title = models.CharField(max_length=200, blank=True)
    text = models.TextField()
    skills = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title or f"Job #{self.pk}"


class Analysis(models.Model):
    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name='analyses')
    job = models.ForeignKey(JobDescription, on_delete=models.CASCADE, related_name='analyses')
    score = models.FloatField()
    skill_score = models.FloatField()
    similarity_score = models.FloatField()
    matched_skills = models.JSONField(default=list, blank=True)
    missing_skills = models.JSONField(default=list, blank=True)
    ai_feedback = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'analyses'

    def __str__(self):
        return f"{self.resume} vs {self.job} ({self.score}%)"

class TailoredResume(models.Model):
    analysis = models.ForeignKey(Analysis, on_delete=models.CASCADE, related_name='tailored_resumes')
    file = models.FileField(upload_to='tailored/')
    added_skills = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    compared_analysis = models.OneToOneField(
    Analysis, null=True, blank=True, on_delete=models.SET_NULL, related_name='compared_from'
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Tailored resume for analysis #{self.analysis_id}"


class CoachMessage(models.Model):
    class Role(models.TextChoices):
        USER = 'user', 'You'
        COACH = 'coach', 'Coach'

    analysis = models.ForeignKey(Analysis, on_delete=models.CASCADE, related_name='coach_messages')
    role = models.CharField(max_length=5, choices=Role.choices)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f"{self.role}: {self.text[:40]}"
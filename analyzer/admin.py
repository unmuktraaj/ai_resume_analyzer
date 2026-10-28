from django.contrib import admin

from .models import Analysis, JobDescription, Resume
from .services.resume_processor import process_resume


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ('file', 'status', 'owner', 'uploaded_at')
    list_filter = ('status',)
    readonly_fields = ('extracted_text', 'skills', 'status', 'error_message', 'uploaded_at')
    actions = ['reprocess']

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change or 'file' in form.changed_data:
            process_resume(obj)

    @admin.action(description="Re-extract text from selected resumes")
    def reprocess(self, request, queryset):
        for resume in queryset:
            process_resume(resume)


@admin.register(JobDescription)
class JobDescriptionAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'owner', 'created_at')
    readonly_fields = ('skills', 'created_at')


@admin.register(Analysis)
class AnalysisAdmin(admin.ModelAdmin):
    list_display = ('resume', 'job', 'score', 'created_at')
    readonly_fields = (
        'resume', 'job', 'score', 'skill_score', 'similarity_score',
        'matched_skills', 'missing_skills', 'created_at',
    )
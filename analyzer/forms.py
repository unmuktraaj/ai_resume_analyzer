from django import forms

from .models import JobDescription, Resume
from .services.skill_extractor import extract_skills
from .utils.extractor import ExtractionError, extract_text

ALLOWED_EXTENSIONS = ('.pdf', '.docx')
MAX_SIZE_MB = 5
MIN_JOB_TEXT_LENGTH = 50


class ResumeUploadForm(forms.ModelForm):
    class Meta:
        model = Resume
        fields = ['file']

    def clean_file(self):
        f = self.cleaned_data['file']
        if not f.name.lower().endswith(ALLOWED_EXTENSIONS):
            raise forms.ValidationError("Only PDF or DOCX files are allowed.")
        if f.size > MAX_SIZE_MB * 1024 * 1024:
            raise forms.ValidationError(f"File is too large (max {MAX_SIZE_MB} MB).")
        return f


class JobDescriptionForm(forms.ModelForm):
    class Meta:
        model = JobDescription
        fields = ['title', 'text']
        labels = {'title': 'Job title (optional)', 'text': 'Job description'}
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Backend Developer'}),
            'text': forms.Textarea(attrs={'rows': 12, 'placeholder': 'Paste the full job posting here...'}),
        }

    def clean_text(self):
        text = self.cleaned_data['text'].strip()
        if len(text) < MIN_JOB_TEXT_LENGTH:
            raise forms.ValidationError(
                f"Please paste a longer job description (at least {MIN_JOB_TEXT_LENGTH} characters)."
            )
        return text

class TailorForm(forms.Form):
    skills = forms.MultipleChoiceField(
        widget=forms.CheckboxSelectMultiple,
        label="Skills you genuinely have",
        error_messages={'required': "Tick at least one skill."},
    )
    confirm = forms.BooleanField(
        label="I confirm I really have every skill I ticked.",
        error_messages={'required': "Please confirm before continuing."},
    )

    def __init__(self, *args, options=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['skills'].choices = [(s, s) for s in options]


class DocxVersionForm(forms.Form):
    file = forms.FileField(label="Word version of your resume")

    def __init__(self, *args, resume=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.resume = resume

    def clean_file(self):
        f = self.cleaned_data['file']
        if not f.name.lower().endswith('.docx'):
            raise forms.ValidationError("Only Word (.docx) files are accepted.")
        if f.size > MAX_SIZE_MB * 1024 * 1024:
            raise forms.ValidationError(f"File is too large (max {MAX_SIZE_MB} MB).")
        try:
            text = extract_text(f)
        except ExtractionError:
            raise forms.ValidationError("This file could not be opened as a Word document.")
        finally:
            f.seek(0)
        if not text:
            raise forms.ValidationError("This Word file has no readable text.")
        if self.resume and self.resume.skills:
            if not set(extract_skills(text)) & set(self.resume.skills):
                raise forms.ValidationError(
                    "This Word file doesn’t seem to match the resume you analysed. "
                    "Upload the Word version of the same resume."
                )
        return f

class CoachForm(forms.Form):
    question = forms.CharField(
        max_length=1000,
        label="Your question",
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'Ask about this resume or job...'}),
        error_messages={'required': "Type a question first."},
    )
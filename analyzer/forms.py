from django import forms

from .models import JobDescription, Resume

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
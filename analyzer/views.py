from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from .forms import JobDescriptionForm, ResumeUploadForm
from .models import Analysis, Resume
from .services.matcher import run_analysis
from .services.resume_processor import process_resume
from .services.skill_extractor import extract_skills


def upload_resume(request):
    if request.method == 'POST':
        form = ResumeUploadForm(request.POST, request.FILES)
        if form.is_valid():
            resume = form.save()
            process_resume(resume)
            if resume.status == Resume.Status.FAILED:
                messages.error(request, resume.error_message)
            return redirect('analyzer:result', pk=resume.pk)
    else:
        form = ResumeUploadForm()
    return render(request, 'analyzer/upload.html', {'form': form})


def result(request, pk):
    resume = get_object_or_404(Resume, pk=pk)
    return render(request, 'analyzer/result.html', {'resume': resume})


def match(request, pk):
    resume = get_object_or_404(Resume, pk=pk)
    if resume.status != Resume.Status.PROCESSED:
        messages.error(request, "This resume could not be processed, so it cannot be matched.")
        return redirect('analyzer:result', pk=resume.pk)

    if request.method == 'POST':
        form = JobDescriptionForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                job = form.save(commit=False)
                job.skills = extract_skills(job.text)
                job.save()
                analysis = run_analysis(resume, job)
            return redirect('analyzer:analysis', pk=analysis.pk)
    else:
        form = JobDescriptionForm()
    return render(request, 'analyzer/match.html', {'form': form, 'resume': resume})


def analysis_detail(request, pk):
    analysis = get_object_or_404(
        Analysis.objects.select_related('resume', 'job'), pk=pk
    )
    return render(request, 'analyzer/analysis.html', {'analysis': analysis})

def history(request):
    analyses = Analysis.objects.select_related('resume', 'job')[:50]
    return render(request, 'analyzer/history.html', {'analyses': analyses})
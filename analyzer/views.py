from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Avg, Count, Max
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .auth_forms import RegisterForm
from .forms import JobDescriptionForm, ResumeUploadForm
from .models import Analysis, JobDescription, Resume
from .services.matcher import run_analysis
from .services.resume_processor import process_resume
from .services.skill_extractor import extract_skills


def register(request):
    if request.user.is_authenticated:
        return redirect('analyzer:dashboard')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('analyzer:dashboard')
    else:
        form = RegisterForm()
    return render(request, 'registration/register.html', {'form': form})


@login_required
def dashboard(request):
    analyses = Analysis.objects.filter(resume__owner=request.user)
    stats = analyses.aggregate(total=Count('id'), average=Avg('score'), best=Max('score'))
    resumes = Resume.objects.filter(owner=request.user).annotate(
        analysis_count=Count('analyses')
    )
    recent = analyses.select_related('resume', 'job')[:5]
    return render(request, 'analyzer/dashboard.html', {
        'stats': stats,
        'resumes': resumes,
        'recent': recent,
    })


@login_required
def upload_resume(request):
    if request.method == 'POST':
        form = ResumeUploadForm(request.POST, request.FILES)
        if form.is_valid():
            resume = form.save(commit=False)
            resume.owner = request.user
            resume.save()
            process_resume(resume)
            if resume.status == Resume.Status.FAILED:
                messages.error(request, resume.error_message)
            return redirect('analyzer:result', pk=resume.pk)
    else:
        form = ResumeUploadForm()
    return render(request, 'analyzer/upload.html', {'form': form})


@login_required
def result(request, pk):
    resume = get_object_or_404(Resume, pk=pk, owner=request.user)
    return render(request, 'analyzer/result.html', {'resume': resume})


@login_required
def match(request, pk):
    resume = get_object_or_404(Resume, pk=pk, owner=request.user)
    if resume.status != Resume.Status.PROCESSED:
        messages.error(request, "This resume could not be processed, so it cannot be matched.")
        return redirect('analyzer:result', pk=resume.pk)

    if request.method == 'POST':
        form = JobDescriptionForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                job = form.save(commit=False)
                job.owner = request.user
                job.skills = extract_skills(job.text)
                job.save()
                analysis = run_analysis(resume, job)
            return redirect('analyzer:analysis', pk=analysis.pk)
    else:
        form = JobDescriptionForm()
    return render(request, 'analyzer/match.html', {'form': form, 'resume': resume})


@login_required
def analysis_detail(request, pk):
    analysis = get_object_or_404(
        Analysis.objects.select_related('resume', 'job'),
        pk=pk,
        resume__owner=request.user,
    )
    return render(request, 'analyzer/analysis.html', {'analysis': analysis})


@login_required
def history(request):
    analyses = Analysis.objects.select_related('resume', 'job').filter(
        resume__owner=request.user
    )[:50]
    return render(request, 'analyzer/history.html', {'analyses': analyses})


@login_required
@require_POST
def delete_resume(request, pk):
    resume = get_object_or_404(Resume, pk=pk, owner=request.user)
    job_ids = list(resume.analyses.values_list('job_id', flat=True))
    with transaction.atomic():
        resume.file.delete(save=False)
        resume.delete()  # also deletes its analyses
        JobDescription.objects.filter(pk__in=job_ids, analyses__isnull=True).delete()
    messages.success(request, "Resume deleted.")
    return redirect('analyzer:dashboard')


@login_required
@require_POST
def delete_analysis(request, pk):
    analysis = get_object_or_404(Analysis, pk=pk, resume__owner=request.user)
    job = analysis.job
    with transaction.atomic():
        analysis.delete()
        if not job.analyses.exists():
            job.delete()
    messages.success(request, "Analysis deleted.")
    return redirect('analyzer:history')
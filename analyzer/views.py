import logging
import re
logger = logging.getLogger(__name__)

from pathlib import Path
from uuid import uuid4
from io import BytesIO
from django.core.files.base import ContentFile

from django.db.models import Prefetch
from django.utils.safestring import mark_safe

from .services.compare import CompareError, compare_tailored
from .services.docx_preview import PreviewError, has_positioned_text, render_docx_html

from django.contrib import messages
from django.contrib.auth import login, logout
from .services.account import delete_account
from django.contrib.auth.decorators import login_required

from django.conf import settings
from django.http import FileResponse

from .services.ai_analysis import get_ai_feedback
from .services.ai_client import AIError
from django.db import transaction
from django.db.models import Avg, Count, Max
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .auth_forms import RegisterForm

from django.urls import reverse
from .forms import CoachForm, DocxVersionForm, JobDescriptionForm, ResumeUploadForm, TailorForm
from .services.coach import STARTERS, ask_coach, questions_left
from .services.insights import build_insights

from .models import Analysis, JobDescription, Resume, TailoredResume
from .services.docx_tailor import TailorError, clean_skills, tailor_docx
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
            messages.success(request, "Welcome! Upload your resume to get started.")
            return redirect('analyzer:dashboard')
    else:
        form = RegisterForm()
    return render(request, 'registration/register.html', {'form': form})


def home(request):
    if request.user.is_authenticated:
        return redirect('analyzer:dashboard')
    return render(request, 'home.html')


@login_required
def dashboard(request):
    analyses = Analysis.objects.filter(resume__owner=request.user)
    stats = analyses.aggregate(total=Count('id'), average=Avg('score'), best=Max('score'))
    resumes = Resume.objects.filter(owner=request.user).annotate(
        analysis_count=Count('analyses')
    )
    recent = analyses.select_related('resume', 'job')[:5]
    insights = build_insights(analyses.select_related('job')[:200])
    return render(request, 'analyzer/dashboard.html', {
        'stats': stats,
        'resumes': resumes,
        'recent': recent,
        'insights': insights,
    })


@login_required
def upload_resume(request):
    if request.method == 'POST':
        form = ResumeUploadForm(request.POST, request.FILES)

        if form.is_valid():
            resume = form.save(commit=False)
            resume.owner = request.user

            try:
                logger.info("Starting resume upload for user %s", request.user.id)

                resume.save()
                logger.info("Resume saved successfully. ID: %s", resume.pk)

                process_resume(resume)
                logger.info("Resume processing completed. ID: %s", resume.pk)

            except Exception:
                logger.exception("RESUME UPLOAD FAILED")
                raise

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
        Analysis.objects.select_related('resume', 'job').prefetch_related(
            Prefetch(
                'tailored_resumes',
                queryset=TailoredResume.objects.select_related('compared_analysis'),
            )
        ),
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
    for tailored in TailoredResume.objects.filter(analysis__resume=resume):
        tailored.file.delete(save=False)
    with transaction.atomic():
        resume.docx_version.delete(save=False)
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
    for tailored in analysis.tailored_resumes.all():
        tailored.file.delete(save=False)
    with transaction.atomic():
        analysis.delete()
        if not job.analyses.exists():
            job.delete()
    messages.success(request, "Analysis deleted.")
    return redirect('analyzer:history')


@login_required
@require_POST
def analysis_ai(request, pk):
    analysis = get_object_or_404(
        Analysis.objects.select_related('resume', 'job'),
        pk=pk,
        resume__owner=request.user,
    )
    try:
        analysis.ai_feedback = get_ai_feedback(analysis)
        analysis.save(update_fields=['ai_feedback'])
    except AIError as exc:
        messages.error(request, str(exc))
    return redirect('analyzer:analysis', pk=analysis.pk)

def _tailor_options(analysis):
    extras = (analysis.ai_feedback or {}).get('extra_job_skills', [])
    candidates = clean_skills(list(analysis.missing_skills) + list(extras))
    have = {s.lower() for s in analysis.matched_skills}
    return [s for s in candidates if s.lower() not in have]


@login_required
def tailor(request, pk):
    analysis = get_object_or_404(
        Analysis.objects.select_related('resume', 'job'),
        pk=pk,
        resume__owner=request.user,
    )
    resume = analysis.resume
    source = resume.editable_file
    if source is None:
        return render(request, 'analyzer/tailor.html', {
            'analysis': analysis,
            'needs_docx': True,
            'docx_form': DocxVersionForm(resume=resume),
        })

    options = _tailor_options(analysis)
    if not options:
        messages.info(request, "There are no missing skills to add for this job.")
        return redirect('analyzer:analysis', pk=analysis.pk)

    if request.method == 'POST':
        form = TailorForm(request.POST, options=options)
        if form.is_valid():
            output = BytesIO()
            try:
                with source.open('rb') as source_file:
                    added = tailor_docx(source_file, output, form.cleaned_data['skills'])
            except TailorError as exc:
                messages.error(request, str(exc))
            else:
                base_name = re.sub(r'^(tailored_)+', '', Path(source.name).name)
                filename = f"tailored_{base_name}"
                tailored = TailoredResume(analysis=analysis, added_skills=added)
                tailored.file.save(filename, ContentFile(output.getvalue()), save=True)
                messages.success(request, "Your tailored resume is ready to download.")
                return redirect('analyzer:analysis', pk=analysis.pk)
    else:
        form = TailorForm(options=options)
    return render(request, 'analyzer/tailor.html', {
        'form': form, 'analysis': analysis, 'needs_docx': False,
    })

DOCX_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def _download_name(stored_name: str) -> str:
    """Name the download after the tailored file itself, always ending in .docx."""
    name = Path(stored_name).name
    name = re.sub(r'^(tailored_)+', 'tailored_', name)
    if not name.lower().endswith('.docx'):
        name = f"{Path(name).stem}.docx"
    return name


@login_required
def tailored_download(request, pk):
    tailored = get_object_or_404(
        TailoredResume.objects.select_related('analysis__resume'),
        pk=pk,
        analysis__resume__owner=request.user,
    )
    return FileResponse(
        tailored.file.open('rb'),
        as_attachment=True,
        filename=_download_name(tailored.file.name),
        content_type=DOCX_MIME,
    )

@login_required
@require_POST
def upload_docx_version(request, pk):
    analysis = get_object_or_404(
        Analysis.objects.select_related('resume'),
        pk=pk,
        resume__owner=request.user,
    )
    resume = analysis.resume
    form = DocxVersionForm(request.POST, request.FILES, resume=resume)
    if form.is_valid():
        if resume.docx_version:
            resume.docx_version.delete(save=False)
        resume.docx_version = form.cleaned_data['file']
        resume.save(update_fields=['docx_version'])
        messages.success(request, "Word version saved. Now choose the skills to add.")
        return redirect('analyzer:tailor', pk=analysis.pk)
    return render(request, 'analyzer/tailor.html', {
        'analysis': analysis, 'needs_docx': True, 'docx_form': form,
    })

def _own_tailored(request, pk, *related):
    return get_object_or_404(
        TailoredResume.objects.select_related('analysis__resume', *related),
        pk=pk,
        analysis__resume__owner=request.user,
    )


@login_required
def tailored_preview(request, pk):
    tailored = _own_tailored(request, pk)
    analysis = tailored.analysis
    baseline = None
    source = analysis.resume.editable_file
    if source is not None:
        try:
            baseline = source.open('rb')
        except Exception:
            baseline = None
    try:
        with tailored.file.open('rb') as handle:
            body = render_docx_html(handle, tailored.added_skills, baseline_file=baseline)
            positioned = has_positioned_text(handle)
    except PreviewError as exc:
        messages.error(request, str(exc))
        return redirect('analyzer:analysis', pk=analysis.pk)
    except Exception:
        logger.exception("Preview failed")
        messages.error(request, "The preview could not be opened. You can still download the file.")
        return redirect('analyzer:analysis', pk=analysis.pk)
    finally:
        if baseline is not None:
            baseline.close()
    return render(request, 'analyzer/tailored_preview.html', {
        'tailored': tailored,
        'analysis': analysis,
        'body': mark_safe(body),  # safe: every piece of text is escaped in render_docx_html
        'positioned': positioned,
    })


@login_required
@require_POST
def tailored_delete(request, pk):
    tailored = _own_tailored(request, pk)
    analysis_pk = tailored.analysis_id
    tailored.file.delete(save=False)
    tailored.delete()
    messages.success(request, "Tailored resume deleted.")
    return redirect('analyzer:analysis', pk=analysis_pk)


@login_required
@require_POST
def tailored_compare_run(request, pk):
    tailored = _own_tailored(request, pk)
    try:
        compare_tailored(tailored)
    except CompareError as exc:
        messages.error(request, str(exc))
        return redirect('analyzer:analysis', pk=tailored.analysis_id)
    return redirect('analyzer:tailored_compare', pk=tailored.pk)


@login_required
def tailored_compare(request, pk):
    tailored = _own_tailored(request, pk, 'analysis__job', 'compared_analysis__resume')
    after = tailored.compared_analysis
    if after is None:
        return redirect('analyzer:analysis', pk=tailored.analysis_id)
    before = tailored.analysis
    change = round(after.score - before.score)
    job_skills = {s.lower() for s in before.job.skills}
    return render(request, 'analyzer/tailored_compare.html', {
        'tailored': tailored,
        'before': before,
        'after': after,
        'change': change,
        'points': abs(change),
        'now_matched': sorted(set(after.matched_skills) - set(before.matched_skills)),
        'not_counted': [s for s in tailored.added_skills if s.lower() not in job_skills],
    })

@login_required
def coach(request, pk):
    analysis = get_object_or_404(
        Analysis.objects.select_related('resume', 'job'),
        pk=pk,
        resume__owner=request.user,
    )
    if request.method == 'POST':
        form = CoachForm(request.POST)
        if form.is_valid():
            try:
                ask_coach(analysis, request.user, form.cleaned_data['question'])
            except AIError as exc:
                messages.error(request, str(exc))
            else:
                url = reverse('analyzer:coach', args=[analysis.pk])
                return redirect(f"{url}#latest")
    else:
        form = CoachForm(initial={'question': STARTERS.get(request.GET.get('ask', ''), '')})
    return render(request, 'analyzer/coach.html', {
        'analysis': analysis,
        'form': form,
        'chat': analysis.coach_messages.all(),
        'left': questions_left(request.user),
        'starters': list(STARTERS.values()),
    })

@login_required
@require_POST
def coach_clear(request, pk):
    analysis = get_object_or_404(Analysis, pk=pk, resume__owner=request.user)
    analysis.coach_messages.all().delete()
    messages.success(request, "Conversation cleared.")
    return redirect('analyzer:coach', pk=analysis.pk)

@login_required
def account(request):
    return render(request, 'analyzer/account.html', {
        'resume_count': Resume.objects.filter(owner=request.user).count(),
        'analysis_count': Analysis.objects.filter(resume__owner=request.user).count(),
    })


@login_required
@require_POST
def account_delete(request):
    user = request.user
    if request.POST.get('confirm_username', '').strip() != user.get_username():
        messages.error(request, "Type your username exactly to confirm.")
        return redirect('analyzer:account')
    delete_account(user)
    logout(request)
    messages.success(request, "Your account and all its data were deleted.")
    return redirect('analyzer:home')
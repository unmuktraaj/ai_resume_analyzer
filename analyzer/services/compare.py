import logging
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import transaction

from analyzer.models import Resume, TailoredResume

from .matcher import run_analysis
from .resume_processor import process_resume

logger = logging.getLogger(__name__)


class CompareError(Exception):
    """Raised when a tailored resume cannot be compared."""


def _discard_file(resume):
    try:
        if resume.file:
            resume.file.delete(save=False)
    except Exception:
        logger.exception("Could not remove the temporary comparison file")


def compare_tailored(tailored):
    """Score the tailored resume against the same job. Runs at most once per file."""
    with transaction.atomic():
        locked = TailoredResume.objects.select_for_update().get(pk=tailored.pk)
        if locked.compared_analysis_id:
            return locked.compared_analysis

        analysis = locked.analysis
        resume_copy = Resume(owner=analysis.resume.owner)
        try:
            with locked.file.open('rb') as source:
                data = source.read()
            resume_copy.file.save(Path(locked.file.name).name, ContentFile(data), save=False)
            resume_copy.save()
            process_resume(resume_copy)
            if resume_copy.status != Resume.Status.PROCESSED:
                raise CompareError(
                    resume_copy.error_message or "The tailored resume could not be read."
                )
            result = run_analysis(resume_copy, analysis.job)
            locked.compared_analysis = result
            locked.save(update_fields=['compared_analysis'])
            return result
        except CompareError:
            _discard_file(resume_copy)
            raise
        except Exception as exc:
            logger.exception("Comparison failed")
            _discard_file(resume_copy)
            raise CompareError("Something went wrong while comparing. Please try again.") from exc
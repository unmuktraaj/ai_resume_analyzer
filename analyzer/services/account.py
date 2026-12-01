import logging

from django.db import transaction

from analyzer.models import JobDescription, Resume, TailoredResume

logger = logging.getLogger(__name__)


def _stored(fields):
    return [(f.storage, f.name) for f in fields if f]


def delete_account(user):
    """Delete the user, their resumes, jobs, analyses, tailored copies and stored files."""
    files = []
    with transaction.atomic():
        for tailored in TailoredResume.objects.filter(analysis__resume__owner=user):
            files += _stored([tailored.file])
        for resume in Resume.objects.filter(owner=user):
            files += _stored([resume.file, resume.docx_version])
        Resume.objects.filter(owner=user).delete()
        JobDescription.objects.filter(owner=user).delete()
        user.delete()
    for storage, name in files:
        try:
            storage.delete(name)
        except Exception:
            logger.exception("Could not delete a stored file")
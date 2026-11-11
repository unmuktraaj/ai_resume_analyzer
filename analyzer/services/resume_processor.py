from analyzer.utils.extractor import ExtractionError, extract_text

from .skill_extractor import extract_skills


def process_resume(resume):
    """Extract text and skills from a resume's file and record the outcome."""
    try:
        with resume.file.open('rb') as file:
            text = extract_text(file)
    except ExtractionError as exc:
        resume.status = resume.Status.FAILED
        resume.error_message = str(exc)
        resume.extracted_text = ''
        resume.skills = []
    else:
        if text:
            resume.status = resume.Status.PROCESSED
            resume.error_message = ''
            resume.extracted_text = text
            resume.skills = extract_skills(text)
        else:
            resume.status = resume.Status.FAILED
            resume.error_message = "No readable text found (the file may be a scanned image)."
            resume.extracted_text = ''
            resume.skills = []

    resume.save(update_fields=['status', 'error_message', 'extracted_text', 'skills'])
    return resume
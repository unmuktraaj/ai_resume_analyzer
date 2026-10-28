from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from analyzer.models import Analysis

SKILL_WEIGHT = 0.8
SIMILARITY_WEIGHT = 0.2


def text_similarity(first: str, second: str) -> float:
    """Return TF-IDF cosine similarity between two texts, from 0 to 1."""
    if not first.strip() or not second.strip():
        return 0.0
    try:
        matrix = TfidfVectorizer(stop_words='english').fit_transform([first, second])
    except ValueError:  # e.g. the texts contain only stop words
        return 0.0
    return float(cosine_similarity(matrix[0], matrix[1])[0][0])


def run_analysis(resume, job) -> Analysis:
    """Compare a resume with a job description and save the result."""
    resume_skills = set(resume.skills)
    job_skills = set(job.skills)

    matched = sorted(resume_skills & job_skills)
    missing = sorted(job_skills - resume_skills)
    similarity = text_similarity(resume.extracted_text, job.text)

    if job_skills:
        skill_ratio = len(matched) / len(job_skills)
        overall = SKILL_WEIGHT * skill_ratio + SIMILARITY_WEIGHT * similarity
    else:
        # No known skills in the job text, so only text similarity is usable.
        skill_ratio = 0.0
        overall = similarity

    return Analysis.objects.create(
        resume=resume,
        job=job,
        score=round(overall * 100, 1),
        skill_score=round(skill_ratio * 100, 1),
        similarity_score=round(similarity * 100, 1),
        matched_skills=matched,
        missing_skills=missing,
    )
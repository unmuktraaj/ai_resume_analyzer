from collections import Counter

MAX_SKILLS = 4


def build_insights(analyses):
    """Summarise a user's analyses (newest first) for the dashboard. No AI involved.

    Each job counts once, using its newest analysis, so a tailored-resume comparison
    replaces the older result for the same job.
    """
    analyses = list(analyses)
    if not analyses:
        return None

    newest_per_job = {}
    for analysis in analyses:
        newest_per_job.setdefault(analysis.job_id, analysis)
    current = list(newest_per_job.values())

    best = max(current, key=lambda a: a.score)
    many = len(current) >= 2
    weakest = min(current, key=lambda a: a.score) if many else None

    counts = Counter(skill for a in current for skill in a.missing_skills)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    shared = [{'name': s, 'jobs': n} for s, n in ranked if n >= 2][:MAX_SKILLS] if many else []

    focus = None
    if not shared:
        target = weakest if many else current[0]
        focus = {'analysis': target, 'skills': list(target.missing_skills[:MAX_SKILLS])}

    return {
        'job_count': len(current),
        'best': best,
        'weakest': weakest if weakest is not best else None,
        'skills': shared,
        'focus': focus,
        'latest': analyses[0],
    }
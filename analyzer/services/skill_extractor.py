import re

from .skills_data import SKILLS


def _build_patterns():
    patterns = {}
    for name, aliases in SKILLS.items():
        alternatives = "|".join(
            re.escape(a) for a in sorted(aliases, key=len, reverse=True)
        )
        # Whole-word match, so "java" does not match inside "javascript"
        # and "sql" does not match inside "postgresql".
        patterns[name] = re.compile(
            rf"(?<![A-Za-z0-9])(?:{alternatives})(?![A-Za-z0-9+#])",
            re.IGNORECASE,
        )
    return patterns


_PATTERNS = _build_patterns()


def extract_skills(text: str) -> list[str]:
    """Return the sorted list of known skills mentioned in the text."""
    if not text:
        return []
    return sorted(name for name, pattern in _PATTERNS.items() if pattern.search(text))
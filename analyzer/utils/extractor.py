import logging
from pathlib import Path

import docx
import pdfplumber

logger = logging.getLogger(__name__)


class ExtractionError(Exception):
    """Raised when text cannot be read from a file."""


def extract_text(path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()

    try:
        if suffix == '.pdf':
            with pdfplumber.open(path) as pdf:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        elif suffix == '.docx':
            document = docx.Document(str(path))
            parts = [p.text for p in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.extend(cell.text for cell in row.cells)
            text = "\n".join(parts)
        else:
            raise ExtractionError(f"Unsupported file type: {suffix or 'unknown'}")
    except ExtractionError:
        raise
    except Exception as exc:
        logger.exception("Failed to extract text from %s", path)
        raise ExtractionError("The file could not be read.") from exc

    return text.strip()
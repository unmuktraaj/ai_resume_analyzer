import pdfplumber
import docx

def extract_text(path):
    path = str(path).lower()

    if path.endswith('.pdf'):
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)

    if path.endswith('.docx'):
        document = docx.Document(path)
        return "\n".join(p.text for p in document.paragraphs)

    return ""
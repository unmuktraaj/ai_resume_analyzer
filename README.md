# AI-Powered Resume Analyzer

A Django web app that analyzes a resume against a job description. Users upload a PDF or DOCX resume, paste a job posting, and get a match score, the skills they have, and the skills they are missing.

## 🚀 Live Demo

**Try the application:** https://ai-resume-analyzer-mzv1.onrender.com

Experience AI-powered resume analysis, job matching, skill gap detection, and AI-generated feedback.

> Note: The application is hosted on a free tier. The server may take a little longer to respond after periods of inactivity.

## Features

- User registration, login and logout
- Resume upload (PDF or DOCX, max 5 MB) with validation
- Automatic text extraction and skill detection
- Job matching with an overall score, skill match and text similarity
- Matched and missing skills, shown with a score gauge chart
- Dashboard with statistics, plus analysis history
- Delete resumes and analyses
- Per-user privacy: users can only see their own data
- 22 automated tests

## Tech stack

HTML, CSS, JavaScript (Chart.js), Python, Django 5.2, PostgreSQL, pdfplumber, python-docx, scikit-learn

## How the score works

- **Skill match (80%)**: the share of the job's required skills that the resume contains. Skills are detected using a curated dictionary in `analyzer/services/skills_data.py`.
- **Text similarity (20%)**:  TF-IDF with cosine similarity between the resume text and the job description.

`overall = 0.8 * skill_match + 0.2 * text_similarity`

The weights are constants in `analyzer/services/matcher.py`.

## Project structure

```
analyzer/
  models.py            Resume, JobDescription, Analysis
  views.py             Request handling (kept thin)
  forms.py             Upload and job description forms
  services/            Business logic: resume processing, skill extraction, matching
  utils/extractor.py   PDF and DOCX text reading
  templates/analyzer/  Page templates
  tests/               Automated tests
config/                Project settings and URLs
templates/             Shared base layout and login/register pages
```

## Setup

1. Clone the repository and enter the folder:
   ```
   git clone <your-repo-url>
   cd resume_analyzer
   ```
2. Create and activate a virtual environment:
   ```
   python -m venv venv
   venv\Scripts\activate
   ```
3. Install the dependencies:
   ```
   pip install -r requirements.txt
   ```
4. Create a PostgreSQL database, then create a `.env` file in the project root:
   ```
   SECRET_KEY=your-secret-key
   DEBUG=True
   ALLOWED_HOSTS=127.0.0.1,localhost
   DB_NAME=your_db_name
   DB_USER=your_db_user
   DB_PASSWORD=your_db_password
   DB_HOST=127.0.0.1
   DB_PORT=5432
   ```
   Generate a secret key with:
   ```
   python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
   ```
5. Create the database tables and an admin user:
   ```
   python manage.py migrate
   python manage.py createsuperuser
   ```
6. Start the server and open http://127.0.0.1:8000/:
   ```
   python manage.py runserver
   ```

## Running the tests

```
python manage.py test
```

## Production notes

Set `DEBUG=False` in `.env`. Security settings (HTTPS redirect, secure cookies, HSTS) switch on automatically. Verify with `python manage.py check --deploy`.

## Limitations

- Scanned (image-only) PDFs cannot be read, because there is no OCR.
- Skill detection uses a fixed dictionary, so skills outside it are not recognized.

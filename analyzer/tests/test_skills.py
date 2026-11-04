from django.test import SimpleTestCase

from analyzer.services.skill_extractor import extract_skills


class SkillExtractionTests(SimpleTestCase):
    def test_finds_common_skills(self):
        skills = extract_skills("Experienced in Python, Django and PostgreSQL.")
        self.assertEqual(skills, ["Django", "PostgreSQL", "Python"])

    def test_java_does_not_match_javascript(self):
        skills = extract_skills("I know JavaScript well.")
        self.assertIn("JavaScript", skills)
        self.assertNotIn("Java", skills)

    def test_sql_does_not_match_postgresql(self):
        skills = extract_skills("Worked with PostgreSQL daily.")
        self.assertIn("PostgreSQL", skills)
        self.assertNotIn("SQL", skills)

    def test_is_case_insensitive(self):
        self.assertIn("Python", extract_skills("PYTHON developer"))

    def test_special_character_skills(self):
        skills = extract_skills("Strong in C++ and C#.")
        self.assertIn("C++", skills)
        self.assertIn("C#", skills)

    def test_empty_text(self):
        self.assertEqual(extract_skills(""), [])
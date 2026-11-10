from django.core.management.base import BaseCommand

from analyzer.services.ai_client import AIError, generate_text


class Command(BaseCommand):
    help = "Check that the Gemini connection works."

    def handle(self, *args, **options):
        try:
            answer = generate_text("Reply with the single word: ready")
        except AIError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            return
        self.stdout.write(self.style.SUCCESS(f"AI replied: {answer}"))
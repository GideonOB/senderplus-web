from django.core.management.base import BaseCommand, CommandError

from packages.booking_email import process_due


class Command(BaseCommand):
    help = "Process a bounded batch of booking emails and report provider outcomes."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=10)
        parser.add_argument("--tracking-code", help="Limit processing to one controlled booking.")

    def handle(self, *args, **options):
        if not 1 <= options["limit"] <= 100:
            raise CommandError("Use a limit from 1 to 100.")
        try:
            results = process_due(options["limit"], options["tracking_code"])
        except ValueError as error:
            raise CommandError(str(error)) from None
        self.stdout.write(", ".join(f"{state}: {count}" for state, count in sorted(results.items())))

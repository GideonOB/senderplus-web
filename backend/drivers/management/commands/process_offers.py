from time import sleep

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from drivers.offers import process_due


class Command(BaseCommand):
    help = "Sweep due offer rounds once or continuously at five-second intervals."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true")
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, **options):
        while True:
            close_old_connections()
            process_due(max(1, min(500, options["limit"])))
            if not options["watch"]:
                break
            sleep(5)

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from accounts.models import CustomerProfile
from drivers.models import CustodyEvent
from packages.models import Package, PrivateMedia
from packages.private_media import Storage, StorageUnavailable


class Command(BaseCommand):
    help = "Inspect or remove aged, unreferenced managed private media. Defaults to dry run."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--grace-hours", type=int, default=24)
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        if options["grace_hours"] < 1 or not 1 <= options["limit"] <= 1000:
            raise CommandError("Use a grace of at least one hour and a limit from 1 to 1000.")
        age = timezone.now() - timedelta(hours=options["grace_hours"])
        eligible = PrivateMedia.objects.filter(
            bucket=settings.SUPABASE_MEDIA_BUCKET, updated_at__lt=age,
        ).filter(
            ~Exists(CustodyEvent.objects.filter(private_photo_id=OuterRef("pk"))),
            ~Exists(Package.objects.filter(private_photo_id=OuterRef("pk"))),
            ~Exists(CustomerProfile.objects.filter(private_photo_id=OuterRef("pk"))),
        )
        ids = list(eligible.order_by("updated_at", "pk").values_list("pk", flat=True)[:options["limit"]])
        if not options["apply"]:
            self.stdout.write(f"Dry run: {len(ids)} eligible managed objects in this batch.")
            return
        try:
            storage = Storage.configured()
        except StorageUnavailable:
            raise CommandError("Private Storage configuration is unavailable.") from None
        removed = failures = 0
        for pk in ids:
            try:
                with transaction.atomic():
                    media = eligible.select_for_update(skip_locked=True).filter(pk=pk).first()
                    if not media:
                        continue
                    storage.delete(media)
                    media.delete()
                removed += 1
            except StorageUnavailable:
                failures += 1
        self.stdout.write(f"Removed: {removed}. Storage errors: {failures}.")
        if failures:
            raise CommandError("Some managed objects could not be removed. Retry after checking Storage.")

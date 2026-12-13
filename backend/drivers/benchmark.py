"""Opt-in Django test-runner benchmark. See docs/matching-performance.md."""
import math
import os
import resource
from datetime import timedelta
from random import Random
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import UserRole
from . import matching
from .management.commands.offer_demo import booking
from .models import (Assignment, Availability, Decision, DirectTask, Driver, Offer,
                     OfferRound, Pairing, Vehicle, VehicleLimits)


def bulk(model, rows):
    return model.objects.bulk_create(rows, batch_size=500)


@override_settings(DRIVER_TEST_ZONES=True)
class GeographicBenchmark(TestCase):
    def test_synthetic(self):
        db = connection.settings_dict
        if (os.getenv("RUN_MATCH_BENCH") != "local" or connection.vendor != "postgresql"
                or db["NAME"] != "test_sender_bench" or db["HOST"] != "127.0.0.1"):
            self.skipTest("Requires a dedicated local test_sender_bench test database")
        from django.core.management import call_command
        call_command("loaddata", "test_zones", verbosity=0)
        self.staff = get_user_model().objects.create_user("benchmark", is_staff=True)
        self.waves = []
        for lat, lon in [(5.51, -.19), (6.61, -1.69)]:
            task = booking(self.staff, lat, lon)
            self.waves.append(OfferRound.objects.create(task=task, dispatcher=self.staff,
                review=task.route_reviews.get(), zone_name="fixture", shared=True,
                fingerprint="test", fee=40, percent=65, earnings=26))
        start = 0
        self.random = Random(502)
        for n in (100, 1000, 10000):
            self.populate(start, n)
            start = n
            with connection.cursor() as cursor:
                cursor.execute("ANALYZE")
            # Identical age distribution throughout both cities and all samples.
            now = timezone.now()
            Availability.objects.update(captured_at=now, received_at=now)
            Availability.objects.filter(driver__user__username__endswith="07").update(
                captured_at=now-timedelta(hours=1))
            with patch("django.utils.timezone.now", lambda: now):
                for city, wave in zip(("dense", "sparse"), self.waves):
                    self.measure(n, city, wave)

    def populate(self, start, end):
        ids = range(start, end)
        users = bulk(get_user_model(), [get_user_model()(username=f"synth{i:05}", password="!") for i in ids])
        bulk(UserRole, [UserRole(user=u, role="driver") for u in users])
        drivers = bulk(Driver, [Driver(user=u, kind="partner") for u in users])
        vehicles = bulk(Vehicle, [Vehicle(label=f"test{i}") for i in ids])
        bulk(VehicleLimits, [VehicleLimits(vehicle=v, kind="e-rickshaw" if i % 13 == 0 else "van",
             capacity_kg=80, usable_km=10 if i % 17 == 0 else 80, permitted_loads=["ordinary"])
             for i, v in zip(ids, vehicles)])
        pairs = bulk(Pairing, [Pairing(driver=d, vehicle=v) for d, v in zip(drivers, vehicles)])
        for field, rows in (("driver", drivers), ("vehicle", vehicles), ("pairing", pairs)):
            bulk(Decision, [Decision(**{field: row}, reviewer=self.staff, reason="test",
                outcome="suspended" if field == "driver" and i % 11 == 0 else "approved")
                for i, row in zip(ids, rows)])
        positions = []
        for i, pair in zip(ids, pairs):
            lat, lon, spread = ((5.51, -.19, .035) if i % 5 == 0 else
                                (6.61, -1.69, .12) if i % 43 == 1 else (8, -2, 2))
            positions.append(Availability(driver=pair.driver, pairing=pair, session=uuid4(),
                latitude=lat+self.random.random()*spread, longitude=lon+self.random.random()*spread,
                accuracy=200 if i % 29 == 0 else 10, captured_at=timezone.now()))
        bulk(Availability, positions)
        busy = [p for i, p in zip(ids, pairs) if i % 19 == 0]
        jobs = bulk(DirectTask, [DirectTask(tracking_id=uuid4().hex) for p in busy])
        bulk(Assignment, [Assignment(task=t, pairing=p, dispatcher=self.staff, request_id=uuid4(), version=1)
                          for t, p in zip(jobs, busy)])
        bulk(Offer, [Offer(round=w, driver=p.driver, pairing=p, session=uuid4(), batch=1, recipients=1,
                           deadline=timezone.now(), outcome="ignored")
                     for w in self.waves for i, p in zip(ids, pairs) if i % 23 == 0])

    def measure(self, n, city, wave):
        measurements = []
        count = {}
        def sql(execute, query, params, many, context):
            count["sql"] += 1
            return execute(query, params, many, context)

        assess = matching.assess
        def detailed(*args):
            count["detailed"] += 1
            return assess(*args)

        for turn in range(int(os.getenv("MATCH_RUNS", "5")) + 1):
            count = dict(sql=0, detailed=0, ranked=0, rows=0)
            wave.exclusions = []
            with connection.execute_wrapper(sql), patch.object(matching, "assess", detailed):
                start = perf_counter()
                match = matching.Match(wave.task)
                exclusion = match.exclusion
                def check(fix):
                    count["rows"] += 1
                    reason = exclusion(fix)
                    count["ranked"] += int(not reason)
                    return reason
                match.exclusion = check
                winners = [f.driver_id for f in match.ranked(wave, 5)]
                elapsed = (perf_counter()-start)*1000
            if turn:
                measurements.append(elapsed)
            else:
                print("warmup", n, city, round(elapsed, 1), winners, flush=True)
        count["rows"] = getattr(match, "retrieved", count["rows"])
        print(n, city, count, "winners", winners, "total/median/p95 ms",
              *(round(v, 2) for v in (sum(measurements), median(measurements),
                sorted(measurements)[math.ceil(.95*len(measurements))-1])),
              "peak process KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
        if n == 10000:
            pool = (match.pool(wave) if hasattr(match, "pool") else
                    matching.fixes().exclude(driver_id__in=wave.offers.values("driver_id")).order_by("driver_id"))
            print(pool.explain(analyze=True, buffers=True), flush=True)

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import UserRole
from packages.models import Package, STATUS_ORDER
from .models import Decision, Driver, Pairing, Vehicle

User = get_user_model()


class DriverAccessTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("reviewer", is_staff=True)
        self.api = APIClient()
        self.now = timezone.now()
        self.fleet, self.partner = [self.intake(kind) for kind in ("fleet", "partner")]

    def intake(self, kind):
        user = User.objects.create_user(kind)
        driver = Driver.objects.create(user=user, kind=kind)
        vehicle = Vehicle.objects.create(label=f"Fictional {kind} van")
        pair = Pairing.objects.create(driver=driver, vehicle=vehicle)
        for subject in ({"driver": driver}, {"vehicle": vehicle}, {"pairing": pair}):
            Decision.objects.create(**subject, outcome="approved", reason="Fixture review",
                                    effective_at=self.now - timedelta(days=5), reviewer=self.staff)
        UserRole.objects.create(user=user, role="driver")
        return pair

    def status(self, user):
        self.api.force_authenticate(user)
        return self.api.get("/driver/status").json()

    def test_independent_access_and_suspension(self):
        for pair in (self.fleet, self.partner):
            status = self.status(pair.driver.user)
            self.assertEqual(status["eligible_vehicles"], [{"id": pair.vehicle_id, "label": pair.vehicle.label}])
            self.assertEqual(status["state"], "ready")
            self.assertEqual(self.api.get(f"/driver/vehicles/{pair.vehicle_id}/access").status_code, 200)
            self.assertNotIn("Fixture review", str(status))
        self.assertEqual(self.api.get(f"/driver/vehicles/{self.fleet.vehicle_id}/access").status_code, 403)
        Decision.objects.create(driver=self.partner.driver, outcome="suspended", reason="Internal",
                                reviewer=self.staff)
        self.assertEqual(self.api.get(f"/driver/vehicles/{self.partner.vehicle_id}/access").status_code, 403)
        self.assertEqual(self.api.get("/driver/status").data["state"], "suspended")
        self.assertEqual(self.status(self.fleet.driver.user)["state"], "ready")

    def test_expiry_future_decisions_and_pairing(self):
        pair = self.fleet
        self.status(pair.driver.user)
        for subject in ({"vehicle": pair.vehicle}, {"pairing": pair}):
            with self.subTest(subject=subject):
                change = Decision.objects.create(**subject, outcome="approved", reason="Limited",
                    effective_at=self.now-timedelta(days=2), expires_at=self.now-timedelta(days=1), reviewer=self.staff)
                self.assertEqual(self.api.get("/driver/status").data["state"], "vehicle_required")
                self.assertEqual(self.api.get(f"/driver/vehicles/{pair.vehicle_id}/access").status_code, 403)
                change.delete()
        Decision.objects.create(driver=pair.driver, outcome="suspended", effective_at=self.now+timedelta(days=1),
                                reason="Scheduled", reviewer=self.staff)
        self.assertEqual(self.api.get("/driver/status").data["state"], "ready")

    def test_role_pending_inactive_and_caller_scope(self):
        user = User.objects.create_user("applicant")
        self.assertEqual(self.status(user)["state"], "no_application")
        self.assertEqual(self.api.get("/driver/status", {"user": self.fleet.driver.user_id}).data["eligible_vehicles"], [])
        UserRole.objects.create(user=user, role="driver")
        Driver.objects.create(user=user, kind="partner")
        self.assertEqual(self.status(user)["state"], "pending")
        self.fleet.driver.user.senderplus_roles.all().delete()
        self.assertEqual(self.status(self.fleet.driver.user)["state"], "role_required")
        user.is_active = False
        user.save()
        self.api.force_authenticate(user)
        self.assertEqual(self.api.get("/driver/status").status_code, 403)
        self.assertIn(APIClient().get("/driver/status").status_code, [401, 403])

    def test_admin_review_is_scoped_and_append_only(self):
        path = reverse("admin:drivers_decision_add")
        self.client.force_login(self.staff)
        payload = {"driver": self.fleet.driver_id, "outcome": "suspended", "reason": "Fictional review",
                   "effective_at_0": "2026-01-01", "effective_at_1": "00:00:00", "reviewer": 999}
        self.assertEqual(self.client.post(path, payload).status_code, 403)
        self.staff.user_permissions.add(Permission.objects.get(codename="add_decision"),
                                        Permission.objects.get(codename="view_decision"))
        self.assertEqual(self.client.post(path, payload).status_code, 302)
        row = Decision.objects.get(reason="Fictional review")
        self.assertEqual(row.reviewer, self.staff)
        self.assertEqual(Decision.objects.filter(driver=self.fleet.driver).count(), 2)
        self.assertEqual(self.client.post(reverse("admin:drivers_decision_change", args=[row.pk]), payload).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:accounts_userrole_add")).status_code, 403)

        parcel = Package.objects.create(package_name="Fictional parcel")
        path = reverse("advance-status", args=[parcel.tracking_id])
        self.api.force_authenticate(self.staff)
        self.assertEqual(self.api.post(path).status_code, 403)
        parcel.refresh_from_db()
        self.assertEqual(parcel.status, STATUS_ORDER[0])

        # Even a reviewer allowed to inspect parcels cannot run the admin bulk action.
        self.staff.user_permissions.add(Permission.objects.get(codename="view_package"))
        parcel_list = reverse("admin:packages_package_changelist")
        self.assertNotContains(self.client.get(parcel_list), "advance_status_action")
        self.client.post(parcel_list, {"action": "advance_status_action", "_selected_action": parcel.pk})
        parcel.refresh_from_db()
        self.assertEqual(parcel.status, STATUS_ORDER[0])

        dispatcher = User.objects.create_user("dispatcher")
        UserRole.objects.create(user=dispatcher, role=UserRole.Role.DISPATCHER)
        self.api.force_authenticate(dispatcher)
        self.assertEqual(self.api.post(path).status_code, 200)
        parcel.refresh_from_db()
        self.assertEqual(parcel.status, STATUS_ORDER[1])

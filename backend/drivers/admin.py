from uuid import uuid4

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.forms.models import model_to_dict
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.utils import timezone

from packages.models import TERMINAL_STATUSES
from .custody import Conflict, STEPS, record
from .dispatch import assign, before_pickup, can_dispatch
from .eligibility import eligible_pairings
from .models import Assignment, CustodyEvent, Decision, DirectTask, Driver, Pairing, Vehicle, VehicleLimits, Zone, RouteReview
from .models import ApproachReview, Availability, DispatchMode, NavigationApproval, Offer, OfferRound
from .offers import operate
from .navigation import bind, latest_fix
from .matching import Match, fixes
from .approach import assess_approach, latest_reviews, location_error, zone_key
from .routing import active_zones, assess, valid_point


@admin.register(Driver, Vehicle, Pairing)
class IntakeAdmin(admin.ModelAdmin):
    # Approved records must never be transferred to a different account or vehicle.
    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Decision)
class DecisionAdmin(IntakeAdmin):
    list_display = ("driver", "vehicle", "pairing", "outcome", "effective_at", "expires_at", "reviewer", "recorded_at")
    list_filter = ("outcome", "effective_at")
    readonly_fields = ("reviewer", "recorded_at")
    search_fields = ("driver__user__username", "pairing__driver__user__username", "vehicle__label", "pairing__vehicle__label")

    def save_model(self, request, obj, form, change):
        obj.reviewer = request.user
        super().save_model(request, obj, form, change)


class ResponseForm(forms.Form):
    action = forms.ChoiceField(choices=[(step, step.title()) for step in STEPS])
    version = forms.IntegerField(widget=forms.HiddenInput)
    revision = forms.IntegerField(widget=forms.HiddenInput)
    request_id = forms.UUIDField(widget=forms.HiddenInput)


class DispatchForm(forms.Form):
    pairing_id = forms.IntegerField(min_value=1, widget=forms.Select, label="Approved driver and vehicle")
    reason = forms.CharField(max_length=300, required=False, label="Reassignment reason")
    version = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    request_id = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, task, review, pairs, positions, **kwargs):
        super().__init__(*args, **kwargs)
        zones = list(active_zones())
        evidence = latest_reviews(review, [p.pk for p in pairs]) if review else {}

        def suitability(pair):
            delivery = assess(task, pair.vehicle, review, zones)
            if delivery.state != "Eligible":
                return str(delivery)
            leg = assess_approach(review, pair, positions.get(pair.pk), zones, evidence.get(pair.pk))
            return f"{leg.state}: {leg.reason}"

        # The transaction validates new selections. An exact replay can still
        # recover its original result after eligibility changes.
        self.fields["pairing_id"].widget.choices = [("", "Select a pairing")] + [
            (pair.pk, f"{pair} — {suitability(pair)}") for pair in pairs
        ]


class DirectionsForm(forms.ModelForm):
    previous = forms.IntegerField(min_value=0, widget=forms.HiddenInput)

    def clean_waypoints(self):
        return self.cleaned_data["waypoints"] or []

    class Meta:
        model = RouteReview
        exclude = ("task", "reviewer")
        widgets = {name: forms.TextInput for name in ("pickup_pin", "delivery_pin", "pickup_estimate", "delivery_estimate")}
        widgets["roads_checked"] = forms.CheckboxInput(attrs={"autocomplete": "off"})
        help_texts = {"roads_checked": "Check the roads, ordered waypoints and both entrances for this revision. "
                                       "Leave unchecked to save for review and pause navigation and collection."}


@admin.register(VehicleLimits)
class LimitsAdmin(admin.ModelAdmin):
    list_display = ("vehicle", "kind", "capacity_kg", "usable_km", "permitted_loads")

    def get_readonly_fields(self, request, obj=None):
        return ("vehicle",) if obj else ()


class ZoneForm(forms.ModelForm):
    class Meta:
        model = Zone
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Require a fresh attestation for each live revision.
        self.initial["verified"] = False

    def clean_name(self):
        name = self.cleaned_data["name"]
        if Zone.objects.filter(name=name, fixture=False).exists():
            raise forms.ValidationError("Edit the latest revision of this zone.")
        return name


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    form = ZoneForm
    list_display = ("name", "region", "restriction", "active", "verified", "source", "author", "recorded_at", "fixture")
    ordering = ("-pk",)
    list_filter = ("region", "fixture", "active")
    search_fields = ("name",)
    actions = None

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            not obj or (not obj.fixture and not Zone.objects.filter(name=obj.name, pk__gt=obj.pk, fixture=False).exists())
        )

    def get_readonly_fields(self, request, obj=None):
        return ("name", "region", "restriction") if obj else ()

    def save_model(self, request, obj, form, change):
        # Keep the full previous geometry and evidence for every edit.
        obj.pk = None
        obj.author = request.user
        obj.save(force_insert=True)


class OperationsAdmin(IntakeAdmin):
    actions = None

    def has_module_permission(self, request):
        return can_dispatch(request.user)

    def has_view_permission(self, request, obj=None):
        return can_dispatch(request.user)

    def has_add_permission(self, request):
        return False


@admin.register(Availability)
class AvailableAdmin(OperationsAdmin):
    list_display = ("driver_id", "driver", "pairing", "received_at", "accuracy", "freshness", "workload")
    fields = list_display
    readonly_fields = list_display

    def get_queryset(self, request):
        return fixes().select_related("pairing__driver__user")

    def workload(self, fix):
        if not fix.approved:
            return "Approval changed"
        return "Assigned" if fix.busy else "No active job"

    def freshness(self, fix):
        return location_error(fix, timezone.now()) or "Fresh"


@admin.register(DispatchMode)
class ModeAdmin(OperationsAdmin):
    list_display = ("zone_name", "shared", "actor", "changed_at")

    def has_add_permission(self, request):
        return can_dispatch(request.user)

    def has_change_permission(self, request, obj=None):
        return can_dispatch(request.user)

    def get_readonly_fields(self, request, obj=None):
        return ("zone_name",) if obj else ()

    def formfield_for_dbfield(self, field, request, **kwargs):
        if field.name == "zone_name":
            return forms.ChoiceField(choices=[(z.name, z.name) for z in active_zones().filter(restriction="")])
        return super().formfield_for_dbfield(field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        obj.actor = request.user
        obj.save()


class ApproachForm(forms.Form):
    review_id = forms.IntegerField(widget=forms.HiddenInput)
    configuration = forms.CharField(widget=forms.HiddenInput)
    pairing = forms.ModelChoiceField(queryset=Pairing.objects.none())
    origin = forms.JSONField(widget=forms.TextInput, label="Current origin [latitude, longitude]")
    accuracy = forms.FloatField(min_value=0.01, label="Origin uncertainty (metres)")
    waypoints = forms.JSONField(required=False, help_text="Ordered intermediate points as [[lat, lon], ...].")
    distance_km = forms.DecimalField(max_digits=8, decimal_places=2, min_value=0, required=False,
        help_text="Road length. Leave blank only for an unrestricted fleet position without a reviewed route.")
    source = forms.CharField(max_length=120, label="Verification source")
    reason = forms.CharField(max_length=300)
    verified = forms.BooleanField(label="I verified this current origin and any submitted road route for this vehicle.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pairing"].queryset = eligible_pairings().select_related("driver__user", "vehicle")

    def clean_origin(self):
        point = self.cleaned_data["origin"]
        if not valid_point(point):
            raise forms.ValidationError("Enter a valid origin.")
        return point

    def clean_waypoints(self):
        points = self.cleaned_data["waypoints"]
        if points is None:
            return []
        if not isinstance(points, list) or not all(map(valid_point, points)):
            raise forms.ValidationError("Enter ordered [latitude, longitude] pairs.")
        return points

    @transaction.atomic
    def record(self, task_id, actor):
        if not can_dispatch(actor):
            raise PermissionDenied
        data = self.cleaned_data
        task = DirectTask.objects.select_for_update().get(pk=task_id)
        review = task.route_reviews.order_by("-pk").first()
        zones = list(active_zones())
        if (not before_pickup(task) or not review or review.pk != data["review_id"]
                or data["configuration"] != zone_key(zones, None)):
            raise ValidationError("Booking or zones changed. Reload and verify again.")
        driver = Driver.objects.select_for_update().get(pk=data["pairing"].driver_id)
        pair = eligible_pairings().select_related("vehicle__limits").filter(pk=data["pairing"].pk).first()
        if not pair:
            raise ValidationError("Pairing is no longer approved.")
        decision = assess(task, pair.vehicle, review, zones)
        if decision.state != "Eligible":
            raise ValidationError(str(decision))
        current = task.assignments.filter(ended_at=None, pairing=pair).first()
        fix = Availability.objects.filter(driver=driver).first()
        if current and driver.kind == Driver.Kind.PARTNER:
            fix = latest_fix(current)
            if fix and not isinstance(fix, Availability):
                fix.pairing_id = pair.pk
                fix.session = None
        kind = pair.vehicle.limits.kind
        row = ApproachReview(review=review, reviewer=actor, pickup=review.pickup_pin,
            vehicle_kind=kind, zone_key=zone_key(zones, kind), session=fix.session if fix else None,
            **{k: data[k] for k in ("pairing", "origin", "accuracy", "waypoints", "distance_km", "source", "reason")})
        row.recorded_at = timezone.now()
        if row.distance_km is None and (driver.kind != Driver.Kind.FLEET or row.waypoints):
            raise ValidationError("Enter the verified approach road distance.")
        if fix:
            row.accuracy = fix.accuracy
        decision = assess_approach(review, pair, fix, zones, row)
        if decision.state != "Eligible":
            raise ValidationError(decision.reason)
        row.save(force_insert=True)
        if current:
            bind(current, review, row, decision, zones, fix)


class ReleaseForm(forms.Form):
    previous = forms.IntegerField(widget=forms.HiddenInput)
    fee = forms.DecimalField(max_digits=10, decimal_places=2, min_value=1, label="Test delivery fee (GHS)")


@admin.register(DirectTask)
class DispatchAdmin(OperationsAdmin):
    list_display = ("tracking_id", "package_name", "status", "current_holder")
    search_fields = ("tracking_id",)
    actions = None

    def offer_status(self, task, zones):
        if task.active or not before_pickup(task):
            return "—"
        if task.latest_round and task.latest_round[0].state in ("open", "review"):
            return task.latest_round[0].state.upper()
        return "Ready for release" if Match(task, zones).ready() else "Review route and load"

    def get_queryset(self, request):
        active = Assignment.objects.filter(ended_at__isnull=True).select_related(
            "pairing__driver__user", "pairing__vehicle__limits",
        )
        request.dispatch_zones = list(active_zones())
        return super().get_queryset(request).prefetch_related(
            Prefetch("rounds", queryset=OfferRound.objects.order_by("-pk")[:1], to_attr="latest_round"),
            Prefetch("assignments", queryset=active, to_attr="active"),
            Prefetch("route_reviews", queryset=RouteReview.objects.order_by("-pk")[:1], to_attr="latest_review"),
        )

    def get_list_display(self, request):
        @admin.display(description="Current route and load")
        def route_flag(task):
            if not task.active or task.status in TERMINAL_STATUSES:
                return "—"
            review = task.latest_review[0] if task.latest_review else None
            return str(assess(task, task.active[0].pairing.vehicle, review, request.dispatch_zones))

        @admin.display(description="Nearby offers")
        def offer_flag(task):
            return self.offer_status(task, request.dispatch_zones)

        return (*self.list_display, offer_flag, route_flag)

    @admin.display(description="Current driver and vehicle")
    def current_holder(self, task):
        return task.active[0].pairing if task.active else "Unassigned"

    def change_view(self, request, object_id, form_url="", extra_context=None):
        if not can_dispatch(request.user):
            raise PermissionDenied
        task = get_object_or_404(DirectTask, pk=object_id)
        history = list(task.assignments.select_related("pairing__driver__user", "pairing__vehicle", "dispatcher")
                       .order_by("-version"))
        current = history[0] if history else None
        clearance = current.navigation.order_by("-pk").first() if current else None
        if "withdraw" in request.POST:
            reason = request.POST.get("reason", "").strip()
            with transaction.atomic():
                locked = DirectTask.objects.select_for_update().get(pk=task.pk)
                live = locked.assignments.filter(ended_at=None).first()
                nav = live.navigation.order_by("-pk").first() if live else None
                if (nav and not nav.withdrawn_at and str(nav.pk) == request.POST["withdraw"]
                        and before_pickup(locked) and 0 < len(reason) <= 300):
                    nav.withdrawn_at, nav.withdrawn_by, nav.withdrawal_reason = timezone.now(), request.user, reason
                    nav.save(update_fields=["withdrawn_at", "withdrawn_by", "withdrawal_reason"])
                else:
                    self.message_user(request, "Check the current approval and enter a reason.", level="error")
            return redirect(request.path)
        events = CustodyEvent.objects.filter(assignment__task=task).select_related("actor", "assignment").order_by("-pk")
        last = events.first()
        paused = last and last.assignment == current and last.action in ("problem", "reschedule", "recovery")
        responding = "action" in request.POST
        response_form = ResponseForm(request.POST if responding else None, initial={
            "version": current.version if current else 0, "revision": last.pk if last else 0, "request_id": uuid4(),
        })
        if current and response_form.is_valid():
            try:
                record(current, request.user, **response_form.cleaned_data)
            except Conflict:
                self.message_user(request, "This exception changed. Check the latest history.", level="error")
            return redirect(request.path)
        reviews = task.route_reviews.select_related("reviewer").order_by("-pk")
        review = reviews.first()
        rounds = task.rounds.order_by("-pk").select_related("dispatcher", "closed_by").prefetch_related(
            Prefetch("offers", queryset=Offer.objects.select_related("pairing__driver__user", "pairing__vehicle").order_by("pk")))
        latest = rounds.first()
        release = ReleaseForm(request.POST if "release" in request.POST else None,
                              initial={"previous": latest.pk if latest else 0})
        if release.is_valid() or "cancel" in request.POST:
            try:
                if "cancel" in request.POST:
                    operate(task.pk, request.user, forms.IntegerField().clean(request.POST["cancel"]))
                else:
                    operate(task.pk, request.user, **release.cleaned_data)
            except ValidationError as exc:
                self.message_user(request, exc.messages[0], level="error")
            return redirect(request.path)
        query = request.GET.get("partner", "").strip()[:80]
        options = eligible_pairings().select_related("driver__user", "vehicle__limits")
        if query:
            search = Q(driver__user__username__icontains=query) | Q(vehicle__label__icontains=query)
            if query.isdecimal() and len(query) < 18:
                search |= Q(driver_id=int(query))
            options = options.filter(search)
        pairs = list(options.order_by("pk")[:50])
        positions = {fix.pairing_id: fix for fix in Availability.objects.filter(
            pairing_id__in=[p.pk for p in pairs]).select_related("pairing__vehicle", "pairing__driver__user")}
        verifying = "approach" in request.POST
        approach_form = ApproachForm(request.POST if verifying else None, initial={
            "review_id": review.pk if review else 0, "configuration": zone_key(active_zones(), None)})
        approach_form.fields["pairing"].widget.choices = [("", "Select a pairing")] + [(p.pk, str(p)) for p in pairs]
        if approach_form.is_valid():
            try:
                approach_form.record(task.pk, request.user)
            except ValidationError as exc:
                approach_form.add_error(None, exc)
            else:
                return redirect(request.path)
        correcting = "directions" in request.POST
        initial = model_to_dict(review) if review else {}
        initial["previous"] = review.pk if review else 0
        # Reuse the recorded points, never the previous dispatcher's attestation.
        initial["roads_checked"] = False
        if not review and current and current.pickup_latitude is not None and current.pickup_longitude is not None:
            initial["pickup_pin"] = [float(current.pickup_latitude), float(current.pickup_longitude)]
        directions = DirectionsForm(request.POST if correcting else None, initial=initial)
        if directions.is_valid():
            with transaction.atomic():
                locked = DirectTask.objects.select_for_update().get(pk=task.pk)
                latest = locked.route_reviews.order_by("-pk").first()
                if directions.cleaned_data["previous"] != (latest.pk if latest else 0):
                    directions.add_error(None, "Directions have changed. Reload before correcting.")
                else:
                    update = directions.save(commit=False)
                    update.task = locked
                    update.reviewer = request.user
                    update.save(force_insert=True)
                    return redirect(request.path)
        form = DispatchForm(request.POST if request.method == "POST" and not verifying and not responding and not correcting and "release" not in request.POST else None,
                            task=task, review=review, pairs=pairs, positions=positions, initial={
            "version": current.version if current else 0, "request_id": uuid4(),
        })
        if form.is_valid():
            try:
                row = assign(task.pk, request.user, **form.cleaned_data)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                self.message_user(request, f"Assignment version {row.version} recorded. Current history is shown below.")
                return redirect(request.path)
        return TemplateResponse(request, "admin/drivers/dispatch.html", {
            **self.admin_site.each_context(request), "title": f"Dispatch {task.tracking_id}", "task": task,
            "rounds": Paginator(rounds, 10).get_page(request.GET.get("page")), "latest": latest,
            "release": release, "ready": not current and before_pickup(task) and Match(task).ready(),
            "withdrawals": NavigationApproval.objects.filter(assignment__task=task, withdrawn_at__isnull=False)
                .select_related("withdrawn_by", "assignment").order_by("-pk"),
            "clearance": clearance, "job_position": latest_fix(current) if current and before_pickup(task) else None,
            "approach_form": approach_form,
            "approaches": ApproachReview.objects.filter(review__task=task).select_related(
                "pairing__driver__user", "pairing__vehicle", "reviewer").order_by("-pk"),
            "origins": positions.values(), "query": query,
            "directions": directions, "reviews": reviews,
            "assessment": assess(task, current.pairing.vehicle, review) if current else None,
            "events": events, "response_form": response_form, "paused": paused,
            "history": history, "form": form, "before_pickup": before_pickup(task),
        })

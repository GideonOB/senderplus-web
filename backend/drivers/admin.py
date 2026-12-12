from uuid import uuid4

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.forms.models import model_to_dict
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse

from packages.models import TERMINAL_STATUSES
from .custody import Conflict, STEPS, record
from .dispatch import assign, before_pickup, can_dispatch
from .eligibility import eligible_pairings
from .models import Assignment, CustodyEvent, Decision, DirectTask, Driver, Pairing, Vehicle, VehicleLimits, Zone, RouteReview
from .routing import active_zones, assess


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

    def __init__(self, *args, task, review, **kwargs):
        super().__init__(*args, **kwargs)
        zones = list(active_zones())
        pairs = eligible_pairings().select_related("driver__user", "vehicle__limits").order_by("driver__user__username", "vehicle__label")
        # The transaction validates new selections. An exact replay can still
        # recover its original result after eligibility changes.
        self.fields["pairing_id"].widget.choices = [("", "Select a pairing")] + [
            (pair.pk, f"{pair} — {assess(task, pair.vehicle, review, zones)}") for pair in pairs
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


@admin.register(DirectTask)
class DispatchAdmin(IntakeAdmin):
    list_display = ("tracking_id", "package_name", "status", "current_holder")
    search_fields = ("tracking_id",)
    actions = None

    def has_module_permission(self, request):
        return can_dispatch(request.user)

    def has_view_permission(self, request, obj=None):
        return can_dispatch(request.user)

    def has_add_permission(self, request):
        return False

    def get_queryset(self, request):
        active = Assignment.objects.filter(ended_at__isnull=True).select_related(
            "pairing__driver__user", "pairing__vehicle__limits",
        )
        request.dispatch_zones = list(active_zones())
        return super().get_queryset(request).prefetch_related(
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

        return (*self.list_display, route_flag)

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
        form = DispatchForm(request.POST if request.method == "POST" and not responding and not correcting else None,
                            task=task, review=review, initial={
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
            "directions": directions, "reviews": reviews,
            "assessment": assess(task, current.pairing.vehicle, review) if current else None,
            "events": events, "response_form": response_form, "paused": paused,
            "history": history, "form": form, "before_pickup": before_pickup(task),
        })

from uuid import uuid4

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse

from .custody import Conflict, STEPS, record
from .dispatch import assign, before_pickup, can_dispatch
from .eligibility import eligible_pairings

from .models import Assignment, CustodyEvent, Decision, DirectTask, Driver, Pairing, Vehicle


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
    pickup_latitude = forms.DecimalField(min_value=-90, max_value=90, decimal_places=5, required=False,
                                         label="Confirmed pickup latitude")
    pickup_longitude = forms.DecimalField(min_value=-180, max_value=180, decimal_places=5, required=False,
                                          label="Confirmed pickup longitude")
    version = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    request_id = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        pairs = eligible_pairings().select_related("driver__user", "vehicle").order_by("driver__user__username", "vehicle__label")
        # The transaction validates new selections. An exact replay can still
        # recover its original result after eligibility changes.
        self.fields["pairing_id"].widget.choices = [("", "Select a pairing")] + [(p.pk, str(p)) for p in pairs]

    def clean(self):
        data = super().clean()
        if (data.get("pickup_latitude") is None) != (data.get("pickup_longitude") is None):
            raise forms.ValidationError("Enter both coordinates of a confirmed pickup pin or leave both blank.")
        return data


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
        active = Assignment.objects.filter(ended_at__isnull=True).select_related("pairing__driver__user", "pairing__vehicle")
        return super().get_queryset(request).prefetch_related(Prefetch("assignments", queryset=active, to_attr="active"))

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
        form = DispatchForm(request.POST if request.method == "POST" and not responding else None, initial={
            "version": current.version if current else 0, "request_id": uuid4(),
            "pickup_latitude": current.pickup_latitude if current else None,
            "pickup_longitude": current.pickup_longitude if current else None,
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
            "events": events, "response_form": response_form, "paused": paused,
            "history": history, "form": form, "before_pickup": before_pickup(task),
        })

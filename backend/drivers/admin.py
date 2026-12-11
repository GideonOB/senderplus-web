from django.contrib import admin

from .models import Decision, Driver, Pairing, Vehicle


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

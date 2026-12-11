from django.contrib import admin

from accounts.permissions import can_manage_deliveries
from .models import BookingEmail, Package, SupportInternalNote, SupportMessage, SupportRequest


@admin.register(Package)
class PackageAdmin(admin.ModelAdmin):
    list_display = (
        "tracking_id",
        "sender_name",
        "recipient_name",
        "service",
        "purpose",
        "business_party",
        "status",
        "clarification_required",
        "created_at",
    )
    search_fields = ("tracking_id", "sender_name", "recipient_name", "sender_business_name", "recipient_business_name")
    list_filter = ("service", "purpose", "business_party", "booking_role", "status", "clarification_required", "created_at")
    readonly_fields = (
        "tracking_id", "service", "status", "purpose", "business_party", "sender_business_name",
        "recipient_business_name", "sender_business_profile", "recipient_business_profile", "created_at", "updated_at",
    )
    actions = ("advance_status_action",)

    def save_model(self, request, obj, form, change):
        if change:
            # Never overwrite a concurrent collection or delivery with a stale form.
            obj.status = Package.objects.select_for_update().get(pk=obj.pk).status
        super().save_model(request, obj, form, change)

    def has_advance_permission(self, request):
        return can_manage_deliveries(request.user)

    @admin.action(permissions=["advance"], description="Advance status for selected packages")
    def advance_status_action(self, request, queryset):
        for package in queryset:
            package.advance_status()


class SupportReplyInline(admin.TabularInline):
    model = SupportMessage
    fields = ("message", "from_staff", "author", "created_at")
    readonly_fields = ("from_staff", "author", "created_at")
    can_delete = False
    extra = 0

    def has_change_permission(self, request, obj=None):
        return False


class SupportNoteInline(SupportReplyInline):
    model = SupportInternalNote
    fields = ("message", "author", "created_at")
    readonly_fields = ("author", "created_at")


@admin.register(SupportRequest)
class SupportAdmin(admin.ModelAdmin):
    list_display = ("reference", "subject", "category", "status", "updated_at")
    list_filter = ("category", "status")
    search_fields = ("reference", "subject", "booking__tracking_id")
    readonly_fields = ("reference", "owner", "booking", "subject", "category", "message", "created_at", "updated_at")
    inlines = [SupportReplyInline, SupportNoteInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_formset(self, request, form, formset, change):
        for entry in formset.save(commit=False):
            if not entry._state.adding:
                continue
            entry.author = request.user
            if isinstance(entry, SupportMessage):
                entry.from_staff = True
            entry.save()


@admin.register(BookingEmail)
class BookingEmailAdmin(admin.ModelAdmin):
    list_display = ("booking", "state", "attempts", "next_attempt_at", "last_error")
    list_filter = ("state",)
    search_fields = ("booking__tracking_id",)
    fields = ("booking", "state", "attempts", "next_attempt_at", "last_error", "created_at", "updated_at")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

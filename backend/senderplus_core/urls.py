from drivers.inbox import JobLocation, AvailabilityView, Inbox, Respond, Receipt
from django.contrib import admin
from django.urls import include, path
from drivers.views import ActionReceipt, JobAction, ProofView, DriverStatus, VehicleAccess, Today, JobDetail

urlpatterns = [
    path("driver/jobs/<int:assignment_id>/location", JobLocation.as_view()),
    path("driver/jobs/<int:assignment_id>/actions", JobAction.as_view()),
    path("driver/jobs/<int:assignment_id>/actions/<int:version>/<uuid:request_id>", ActionReceipt.as_view()),
    path("deliveries/<str:tracking_id>/proof", ProofView.as_view()),
    path("driver/availability", AvailabilityView.as_view()),
    path("driver/offers", Inbox.as_view()),
    path("driver/offers/<int:offer_id>/respond", Respond.as_view()),
    path("driver/offers/<int:offer_id>/responses/<uuid:request_id>", Receipt.as_view()),
    path("driver/status", DriverStatus.as_view()),
    path("driver/jobs", Today.as_view()),
    path("driver/jobs/<int:assignment_id>", JobDetail.as_view()),
    path("driver/vehicles/<int:vehicle_id>/access", VehicleAccess.as_view()),
    path("admin/", admin.site.urls),

    # API endpoints used by the React frontend
    path("auth/", include("accounts.urls")),
    path("", include("packages.urls")),
]

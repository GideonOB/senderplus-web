from django.contrib import admin
from django.urls import include, path
from drivers.views import DriverStatus, VehicleAccess, Today, JobDetail

urlpatterns = [
    path("driver/status", DriverStatus.as_view()),
    path("driver/jobs", Today.as_view()),
    path("driver/jobs/<int:assignment_id>", JobDetail.as_view()),
    path("driver/vehicles/<int:vehicle_id>/access", VehicleAccess.as_view()),
    path("admin/", admin.site.urls),

    # API endpoints used by the React frontend
    path("auth/", include("accounts.urls")),
    path("", include("packages.urls")),
]

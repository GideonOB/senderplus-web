from django.contrib import admin
from django.urls import include, path
from drivers.views import DriverStatus, VehicleAccess

urlpatterns = [
    path("driver/status", DriverStatus.as_view()),
    path("driver/vehicles/<int:vehicle_id>/access", VehicleAccess.as_view()),
    path("admin/", admin.site.urls),

    # API endpoints used by the React frontend
    path("auth/", include("accounts.urls")),
    path("", include("packages.urls")),
]

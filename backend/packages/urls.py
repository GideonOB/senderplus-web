from django.urls import path

from .customer_views import (
    AddressCollection, AddressDetail, BusinessCollection, BusinessDetail, PublicSupportView, SupportCollection,
    SupportMessagesView, SupportTicketView,
)
from .media_views import MediaPolicyView, ParcelPhotoView
from .views import (
    AdvanceStatusView,
    CustomerDashboardView,
    MyDeliveryDetailView,
    MyDeliveryListView,
    SubmitPackageView,
    TrackPackageView,
)

urlpatterns = [
    path("media-policy", MediaPolicyView.as_view()),
    path("deliveries/<str:tracking_id>/photo", ParcelPhotoView.as_view(), name="parcel-photo"),
    path("dashboard", CustomerDashboardView.as_view()),
    path("business-profiles", BusinessCollection.as_view()),
    path("business-profiles/<uuid:pk>", BusinessDetail.as_view()),
    path("addresses", AddressCollection.as_view()),
    path("addresses/<int:pk>", AddressDetail.as_view()),
    path("help", PublicSupportView.as_view()),
    path("support-requests", SupportCollection.as_view()),
    path("support-requests/<uuid:ref>", SupportTicketView.as_view()),
    path("support-requests/<uuid:ref>/messages", SupportMessagesView.as_view()),
    path("submit-package", SubmitPackageView.as_view(), name="submit-package"),
    path("track/<str:tracking_id>", TrackPackageView.as_view(), name="track-package"),
    path("deliveries", MyDeliveryListView.as_view(), name="my-deliveries"),
    path(
        "deliveries/<str:tracking_id>",
        MyDeliveryDetailView.as_view(),
        name="my-delivery-detail",
    ),
    path(
        "advance-status/<str:tracking_id>",
        AdvanceStatusView.as_view(),
        name="advance-status",
    ),
]

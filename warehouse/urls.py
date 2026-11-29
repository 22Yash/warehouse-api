from django.urls import path

from .views import (
    DashboardActivityView,
    DashboardHistoryView,
    DashboardPalletsView,
    DashboardSummaryView,
    LocationListView,
    PalletDetailView,
    PalletLoadView,
    PalletUnloadView,
    ShuttleListView,
)

urlpatterns = [
    path("locations/", LocationListView.as_view(), name="location-list"),
    path("pallets/load/", PalletLoadView.as_view(), name="pallet-load"),
    path("pallets/<int:pallet_id>/", PalletDetailView.as_view(), name="pallet-detail"),
    path(
        "pallets/<int:pallet_id>/unload/",
        PalletUnloadView.as_view(),
        name="pallet-unload",
    ),
    path("shuttles/", ShuttleListView.as_view(), name="shuttle-list"),
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("dashboard/history/", DashboardHistoryView.as_view(), name="dashboard-history"),
    path("dashboard/pallets/", DashboardPalletsView.as_view(), name="dashboard-pallets"),
    path(
        "dashboard/activity/",
        DashboardActivityView.as_view(),
        name="dashboard-activity",
    ),
]

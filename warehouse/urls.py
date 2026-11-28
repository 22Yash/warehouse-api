from django.urls import path

from .views import LocationListView, PalletDetailView, PalletLoadView, PalletUnloadView

urlpatterns = [
    path("locations/", LocationListView.as_view(), name="location-list"),
    path("pallets/load/", PalletLoadView.as_view(), name="pallet-load"),
    path("pallets/<int:pallet_id>/", PalletDetailView.as_view(), name="pallet-detail"),
    path(
        "pallets/<int:pallet_id>/unload/",
        PalletUnloadView.as_view(),
        name="pallet-unload",
    ),
]

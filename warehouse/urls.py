from django.urls import path

from .views import LocationListView, PalletDetailView

urlpatterns = [
    path("locations/", LocationListView.as_view(), name="location-list"),
    path("pallets/<int:pallet_id>/", PalletDetailView.as_view(), name="pallet-detail"),
]

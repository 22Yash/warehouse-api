from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.errors import error_response

from .models import Location, Pallet
from .serializers import PalletDetailSerializer, PalletSummarySerializer


class HealthView(APIView):
    """Unauthenticated readiness check verifying database connectivity."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except DatabaseError:
            return Response(
                {"status": "error"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class LocationListView(APIView):
    """Return all 25 grid cells ordered row-major (row, column) with derived occupancy."""

    def get(self, request):
        locations = list(Location.objects.order_by("row", "column"))
        in_stock_pallets = Pallet.objects.filter(status=Pallet.Status.IN_STOCK)
        pallet_by_location_id = {
            pallet.location_id: pallet for pallet in in_stock_pallets
        }

        payload = []
        for loc in locations:
            pallet = pallet_by_location_id.get(loc.id)
            payload.append(
                {
                    "code": loc.code,
                    "column": loc.column,
                    "row": loc.row,
                    "is_transfer_point": loc.is_transfer_point,
                    "occupied": pallet is not None,
                    "pallet": (
                        PalletSummarySerializer(pallet).data
                        if pallet is not None
                        else None
                    ),
                }
            )
        return Response(payload, status=status.HTTP_200_OK)


class PalletDetailView(APIView):
    """Return full details for a pallet by id."""

    def get(self, request, pallet_id: int):
        pallet = (
            Pallet.objects.select_related("location", "loaded_by", "unloaded_by")
            .filter(id=pallet_id)
            .first()
        )
        if pallet is None:
            return error_response(
                code="not_found",
                message="Pallet not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return Response(PalletDetailSerializer(pallet).data, status=status.HTTP_200_OK)

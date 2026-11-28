from django.db import DatabaseError, connection
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsTechnicianOrAdmin
from config.errors import error_response

from .models import Location, Pallet
from .serializers import (
    LoadPalletSerializer,
    PalletDetailSerializer,
    PalletSummarySerializer,
    UnloadPalletSerializer,
)
from .services import ServiceError, load_pallet, unload_pallet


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


class PalletLoadView(APIView):
    """Load a pallet at A1 and transfer it to a free storage location."""

    permission_classes = [IsTechnicianOrAdmin]

    def post(self, request):
        serializer = LoadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            pallet = load_pallet(
                user=request.user,
                pallet_number=data["pallet_number"],
                barcode=data["barcode"],
                product_name=data["product_name"],
                quantity=data["quantity"],
                destination_code=data["destination"],
            )
        except ServiceError as err:
            return error_response(
                code=err.code,
                message=err.message,
                status_code=err.status_code,
                fields=err.fields,
            )

        return Response(
            PalletDetailSerializer(pallet).data,
            status=status.HTTP_201_CREATED,
        )


class PalletUnloadView(APIView):
    """Unload a pallet from the seen location back to A1 and remove it from stock."""

    permission_classes = [IsTechnicianOrAdmin]

    def post(self, request, pallet_id: int):
        serializer = UnloadPalletSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            pallet = unload_pallet(
                user=request.user,
                pallet_id=pallet_id,
                location_code=serializer.validated_data["location"],
            )
        except ServiceError as err:
            return error_response(
                code=err.code,
                message=err.message,
                status_code=err.status_code,
                fields=err.fields,
            )

        return Response(
            PalletDetailSerializer(pallet).data,
            status=status.HTTP_200_OK,
        )

from rest_framework import serializers

from .models import Pallet


class PalletSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    pallet_number = serializers.CharField(read_only=True)
    product_name = serializers.CharField(read_only=True)
    quantity = serializers.IntegerField(read_only=True)


class PalletDetailSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()
    loaded_by = serializers.CharField(source="loaded_by.username", read_only=True)
    unloaded_by = serializers.SerializerMethodField()

    class Meta:
        model = Pallet
        fields = [
            "id",
            "pallet_number",
            "barcode",
            "product_name",
            "quantity",
            "status",
            "location",
            "loaded_at",
            "loaded_by",
            "unloaded_at",
            "unloaded_by",
        ]

    def get_location(self, obj: Pallet) -> str | None:
        return obj.location.code if obj.location else None

    def get_unloaded_by(self, obj: Pallet) -> str | None:
        return obj.unloaded_by.username if obj.unloaded_by else None

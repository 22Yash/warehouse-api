from rest_framework import serializers

from .models import Pallet


class StrictTextField(serializers.Field):
    """Require a JSON string, trim whitespace, preserve case, and check length."""

    def __init__(self, *, min_length: int, max_length: int, **kwargs):
        self.min_length = min_length
        self.max_length = max_length
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError("Must be a text string.")
        trimmed = data.strip()
        if len(trimmed) < self.min_length:
            if self.min_length == 1:
                raise serializers.ValidationError("This field may not be blank.")
            raise serializers.ValidationError(
                f"Ensure this field has at least {self.min_length} characters."
            )
        if len(trimmed) > self.max_length:
            raise serializers.ValidationError(
                f"Ensure this field has no more than {self.max_length} characters."
            )
        return trimmed


class StrictIntegerField(serializers.Field):
    """Require an actual JSON integer (rejecting strings, floats, and booleans)."""

    def __init__(self, *, min_value: int, max_value: int, **kwargs):
        self.min_value = min_value
        self.max_value = max_value
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        if isinstance(data, bool) or not isinstance(data, int):
            raise serializers.ValidationError("Must be a whole integer.")
        if data < self.min_value or data > self.max_value:
            raise serializers.ValidationError(
                f"Must be between {self.min_value} and {self.max_value}."
            )
        return data


class LoadPalletSerializer(serializers.Serializer):
    pallet_number = StrictTextField(min_length=3, max_length=30)
    barcode = StrictTextField(min_length=3, max_length=64)
    product_name = StrictTextField(min_length=1, max_length=100)
    quantity = StrictIntegerField(min_value=1, max_value=10_000)
    destination = StrictTextField(min_length=1, max_length=4)


class UnloadPalletSerializer(serializers.Serializer):
    location = StrictTextField(min_length=1, max_length=4)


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

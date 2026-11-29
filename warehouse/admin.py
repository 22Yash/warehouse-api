from django.contrib import admin

from .models import DailyOccupancy, Location, Pallet, Shuttle, StockMovement


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("code", "column", "row", "is_transfer_point")
    list_filter = ("is_transfer_point", "column")


@admin.register(Pallet)
class PalletAdmin(admin.ModelAdmin):
    list_display = (
        "pallet_number",
        "barcode",
        "product_name",
        "quantity",
        "status",
        "location",
    )
    list_filter = ("status",)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        "pallet",
        "action",
        "from_location",
        "to_location",
        "performed_by",
        "performed_at",
    )
    list_filter = ("action",)


@admin.register(Shuttle)
class ShuttleAdmin(admin.ModelAdmin):
    list_display = ("identifier", "status", "battery_percent", "updated_at")
    list_filter = ("status",)


@admin.register(DailyOccupancy)
class DailyOccupancyAdmin(admin.ModelAdmin):
    list_display = ("date", "occupied", "capacity")

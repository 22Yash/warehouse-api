from django.conf import settings
from django.db import models
from django.utils import timezone


class Location(models.Model):
    """A cell on the 5x5 warehouse grid (24 storage cells + transfer point A1)."""

    code = models.CharField(max_length=4, unique=True)
    column = models.CharField(max_length=1)
    row = models.PositiveSmallIntegerField()
    is_transfer_point = models.BooleanField(default=False)

    class Meta:
        ordering = ["row", "column"]

    def __str__(self) -> str:
        return self.code


class PalletStatus(models.TextChoices):
    IN_STOCK = "IN_STOCK", "In stock"
    UNLOADED = "UNLOADED", "Unloaded"


class Pallet(models.Model):
    """A pallet record; UNLOADED rows remain for audit history."""

    Status = PalletStatus

    pallet_number = models.CharField(max_length=30)
    barcode = models.CharField(max_length=64)
    product_name = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16,
        choices=PalletStatus.choices,
        default=PalletStatus.IN_STOCK,
    )
    location = models.ForeignKey(
        Location,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="pallets",
    )
    loaded_at = models.DateTimeField(default=timezone.now)
    loaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="loaded_pallets",
    )
    unloaded_at = models.DateTimeField(null=True, blank=True)
    unloaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="unloaded_pallets",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["location"],
                condition=models.Q(status=PalletStatus.IN_STOCK),
                name="uniq_in_stock_pallet_per_location",
            ),
            models.UniqueConstraint(
                fields=["pallet_number"],
                condition=models.Q(status=PalletStatus.IN_STOCK),
                name="uniq_in_stock_pallet_number",
            ),
            models.UniqueConstraint(
                fields=["barcode"],
                condition=models.Q(status=PalletStatus.IN_STOCK),
                name="uniq_in_stock_barcode",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status=PalletStatus.IN_STOCK, location__isnull=False)
                    | models.Q(status=PalletStatus.UNLOADED, location__isnull=True)
                ),
                name="chk_pallet_status_matches_location",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="chk_pallet_quantity_gte_1",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pallet_number} ({self.status})"


class MovementAction(models.TextChoices):
    LOAD = "LOAD", "Load"
    UNLOAD = "UNLOAD", "Unload"


class StockMovement(models.Model):
    """Append-only movement log between A1 and storage locations."""

    Action = MovementAction

    pallet = models.ForeignKey(
        Pallet,
        on_delete=models.PROTECT,
        related_name="movements",
    )
    action = models.CharField(max_length=16, choices=MovementAction.choices)
    from_location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name="outgoing_movements",
    )
    to_location = models.ForeignKey(
        Location,
        on_delete=models.PROTECT,
        related_name="incoming_movements",
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stock_movements",
    )
    performed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-performed_at", "-id"]

    def __str__(self) -> str:
        return f"{self.action} {self.pallet.pallet_number}: {self.from_location} -> {self.to_location}"

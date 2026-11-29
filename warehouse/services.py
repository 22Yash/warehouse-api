from datetime import datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from warehouse.models import DailyOccupancy, Location, Pallet, StockMovement


class ServiceError(Exception):
    """Domain error mapped cleanly to the standard API error response."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int,
        fields: dict[str, list[str]] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.fields = fields or {}


def _find_load_conflict(
    destination: Location, pallet_number: str, barcode: str
) -> ServiceError | None:
    if Pallet.objects.filter(
        location=destination, status=Pallet.Status.IN_STOCK
    ).exists():
        msg = f"Location {destination.code} is already occupied."
        return ServiceError(
            code="location_occupied",
            message=msg,
            status_code=409,
            fields={"destination": [msg]},
        )

    if Pallet.objects.filter(
        pallet_number=pallet_number, status=Pallet.Status.IN_STOCK
    ).exists():
        msg = f"Pallet number '{pallet_number}' is already in stock."
        return ServiceError(
            code="duplicate_pallet_number",
            message=msg,
            status_code=409,
            fields={"pallet_number": [msg]},
        )

    if Pallet.objects.filter(barcode=barcode, status=Pallet.Status.IN_STOCK).exists():
        msg = f"Barcode '{barcode}' is already in stock."
        return ServiceError(
            code="duplicate_barcode",
            message=msg,
            status_code=409,
            fields={"barcode": [msg]},
        )

    return None


def _check_load_fast_path(
    destination: Location, pallet_number: str, barcode: str
) -> ServiceError | None:
    return _find_load_conflict(destination, pallet_number, barcode)


def load_pallet(
    *,
    user,
    pallet_number: str,
    barcode: str,
    product_name: str,
    quantity: int,
    destination_code: str,
) -> Pallet:
    destination = Location.objects.filter(code=destination_code).first()
    if destination is None:
        msg = f"Unknown location '{destination_code}'."
        raise ServiceError(
            code="unknown_location",
            message=msg,
            status_code=400,
            fields={"destination": [msg]},
        )

    if destination.is_transfer_point:
        msg = f"{destination.code} is the transfer point and cannot store pallets."
        raise ServiceError(
            code="transfer_point_not_allowed",
            message=msg,
            status_code=400,
            fields={"destination": [msg]},
        )

    conflict = _check_load_fast_path(destination, pallet_number, barcode)
    if conflict is not None:
        raise conflict

    transfer_point = Location.objects.filter(is_transfer_point=True).first()
    if transfer_point is None:
        raise ServiceError(
            code="transfer_point_missing",
            message="Warehouse transfer point is not configured.",
            status_code=500,
        )

    # Catch IntegrityError outside transaction.atomic() so Django rolls back cleanly
    # before re-querying current state.
    try:
        with transaction.atomic():
            now = timezone.now()
            pallet = Pallet.objects.create(
                pallet_number=pallet_number,
                barcode=barcode,
                product_name=product_name,
                quantity=quantity,
                status=Pallet.Status.IN_STOCK,
                location=destination,
                loaded_at=now,
                loaded_by=user,
            )
            StockMovement.objects.create(
                pallet=pallet,
                action=StockMovement.Action.LOAD,
                from_location=transfer_point,
                to_location=destination,
                performed_by=user,
                performed_at=now,
            )
    except IntegrityError as exc:
        conflict = _find_load_conflict(destination, pallet_number, barcode)
        if conflict is not None:
            raise conflict from exc
        raise ServiceError(
            code="conflict",
            message="Could not load pallet due to a concurrent state change.",
            status_code=409,
        ) from exc

    return Pallet.objects.select_related("location", "loaded_by", "unloaded_by").get(
        id=pallet.id
    )


def unload_pallet(*, user, pallet_id: int, location_code: str) -> Pallet:
    location = Location.objects.filter(code=location_code).first()
    if location is None:
        msg = f"Unknown location '{location_code}'."
        raise ServiceError(
            code="unknown_location",
            message=msg,
            status_code=400,
            fields={"location": [msg]},
        )

    if location.is_transfer_point:
        msg = f"{location.code} is the transfer point and holds no stored pallets."
        raise ServiceError(
            code="transfer_point_not_allowed",
            message=msg,
            status_code=400,
            fields={"location": [msg]},
        )

    pallet = Pallet.objects.filter(id=pallet_id).first()
    if pallet is None:
        raise ServiceError(
            code="not_found",
            message="Pallet not found.",
            status_code=404,
        )

    transfer_point = Location.objects.filter(is_transfer_point=True).first()
    if transfer_point is None:
        raise ServiceError(
            code="transfer_point_missing",
            message="Warehouse transfer point is not configured.",
            status_code=500,
        )

    with transaction.atomic():
        now = timezone.now()
        updated = Pallet.objects.filter(
            id=pallet_id,
            status=Pallet.Status.IN_STOCK,
            location=location,
        ).update(
            status=Pallet.Status.UNLOADED,
            location=None,
            unloaded_at=now,
            unloaded_by=user,
        )
        if updated == 1:
            StockMovement.objects.create(
                pallet_id=pallet_id,
                action=StockMovement.Action.UNLOAD,
                from_location=location,
                to_location=transfer_point,
                performed_by=user,
                performed_at=now,
            )
            return Pallet.objects.select_related(
                "location", "loaded_by", "unloaded_by"
            ).get(id=pallet_id)

    current = Pallet.objects.select_related("location").get(id=pallet_id)
    other_at_location = (
        Pallet.objects.filter(location=location, status=Pallet.Status.IN_STOCK)
        .exclude(id=pallet_id)
        .exists()
    )

    if other_at_location:
        raise ServiceError(
            code="location_holds_other_pallet",
            message=f"Location {location.code} now holds a different pallet.",
            status_code=409,
        )

    if current.status == Pallet.Status.UNLOADED:
        raise ServiceError(
            code="already_unloaded",
            message="This pallet has already been unloaded.",
            status_code=409,
        )

    current_loc = current.location.code if current.location else "unknown"
    raise ServiceError(
        code="pallet_not_at_location",
        message=f"This pallet is no longer at {location.code} (currently at {current_loc}).",
        status_code=409,
    )


def get_dashboard_summary() -> dict:
    capacity = Location.objects.filter(is_transfer_point=False).count()
    in_stock = Pallet.objects.filter(status=Pallet.Status.IN_STOCK)
    agg = in_stock.aggregate(
        total_pallets=Count("id"),
        total_quantity=Sum("quantity"),
    )
    occupied = agg["total_pallets"] or 0
    free = max(0, capacity - occupied)
    occupancy_percent = round((occupied / capacity) * 100, 1) if capacity else 0.0
    oldest = in_stock.order_by("loaded_at", "id").values("pallet_number", "loaded_at").first()

    return {
        "occupied": occupied,
        "free": free,
        "capacity": capacity,
        "occupancy_percent": occupancy_percent,
        "total_pallets": occupied,
        "total_quantity": agg["total_quantity"] or 0,
        "oldest_pallet": (
            {
                "pallet_number": oldest["pallet_number"],
                "loaded_at": oldest["loaded_at"],
            }
            if oldest
            else None
        ),
    }


def get_dashboard_history() -> list[dict]:
    today = timezone.localdate()
    capacity = Location.objects.filter(is_transfer_point=False).count()
    past_dates = [today - timedelta(days=offset) for offset in range(6, 0, -1)]
    seeded_by_date = {
        row.date: row for row in DailyOccupancy.objects.filter(date__in=past_dates)
    }
    tz = timezone.get_current_timezone()

    points: list[dict] = []
    for day in past_dates:
        seeded = seeded_by_date.get(day)
        if seeded is not None:
            occupied = seeded.occupied
            day_capacity = seeded.capacity
            source = "seeded"
        else:
            end_of_day = timezone.make_aware(datetime.combine(day, time.max), tz)
            occupied = (
                Pallet.objects.filter(loaded_at__lte=end_of_day)
                .filter(Q(unloaded_at__isnull=True) | Q(unloaded_at__gt=end_of_day))
                .count()
            )
            day_capacity = capacity
            source = "computed"

        points.append(
            {
                "date": day.isoformat(),
                "occupied": occupied,
                "free": max(0, day_capacity - occupied),
                "capacity": day_capacity,
                "source": source,
            }
        )

    live_occupied = Pallet.objects.filter(status=Pallet.Status.IN_STOCK).count()
    points.append(
        {
            "date": today.isoformat(),
            "occupied": live_occupied,
            "free": max(0, capacity - live_occupied),
            "capacity": capacity,
            "source": "live",
        }
    )
    return points

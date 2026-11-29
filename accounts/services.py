from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.authtoken.models import Token

from accounts.models import User


class AccountServiceError(Exception):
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


def create_managed_user(*, username: str, password: str, role: str) -> User:
    if User.objects.filter(username=username).exists():
        msg = "A user with that username already exists."
        raise AccountServiceError(
            code="validation_error",
            message="Validation failed.",
            status_code=status.HTTP_400_BAD_REQUEST,
            fields={"username": [msg]},
        )

    try:
        with transaction.atomic():
            return User.objects.create_user(
                username=username,
                password=password,
                role=role,
                is_active=True,
            )
    except IntegrityError as exc:
        msg = "A user with that username already exists."
        raise AccountServiceError(
            code="validation_error",
            message="Validation failed.",
            status_code=status.HTTP_400_BAD_REQUEST,
            fields={"username": [msg]},
        ) from exc


def update_managed_user(
    *,
    user_id: int,
    role: str | None = None,
    is_active: bool | None = None,
) -> User:
    target = User.objects.filter(id=user_id).first()
    if target is None:
        raise AccountServiceError(
            code="not_found",
            message="User not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    with transaction.atomic():
        target = User.objects.select_for_update().get(id=user_id)
        role_changed = role is not None and role != target.role
        deactivating = is_active is False and target.is_active

        if target.role == User.Role.ADMIN and target.is_active and (role_changed or deactivating):
            has_other_active_admin = (
                User.objects.filter(role=User.Role.ADMIN, is_active=True)
                .exclude(id=target.id)
                .exists()
            )
            if not has_other_active_admin:
                raise AccountServiceError(
                    code="last_admin_protected",
                    message="Cannot deactivate or demote the last active admin.",
                    status_code=status.HTTP_409_CONFLICT,
                )

        updated_fields: list[str] = []
        if role_changed and role is not None:
            target.role = role
            updated_fields.append("role")
        if is_active is not None and is_active != target.is_active:
            target.is_active = is_active
            updated_fields.append("is_active")

        if updated_fields:
            target.save(update_fields=updated_fields)

        if role_changed or deactivating:
            Token.objects.filter(user=target).delete()

        return target


def reset_managed_user_password(*, user_id: int, password: str) -> User:
    target = User.objects.filter(id=user_id).first()
    if target is None:
        raise AccountServiceError(
            code="not_found",
            message="User not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    with transaction.atomic():
        target.set_password(password)
        target.save(update_fields=["password"])
        Token.objects.filter(user=target).delete()
    return target

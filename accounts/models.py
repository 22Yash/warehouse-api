from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.TextChoices):
    ADMIN = "ADMIN", "Admin"
    AUDITOR = "AUDITOR", "Auditor"
    TECHNICIAN = "TECHNICIAN", "Technician"


class User(AbstractUser):
    """Custom user model carrying a single warehouse role."""

    Role = UserRole

    role = models.CharField(
        max_length=16,
        choices=UserRole.choices,
        # Least-privilege default: read-only until explicitly assigned otherwise.
        default=UserRole.AUDITOR,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role__in=UserRole.values),
                name="accounts_user_valid_role",
            ),
        ]

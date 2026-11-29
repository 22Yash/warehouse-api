from rest_framework import serializers

from .models import User

ASSIGNABLE_ROLES = (User.Role.AUDITOR, User.Role.TECHNICIAN)


class StrictUsernameField(serializers.Field):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError("Must be a text string.")
        trimmed = data.strip()
        if not trimmed:
            raise serializers.ValidationError("This field may not be blank.")
        if len(trimmed) > 150:
            raise serializers.ValidationError(
                "Ensure this field has no more than 150 characters."
            )
        return trimmed


class StrictPasswordField(serializers.Field):
    def __init__(self, **kwargs):
        kwargs.setdefault("write_only", True)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError("Must be a text string.")
        if any(ch.isspace() for ch in data):
            raise serializers.ValidationError("Password must not contain whitespace.")
        if len(data) < 12 or len(data) > 128:
            raise serializers.ValidationError(
                "Password must be between 12 and 128 characters."
            )
        return data


class AssignableRoleField(serializers.Field):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            raise serializers.ValidationError("Must be a valid role string.")
        if data not in ASSIGNABLE_ROLES:
            raise serializers.ValidationError(
                "Role must be AUDITOR or TECHNICIAN."
            )
        return data


class StrictBooleanField(serializers.Field):
    def to_internal_value(self, data):
        if not isinstance(data, bool):
            raise serializers.ValidationError("Must be a boolean.")
        return data


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(trim_whitespace=True, max_length=150)
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class UserSummarySerializer(serializers.Serializer):
    username = serializers.CharField(read_only=True)
    role = serializers.CharField(read_only=True)


class UserAdminListSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "role", "is_active", "date_joined"]


class UserCreateSerializer(serializers.Serializer):
    username = StrictUsernameField()
    password = StrictPasswordField()
    role = AssignableRoleField()


class UserUpdateSerializer(serializers.Serializer):
    role = AssignableRoleField(required=False)
    is_active = StrictBooleanField(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Provide at least one of role or is_active."
            )
        return attrs


class ResetPasswordSerializer(serializers.Serializer):
    password = StrictPasswordField()

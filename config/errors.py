from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


def error_response(
    code: str,
    message: str,
    status_code: int,
    fields: dict[str, list[str]] | None = None,
) -> Response:
    """Build the standard API error payload: {code, message, fields}."""
    return Response(
        {
            "code": code,
            "message": message,
            "fields": fields or {},
        },
        status=status_code,
    )


def _normalize_fields(data: object) -> dict[str, list[str]]:
    if not isinstance(data, dict):
        return {}
    normalized: dict[str, list[str]] = {}
    for key, value in data.items():
        if isinstance(value, list):
            normalized[str(key)] = [str(item) for item in value]
        else:
            normalized[str(key)] = [str(value)]
    return normalized


_STATUS_DEFAULT_CODES = {
    status.HTTP_400_BAD_REQUEST: "validation_error",
    status.HTTP_401_UNAUTHORIZED: "not_authenticated",
    status.HTTP_403_FORBIDDEN: "permission_denied",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
}


def custom_exception_handler(exc: Exception, context: dict) -> Response | None:
    """Wrap DRF exceptions in the standard {code, message, fields} shape."""
    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, ValidationError):
        fields = _normalize_fields(response.data)
        message = (
            str(response.data[0])
            if isinstance(response.data, list) and response.data
            else "Validation failed."
        )
        return Response(
            {"code": "validation_error", "message": message, "fields": fields},
            status=response.status_code,
            headers=response.headers,
        )

    detail = response.data.get("detail") if isinstance(response.data, dict) else None
    code = getattr(detail, "code", None) or _STATUS_DEFAULT_CODES.get(
        response.status_code, "error"
    )
    message = str(detail) if detail is not None else "Request failed."

    return Response(
        {"code": str(code), "message": message, "fields": {}},
        status=response.status_code,
        headers=response.headers,
    )

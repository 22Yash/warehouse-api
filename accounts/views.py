from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.errors import error_response

from .models import User
from .permissions import IsAdminRole
from .serializers import (
    LoginSerializer,
    ResetPasswordSerializer,
    UserAdminListSerializer,
    UserCreateSerializer,
    UserSummarySerializer,
    UserUpdateSerializer,
)
from .services import (
    AccountServiceError,
    create_managed_user,
    reset_managed_user_password,
    update_managed_user,
)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]

        user = authenticate(request=request, username=username, password=password)
        if user is None or not user.is_active:
            return error_response(
                code="invalid_credentials",
                message="Invalid username or password",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                "token": token.key,
                "user": UserSummarySerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            UserSummarySerializer(request.user).data,
            status=status.HTTP_200_OK,
        )


class UserListCreateView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        users = User.objects.order_by("id")
        return Response(
            UserAdminListSerializer(users, many=True).data,
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            user = create_managed_user(
                username=data["username"],
                password=data["password"],
                role=data["role"],
            )
        except AccountServiceError as err:
            return error_response(
                code=err.code,
                message=err.message,
                status_code=err.status_code,
                fields=err.fields,
            )

        return Response(
            UserAdminListSerializer(user).data,
            status=status.HTTP_201_CREATED,
        )


class UserUpdateView(APIView):
    permission_classes = [IsAdminRole]

    def patch(self, request, user_id: int):
        serializer = UserUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            user = update_managed_user(
                user_id=user_id,
                role=data.get("role"),
                is_active=data.get("is_active"),
            )
        except AccountServiceError as err:
            return error_response(
                code=err.code,
                message=err.message,
                status_code=err.status_code,
                fields=err.fields,
            )

        return Response(
            UserAdminListSerializer(user).data,
            status=status.HTTP_200_OK,
        )


class UserResetPasswordView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, user_id: int):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = reset_managed_user_password(
                user_id=user_id,
                password=serializer.validated_data["password"],
            )
        except AccountServiceError as err:
            return error_response(
                code=err.code,
                message=err.message,
                status_code=err.status_code,
                fields=err.fields,
            )

        return Response(
            UserAdminListSerializer(user).data,
            status=status.HTTP_200_OK,
        )

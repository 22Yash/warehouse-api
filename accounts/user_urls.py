from django.urls import path

from .views import UserListCreateView, UserResetPasswordView, UserUpdateView

urlpatterns = [
    path("", UserListCreateView.as_view(), name="user-list-create"),
    path("<int:user_id>/", UserUpdateView.as_view(), name="user-update"),
    path(
        "<int:user_id>/reset-password/",
        UserResetPasswordView.as_view(),
        name="user-reset-password",
    ),
]

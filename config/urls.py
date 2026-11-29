from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from warehouse.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/users/", include("accounts.user_urls")),
    path("api/", include("warehouse.urls")),
]

if settings.DEBUG:
    urlpatterns += [
        path("admin/", admin.site.urls),
    ]

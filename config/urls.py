from django.conf import settings
from django.contrib import admin
from django.urls import path

from warehouse.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
]

if settings.DEBUG:
    urlpatterns += [
        path("admin/", admin.site.urls),
    ]

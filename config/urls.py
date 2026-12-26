"""Корневые маршруты проекта.

Аутентификация живёт на уровне проекта (accounts/...), а не внутри
приложения todo: стандартные имена login/logout/password_change
Django ожидает найти глобально, без namespace приложения.
"""

from django.contrib import admin
from django.contrib.auth.views import (
    LogoutView,
    PasswordChangeDoneView,
    PasswordChangeView,
)
from django.urls import include, path

from todo.views import TodoLoginView, register

from . import views

urlpatterns = [
    path("health", views.health_check, name="health"),
    path("admin/", admin.site.urls),
    # --- Аутентификация (модуль 5) ---
    path("accounts/login/", TodoLoginView.as_view(), name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/register/", register, name="register"),
    path(
        "accounts/password-change/",
        PasswordChangeView.as_view(
            template_name="registration/password_change_form.html"
        ),
        name="password_change",
    ),
    path(
        "accounts/password-change/done/",
        PasswordChangeDoneView.as_view(
            template_name="registration/password_change_done.html"
        ),
        name="password_change_done",
    ),
    path("", include("todo.urls")),
]

"""Настройки учебного проекта TodoApp (модуль 6: сложные запросы).

База по умолчанию — SQLite. Переменная окружения DATABASE_URL переключает
проект на PostgreSQL (см. docker-compose.yml): хранимые функции и процедуры
из модуля 6 доступны только там.
"""

import os
from pathlib import Path
from urllib.parse import unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "django-insecure-course-only-change-me"
DEBUG = True
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "todo",
    "django_extensions",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Ставит заголовок Content-Security-Policy (SECURE_CSP ниже) и nonce.
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Даёт {{ csp_nonce }} и {% csp_nonce_attr %} в шаблонах.
                "django.template.context_processors.csp",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

def _database_from_url(url: str) -> dict:
    """Разобрать DATABASE_URL вида postgres://user:pass@host:5432/dbname."""
    parsed = urlparse(url)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ImproperlyConfigured(
            "DATABASE_URL должен начинаться с postgres:// или postgresql://"
        )
    if not parsed.path.lstrip("/"):
        raise ImproperlyConfigured("В DATABASE_URL не указано имя базы данных")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": parsed.path.lstrip("/"),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "localhost",
        "PORT": str(parsed.port or 5432),
    }


_database_url = os.environ.get("DATABASE_URL", "").strip()
if _database_url:
    DATABASES = {"default": _database_from_url(_database_url)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "ru-ru"
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True

# --- Аутентификация (модуль 5) ---
# Куда вести анониму: login_required сам добавит ?next=<исходный адрес>.
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "todo:project_list"
LOGOUT_REDIRECT_URL = "todo:project_list"

# --- Безопасность (модуль 5) ---
# Ставим явно, хотя часть совпадает с умолчаниями Django.
SECURE_CONTENT_TYPE_NOSNIFF = True  # X-Content-Type-Options: nosniff
X_FRAME_OPTIONS = "DENY"  # запрет встраивания сайта в чужие iframe

# Content-Security-Policy. Внешние CSS/JS Bootstrap грузятся с jsDelivr,
# поэтому хост разрешён явно; инлайн-скриптам нужен nonce (CSP.NONCE),
# в шаблонах это {% csp_nonce_attr %}. Для style оставлен unsafe-inline:
# Bootstrap ставит инлайн-стили сам, без этого ломается вёрстка уведомлений.
SECURE_CSP = {
    "default-src": {CSP.SELF},
    "base-uri": {CSP.SELF},
    "object-src": {CSP.NONE},
    "frame-ancestors": {CSP.SELF},
    "script-src": {CSP.SELF, "https://cdn.jsdelivr.net", CSP.NONCE},
    "style-src": {CSP.SELF, "https://cdn.jsdelivr.net", CSP.UNSAFE_INLINE},
    "img-src": {CSP.SELF, "data:"},
    "font-src": {CSP.SELF, "https://cdn.jsdelivr.net", "data:"},
    "connect-src": {CSP.SELF},
}

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Django 6.1: новый способ настройки почты.
# В модуле 8 заменим console backend на SMTP.
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    },
}

import os
from django.core.management.utils import get_random_secret_key

from .paths import storage_path

STORAGE = storage_path()
STORAGE.mkdir(parents=True, exist_ok=True)

secret_file = STORAGE / ".secret"
if not secret_file.exists():
    try:
        with secret_file.open("x", encoding="ascii") as output:
            output.write(get_random_secret_key())
    except FileExistsError:
        pass
SECRET_KEY = os.getenv("CYCLING_SECRET", "") or secret_file.read_text(encoding="ascii")
DEBUG = os.getenv("CYCLING_DEBUG") == "1"
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]", "testserver"]
CSRF_TRUSTED_ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes",
    "rest_framework", "cycling",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "config.middleware.LocalApiCsrfMiddleware",
]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3", "NAME": STORAGE / "cycling.sqlite3",
    "OPTIONS": {"timeout": 30, "transaction_mode": "IMMEDIATE"},
}}
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}
TIME_ZONE = os.getenv("CYCLING_TIME_ZONE", "America/Costa_Rica")
LANGUAGE_CODE = "es"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
FILE_UPLOAD_MAX_MEMORY_SIZE = 512 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 25
SECURE_REFERRER_POLICY = "no-referrer"

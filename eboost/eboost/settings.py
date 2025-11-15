from pathlib import Path
import os
from datetime import timedelta
import CONSTANTS
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# root directory of the project
REAL_BASE_DIR = Path(__file__).resolve().parent.parent.parent

load_dotenv(REAL_BASE_DIR / ".env")

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/4.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = "django-insecure-yt%gs43o0$&t0twn!ar1--%e-09-0!cibzekl&bfd8i0^w@$dp"

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = CONSTANTS.DEBUG

## DOMAIN RELATED
DOMAIN_PROTOCOL = CONSTANTS.DOMAIN_PROTOCOL
DOMAIN_NAME = CONSTANTS.DOMAIN_NAME

ALLOWED_HOSTS = [
    # Below is also used for sharing cookies across subdomains
    ".eboostpf.com",
    # If logged into app.eboostmobile.com, could also access api
    ".eboostmobile.com",
    "172.26.12.120",
    "52.13.4.32",
    "65.2.143.191",
    ".localhost",
    "3.131.230.39",
    "127.0.0.1",
    "35.86.171.63",
]

# Application definition

SHARED_APPS = [
    "django_tenants",
    "tenant",
    "onboarding",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "sharedapp",
    "corsheaders",
    "rest_framework.authtoken",
    "dj_rest_auth",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.auth0",
    "dj_rest_auth.registration",
    "django_celery_beat",
    "silk",
    "storages",
]

TENANT_APPS = (
    "telemetry",
    "client",
    "onboarding",
    "crudops",
    "alertman",
    "oauthapp",
    "charger",
    "camera",
    "maintenance",
    "alarms",
)

# Debug Toolbar - Only in development
if CONSTANTS.DEBUG:
    SHARED_APPS += ["debug_toolbar"]

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:3000",  # react app local dev
    "https://*.eboostpf.com",
    "https://*.eboostmobile.com",
]

INSTALLED_APPS = list(SHARED_APPS) + [
    app for app in TENANT_APPS if app not in SHARED_APPS
]

TENANT_MODEL = "tenant.Tenant"  # app.Model

TENANT_DOMAIN_MODEL = "tenant.Domain"  # app.Model

MIDDLEWARE = [
    # "client.middleware.StructuredLoggingMiddleware",  # Modify the structure  of requests for Logdy
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django_tenants.middleware.main.TenantMainMiddleware",
    "client.middleware.IpLoggingMiddleware",  # Collect IP address of requests
    # Whitenoise for static contents
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "client.middleware.schema_middleware",  # custom middleware for request.schema
    "silk.middleware.SilkyMiddleware",
]

# Debug Toolbar Middleware - Only in development
if CONSTANTS.DEBUG:
    MIDDLEWARE += ["debug_toolbar.middleware.DebugToolbarMiddleware"]


ROOT_URLCONF = "eboost.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [os.path.join(REAL_BASE_DIR)],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.debug",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# WSGI_APPLICATION = "eboost.wsgi.application"

ASGI_APPLICATION = "eboost.asgi.application"

# Database

DATABASES = CONSTANTS.DATABASES
DATABASE_ROUTERS = ("django_tenants.routers.TenantSyncRouter",)

# Password validation
# https://docs.djangoproject.com/en/4.1/ref/settings/#auth-password-validators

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


# ======================================
# Enable below LOGGING for verbose console logs
# ======================================

# Disable default logging:
# https://docs.djangoproject.com/en/5.2/topics/logging/#configuring-logging
# LOGGING_CONFIG = None

LOGGING = CONSTANTS.LOGGING

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True

SHOW_PUBLIC_IF_NO_TENANT_FOUND = True

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/4.1/howto/static-files/

STATIC_URL = "static/"
# https://whitenoise.readthedocs.io/en/latest/django.html#make-sure-staticfiles-is-configured-correctly
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "https://app.eboostpf.com",
    "https://dev.eboostpf.com",
    "https://api.eboostpf.com",
    "https://api-dev.eboostpf.com",
    "https://api.eboostmobile.com",
    "https://app.eboostmobile.com",
    "https://devapi-realmv2.eboostpf.com",
    "https://dev-realmv2.eboostpf.com",
    "http://dev.eboostmobile.com:3003",
]

CORS_ALLOW_HEADERS = (
    "accept",
    "authorization",
    "content-type",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
    "customer",  # For requesting data of a specific schema
)
CORS_ALLOW_CREDENTIALS = True

# Custom user model
AUTH_USER_MODEL = "tenant.LocalUserAccounts"

# Related to auth0 for dj-rest-auth
SOCIALACCOUNT_PROVIDERS = {
    "auth0": {
        "AUTH0_URL": CONSTANTS.AUTH0_URL,
        "OAUTH_PKCE_ENABLED": True,
    },
    "microsoft": {
        'TENANT': 'common',
        "SCOPE": [
            "openid",
            "profile",
            "email",
            "User.Read",
        ],
    },
   'github': {
        'SCOPE': [
            'user',
            'repo',
            'read:org',
        ],
    }
}


# https://docs.allauth.org/en/latest/account/configuration.html
ACCOUNT_EMAIL_REQUIRED = True
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_USER_MODEL_EMAIL_FIELD = "email"
ACCOUNT_UNIQUE_EMAIL = True

# https://docs.allauth.org/en/latest/account/configuration.html

DEFAULT_RENDERER_CLASSES = ("rest_framework.renderers.JSONRenderer",)

if DEBUG:
    DEFAULT_RENDERER_CLASSES = DEFAULT_RENDERER_CLASSES + (
        "rest_framework.renderers.BrowsableAPIRenderer",
    )
else:
    DEFAULT_RENDERER_CLASSES = ("rest_framework.renderers.JSONRenderer",)


REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework.authentication.TokenAuthentication",
        # "rest_framework.authentication.SessionAuthentication",
        "dj_rest_auth.jwt_auth.JWTCookieAuthentication",
    ),
    "DEFAULT_RENDERER_CLASSES": DEFAULT_RENDERER_CLASSES,
    "DEFAULT_SCHEMA_CLASS": "rest_framework.schemas.coreapi.AutoSchema",
    "EXCEPTION_HANDLER": "client.views.custom_exception_handler",
    # "EXCEPTION_HANDLER": "client.views.custom_exception_handler_v2",
}


# SIMPLE JWT SETTINGS and RESTAUTH settings
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(days=30),
    # "REFRESH_TOKEN_LIFETIME": timedelta(days=32),
    "ROTATE_REFRESH_TOKENS": False,  # disables refresh token for time being
}
REST_AUTH = {
    "USE_JWT": True,
    "JWT_AUTH_COOKIE": "realm-accesstoken",
    # Enable/Disable Refresh token feature below
    # "JWT_AUTH_REFRESH_COOKIE": "realm-refreshtoken",
}

# https://docs.djangoproject.com/en/5.0/ref/settings/#session-cookie-domain
# This should be like (allow subdomain) ".eboostmobile.com"
SESSION_COOKIE_DOMAIN = CONSTANTS.SESSION_COOKIE_DOMAIN

# https://docs.djangoproject.com/en/5.0/ref/settings/#csrf-cookie-domain
# This should be like (allow subdomain) ".eboostmobile.com"
CSRF_COOKIE_DOMAIN = CONSTANTS.SESSION_COOKIE_DOMAIN

# Additional security settings
# https://docs.djangoproject.com/en/5.0/ref/settings/#session-cookie-httponly
SESSION_COOKIE_HTTPONLY = True

# Celery settings
CELERY_BROKER_URL = CONSTANTS.CELERY_BROKER_URL
# CELERY_TIMEZONE = "UTC"

# to store static files like xls, images, etc
MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "reports", "media")

# https://docs.djangoproject.com/en/5.1/ref/settings/#storages
STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
broker_connection_retry_on_startup = True
# https://silk.readthedocs.io/en/latest/configuration.html#authentication-authorisation
SILKY_AUTHENTICATION = True

# loading aws credentials from env
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
AWS_STORAGE_BUCKET_NAME = os.environ.get("AWS_STORAGE_BUCKET_NAME")
AWS_S3_REGION_NAME = os.environ.get("AWS_S3_REGION_NAME")


# Django Debug Toolbar Configuration - Only in development
if CONSTANTS.DEBUG:
    DEBUG_TOOLBAR_CONFIG = {
        "SHOW_TOOLBAR_CALLBACK": lambda request: True,  # Always show in debug mode
        "SHOW_COLLAPSED": True,  # Start collapsed
    }

# General Logging structure
from .logging_config import setup_logging

logger = setup_logging(BASE_DIR)

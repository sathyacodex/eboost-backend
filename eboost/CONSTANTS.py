# Local eboost_local
import json
import logging
import os

# DATABASES = {
#     "default": {
#         "ENGINE": "django_tenants.postgresql_backend",
#         "NAME": os.getenv("POSTGRES_DB", "new_db"),
#         "USER": os.getenv("POSTGRES_USER", "user_sathya"),
#         "PASSWORD": os.getenv("POSTGRES_PASSWORD", "cvbnm,./"),
#         "HOST": os.getenv("POSTGRES_HOST", "db"),  # Changed from localhost to 'db'
#         "PORT": os.getenv("POSTGRES_PORT", "5432"),
#     }
# }

LOGGING = None

# Local configuration for testing
DATABASES = {
    "default": {
        "ENGINE": "django_tenants.postgresql_backend",
        "NAME": "telemetry",
        "USER": "user_sathya",
        "PASSWORD": "cvbnm,./",
        "HOST": "localhost",  # Changed from localhost to 'postgres'
        "PORT": "5432",
    }
}


# DEV eboostpf.com
# DATABASES = {
#     "default": {
#         "ENGINE": "django_tenants.postgresql_backend",
#         "NAME": "eboost_v3_dev",
#         "USER": "eboostmaster",
#         "PASSWORD": "p$ql@eboo$tage",
#         "HOST": "54.189.199.91",
#         "PORT": "5432",
#     }
# }

# Prod ----
# DATABASES = {
#     "default": {
#         "ENGINE": "django_tenants.postgresql_backend",
#         "NAME": "eboostdev_v3rel",
#         "USER": "postgres",
#         "PASSWORD": "p$ql@eboo$td3v",
#         "HOST": "3.131.230.39",
#         "PORT": "5432",
#     }
# }

# new_dev
# DATABASES = {
#     "default": {
#         "ENGINE": "django.db.backends.postgresql",
#         "NAME": "flattenedv2",
#         "USER": "postgres",
#         "PASSWORD": "postgres@betadev",
#         "HOST": "44.253.65.51",
#         "PORT": "5432",
#     }
# }

WEATHER_API_KEY = "71b28171d47ef7ed490614b834c1fab9"

# debug. With False, static files won't be served else
DEBUG = True

# domain protocol
DOMAIN_PROTOCOL = "https"
"""
For localhost use PROTOCOL as 'http' and DOMAIN as 'localhost'.
If its hosted somewhere, it should be, 'https' and 'dev.domain.com'
"""
DOMAIN_NAME = "dev.eboostpf.com"

OAUTH_CALLBACK_URL = "https://dev.eboostpf.com"
SESSION_COOKIE_DOMAIN = ".eboostpf.com"

# # Set when its local system
LOGGING = None

# LOGGING = {
#     "version": 1,
#     "disable_existing_loggers": False,
#     "handlers": {
#         "console": {
#             "level": "DEBUG",
#             "class": "logging.StreamHandler",
#         },
#     },
#     "loggers": {
#         "django.db.backends": {
#             "handlers": ["console"],
#             "level": "DEBUG",
#             "propagate": False,
#         },
#     },
# }

# Settings related to auth0
SOCIALACCOUNT_PROVIDERS = {
    "auth0": {
        "AUTH0_URL": "https://eboost.us.auth0.com",
        "OAUTH_PKCE_ENABLED": True,
    }
}

AUTH0_URL = "https://eboost.us.auth0.com"

# Freshdesk
FRESHDESK_API_ENDPOINT = "https://pioneeremobility.freshdesk.com/api/v2/tickets"
FRESHDESK_TOKEN = "Basic ZTFRUU5acGtQWThBeGt5bGI0cDQ6WA=="

# reports/carbone related
# carbone cloud api +mitch
CARBONE_API_URL = "https://api.carbone.io/"
# productionkey key of mitch
CARBONE_API_KEY = "eyJhbGciOiJFUzUxMiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiIxMTI0NjYzMDc2NzE4NzA2MDYzIiwiYXVkIjoiY2FyYm9uZSIsImV4cCI6MjQwNTc5NDQyMiwiZGF0YSI6eyJ0eXBlIjoicHJvZCJ9fQ.AJUlqawSPk5hLRAN5-Yoeec0aOFycxcG9bC6RZNZQWjBtKnWVbs9YI0niKGfRnAGPH3O5rHW4BXeuJUbN9nsOwK2AWSp5_NbKJlyyR_RoG2HJFnVrD_BuucOQHa1YbXE9Y9K1-cKst8iDKwLjj_sSr_7e8pYepIQyyMjCBV4D1pTKf2x"

# test key of mitch
# CARBONE_API_KEY ="test_eyJhbGciOiJFUzUxMiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiIxMTI0NjYzMDc2NzE4NzA2MDYzIiwiYXVkIjoiY2FyYm9uZSIsImV4cCI6MjQwNTc4NTQ4NiwiZGF0YSI6eyJ0eXBlIjoidGVzdCJ9fQ.AAzL0SHo0ul9GO4YgeSyMExAXzO2SE5J2iWTXZASwg2MzG3Qb8JFwyyv2124glnx6BOIWCW9JU9EJ0n8UNv0271PAOQlnAGwUXNZ9wKKrKw-vCTKg-Lasio9-Nn8eQmA8RlGq55SAk45Olqeik4ENwCoxH6zSAztyVKxpEMVFIVK90-I"

EMAIL_ADDR = "support@eboostmobile.com"
EMAIL_PASS = "zmfmzbfvsajylnhi"
EMAIL_NAME = "e-Boost Reports"
emaildata = {
    "subject": "Sample Report",
    "comment": "some comment",
    "notify": "manju@sequoiaat.com",
    "requested_by": "manju",
    #  "cc":["manju@sequoiaat.com","ben.shaji@sequoiaat.com","gautham@sequoiaat.com","raghu@sequoiaat.com"]
    "cc": ["manju@sequoiaat.com"],
}

EMAIL_SUBJECT = "[DEV]"
# TOGGLE authentication FOR TESTING!!!
DISABLE_AUTH = False

# Celery settings
CELERY_BROKER_URL = 'redis://redis:6379/0'

DOMAIN_URL = "https://api.eboostpf.com"
HTMLTOPDF_CARBONEID = "98060040e39a61561381ba144f394c0b39b32f3ab3f8839b4b1a1d051f6763d4"
LOCATION_HISTORY_SECRET_KEY = "f8d7c6b5a4938271605948372615038472951734602857194738251940375829"